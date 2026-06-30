"""
subscription_api.py
All routes for package management, client subscriptions, Clink payments,
and the 1-Bill acknowledgment webhook.
"""
from datetime import datetime
from typing import Optional, List, Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

import src.mongo_storage as mongo_storage
import src.middlewares as middlewares
import src.request_models as models_mod

try:
    import src.api_models as models
except ImportError:
    import src.api_models as models

from src.constants import (
    CLIENTS_CN, PACKAGES_CN, CLIENT_SUBSCRIPTIONS_CN, CLINK_PAYMENTS_CN, ADMINS_CN
)
from src.acl import ACL
import src.utils as utils

try:
    from src.clink_service import generate_clink_payment, _due_date_str
except Exception:
    generate_clink_payment = None

    def _due_date_str(days=7):
        from datetime import timedelta
        return (datetime.utcnow() + timedelta(days=days)).strftime("%Y-%m-%d")

router = APIRouter(prefix="/api")


# ─── Pydantic models ─────────────────────────────────────────────────────────

class PackageCreate(BaseModel):
    name: str
    price: float
    invoices_per_year: int
    description: Optional[str] = ""
    features: Optional[List[str]] = []
    contact_for_more: bool = False   # "contact us" flag for enterprise+
    is_active: bool = True


class PackageUpdate(PackageCreate):
    package_id: str


class GeneratePaymentRequest(BaseModel):
    client_id: str
    package_id: str
    applicant_cnic: str = Field(...,
                                description="13-digit CNIC without dashes")
    applicant_name: str
    applicant_father_name: str = Field(...,
                                       description="Business name is fine here")
    applicant_cell: str
    applicant_email: str


class ClinkAcknowledgeRequest(BaseModel):
    Clink_ID: str
    Payment_DateTime: str


class SetActiveSubscriptionRequest(BaseModel):
    """Admin manually activates a subscription after payment confirmed."""
    client_id: str
    clink_payment_id: str  # DB _id of the clink_payment doc


class UpgradeSubscriptionRequest(BaseModel):
    client_id: str
    subscription_id: str
    applicant_cnic: str
    applicant_name: str
    applicant_father_name: str
    applicant_cell: str
    applicant_email: str


# ─── Seed default packages ───────────────────────────────────────────────────

SEED_PACKAGES = [
    {
        "name": "Basic",
        "price": 5000,
        "invoices_per_year": 24,
        "avg_per_month": 1,
        "description": "Ideal for micro businesses. Average 1 invoice per month.",
        "features": [
            "24 invoices per year",
            "Average 1 invoice/month",
            "Valid: 1 Jul 2026 – 30 Jun 2027",
            "Email support",
        ],
        "contact_for_more": False,
        "is_active": True,
    },
    {
        "name": "Starter",
        "price": 10000,
        "invoices_per_year": 120,
        "avg_per_month": 10,
        "description": "For growing businesses with moderate invoice volume.",
        "features": [
            "120 invoices per year",
            "Average 10 invoices/month",
            "Valid: 1 Jul 2026 – 30 Jun 2027",
            "Priority email support",
        ],
        "contact_for_more": False,
        "is_active": True,
    },
    {
        "name": "Professional",
        "price": 15000,
        "invoices_per_year": 1200,
        "avg_per_month": 100,
        "description": "For established businesses with high invoice frequency.",
        "features": [
            "1,200 invoices per year",
            "Average 100 invoices/month",
            "Valid: 1 Jul 2026 – 30 Jun 2027",
            "Dedicated support",
        ],
        "contact_for_more": False,
        "is_active": True,
    },
    {
        "name": "Enterprise",
        "price": 25000,
        "invoices_per_year": 12000,
        "avg_per_month": 1000,
        "description": "For large operations with high-volume invoice submission.",
        "features": [
            "12,000 invoices per year",
            "Average 1,000 invoices/month",
            "Valid: 1 Jul 2026 – 30 Jun 2027",
            "Priority dedicated support",
        ],
        "contact_for_more": False,
        "is_active": True,
    },
    {
        "name": "Enterprise+",
        "price": 0,
        "invoices_per_year": 0,
        "avg_per_month": 0,
        "description": "For more than 1,000 invoices/month. Get an exclusive discount.",
        "features": [
            "Unlimited invoices",
            "Custom pricing",
            "Call 0300-5174187 for quote",
            "Exclusive discount available",
        ],
        "contact_for_more": True,
        "is_active": True,
    },
]


def seed_packages_if_empty():
    count = mongo_storage.count_coll(PACKAGES_CN, {"is_active": True})
    if count == 0:
        for pkg in SEED_PACKAGES:
            existing = mongo_storage.get_doc_by_filter(
                PACKAGES_CN, {"name": pkg["name"]})
            if not existing:
                mongo_storage.save_as_new_doc(PACKAGES_CN, pkg)


# ─── Package endpoints ───────────────────────────────────────────────────────

@router.get(ACL["list_packages"]["endpoint"], summary=ACL["list_packages"]["summary"], tags=["Subscriptions"])
def list_packages(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]):
    """List all active packages."""
    seed_packages_if_empty()
    docs = list(mongo_storage.list_coll(
        PACKAGES_CN, filter={"is_active": True}))
    for d in docs:
        d["id"] = d.pop("_id")
    return docs


@router.post(ACL["create_package"]["endpoint"], summary=ACL["create_package"]["summary"], tags=["Subscriptions"])
def create_package(
    request: PackageCreate,
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)]
):
    if user.adminType != "super":
        raise HTTPException(
            status_code=403, detail="Super admin access required")
    pkg_id = mongo_storage.save_as_new_doc(PACKAGES_CN, request.dict())
    return {"detail": "Package created", "id": pkg_id}


@router.put(ACL["update_package"]["endpoint"], summary=ACL["update_package"]["summary"], tags=["Subscriptions"])
def update_package(
    request: PackageUpdate,
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)]
):
    if user.adminType != "super":
        raise HTTPException(
            status_code=403, detail="Super admin access required")
    data = request.dict(exclude={"package_id"})
    modified = mongo_storage.update_doc(
        PACKAGES_CN, request.package_id, content=data)
    if not modified:
        raise HTTPException(status_code=404, detail="Package not found")
    return {"detail": "Package updated"}


@router.delete(ACL["delete_package"]["endpoint"], summary=ACL["delete_package"]["summary"], tags=["Subscriptions"])
def delete_package(
    package_id: str,
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)]
):
    if user.adminType != "super":
        raise HTTPException(
            status_code=403, detail="Super admin access required")
    modified = mongo_storage.update_doc(
        PACKAGES_CN, package_id, content={"is_active": False})
    if not modified:
        raise HTTPException(status_code=404, detail="Package not found")
    return {"detail": "Package deactivated"}


# ─── Client Subscription endpoints ──────────────────────────────────────────

@router.get(ACL["get_client_subscription"]["endpoint"], summary=ACL["get_client_subscription"]["summary"], tags=["Subscriptions"])
def get_client_subscription(
    client_id: str = Query(...),
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)] = None
):
    """Get the active (or latest) subscription for a client."""
    sub = mongo_storage.get_doc_by_filter(
        CLIENT_SUBSCRIPTIONS_CN,
        {"client_id": client_id, "status": "active"}
    )
    if not sub:
        sub = mongo_storage.get_doc_by_filter(
            CLIENT_SUBSCRIPTIONS_CN,
            {"client_id": client_id}
        )
    if not sub:
        return None

    sub["id"] = sub.pop("_id")
    # Fetch package info
    if sub.get("package_id"):
        pkg = mongo_storage.get_doc_by_id(PACKAGES_CN, sub["package_id"])
        if pkg:
            pkg["id"] = pkg.pop("_id")
            sub["package"] = pkg

    # Compute remaining invoices
    from src.constants import INVOICES_CN
    submitted = mongo_storage.count_coll(
        INVOICES_CN,
        {"client_id": client_id, "status": "submitted", "deleted": False,
         "updated_at": {"$gte": sub.get("valid_from", datetime.min)}}
    )
    sub["invoices_used"] = submitted
    sub["invoices_remaining"] = max(
        0, sub.get("invoices_quota", 0) - submitted)
    return sub


@router.get(ACL["list_client_subscriptions"]["endpoint"], summary=ACL["list_client_subscriptions"]["summary"], tags=["Subscriptions"])
def list_client_subscriptions(
    client_id: str = Query(...),
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)] = None
):
    docs = list(mongo_storage.list_coll(
        CLIENT_SUBSCRIPTIONS_CN,
        filter={"client_id": client_id},
        sorting=[("created_at", -1)]
    ))
    for d in docs:
        d["id"] = d.pop("_id")
        if d.get("package_id"):
            pkg = mongo_storage.get_doc_by_id(PACKAGES_CN, d["package_id"])
            if pkg:
                pkg["id"] = pkg.pop("_id")
                d["package"] = pkg
    return docs


# ─── Clink Payment Generation ────────────────────────────────────────────────

@router.post(ACL["generate_clink_payment"]["endpoint"], summary=ACL["generate_clink_payment"]["summary"], tags=["Subscriptions"])
async def generate_payment(
    request: GeneratePaymentRequest,
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)]
):
    if user.adminType != "super":
        raise HTTPException(
            status_code=403, detail="Super admin access required")

    # Validate client & package
    client = mongo_storage.get_doc_by_id(CLIENTS_CN, request.client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    package = mongo_storage.get_doc_by_id(PACKAGES_CN, request.package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")

    if package.get("contact_for_more"):
        raise HTTPException(
            status_code=400,
            detail="Enterprise+ requires manual pricing. Call 0300-5174187."
        )

    # Check for existing pending payment
    existing = mongo_storage.get_doc_by_filter(
        CLINK_PAYMENTS_CN,
        {"client_id": request.client_id,
            "package_id": request.package_id, "status": "pending"}
    )
    if existing:
        existing["id"] = existing.pop("_id")
        return {"detail": "Existing pending payment found", "payment": existing}

    # Generate Clink payment
    if generate_clink_payment is None:
        raise HTTPException(
            status_code=500, detail="Clink service not configured")

    try:
        result = await generate_clink_payment(
            total_amount=package["price"],
            applicant_cnic=request.applicant_cnic,
            applicant_name=request.applicant_name,
            applicant_father_name=request.applicant_father_name,
            applicant_cell=request.applicant_cell,
            applicant_email=request.applicant_email,
            applicant_ref=f"VIZEFBR-{request.client_id[:8]}-{utils.random_uuid()[:8]}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Clink gateway error: {str(e)}")

    # Save payment record
    payment_doc = {
        "client_id":             request.client_id,
        "package_id":            request.package_id,
        "amount":                package["price"],
        "clink_id":              result["clink_id"],
        "one_bill_consumer_no":  result["one_bill_consumer_no"],
        "biller_no":             result["biller_no"],
        "due_date":              _due_date_str(7),
        "status":                "pending",   # pending | paid | failed
        "paid_at":               None,
        "generated_by":          user.id,
    }
    payment_id = mongo_storage.save_as_new_doc(CLINK_PAYMENTS_CN, payment_doc)
    payment_doc["id"] = payment_id

    return {"detail": "Payment voucher generated", "payment": payment_doc}


# ─── 1-Bill Acknowledgment Webhook ──────────────────────────────────────────

@router.post("/payments/acknowledge", summary="1-Bill payment acknowledgment webhook", tags=["Subscriptions"])
async def acknowledge_payment(request: ClinkAcknowledgeRequest):
    """
    Called by Clink gateway when customer completes payment.
    Section 2.3 of the API spec.
    Must return Status_Code 1/2/0 format.
    """
    clink_id = request.Clink_ID

    payment = mongo_storage.get_doc_by_filter(
        CLINK_PAYMENTS_CN, {"clink_id": clink_id})
    if not payment:
        return [{"Status_Code": "0", "Status_Desc": f"Payment {clink_id} not found"}]

    if payment["status"] == "paid":
        return [{"Status_Code": "2", "Status_Desc": "Already Acknowledged"}]

    # Mark payment paid
    paid_at = datetime.utcnow()
    try:
        paid_at = datetime.strptime(
            request.Payment_DateTime, "%Y-%m-%d %H:%M:%S")
    except Exception:
        pass

    mongo_storage.update_doc(
        CLINK_PAYMENTS_CN, payment["_id"],
        content={"status": "paid", "paid_at": paid_at}
    )

    if payment.get("is_upgrade"):
        # Upgrade payment: top up the invoice quota on the existing active subscription
        # rather than creating a brand new one. Extends quota by the same package's
        # full yearly allotment (the policy is "Rs. 5,000 to continue using the service").
        sub_id = payment.get("subscription_id")
        sub = mongo_storage.get_doc_by_id(
            CLIENT_SUBSCRIPTIONS_CN, sub_id) if sub_id else None
        if not sub:
            sub = mongo_storage.get_doc_by_filter(
                CLIENT_SUBSCRIPTIONS_CN, {
                    "client_id": payment["client_id"], "status": "active"}
            )
        if sub:
            package = mongo_storage.get_doc_by_id(
                PACKAGES_CN, payment.get("package_id"))
            top_up_quota = package["invoices_per_year"] if package else 0
            new_quota = sub.get("invoices_quota", 0) + top_up_quota
            history_entry = {
                "amount": payment["amount"],
                "clink_id": payment["clink_id"],
                "added_quota": top_up_quota,
                "paid_at": paid_at,
            }
            mongo_storage.update_doc(
                CLIENT_SUBSCRIPTIONS_CN, sub["_id"],
                update={
                    "$set": {"invoices_quota": new_quota},
                    "$push": {"upgrade_history": history_entry}
                }
            )
        return [{"Status_Code": "1", "Status_Desc": "Acknowledged"}]

    # Create subscription record
    package = mongo_storage.get_doc_by_id(PACKAGES_CN, payment["package_id"])
    if package:
        valid_from = datetime(2026, 7, 1)
        valid_to = datetime(2027, 6, 30, 23, 59, 59)
        sub_doc = {
            "client_id":       payment["client_id"],
            "package_id":      payment["package_id"],
            "clink_payment_id": payment["_id"],
            "package_name":    package["name"],
            "price_paid":      payment["amount"],
            "invoices_quota":  package["invoices_per_year"],
            "valid_from":      valid_from,
            "valid_to":        valid_to,
            "status":          "active",
            "upgrade_history": [],
        }
        # Deactivate previous active subscription if any
        old_sub = mongo_storage.get_doc_by_filter(
            CLIENT_SUBSCRIPTIONS_CN,
            {"client_id": payment["client_id"], "status": "active"}
        )
        if old_sub:
            mongo_storage.update_doc(CLIENT_SUBSCRIPTIONS_CN, old_sub["_id"], content={
                                     "status": "superseded"})

        mongo_storage.save_as_new_doc(CLIENT_SUBSCRIPTIONS_CN, sub_doc)

    return [{"Status_Code": "1", "Status_Desc": "Acknowledged"}]


# ─── List all Clink payments for a client ────────────────────────────────────

@router.get("/admin/client/clink-payments", summary="List Clink payments for a client", tags=["Subscriptions"])
def list_clink_payments(
    client_id: str = Query(...),
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)] = None
):
    docs = list(mongo_storage.list_coll(
        CLINK_PAYMENTS_CN,
        filter={"client_id": client_id},
        sorting=[("created_at", -1)]
    ))
    for d in docs:
        d["id"] = d.pop("_id")
        if d.get("package_id"):
            pkg = mongo_storage.get_doc_by_id(PACKAGES_CN, d["package_id"])
            if pkg:
                d["package_name"] = pkg.get("name")
    return docs


# ─── Subscription Upgrade (Rs. 5,000 top-up) ─────────────────────────────────

@router.post(ACL["upgrade_subscription"]["endpoint"], summary=ACL["upgrade_subscription"]["summary"], tags=["Subscriptions"])
async def upgrade_subscription(
    request: UpgradeSubscriptionRequest,
    user: Annotated[models.User, Depends(
        middlewares.auth_admin_user_via_token)]
):
    """
    Generates a 5,000 PKR Clink payment for plan upgrade when quota is exhausted.
    On payment, the next package tier's quota is added to the subscription.
    """
    if user.adminType != "super":
        raise HTTPException(
            status_code=403, detail="Super admin access required")

    sub = mongo_storage.get_doc_by_id(
        CLIENT_SUBSCRIPTIONS_CN, request.subscription_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription not found")

    UPGRADE_AMOUNT = 5000.0

    try:
        result = await generate_clink_payment(
            total_amount=UPGRADE_AMOUNT,
            applicant_cnic=request.applicant_cnic,
            applicant_name=request.applicant_name,
            applicant_father_name=request.applicant_father_name,
            applicant_cell=request.applicant_cell,
            applicant_email=request.applicant_email,
            applicant_ref=f"UPGRADE-{request.client_id[:8]}-{utils.random_uuid()[:8]}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Clink gateway error: {str(e)}")

    payment_doc = {
        "client_id":            request.client_id,
        "package_id":           sub.get("package_id", ""),
        "amount":               UPGRADE_AMOUNT,
        "clink_id":             result["clink_id"],
        "one_bill_consumer_no": result["one_bill_consumer_no"],
        "biller_no":            result["biller_no"],
        "due_date":             _due_date_str(7),
        "status":               "pending",
        "paid_at":              None,
        "generated_by":         user.id,
        "is_upgrade":           True,
        "subscription_id":      request.subscription_id,
    }
    payment_id = mongo_storage.save_as_new_doc(CLINK_PAYMENTS_CN, payment_doc)
    payment_doc["id"] = payment_id

    return {"detail": "Upgrade payment voucher generated", "payment": payment_doc}
