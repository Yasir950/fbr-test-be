"""
clink_service.py
Thin async client for the Clink / 1-Bill payment gateway.

Exposes the two symbols the rest of the app imports:
  - async generate_clink_payment(...) -> {"clink_id", "one_bill_consumer_no", "biller_no"}
  - _due_date_str(days=7) -> "YYYY-MM-DD"

Flow used by this project:
  1. We call the gateway's "create voucher / consumer" endpoint with the
     applicant details + amount. It returns a Clink_ID plus a 1-Bill Consumer
     Number that the customer pays against at any bank / wallet.
  2. When the customer pays, the gateway POSTs our /api/payments/acknowledge
     webhook with that SAME Clink_ID. The webhook looks the payment up by
     {"clink_id": ...}, so the `clink_id` returned here MUST be the value the
     gateway will echo back on acknowledge.

IMPORTANT — field names below follow the typical 1LINK 1-Bill voucher-create
shape, but they are NOT guaranteed to match your gateway. Confirm the request
body keys and the response parse paths against your own gateway spec (the same
document whose "Section 2.3" defines the acknowledge webhook in
subscription_api.acknowledge_payment) and adjust every line marked `# SPEC:`.

Configuration (environment variables):
  CLINK_MOCK          "1" => skip real HTTP and return synthetic IDs.
                      Defaults to ON when CLINK_BASE_URL is unset, so dev/test
                      works end-to-end without the live gateway.
  CLINK_BASE_URL      e.g. https://clink.example.com
  CLINK_CREATE_PATH   voucher-create endpoint path (default "/api/v1/voucher/create")
  CLINK_BILLER_NO     your assigned 1-Bill biller / company number
  CLINK_AUTH_TOKEN    bearer token / API key issued by the gateway (optional)
  CLINK_TIMEOUT       request timeout in seconds (default "60")
"""
import os
import uuid
from datetime import datetime, timedelta

import httpx

from src.configs import logger


def _env(name: str, default=None):
    val = os.getenv(name)
    return val if val not in (None, "") else default


CLINK_BASE_URL = _env("CLINK_BASE_URL", "")
CLINK_CREATE_PATH = _env("CLINK_CREATE_PATH", "/api/v1/voucher/create")
CLINK_BILLER_NO = _env("CLINK_BILLER_NO", "00000")
CLINK_AUTH_TOKEN = _env("CLINK_AUTH_TOKEN", "")
CLINK_TIMEOUT = float(_env("CLINK_TIMEOUT", "60"))

# Mock is ON by default unless a real base URL is configured. Force either way
# with CLINK_MOCK=1 / CLINK_MOCK=0.
_mock_env = _env("CLINK_MOCK")
CLINK_MOCK = (_mock_env == "1") if _mock_env is not None else (
    not bool(CLINK_BASE_URL))


def _due_date_str(days: int = 7) -> str:
    """Voucher due date, N days from now, as YYYY-MM-DD."""
    return (datetime.utcnow() + timedelta(days=days)).strftime("%Y-%m-%d")


def _mock_payment(applicant_ref: str) -> dict:
    """Synthetic voucher so the full flow (poll -> acknowledge) is testable offline."""
    consumer_no = str(10 ** 13 + (uuid.uuid4().int %
                      10 ** 13))  # 14-digit numeric
    logger.warning(
        "[CLINK MOCK] Generated synthetic 1-Bill voucher (no live gateway). "
        "Set CLINK_BASE_URL and CLINK_MOCK=0 for production. ref=%s", applicant_ref)
    return {
        "clink_id": uuid.uuid4().hex,
        "one_bill_consumer_no": consumer_no,
        "biller_no": CLINK_BILLER_NO,
    }


async def generate_clink_payment(
    total_amount: float,
    applicant_cnic: str,
    applicant_name: str,
    applicant_father_name: str,
    applicant_cell: str,
    applicant_email: str,
    applicant_ref: str,
) -> dict:
    """
    Create a 1-Bill voucher and return the identifiers the app persists.

    Returns: {"clink_id": str, "one_bill_consumer_no": str, "biller_no": str}
    Raises:  RuntimeError or httpx errors on gateway failure. Callers already
             wrap this in try/except and surface a 502, so let it propagate.
    """
    if CLINK_MOCK:
        return _mock_payment(applicant_ref)

    # SPEC: adjust these request keys to match your gateway's create-voucher body.
    payload = {
        "Biller_No": CLINK_BILLER_NO,
        "Amount": f"{float(total_amount):.2f}",
        "Due_Date": _due_date_str(7),
        "Applicant_CNIC": applicant_cnic,
        "Applicant_Name": applicant_name,
        "Applicant_Father_Name": applicant_father_name,
        "Applicant_Cell": applicant_cell,
        "Applicant_Email": applicant_email,
        "Reference": applicant_ref,
    }

    headers = {"Content-Type": "application/json"}
    if CLINK_AUTH_TOKEN:
        headers["Authorization"] = f"Bearer {CLINK_AUTH_TOKEN}"

    url = f"{CLINK_BASE_URL.rstrip('/')}{CLINK_CREATE_PATH}"

    async with httpx.AsyncClient(timeout=CLINK_TIMEOUT) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    # SPEC: the gateway may wrap the result in a list or an envelope object.
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict) and isinstance(data.get("data"), dict):
        data = data["data"]

    # SPEC: adjust these parse paths to match your gateway's response field names.
    clink_id = data.get("Clink_ID") or data.get("clink_id")
    consumer_no = (
        data.get("Consumer_Number")
        or data.get("One_Bill_Consumer_No")
        or data.get("one_bill_consumer_no")
    )
    biller_no = data.get("Biller_No") or data.get(
        "biller_no") or CLINK_BILLER_NO

    if not clink_id or not consumer_no:
        raise RuntimeError(
            f"Clink gateway returned an unexpected response: {data}")

    return {
        "clink_id": str(clink_id),
        "one_bill_consumer_no": str(consumer_no),
        "biller_no": str(biller_no),
    }
