import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any, Callable

from fastapi import HTTPException
from httpx import (
    HTTPStatusError,
    RequestError,
    AsyncClient,
    Limits,
    Timeout,
    AsyncHTTPTransport,
)
# Correct imports for the retry mechanism
from httpx_retry import AsyncRetryTransport, RetryPolicy

# Assuming these are from your project structure
from src import request_models, mongo_storage
from src.api_models import User
from src.mongo_storage import db, get_latest_address_by_ntn

# ====== CONFIGURATION & CONSTANTS ======
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Security Improvement: Load token from environment variables ---
FBR_API_TOKEN = os.getenv(
    "FBR_API_TOKEN", "7181dda7-993f-37c7-8c3d-9768dc5b01cf")
if FBR_API_TOKEN == "7181dda7-993f-37c7-8c3d-9768dc5b01cf":
    logger.warning(
        "Using a default FBR API token. Please set the FBR_API_TOKEN environment variable for production.")

FBR_BASE_URL = "https://gw.fbr.gov.pk"
EXPIRY_HOURS = 24 * 20  # 20 days

# ====== HTTP CLIENT WITH RETRIES (CORRECTED & VERIFIED) ======

# --- Step 1: Configure the retry transport layer ---
retry_policy = RetryPolicy(
    # This is the number of re-attempts. 3 is a good starting point.
    max_retries=3,
    # This is the crucial parameter for our 5-second wait requirement.
    initial_delay=5.0,
    # This correctly tells the policy which status codes to retry on.
    retry_on=[500, 502, 503, 504]
    # We remove `timeout` and `max_delay` for clarity and correctness.
)

retry_transport = AsyncRetryTransport(
    transport=AsyncHTTPTransport(),
    policy=retry_policy
)

# --- Step 2: Create a standard AsyncClient and pass it the custom transport ---
# This is the correct pattern. The client itself is standard, but its
# request/response mechanism is now enhanced with our retry logic.
http_client = AsyncClient(
    transport=retry_transport,
    base_url=FBR_BASE_URL,
    headers={"Authorization": f"Bearer {FBR_API_TOKEN}"},
    timeout=Timeout(200.0, connect=60.0),
    limits=Limits(max_connections=100, max_keepalive_connections=20),
)


# ====== HELPERS ======

async def _api_request(method: str, endpoint: str, **kwargs) -> Any:
    """
    A centralized async function to make API requests with robust error handling.
    This function does not need to change, as it uses the pre-configured http_client.
    """
    try:
        response = await http_client.request(method, endpoint, **kwargs)
        response.raise_for_status()
        return response.json()
    except HTTPStatusError as exc:
        status_code = exc.response.status_code
        logger.error(
            f"FBR API request failed with status {status_code}: {exc.response.text}")
        try:
            error_details = exc.response.json()
        except Exception:
            error_details = exc.response.text

        raise HTTPException(
            status_code=400,
            detail={
                "error": f"FBR API returned an error (HTTP {status_code})",
                "fbr_response": error_details,
            }
        )
    except RequestError as exc:
        logger.error(f"FBR API request failed due to a network error: {exc}")
        raise HTTPException(
            status_code=502,
            detail={"error": "Unable to connect to FBR API",
                    "message": str(exc)},
        )
    except Exception as exc:
        logger.error(
            f"An unexpected error occurred during FBR API request: {exc}")
        raise HTTPException(
            status_code=500,
            detail={"error": "An internal server error occurred",
                    "message": str(exc)},
        )


def save_data_to_db(collection_name: str, data: list):
    """(Sync) Clear collection, insert new data with last_updated."""
    coll = db[collection_name]
    coll.delete_many({})
    coll.insert_one({
        "last_updated": datetime.utcnow(),
        "records": data
    })


def get_data_from_db(collection_name: str):
    """(Sync) Return data if fresh, else None."""
    coll = db[collection_name]
    doc = coll.find_one()
    if not doc or "last_updated" not in doc:
        return None

    if datetime.utcnow() - doc["last_updated"] < timedelta(hours=EXPIRY_HOURS):
        return doc.get("records", [])
    return None


async def _get_cached_or_fetch_data(
        collection_name: str,
        api_endpoint: str,
        transform_func: Callable[[List[Dict]], List[Dict]]
) -> List[Dict]:
    """
    Generic helper to get data from DB cache or fetch from API, transform, and save.
    """
    cached_data = get_data_from_db(collection_name)
    if cached_data is not None:
        return cached_data

    logger.info(
        f"Cache miss for '{collection_name}'. Fetching from FBR API...")
    api_response = await _api_request("GET", api_endpoint)
    formatted_data = transform_func(api_response)
    save_data_to_db(collection_name, formatted_data)
    return formatted_data


# ====== API FUNCTIONS (Refactored to be Async) ======

async def get_provinces() -> List[Dict]:
    """Return provinces data [{code, value}] either from DB or API."""
    return await _get_cached_or_fetch_data(
        collection_name="provinces",
        api_endpoint="/pdi/v1/provinces",
        transform_func=lambda data: [
            {"code": item["stateProvinceCode"], "value": item["stateProvinceDesc"]} for item in data
        ],
    )


async def get_doctypes() -> List[Dict]:
    """Return doctypes data [{id, value}] either from DB or API."""
    return await _get_cached_or_fetch_data(
        collection_name="doctypes",
        api_endpoint="/pdi/v1/doctypecode",
        transform_func=lambda data: [
            {"id": item["docTypeId"], "value": item["docDescription"]} for item in data
        ],
    )


async def get_hscodes() -> List[Dict]:
    """Return HS codes data [{code, description}] either from DB or API."""
    return await _get_cached_or_fetch_data(
        collection_name="hscodes",
        api_endpoint="/pdi/v1/itemdesccode",
        transform_func=lambda data: [
            {"code": item["hS_CODE"], "description": item["description"]} for item in data
        ],
    )


async def get_sroitems() -> List[Dict]:
    """Return SRO items data [{id, description}] either from DB or API."""
    return await _get_cached_or_fetch_data(
        collection_name="sroitems",
        api_endpoint="/pdi/v1/sroitemcode",
        transform_func=lambda data: [
            {"id": item["srO_ITEM_ID"], "description": item["srO_ITEM_DESC"]} for item in data
        ],
    )


async def get_transaction_types() -> List[Dict]:
    """Return transaction types data [{id, description}] either from DB or API."""
    return await _get_cached_or_fetch_data(
        collection_name="transaction_types",
        api_endpoint="/pdi/v1/transtypecode",
        transform_func=lambda data: [
            {"id": item["transactioN_TYPE_ID"], "description": item["transactioN_DESC"]} for item in data
        ],
    )


async def get_uoms() -> List[Dict]:
    """Return UOMs data [{id, description}] either from DB or API."""
    return await _get_cached_or_fetch_data(
        collection_name="uoms",
        api_endpoint="/pdi/v1/uom",
        transform_func=lambda data: [
            {"id": item["uoM_ID"], "description": item["description"]} for item in data
        ],
    )


async def get_registration_type(registration_no: str) -> Dict[str, Any]:
    """
    Return registration type for a given Registration_No.
    """
    payload = {"Registration_No": registration_no}
    api_response = await _api_request("POST", "/dist/v1/Get_Reg_Type", json=payload)
    address_data = get_latest_address_by_ntn(ntn=registration_no)
    return {"type": api_response.get("REGISTRATION_TYPE"), "province": address_data.get("province"), "address": address_data.get("address"), "name": address_data.get("name")}


async def get_sro_items_by_date(date: str, sro_id: int) -> List[Dict]:
    """Fetch SRO items by date and sro_id."""
    params = {"date": date, "sro_id": sro_id}
    return await _api_request("GET", "/pdi/v2/SROItem", params=params)


async def get_sro_schedule(rate_id: int, date: str) -> List[Dict]:
    """Fetch SRO schedule by rate_id and date."""
    params = {"rate_id": rate_id, "date": date}
    return await _api_request("GET", "/pdi/v1/SroSchedule", params=params)


async def get_sale_type_to_rate(trans_type_id: int, date: str) -> List[Dict]:
    """Fetch SaleTypeToRate by transTypeId and date."""
    params = {"transTypeId": trans_type_id, "date": date}
    return await _api_request("GET", "/pdi/v2/SaleTypeToRate", params=params)


async def get_all_cached_data() -> Dict[str, List[Dict]]:
    """
    Fetch all cached datasets from DB (or refresh if expired) concurrently.
    """
    results = await asyncio.gather(
        get_provinces(),
        get_doctypes(),
        get_hscodes(),
        get_transaction_types(),
        get_uoms(),
    )
    return {
        "provinces": results[0],
        "doctypes": results[1],
        "hscodes": results[2],
        "transaction_types": results[3],
        "uoms": results[4],
    }


def save_invoice(user: User, client_id: str, request: request_models.SaveInvoiceRequest, collection: str, status: str, comments: str, error=None, response=None):
    """(Sync) Save the invoice details to the database."""
    now = datetime.utcnow()
    user_obj = {"id": user.id, "type": "admin"}
    doc = {
        "status": status,
        "history": [{"status": status, "timestamp": now, "comments": comments, "user": user_obj}],
        "submitter": user_obj,
        "client_id": client_id,
        "invoice_data": request.dict(),
        "deleted": False,
        "response": response,
        "error": error
    }
    _id = mongo_storage.save_as_new_doc(
        collection_name=collection, content=doc)
    return {"invoice_db_id": _id, "message": "Invoice saved successfully"}


async def validate_invoice_data(invoice: request_models.SaveInvoiceRequest, auth_token: str) -> Dict[str, Any]:
    """Validate invoice data with FBR API."""
    headers = {"Authorization": f"Bearer {auth_token}"}
    return await _api_request(
        "POST",
        "/di_data/v1/di/validateinvoicedata_sb",
        json=invoice.dict(),
        headers=headers
    )


async def submit_invoice_data(invoice: request_models.SaveInvoiceRequest, auth_token: str, endpoint: str) -> Any:
    """Submit invoice data to FBR API."""
    headers = {"Authorization": f"Bearer {auth_token}"}
    return await _api_request(
        "POST",
        f"/di_data/v1/di/{endpoint}",
        json=invoice.dict(),
        headers=headers
    )


async def get_hs_uom(hs_code: str, annexure_id: int) -> List[Dict]:
    """Fetch Unit of Measurement by HS code and annexure_id."""
    params = {"hs_code": hs_code, "annexure_id": annexure_id}
    return await _api_request("GET", "/pdi/v2/HS_UOM", params=params)
