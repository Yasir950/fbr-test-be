"""
public_auth_api.py
Public (non-admin-gated) authentication endpoints:
  - POST /api/signup            → client self-registration (creates Client + admin user, adminType='submitter')
  - POST /api/forgot-password   → generates a reset token & "sends" a reset link (logs it; pluggable email sender)
  - POST /api/reset-password    → consumes the token and sets a new password
  - GET  /api/validate-reset-token → check token validity before showing the reset form
"""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field

import src.mongo_storage as mongo_storage
import src.encryption as encryption
import src.utils as utils
from src.constants import (
    ADMINS_CN, CLIENTS_CN, PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
)

router = APIRouter(prefix="/api")


# ─── Request / Response models ───────────────────────────────────────────────

class SignupRequest(BaseModel):
    # Personal / login details (mirrors AdminAddUserRequest minus adminType)
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=8)
    firstName: str = Field(..., min_length=2)
    lastName: str = Field(..., min_length=2)
    cellNumber1: str = Field(..., description="Primary cell number")
    cellNumber2: Optional[str] = None
    address: str = Field(..., min_length=5)
    email: EmailStr = Field(...,
                            description="Used for login recovery and notifications")

    # Business / client details (creates the Client document)
    sellerNTNCNIC: str = Field(..., description="Seller NTN/CNIC number")
    sellerBusinessName: str = Field(..., min_length=3)
    sellerProvince: str
    sellerAddress: str = Field(..., min_length=5)


class SignupResponse(BaseModel):
    detail: str = "Signup successful"
    token: str
    user_id: str
    client_id: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    detail: str = "If an account with that email exists, a reset link has been sent."
    # Only populated in dev/test environments where no real email sender is configured.
    dev_reset_token: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8)


class OperationSuccessful(BaseModel):
    detail: str = "Operation is successful."


# ─── Signup ───────────────────────────────────────────────────────────────────

@router.post("/signup", summary="Client self-registration", tags=["Public Auth"], response_model=SignupResponse)
async def signup(request: SignupRequest):
    # Username uniqueness
    if mongo_storage.find_user_by_field(collection=ADMINS_CN, match=request.username, field="username"):
        raise HTTPException(
            status_code=400, detail="This username is already registered.")

    # Email uniqueness
    if mongo_storage.find_user_by_field(collection=ADMINS_CN, match=request.email, field="email"):
        raise HTTPException(
            status_code=400, detail="This email is already registered.")

    # NTN uniqueness for the client business
    existing_client = mongo_storage.get_doc_by_filter(
        CLIENTS_CN, {"sellerNTNCNIC": request.sellerNTNCNIC, "deleted": False})
    if existing_client:
        raise HTTPException(
            status_code=400, detail="A business with this NTN/CNIC is already registered.")

    if len(request.password) < 8:
        raise HTTPException(
            status_code=400, detail="Password length must be at least 8 characters.")

    # 1. Create the Client (business) document.
    #    No tokens yet — sandboxToken/productionToken are set manually by admin once
    #    the package payment is confirmed and the client is registered on the FBR portal.
    client_content = {
        "sellerNTNCNIC": request.sellerNTNCNIC,
        "sellerBusinessName": request.sellerBusinessName,
        "sellerProvince": request.sellerProvince,
        "sellerAddress": request.sellerAddress,
        "ip": None,
        "sandboxToken": None,
        "productionToken": None,
        "active": True,
        "verified": False,      # becomes True once admin sets the production token
        "deleted": False,
        "deleteable": True,
        "managers": [],
    }
    client_id = mongo_storage.save_as_new_doc(CLIENTS_CN, client_content)

    # 2. Create the admin (login) user tied to this client, fixed adminType='submitter'.
    enc_password = encryption.encrypt(request.password)
    user_content = {
        "username": request.username.lower(),
        "password": enc_password,
        "active": True,
        # login is allowed immediately; FBR verification is separate (client.verified)
        "verified": True,
        "firstName": request.firstName,
        "lastName": request.lastName,
        "cellNumber1": request.cellNumber1,
        "cellNumber2": request.cellNumber2,
        "address": request.address,
        "email": request.email.lower(),
        "adminType": "submitter",   # fixed, not user-selectable
        "clientId": client_id,
        "deleted": False,
        "deleteable": True,
        "picture": None,
    }
    user_id = mongo_storage.save_as_new_doc(ADMINS_CN, user_content)

    # 3. Also attach this user as a manager of the client for visibility in admin panel.
    mongo_storage.update_doc(CLIENTS_CN, client_id, content={
                             "managers": [user_id]})

    # 4. Issue a login token immediately so the new user lands on the package-selection screen.
    access_token = utils.create_access_token({"_id": user_id})
    mongo_storage.update_doc(collection_name=ADMINS_CN,
                             doc_id=user_id, content={"token": access_token})

    return SignupResponse(token=access_token, user_id=user_id, client_id=client_id)


# ─── Forgot / Reset Password ─────────────────────────────────────────────────

@router.post("/forgot-password", summary="Request a password reset link", tags=["Public Auth"], response_model=ForgotPasswordResponse)
async def forgot_password(request: ForgotPasswordRequest):
    user_doc = mongo_storage.find_user_by_field(
        collection=ADMINS_CN, match=request.email, field="email")

    # Always return a generic success message to avoid leaking which emails are registered.
    generic_response = ForgotPasswordResponse()

    if not user_doc or user_doc.get("deleted"):
        return generic_response

    reset_token = utils.random_uuid()
    expiry = datetime.utcnow() + timedelta(minutes=PASSWORD_RESET_TOKEN_EXPIRE_MINUTES)

    mongo_storage.update_doc(
        ADMINS_CN, user_doc["_id"],
        content={"resetToken": reset_token, "resetTokenExpiry": expiry}
    )

    # Pluggable email sending — wire this to your SMTP/SES/SendGrid provider.
    # For now we log the link so it can be manually shared during development/testing.
    _send_reset_email(to_email=user_doc.get("email"), username=user_doc.get(
        "username"), reset_token=reset_token)

    import os
    is_dev = os.getenv("ENV", "development") != "production"

    return ForgotPasswordResponse(dev_reset_token=reset_token if is_dev else None)


@router.get("/validate-reset-token", summary="Check whether a password reset token is valid", tags=["Public Auth"], response_model=OperationSuccessful)
async def validate_reset_token(token: str = Query(...)):
    user_doc = mongo_storage.get_doc_by_filter(
        ADMINS_CN, {"resetToken": token})
    if not user_doc:
        raise HTTPException(
            status_code=400, detail="Invalid or expired reset link.")

    expiry = user_doc.get("resetTokenExpiry")
    if not expiry or expiry < datetime.utcnow():
        raise HTTPException(
            status_code=400, detail="This reset link has expired. Please request a new one.")

    return OperationSuccessful(detail="Token is valid.")


@router.post("/reset-password", summary="Reset password using a valid token", tags=["Public Auth"], response_model=OperationSuccessful)
async def reset_password(request: ResetPasswordRequest):
    user_doc = mongo_storage.get_doc_by_filter(
        ADMINS_CN, {"resetToken": request.token})
    if not user_doc:
        raise HTTPException(
            status_code=400, detail="Invalid or expired reset link.")

    expiry = user_doc.get("resetTokenExpiry")
    if not expiry or expiry < datetime.utcnow():
        raise HTTPException(
            status_code=400, detail="This reset link has expired. Please request a new one.")

    if len(request.new_password) < 8:
        raise HTTPException(
            status_code=400, detail="Password length must be at least 8 characters.")

    enc_password = encryption.encrypt(request.new_password)
    mongo_storage.update_doc(
        ADMINS_CN, user_doc["_id"],
        content={"password": enc_password, "resetToken": None,
                 "resetTokenExpiry": None, "token": None}
    )

    return OperationSuccessful(detail="Password has been reset successfully. You can now log in.")


# ─── Email sending (pluggable) ───────────────────────────────────────────────

def _send_reset_email(to_email: str, username: str, reset_token: str):
    """
    Replace this with a real email provider integration (SMTP, SES, SendGrid, etc).
    Currently logs the reset link so it is visible in server logs / console during development.
    """
    import os
    from src.configs import logger

    frontend_url = os.getenv("FRONTEND_BASE_URL", "http://localhost:4200")
    reset_link = f"{frontend_url}/reset-password?token={reset_token}"

    logger.warning(
        f"[PASSWORD RESET] To: {to_email} (username={username}) | Reset link: {reset_link} "
        f"| Expires in {PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes."
    )
    # TODO: integrate real email provider here, e.g.:
    # send_email(to=to_email, subject="Reset your password",
    #            body=f"Click here to reset your password: {reset_link}")
