"""
account_lock.py
Shared helper used by production invoice submission endpoints to enforce
package subscription status and invoice quota limits for client (submitter) users.

Portal staff (user.clientId is None) are never restricted.
"""
from datetime import datetime

from fastapi import HTTPException

import src.mongo_storage as mongo_storage
from src.constants import CLIENTS_CN, CLIENT_SUBSCRIPTIONS_CN, INVOICES_CN


def enforce_submission_allowed(user) -> None:
    """
    Raises HTTPException(403) if the client tied to this user is not allowed
    to submit a production invoice right now (no active subscription, expired,
    not yet FBR-verified, or quota exhausted).

    Safe to call for portal staff too — it's a no-op when user.clientId is None.
    """
    if not getattr(user, "clientId", None):
        return  # portal staff — unrestricted

    client = mongo_storage.get_doc_by_id(CLIENTS_CN, user.clientId)
    if not client:
        raise HTTPException(
            status_code=403, detail="Associated client record not found.")

    if not client.get("productionToken") or not client.get("verified"):
        raise HTTPException(
            status_code=403,
            detail="Your account is still pending FBR verification. You cannot submit invoices yet."
        )

    sub = mongo_storage.get_doc_by_filter(
        CLIENT_SUBSCRIPTIONS_CN, {
            "client_id": user.clientId, "status": "active"}
    )
    if not sub:
        raise HTTPException(
            status_code=403,
            detail="No active subscription package found. Please subscribe to a package to submit invoices."
        )

    valid_to = sub.get("valid_to")
    if isinstance(valid_to, str):
        try:
            valid_to = datetime.fromisoformat(valid_to)
        except Exception:
            valid_to = None
    if valid_to and valid_to < datetime.utcnow():
        raise HTTPException(
            status_code=403,
            detail="Your subscription has expired. Please renew your package to continue."
        )

    quota = sub.get("invoices_quota", 0)
    submitted_count = mongo_storage.count_coll(
        INVOICES_CN,
        {
            "client_id": user.clientId,
            "status": "submitted",
            "deleted": False,
            "updated_at": {"$gte": sub.get("valid_from", datetime.min)},
        }
    )
    if submitted_count >= quota:
        raise HTTPException(
            status_code=403,
            detail=f"Your account is locked: you have used all {quota} invoices included in your package. "
            f"Please pay Rs. 5,000 to upgrade and continue submitting invoices."
        )
