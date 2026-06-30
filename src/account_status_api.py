"""
account_status_api.py
Drives the post-signup flow for client (submitter) users:
  GET  /api/my-account-status   → tells the frontend which screen to show
  POST /api/select-package      → self-service: client user picks a package, generates 1-Bill payment

Account status stages (returned as `stage`):
  no_package        → user has not selected a package yet
  payment_pending    → payment voucher generated, awaiting 1-Bill confirmation
  awaiting_verification → payment confirmed, waiting for admin to set FBR production token manually
  locked_quota_exhausted → subscription active but invoice quota used up; needs upgrade payment
  locked_expired      → subscription's valid_to date has passed
  active             → fully verified, has quota remaining, can submit invoices
"""
from datetime import datetime
from typing import Optional, Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import src.api_models as models
import src.mongo_storage as mongo_storage
import src.middlewares as middlewares
from src.constants import CLIENTS_CN, PACKAGES_CN, CLIENT_SUBSCRIPTIONS_CN, CLINK_PAYMENTS_CN, INVOICES_CN
from src.acl import ACL

try:
    from src.clink_service import generate_clink_payment, _due_date_str
except Exception:
    generate_clink_payment = None

    def _due_date_str(days=7):
        from datetime import timedelta
        return (datetime.utcnow() + timedelta(days=days)).strftime("%Y-%m-%d")

router = APIRouter(prefix="/api")


class SelectPackageRequest(BaseModel):
    package_id: str


class AccountStatusResponse(BaseModel):
    stage: str
    client_id: Optional[str] = None
    client: Optional[dict] = None
    subscription: Optional[dict] = None
    pending_payment: Optional[dict] = None
    invoices_used: int = 0
    invoices_quota: int = 0
    invoices_remaining: int = 0
    message: Optional[str] = None


@router.get(ACL["my_account_status"]["endpoint"], summary=ACL["my_account_status"]["summary"], tags=["Account Status"])
def my_account_status(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> AccountStatusResponse:
    # Super admins / portal staff don't go through this flow.
    if not user.clientId:
        return AccountStatusResponse(stage="active", message="Portal staff account — no subscription flow applies.")

    client = mongo_storage.get_doc_by_id(CLIENTS_CN, user.clientId)
    if not client:
        raise HTTPException(
            status_code=404, detail="Associated client record not found.")

    client_public = {
        "id": client["_id"],
        "sellerNTNCNIC": client.get("sellerNTNCNIC"),
        "sellerBusinessName": client.get("sellerBusinessName"),
        "verified": client.get("verified", False),
        "productionToken": bool(client.get("productionToken")),
    }

    # 1. Look for an active subscription
    sub = mongo_storage.get_doc_by_filter(
        CLIENT_SUBSCRIPTIONS_CN, {
            "client_id": user.clientId, "status": "active"}
    )

    if not sub:
        # 2. No active subscription yet — check for a pending (unpaid) Clink payment
        pending_payment = mongo_storage.get_doc_by_filter(
            CLINK_PAYMENTS_CN, {
                "client_id": user.clientId, "status": "pending"}
        )
        if pending_payment:
            pkg = mongo_storage.get_doc_by_id(
                PACKAGES_CN, pending_payment.get("package_id"))
            pending_payment["id"] = pending_payment.pop("_id")
            if pkg:
                pending_payment["package_name"] = pkg.get("name")
            return AccountStatusResponse(
                stage="payment_pending",
                client_id=user.clientId,
                client=client_public,
                pending_payment=pending_payment,
                message="Payment voucher generated. Awaiting 1-Bill confirmation."
            )

        return AccountStatusResponse(
            stage="no_package",
            client_id=user.clientId,
            client=client_public,
            message="Please select a subscription package to get started."
        )

    sub["id"] = sub.pop("_id")
    pkg = mongo_storage.get_doc_by_id(PACKAGES_CN, sub.get("package_id"))
    if pkg:
        pkg["id"] = pkg.pop("_id")
        sub["package"] = pkg

    # 3. Subscription exists — check expiry
    valid_to = sub.get("valid_to")
    if isinstance(valid_to, str):
        try:
            valid_to = datetime.fromisoformat(valid_to)
        except Exception:
            valid_to = None

    if valid_to and valid_to < datetime.utcnow():
        return AccountStatusResponse(
            stage="locked_expired",
            client_id=user.clientId,
            client=client_public,
            subscription=sub,
            message="Your subscription has expired. Please renew to continue submitting invoices."
        )

    # 4. Check FBR verification (admin must manually set productionToken)
    if not client.get("productionToken") or not client.get("verified"):
        return AccountStatusResponse(
            stage="awaiting_verification",
            client_id=user.clientId,
            client=client_public,
            subscription=sub,
            message="Payment confirmed. Our team is registering your business on FBR's portal — this usually takes 1-2 business days."
        )

    # 5. Compute invoice usage against quota
    submitted_count = mongo_storage.count_coll(
        INVOICES_CN,
        {
            "client_id": user.clientId,
            "status": "submitted",
            "deleted": False,
            "updated_at": {"$gte": sub.get("valid_from", datetime.min)},
        }
    )
    quota = sub.get("invoices_quota", 0)
    remaining = max(0, quota - submitted_count)

    if remaining <= 0:
        return AccountStatusResponse(
            stage="locked_quota_exhausted",
            client_id=user.clientId,
            client=client_public,
            subscription=sub,
            invoices_used=submitted_count,
            invoices_quota=quota,
            invoices_remaining=0,
            message=f"You have used all {quota} invoices included in your package. Pay Rs. 5,000 to upgrade and continue."
        )

    # 6. All good — fully active
    return AccountStatusResponse(
        stage="active",
        client_id=user.clientId,
        client=client_public,
        subscription=sub,
        invoices_used=submitted_count,
        invoices_quota=quota,
        invoices_remaining=remaining,
    )


@router.post(ACL["self_select_package"]["endpoint"], summary=ACL["self_select_package"]["summary"], tags=["Account Status"])
async def self_select_package(
    request: SelectPackageRequest,
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)]
):
    """Client (submitter) user selects a package for their own client and generates a Clink/1-Bill payment."""
    if not user.clientId:
        raise HTTPException(
            status_code=400, detail="Only client users can select a package.")

    client = mongo_storage.get_doc_by_id(CLIENTS_CN, user.clientId)
    if not client:
        raise HTTPException(
            status_code=404, detail="Associated client record not found.")

    package = mongo_storage.get_doc_by_id(PACKAGES_CN, request.package_id)
    if not package or not package.get("is_active"):
        raise HTTPException(
            status_code=404, detail="Package not found or inactive.")

    if package.get("contact_for_more"):
        raise HTTPException(
            status_code=400,
            detail="This plan requires custom pricing. Please call 0300-5174187 for a quote."
        )

    # Prevent duplicate pending payments for the same package
    existing = mongo_storage.get_doc_by_filter(
        CLINK_PAYMENTS_CN, {"client_id": user.clientId,
                            "package_id": request.package_id, "status": "pending"}
    )
    if existing:
        existing["id"] = existing.pop("_id")
        return {"detail": "A payment voucher already exists for this package.", "payment": existing}

    if generate_clink_payment is None:
        raise HTTPException(
            status_code=500, detail="Payment gateway is not configured.")

    # Need full user doc for CNIC etc. — re-fetch the raw admin doc since `models.User` strips password.
    user_doc = mongo_storage.find_admin_by_id(user.id)

    try:
        result = await generate_clink_payment(
            total_amount=package["price"],
            applicant_cnic=_extract_cnic(client.get("sellerNTNCNIC", "")),
            applicant_name=f"{user_doc.get('firstName', '')} {user_doc.get('lastName', '')}".strip(
            ) or client.get("sellerBusinessName"),
            applicant_father_name=client.get("sellerBusinessName", ""),
            applicant_cell=user_doc.get("cellNumber1", ""),
            applicant_email=user_doc.get("email", ""),
            applicant_ref=f"VIZEFBR-{user.clientId[:8]}-{user.id[:8]}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Payment gateway error: {str(e)}")

    payment_doc = {
        "client_id": user.clientId,
        "package_id": request.package_id,
        "amount": package["price"],
        "clink_id": result["clink_id"],
        "one_bill_consumer_no": result["one_bill_consumer_no"],
        "biller_no": result["biller_no"],
        "due_date": _due_date_str(7),
        "status": "pending",
        "paid_at": None,
        "generated_by": user.id,
    }
    payment_id = mongo_storage.save_as_new_doc(CLINK_PAYMENTS_CN, payment_doc)
    payment_doc["id"] = payment_id

    return {"detail": "Payment voucher generated successfully.", "payment": payment_doc}


def _extract_cnic(ntn_or_cnic: str) -> str:
    """Strip non-digits; Clink requires a 13-digit numeric CNIC."""
    digits = "".join(c for c in ntn_or_cnic if c.isdigit())
    return digits[-13:] if len(digits) >= 13 else digits.zfill(13)


@router.post("/upgrade-package", summary="Self-service: client pays Rs. 5,000 to upgrade after quota exhaustion", tags=["Account Status"])
async def self_upgrade_package(
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)]
):
    """Client (submitter) user pays the flat Rs. 5,000 upgrade fee for their own client."""
    if not user.clientId:
        raise HTTPException(
            status_code=400, detail="Only client users can request an upgrade.")

    client = mongo_storage.get_doc_by_id(CLIENTS_CN, user.clientId)
    if not client:
        raise HTTPException(
            status_code=404, detail="Associated client record not found.")

    sub = mongo_storage.get_doc_by_filter(
        CLIENT_SUBSCRIPTIONS_CN, {
            "client_id": user.clientId, "status": "active"}
    )
    if not sub:
        raise HTTPException(
            status_code=400, detail="No active subscription found to upgrade.")

    UPGRADE_AMOUNT = 5000.0

    # Prevent duplicate pending upgrade payments
    existing = mongo_storage.get_doc_by_filter(
        CLINK_PAYMENTS_CN,
        {"client_id": user.clientId,
            "subscription_id": sub["_id"], "status": "pending", "is_upgrade": True}
    )
    if existing:
        existing["id"] = existing.pop("_id")
        return {"detail": "An upgrade payment voucher already exists.", "payment": existing}

    if generate_clink_payment is None:
        raise HTTPException(
            status_code=500, detail="Payment gateway is not configured.")

    user_doc = mongo_storage.find_admin_by_id(user.id)

    try:
        result = await generate_clink_payment(
            total_amount=UPGRADE_AMOUNT,
            applicant_cnic=_extract_cnic(client.get("sellerNTNCNIC", "")),
            applicant_name=f"{user_doc.get('firstName', '')} {user_doc.get('lastName', '')}".strip(
            ) or client.get("sellerBusinessName"),
            applicant_father_name=client.get("sellerBusinessName", ""),
            applicant_cell=user_doc.get("cellNumber1", ""),
            applicant_email=user_doc.get("email", ""),
            applicant_ref=f"UPGRADE-{user.clientId[:8]}-{user.id[:8]}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Payment gateway error: {str(e)}")

    payment_doc = {
        "client_id": user.clientId,
        "package_id": sub.get("package_id", ""),
        "amount": UPGRADE_AMOUNT,
        "clink_id": result["clink_id"],
        "one_bill_consumer_no": result["one_bill_consumer_no"],
        "biller_no": result["biller_no"],
        "due_date": _due_date_str(7),
        "status": "pending",
        "paid_at": None,
        "generated_by": user.id,
        "is_upgrade": True,
        "subscription_id": sub["_id"],
    }
    payment_id = mongo_storage.save_as_new_doc(CLINK_PAYMENTS_CN, payment_doc)
    payment_doc["id"] = payment_id

    return {"detail": "Upgrade payment voucher generated successfully.", "payment": payment_doc}
