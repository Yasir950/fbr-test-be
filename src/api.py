import socket
from datetime import datetime, timedelta
from typing import Optional, Any, List

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from typing_extensions import Annotated
import src.api_models as models
import src.mongo_storage as mongo_storage
import src.middlewares as middlewares
import src.utils as utils
from src.constants import ADMINS_CN, CLIENTS_CN, SB_INVOICES_CN, INVOICES_CN, CLIENT_BILLS_CN, SUBMISSION_JOBS_CN
import src.encryption as encryption
from src.acl import ACL
import src.request_models as request_models
import src.fbr as fbr
import pytz

from src.submission_queue import process_submission_job
import src.account_lock as account_lock

router = APIRouter(prefix="/api")


@router.get("/health/mongodb", summary="Check MongoDB connection", tags=["Health"])
def check_mongodb_connection():
    try:
        # Ping the MongoDB server
        mongo_storage.db.command("ping")
        return {"status": "ok", "message": "MongoDB is connected"}
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"MongoDB connection failed: {str(e)}")


@router.get("/server-ip")
async def get_server_ip():
    hostname = socket.gethostname()
    server_ip = socket.gethostbyname(hostname)
    return {"server_ip": server_ip}


@router.get("/me", summary="Get admin user info", tags=["user"])
async def read_user(user: Annotated[models.User, Depends(middlewares.auth_user_via_token)]) -> models.User:
    return user


@router.post("/login", summary="Login user via username and password", tags=["user"])
async def admin_login(request: request_models.LoginRequest) -> models.LoginSuccessful:
    username = request.username
    password = request.password
    user = mongo_storage.find_user_by_field(
        collection=ADMINS_CN, match=username, field="username")
    if user is None:
        raise HTTPException(
            status_code=400, detail="The provided username is not registered.")
    user = models.User.transform(self=user)
    is_password_valid = utils.verify_password(
        provided_password=password, user_password=user.password)
    if not is_password_valid:
        raise HTTPException(
            status_code=400, detail="The provided password is not valid.")
    if user.active is False:
        raise HTTPException(status_code=400, detail="This user is not active.")
    if user.deleted is True:
        raise HTTPException(
            status_code=400, detail="This user is does not exists anymore.")

    access_token = utils.create_access_token({"_id": user.id})
    mongo_storage.update_doc(collection_name=ADMINS_CN,
                             doc_id=user.id, content={"token": access_token})
    return models.LoginSuccessful(detail='Admin login is successful!', token=access_token, user=user)


@router.get(ACL["admin_list_user"]["endpoint"], summary=ACL["admin_list_user"]["summary"], tags=ACL["admin_list_user"]["acl"])
async def admin_list_user(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> list[models.User]:
    docs = mongo_storage.list_coll(collection_name=ADMINS_CN, limit=100, filter={
                                   "deleted": False, "clientId": None})
    return [models.User.forAdminList(self=doc) for doc in docs]


@router.get(ACL["admin_get_user"]["endpoint"], summary=ACL["admin_get_user"]["summary"], tags=ACL["admin_get_user"]["acl"])
async def admin_get_user_by_id(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], id: str) -> models.User:
    doc = mongo_storage.find_admin_by_id(id)
    if not doc:
        raise HTTPException(
            status_code=400, detail="The user does not exists in the system.")
    user_data = models.User.transform(self=doc)
    return user_data


@router.post(ACL["admin_add_user"]["endpoint"], summary=ACL["admin_add_user"]["summary"], tags=ACL["admin_add_user"]["acl"])
async def admin_add_user(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], request: request_models.AdminAddUserRequest) -> models.OperationSuccessful:
    username_exists = mongo_storage.find_user_by_field(
        collection=ADMINS_CN, match=request.username, field="username")
    if username_exists is not None:
        raise HTTPException(
            status_code=400, detail="This username is already registered.")
    if len(request.password) < 8:
        raise HTTPException(
            status_code=400, detail="Password length must be at least 8 characters.")
    enc_password = encryption.encrypt(request.password)
    user_id = mongo_storage.save_as_new_doc(collection_name=ADMINS_CN, content={"username": request.username.lower(), "password": enc_password, "active": True, "verified": True, "firstName": request.firstName, "lastName": request.lastName,
                                                                                "cellNumber1": request.cellNumber1, "adminType": request.adminType, "address": request.address, "cellNumber2": request.cellNumber2, "deleted": False, "deleteable": True, "clientId": None, "picture": None})
    return models.OperationSuccessful(detail="User added successfully")


@router.post(ACL["admin_add_client_user"]["endpoint"], summary=ACL["admin_add_client_user"]["summary"], tags=ACL["admin_add_client_user"]["acl"])
async def admin_add_client_user(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], clientId: str) -> list[models.User]:
    username = utils.generate_alphanumeric_string()
    password = utils.random_uuid()
    enc_password = encryption.encrypt(password)
    user_id = mongo_storage.save_as_new_doc(collection_name=ADMINS_CN, content={"username": username.lower(), "password": enc_password, "active": True, "verified": True, "firstName": None, "lastName": None,
                                                                                "cellNumber1": None, "adminType": "invoice_generator", "address": None, "cellNumber2": None, "deleted": False, "deleteable": True, "clientId": clientId, "picture": None})
    docs = mongo_storage.list_coll(collection_name=ADMINS_CN, limit=100, filter={
                                   "deleted": False, "clientId": clientId})
    return [models.User.forClientUsersList(self=doc) for doc in docs]


@router.get(ACL["admin_list_client_user"]["endpoint"], summary=ACL["admin_list_client_user"]["summary"], tags=ACL["admin_list_client_user"]["acl"])
async def admin_list_client_user(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], clientId: str) -> list[models.User]:
    docs = mongo_storage.list_coll(collection_name=ADMINS_CN, limit=100, filter={
                                   "deleted": False, "clientId": clientId})
    return [models.User.forClientUsersList(self=doc) for doc in docs]


@router.post(ACL["admin_edit_user"]["endpoint"], summary=ACL["admin_edit_user"]["summary"], tags=ACL["admin_edit_user"]["acl"])
async def admin_edit_user(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], request: request_models.AdminEditUserRequest) -> models.OperationSuccessful:
    user_doc = mongo_storage.find_admin_by_id(_id=request.user_id)
    if not user_doc:
        raise HTTPException(
            status_code=400, detail="The user does not exists in the system.")
    target_user = models.User.transform(self=user_doc)
    if target_user.username != request.username:
        username_exists = mongo_storage.find_user_by_field(
            collection=ADMINS_CN, match=request.username, field="username")
        if username_exists is not None:
            raise HTTPException(
                status_code=400, detail="This username is already registered.")
    if len(request.password) < 8:
        raise HTTPException(
            status_code=400, detail="Password length must be at least 8 characters.")
    enc_password = encryption.encrypt(request.password)
    user_id = mongo_storage.update_doc(collection_name=ADMINS_CN, doc_id=request.user_id, content={"username": request.username.lower(), "password": enc_password, "firstName": request.firstName,
                                                                                                   "lastName": request.lastName, "cellNumber1": request.cellNumber1, "adminType": request.adminType, "address": request.address, "cellNumber2": request.cellNumber2})
    return models.OperationSuccessful(detail="User edited successfully")


@router.delete(ACL["admin_delete_user"]["endpoint"], summary=ACL["admin_delete_user"]["summary"], tags=ACL["admin_delete_user"]["acl"])
async def admin_delete_user(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], user_id: str) -> models.OperationSuccessful:
    user_doc = mongo_storage.find_admin_by_id(_id=user_id)
    if not user_doc:
        raise HTTPException(
            status_code=400, detail="The user does not exists in the system.")
    target_user = models.User.transform(self=user_doc)
    if not target_user.deleteable:
        raise HTTPException(
            status_code=400, detail="This user cannot be deleted.")
    if target_user.id == user.id:
        raise HTTPException(
            status_code=400, detail="You cannot delete yourself from the system. Try deleting from another account.")
    mongo_storage.update_doc(collection_name=ADMINS_CN,
                             doc_id=user_id, content={"deleted": True})
    return models.OperationSuccessful(detail="User deleted successfully")


@router.post(ACL["client_create"]["endpoint"], summary=ACL["client_create"]["summary"], tags=ACL["client_create"]["acl"])
def create_client(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], request: request_models.ClientCreateRequest):
    content = request.dict()
    content.update({
        "active": True,
        "verified": True,
        "deleted": False,
        "deleteable": True,
        "managers": []
    })
    client_id = mongo_storage.save_as_new_doc(CLIENTS_CN, content)
    return models.OperationSuccessful()


@router.put(ACL["update_client_managers"]["endpoint"], summary=ACL["update_client_managers"]["summary"], tags=ACL["update_client_managers"]["acl"])
def update_client_managers(request: request_models.ClientManagersUpdateRequest, client_id: str = Query(..., description="Database _id of the client"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    update_query = {
        "$set": {"managers": request.managers}
    }

    modified = mongo_storage.update_doc(
        CLIENTS_CN, client_id, update=update_query)
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or no change applied")

    return models.OperationSuccessful()


@router.get(ACL["admin_get_client"]["endpoint"], summary=ACL["admin_get_client"]["summary"], tags=ACL["admin_get_client"]["acl"])
async def admin_get_client_by_id(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], id: str) -> models.Client:
    doc = mongo_storage.get_doc_by_id(collection_name=CLIENTS_CN, doc_id=id)
    if not doc:
        raise HTTPException(
            status_code=400, detail="The client does not exists in the system.")
    client = models.Client.transform(
        self=doc) if user.adminType == 'super' else models.Client.forList(self=doc)
    return client


@router.get(ACL["admin_get_client_mini"]["endpoint"], summary=ACL["admin_get_client_mini"]["summary"], tags=ACL["admin_get_client_mini"]["acl"])
async def admin_get_client_mini(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], id: str) -> models.ClientList:
    doc = mongo_storage.get_doc_by_id(collection_name=CLIENTS_CN, doc_id=id)
    if not doc:
        raise HTTPException(
            status_code=400, detail="The client does not exists in the system.")
    client = models.Client.transform(self=doc)
    return client


@router.get(ACL["admin_list_clients"]["endpoint"], summary=ACL["admin_list_clients"]["summary"], tags=ACL["admin_list_clients"]["acl"])
async def admin_list_clients(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], sort: str = 'desc') -> list[models.ClientList]:
    filter_query = {"deleted": False}
    if user.adminType != "super":
        # Only return clients managed by this user
        filter_query["managers"] = {"$in": [user.id]}
    docs = mongo_storage.list_coll(
        collection_name=CLIENTS_CN, limit=1000, filter=filter_query)
    return [models.Client.forList(self=doc) for doc in docs]


@router.get(ACL["admin_list_clients_with_managers"]["endpoint"], summary=ACL["admin_list_clients_with_managers"]["summary"], tags=ACL["admin_list_clients_with_managers"]["acl"])
async def admin_list_clients_with_managers(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], sort: str = 'desc') -> list[models.ClientList]:
    filter_query = {"deleted": False}
    docs = mongo_storage.list_coll(
        collection_name=CLIENTS_CN, limit=1000, filter=filter_query)
    return [models.Client.forList(self=doc) for doc in docs]


@router.get(ACL["admin_client_stats"]["endpoint"], summary=ACL["admin_client_stats"]["endpoint"], tags=ACL["admin_client_stats"]["endpoint"])
async def client_stats(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str = Query(..., description="Client ID")):
    coll = mongo_storage.db.get_collection(INVOICES_CN)

    # Time ranges in PST
    tz = pytz.timezone("Asia/Karachi")  # PST
    now = datetime.now(tz)

    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_today = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    start_week = now - timedelta(days=7)
    start_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    start_year = now.replace(month=1, day=1, hour=0,
                             minute=0, second=0, microsecond=0)

    # Base filter
    base_filter = {"client_id": client_id, "deleted": False}

    result = {"initial_review": coll.count_documents({**base_filter, "status": "initial_review"}), "final_review": coll.count_documents(
        {**base_filter, "status": "final_review"}), "rejected": coll.count_documents({**base_filter, "status": "rejected"})}
    result["pending"] = result["initial_review"] + \
        result["final_review"] + result["rejected"]

    # Submitted counts
    result["submitted_today"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_today, "$lte": end_today}
    })

    result["submitted_this_week"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_week}
    })

    result["submitted_this_month"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_month}
    })

    result["submitted_this_year"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_year}
    })

    return result


@router.get(ACL["admin_system_stats"]["endpoint"], summary=ACL["admin_system_stats"]["summary"], tags=ACL["admin_system_stats"]["acl"])
async def system_stats(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]):
    coll = mongo_storage.db.get_collection(INVOICES_CN)

    # Time ranges in PST
    tz = pytz.timezone("Asia/Karachi")
    now = datetime.now(tz)

    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_today = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    start_week = now - timedelta(days=7)
    start_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    start_year = now.replace(month=1, day=1, hour=0,
                             minute=0, second=0, microsecond=0)

    # Build filter
    base_filter = {"deleted": False}

    if user.adminType != "super":
        # Restrict to clients this user manages
        client_docs = mongo_storage.list_coll(
            collection_name=CLIENTS_CN,
            filter={"deleted": False, "managers": {"$in": [user.id]}}
        )
        client_ids = [doc["_id"] for doc in client_docs]
        base_filter["client_id"] = {"$in": client_ids}

    result = {"initial_review": coll.count_documents({**base_filter, "status": "initial_review"}), "final_review": coll.count_documents(
        {**base_filter, "status": "final_review"}), "rejected": coll.count_documents({**base_filter, "status": "rejected"})}
    result["pending"] = result["initial_review"] + \
        result["final_review"] + result["rejected"]

    result["submitted_today"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_today, "$lte": end_today}
    })

    result["submitted_this_week"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_week}
    })

    result["submitted_this_month"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_month}
    })

    result["submitted_this_year"] = coll.count_documents({
        **base_filter,
        "status": "submitted",
        "updated_at": {"$gte": start_year}
    })

    return result


@router.put(ACL["client_update_sandbox_token"]["endpoint"], summary=ACL["client_update_sandbox_token"]["summary"], tags=ACL["client_update_sandbox_token"]["acl"])
def update_sandbox_token(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str, request: request_models.SandboxTokenUpdateRequest):
    modified = mongo_storage.update_doc(CLIENTS_CN, client_id, content={
                                        "sandboxToken": request.sandboxToken})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or no change applied")
    return models.OperationSuccessful()


@router.put(ACL["client_update_production_token"]["endpoint"], summary=ACL["client_update_production_token"]["summary"], tags=ACL["client_update_production_token"]["acl"])
def update_production_token(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str, request: request_models.ProductionTokenUpdateRequest):
    modified = mongo_storage.update_doc(CLIENTS_CN, client_id, content={
                                        "productionToken": request.productionToken, "verified": True})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or no change applied")
    return models.OperationSuccessful()


@router.put(ACL["client_update_ip"]["endpoint"], summary=ACL["client_update_ip"]["summary"], tags=ACL["client_update_ip"]["acl"])
def update_ip(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str, request: request_models.IpUpdateRequest):
    modified = mongo_storage.update_doc(
        CLIENTS_CN, client_id, content={"ip": request.ip})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or no change applied")
    return models.OperationSuccessful()


@router.put(ACL["client_update_business_name"]["endpoint"], summary=ACL["client_update_business_name"]["summary"], tags=ACL["client_update_business_name"]["acl"])
def update_business_name(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str, request: request_models.SellerBusinessNameUpdateRequest):
    modified = mongo_storage.update_doc(CLIENTS_CN, client_id, content={
                                        "sellerBusinessName": request.sellerBusinessName})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or no change applied")
    return models.OperationSuccessful()


@router.put(ACL["client_update_province"]["endpoint"], summary=ACL["client_update_province"]["summary"], tags=ACL["client_update_province"]["acl"])
def update_province(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str, request: request_models.SellerProvinceUpdateRequest):
    modified = mongo_storage.update_doc(CLIENTS_CN, client_id, content={
                                        "sellerProvince": request.sellerProvince})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or no change applied")
    return models.OperationSuccessful()


@router.put(ACL["client_update_address"]["endpoint"], summary=ACL["client_update_address"]["summary"], tags=ACL["client_update_address"]["acl"])
def update_address(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str, request: request_models.SellerAddressUpdateRequest):
    modified = mongo_storage.update_doc(CLIENTS_CN, client_id, content={
                                        "sellerAddress": request.sellerAddress})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or no change applied")
    return models.OperationSuccessful()


@router.delete(ACL["client_soft_delete"]["endpoint"], summary=ACL["client_soft_delete"]["summary"], tags=ACL["client_soft_delete"]["acl"])
def soft_delete_client(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], client_id: str):
    modified = mongo_storage.update_doc(
        CLIENTS_CN, client_id, content={"deleted": True})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Client not found or already deleted")
    return models.OperationSuccessful()


@router.get(ACL["fbr_provinces"]["endpoint"], summary=ACL["fbr_provinces"]["summary"], tags=["fbr"])
async def fbr_provinces(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> list[dict]:
    return await fbr.get_provinces()


@router.get(ACL["fbr_doctypes"]["endpoint"], summary=ACL["fbr_doctypes"]["summary"], tags=["fbr"])
async def fbr_doctypes(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> list[dict]:
    return await fbr.get_doctypes()


@router.get(ACL["fbr_hscodes"]["endpoint"], summary=ACL["fbr_hscodes"]["summary"], tags=["fbr"])
async def fbr_hscodes(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> list[dict]:
    return await fbr.get_hscodes()


@router.get(ACL["fbr_sroitems"]["endpoint"], summary=ACL["fbr_sroitems"]["summary"], tags=["fbr"])
async def fbr_sroitems(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> list[dict]:
    return await fbr.get_sroitems()


@router.get(ACL["fbr_transaction_types"]["endpoint"], summary=ACL["fbr_transaction_types"]["summary"], tags=["fbr"])
async def fbr_transaction_types(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> list[dict]:
    return await fbr.get_transaction_types()


@router.get(ACL["fbr_uoms"]["endpoint"], summary=ACL["fbr_uoms"]["summary"], tags=["fbr"])
async def fbr_uoms(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]) -> list[dict]:
    return await fbr.get_uoms()


@router.get("/fbr/HS_UOM", summary="Get UoM by HS Code", tags=["fbr"])
async def fbr_get_hs_uom(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], hs_code: str, annexure_id: int = 3):
    return await fbr.get_hs_uom(hs_code=hs_code, annexure_id=annexure_id)


@router.get(ACL["fbr_get_reg_type"]["endpoint"], summary=ACL["fbr_get_reg_type"]["summary"], tags=["fbr"])
async def fbr_get_reg_type(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], reg: str):
    return await fbr.get_registration_type(registration_no=reg)


@router.get(ACL["fbr_get_sro_schedule"]["endpoint"], summary=ACL["fbr_get_sro_schedule"]["summary"], tags=["fbr"])
async def fbr_get_sro_schedule(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], date: str, rate_id: int):
    return await fbr.get_sro_schedule(date=date, rate_id=rate_id)


@router.get(ACL["fbr_get_sro_items"]["endpoint"], summary=ACL["fbr_get_sro_items"]["summary"], tags=["fbr"])
async def fbr_get_sro_items(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], date: str, sro_id: int):
    return await fbr.get_sro_items_by_date(date=date, sro_id=sro_id)


@router.get(ACL["fbr_sale_type_to_rate"]["endpoint"], summary=ACL["fbr_sale_type_to_rate"]["summary"], tags=["fbr"])
async def fbr_sale_type_to_rate(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], date: str, trans_type_id: int):
    return await fbr.get_sale_type_to_rate(date=date, trans_type_id=trans_type_id)


@router.get(ACL["fbr_get_dropdowns"]["endpoint"], summary=ACL["fbr_get_dropdowns"]["summary"], tags=["fbr"])
async def fbr_get_dropdowns(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)]):
    return await fbr.get_all_cached_data()


@router.get(ACL["list_invoices"]["endpoint"], summary=ACL["list_invoices"]["summary"], tags=ACL["list_invoices"]["acl"])
def list_invoices(client_id: str = Query(..., description="Client id to fetch invoices for"), user: models.User = Depends(middlewares.auth_admin_user_via_token), limit: int = 100000, offset: int = 0) -> list[dict[str, Optional[Any]]]:
    cursor = mongo_storage.list_coll(INVOICES_CN, filter={
                                     "client_id": client_id, "deleted": False}, limit=limit, offset=offset)
    invoices = []
    for doc in cursor:
        doc['invoice_data']['FBRInvoice'] = doc["response"]["invoiceNumber"] if doc.get(
            "status") == 'submitted' else None
        invoices.append({"id": doc.get("_id"), "buyerNTNCNIC": doc["invoice_data"]["buyerNTNCNIC"], "buyerBusinessName": doc["invoice_data"]["buyerBusinessName"],
                         "status": doc.get("status"), "invoiceDate": doc["invoice_data"]["invoiceDate"], "invoiceData": doc["invoice_data"]})
    return invoices


@router.get(ACL["get_invoice"]["endpoint"], summary=ACL["get_invoice"]["summary"], tags=ACL["get_invoice"]["acl"])
def get_invoice(invoice_id: str = Query(..., description="Database _id of the invoice"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    doc = mongo_storage.get_doc_by_id(INVOICES_CN, invoice_id)
    if not doc or doc.get("deleted", False):
        raise HTTPException(status_code=404, detail="Invoice not found")

    submitter_id = doc["submitter"]["id"]
    submitter_doc = mongo_storage.get_doc_by_id(
        collection_name=ADMINS_CN, doc_id=submitter_id)
    doc["submitter"] = models.User.forAdminList(self=submitter_doc)
    history = []
    for _ in doc['history']:
        d = mongo_storage.get_doc_by_id(
            collection_name=ADMINS_CN, doc_id=_['user']['id'])
        _["user"] = models.User.forAdminList(self=d)
        history.append(_)

    return doc


@router.post(ACL["validate_sb_invoice"]["endpoint"], summary=ACL["validate_sb_invoice"]["summary"], tags=ACL["validate_sb_invoice"]["acl"])
async def validate_sb_invoice(request: request_models.SaveSBInvoiceRequest, client_id: str = Query(..., description="Client id for this invoice"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    client = get_client_details(client_id=client_id)
    return await fbr.validate_invoice_data(invoice=request, auth_token=client.sandboxToken)


@router.post(ACL["submit_sb_invoice"]["endpoint"], summary=ACL["submit_sb_invoice"]["summary"], tags=ACL["submit_sb_invoice"]["acl"])
async def submit_sb_invoice(request: request_models.SaveSBInvoiceRequest, client_id: str = Query(..., description="Client id for this invoice"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    client = get_client_details(client_id=client_id)
    try:
        response: dict = await fbr.submit_invoice_data(invoice=request, auth_token=client.sandboxToken, endpoint="postinvoicedata_sb")
        fbr.save_invoice(user=user, client_id=client_id, request=request, collection=SB_INVOICES_CN,
                         status="submitted", comments="Sandbox submission", response=response)
        return {"invoice": response, "message": "Invoice submitted to FBR successfully!"}
    except HTTPException as e:
        raise HTTPException(status_code=400, detail=e.detail)


@router.post(ACL["create_invoice"]["endpoint"], summary=ACL["create_invoice"]["summary"], tags=ACL["create_invoice"]["acl"])
async def create_invoice(request: request_models.SaveInvoiceRequest, client_id: str = Query(..., description="Client id for this invoice"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    client = get_client_details(client_id=client_id)
    if not client:
        raise HTTPException(
            status_code=400, detail="No client found in the system")
    fbr.save_invoice(user=user, client_id=client_id, request=request, collection=INVOICES_CN,
                     status="initial_review", comments="Submitted for initial review")
    return models.OperationSuccessful(detail="Invoice added into the system successfully")


@router.post(ACL["create_bulk_invoice"]["endpoint"], summary=ACL["create_bulk_invoice"]["summary"], tags=ACL["create_bulk_invoice"]["acl"])
async def create_bulk_invoice(invoice_requests: List[request_models.SaveInvoiceRequest], client_id: str = Query(..., description="Client id for all invoices in this bulk upload"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    """
    Accepts a list of invoices and saves them to the database in a single bulk operation.
    """
    # 1. Validate the client ID once for the entire batch
    client = get_client_details(client_id=client_id)
    if not client:
        raise HTTPException(
            status_code=404, detail="Client not found for the provided client_id.")

    if not invoice_requests:
        raise HTTPException(
            status_code=400, detail="The list of invoices cannot be empty.")

    # 2. Prepare all documents for the bulk insert
    now = datetime.utcnow()
    user_obj = {"id": user.id, "type": "admin"}
    docs_to_save = []

    for request in invoice_requests:
        doc = {
            "_id": utils.random_uuid(),
            "status": "initial_review",  # Default status for bulk uploads
            "history": [{"status": "initial_review", "timestamp": now, "comments": "Submitted via bulk upload", "user": user_obj}],
            "submitter": user_obj,
            "client_id": client_id,
            "invoice_data": request.dict(),
            "deleted": False,
            "response": None,
            "error": None,
            "created_at": now
        }
        docs_to_save.append(doc)

    # 3. Perform the bulk insert using the new storage function
    try:
        inserted_ids = mongo_storage.save_many_docs(
            collection_name=INVOICES_CN, list_of_docs=docs_to_save)
    except Exception as e:
        # Handle potential database errors during the bulk write
        raise HTTPException(
            status_code=500, detail=f"Database error during bulk insert: {e}")

    # 4. Return a success response
    return models.OperationSuccessful(detail=f"Successfully saved {len(inserted_ids)} invoices into the system.")


@router.put(ACL["edit_invoice"]["endpoint"], summary=ACL["edit_invoice"]["summary"], tags=ACL["edit_invoice"]["acl"])
def edit_invoice(
        invoice_id: str = Query(...,
                                description="Database _id of the invoice"),
        request: request_models.EditInvoiceDataRequest = None,
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    modified = mongo_storage.update_doc(
        collection_name=INVOICES_CN, doc_id=invoice_id, content={"invoice_data": request.dict()})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Invoice not found or no change applied")

    return models.OperationSuccessful(detail="Invoice updated successfully")


@router.put(ACL["update_invoice_status"]["endpoint"], summary=ACL["update_invoice_status"]["summary"], tags=ACL["update_invoice_status"]["acl"])
def update_invoice_status(invoice_id: str = Query(..., description="Database _id of the invoice"), request: request_models.InvoiceStatusUpdateRequest = None, user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    now = datetime.utcnow()
    history_entry = {
        "status": request.status,
        "timestamp": now,
        "comments": request.comments or "",
        "user": {"id": user.id, "type": "admin"}
    }

    update_query = {
        "$set": {"status": request.status},
        "$push": {"history": history_entry}
    }

    modified = mongo_storage.update_doc(
        INVOICES_CN, invoice_id, update=update_query)

    if not modified:
        raise HTTPException(
            status_code=404, detail="Invoice not found or no change applied")

    return models.OperationSuccessful(detail="Invoice status updated")


@router.put(ACL["mark_invoices_as_reviewed"]["endpoint"], summary=ACL["mark_invoices_as_reviewed"]["summary"], tags=ACL["mark_invoices_as_reviewed"]["acl"])
def mark_invoices_as_reviewed(request: models.BulkInvoicesRequest, user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    """
    Updates the status of multiple invoices to 'final_review' in a single bulk operation.
    """
    if not request.invoice_ids:
        raise HTTPException(
            status_code=400, detail="The list of invoice_ids cannot be empty.")

    # 1. Prepare the update payload once. It's the same for all invoices.
    now = datetime.utcnow()
    history_entry = {
        "status": "final_review",
        "timestamp": now,
        "comments": "Marked via bulk review action",
        "user": {"id": user.id, "type": "admin"}
    }

    update_query = {
        "$set": {"status": "final_review", "updated_at": now},
        "$push": {"history": history_entry}
    }

    # 2. Prepare the filter to select all documents with the given _ids.
    filter_query = {
        "_id": {"$in": request.invoice_ids}
    }

    # 3. Execute the single, efficient bulk update command.
    try:
        modified_count = mongo_storage.update_many_docs(
            collection_name=INVOICES_CN,
            filter_query=filter_query,
            update_query=update_query
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"A database error occurred during the bulk update: {e}")

    # 4. Return a descriptive success message.
    return models.OperationSuccessful(
        detail=f"Successfully updated the status of {modified_count} invoices to 'final_review'."
    )


@router.put(ACL["bulk_delete_invoices"]["endpoint"], summary=ACL["bulk_delete_invoices"]["summary"], tags=ACL["bulk_delete_invoices"]["acl"])
def bulk_delete_invoices(request: models.BulkInvoicesRequest, user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    """
    Updates the status of multiple invoices to 'deleted' in a single bulk operation.
    """
    if not request.invoice_ids:
        raise HTTPException(
            status_code=400, detail="The list of invoice_ids cannot be empty.")

    # 1. Prepare the update payload once.
    now = datetime.utcnow()
    update_query = {
        "$set": {"deleted": True, "updated_at": now}
    }

    # 2. Prepare the filter to select all documents with the given _ids.
    filter_query = {
        "_id": {"$in": request.invoice_ids}
    }

    # 3. Execute the single, efficient bulk update command.
    try:
        modified_count = mongo_storage.update_many_docs(
            collection_name=INVOICES_CN,
            filter_query=filter_query,
            update_query=update_query
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"A database error occurred during the bulk update: {e}")

    # 4. Return a descriptive success message.
    return models.OperationSuccessful(
        detail=f"Successfully deleted {modified_count} invoices."
    )


@router.post(ACL["validate_invoice"]["endpoint"], summary=ACL["validate_invoice"]["summary"], tags=ACL["validate_invoice"]["acl"])
async def validate_invoice(request: request_models.SaveInvoiceRequest, client_id: str = Query(..., description="Client id for this invoice"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    client = get_client_details(client_id=client_id)
    if not client.productionToken:
        raise HTTPException(
            status_code=400, detail="Production token not found for the client.")

    return await fbr.validate_invoice_data(invoice=request, auth_token=client.productionToken)


@router.post(ACL["submit_invoice"]["endpoint"], summary=ACL["submit_invoice"]["summary"], tags=ACL["submit_invoice"]["acl"])
async def submit_invoice(request: request_models.SaveInvoiceRequest, client_id: str = Query(..., description="Client id for this invoice"), invoice_id: str = Query(..., description="Invoice id for the invoice"), user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    account_lock.enforce_submission_allowed(user)
    client = get_client_details(client_id=client_id)

    if not client.productionToken:
        raise HTTPException(
            status_code=400, detail="Production token not found for the client.")

    invoice_doc = mongo_storage.get_doc_by_id(
        collection_name=INVOICES_CN, doc_id=invoice_id)
    if not invoice_doc:
        raise HTTPException(
            status_code=400, detail="Invoice not found in the system")

    try:
        response: dict = await fbr.submit_invoice_data(invoice=request, auth_token=client.productionToken, endpoint="postinvoicedata")

        if str(response["validationResponse"]["status"]).upper() == "INVALID":
            mongo_storage.update_doc(
                collection_name=INVOICES_CN, doc_id=invoice_id, content={"error": response})
        else:
            update_invoice_status(invoice_id=invoice_id, request=request_models.InvoiceStatusUpdateRequest(
                status="submitted", comments="Submitted to FBR"), user=user)
            mongo_storage.update_doc(
                collection_name=INVOICES_CN, doc_id=invoice_id, content={"response": response})
        return {"response": response, "message": "Invoice submitted to FBR successfully!"}
    except HTTPException as e:
        mongo_storage.update_doc(collection_name=INVOICES_CN, doc_id=invoice_id, content={
                                 "error": str(e.detail)})
        raise HTTPException(status_code=400, detail=str(e.detail))


@router.post(ACL["generate_client_bill"]["endpoint"], summary=ACL["generate_client_bill"]["summary"], tags=ACL["generate_client_bill"]["acl"])
def generate_client_bill(
        client_id: str = Query(..., description="ID of the client"),
        month: str = Query(..., description="Month in format YYYY-MM"),
        request: request_models.ClientBillRequest = None,
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    # ensure month is valid date
    try:
        month_date = datetime.strptime(month, "%Y-%m")
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Month must be in format YYYY-MM")

    # prevent billing for current month
    now = datetime.utcnow()
    if month_date.year == now.year and month_date.month == now.month:
        raise HTTPException(
            status_code=400, detail="Cannot generate bill for current month")

    # check if bill exists
    existing_bill = mongo_storage.get_doc_by_filter(
        CLIENT_BILLS_CN, {"client_id": client_id, "month": month})

    bill_data = {
        "client_id": client_id,
        "month": month,
        "amount": request.amount,
        "costPerInvoice": request.costPerInvoice,
        "totalInvoices": request.totalInvoices,
        "otherExpenses": [e.dict() for e in request.otherExpenses],
        "totalChargeableAmount": request.totalChargeableAmount,
        "status": "UNPAID",
        "deleted": False,
        "user_id": user.id,
        "updated_at": datetime.utcnow()
    }

    if existing_bill:
        if existing_bill["status"] == "PAID":
            raise HTTPException(
                status_code=400, detail="Bill already paid, cannot update")
        # update existing
        modified = mongo_storage.update_doc(
            CLIENT_BILLS_CN, existing_bill["_id"], content=bill_data)
        return models.OperationSuccessful()
    else:
        # create new
        bill_id = mongo_storage.save_as_new_doc(CLIENT_BILLS_CN, bill_data)
        return models.OperationSuccessful()


@router.get(ACL["list_client_bills"]["endpoint"], summary=ACL["list_client_bills"]["summary"], tags=ACL["list_client_bills"]["acl"])
def list_client_bills(
        client_id: str = Query(..., description="ID of the client"),
        user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    cursor = mongo_storage.list_coll(CLIENT_BILLS_CN, filter={
                                     "client_id": client_id, "deleted": False}, sorting=[("month", -1)])
    bills = []
    for bill in cursor:
        bills.append({
            "id": str(bill["_id"]),
            "month": bill["month"],
            "invoicesSubmitted": bill["totalInvoices"],
            "status": bill["status"]
        })
    return bills


@router.put(ACL["update_client_bill_status"]["endpoint"], summary=ACL["update_client_bill_status"]["summary"], tags=ACL["update_client_bill_status"]["acl"])
def update_client_bill_status(
        bill_id: str = Query(..., description="ID of the bill"),
        request: request_models.ClientBillStatusUpdateRequest = None,
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    modified = mongo_storage.update_doc(CLIENT_BILLS_CN, bill_id, update={
                                        "$set": {"status": request.status, "updated_at": datetime.utcnow()}})
    if not modified:
        raise HTTPException(status_code=404, detail="Bill not found")
    return models.OperationSuccessful()


@router.get(ACL["client_invoices_summary"]["endpoint"], summary=ACL["client_invoices_summary"]["endpoint"], tags=ACL["client_invoices_summary"]["endpoint"])
def client_invoices_summary(
        client_id: str = Query(..., description="ID of the client"),
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    coll = mongo_storage.db.get_collection(INVOICES_CN)
    pipeline = [
        {
            "$match": {
                "client_id": client_id,
                "status": "submitted",
                "deleted": False
            }
        },
        {
            "$group": {
                "_id": {
                    "$dateToString": {"format": "%Y-%m", "date": "$updated_at"}
                },
                "invoicesSubmitted": {"$sum": 1}
            }
        },
        {"$sort": {"_id": -1}}
    ]
    invoices_summary = list(coll.aggregate(pipeline))

    # Get bills for this client
    bills_cursor = mongo_storage.list_coll(
        "client_bills", filter={"client_id": client_id, "deleted": False})
    # normalize "YYYY-MM-01" → "YYYY-MM"
    bills = {bill["month"][:7]: bill for bill in bills_cursor}

    response = []
    for inv in invoices_summary:
        month = inv["_id"]  # this is "YYYY-MM"
        bill = bills.get(month)
        response.append({
            "month": month,
            "invoicesSubmitted": inv["invoicesSubmitted"],
            "status": bill["status"] if bill else "UNPAID",
            "bill": bill if bill else None
        })

    return response


@router.get(ACL["invoice_by_scenario"]["endpoint"], summary=ACL["invoice_by_scenario"]["endpoint"], tags=ACL["invoice_by_scenario"]["endpoint"])
async def get_invoice_by_scenario(
        user: models.User = Depends(middlewares.auth_admin_user_via_token),
        scenario: str = Query(..., description="Scenario ID like SN001")
) -> Optional[dict]:
    coll = mongo_storage.db.get_collection(SB_INVOICES_CN)

    doc = coll.find_one(
        {"deleted": False, "invoice_data.scenarioId": scenario},
        sort=[("created_at", -1)],  # latest by created_at
        projection={"invoice_data": 1, "_id": 0}
    )

    if not doc:
        return None

    return doc.get("invoice_data")


@router.delete(ACL["invoice_soft_delete"]["endpoint"], summary=ACL["invoice_soft_delete"]["summary"], tags=ACL["invoice_soft_delete"]["acl"])
def invoice_soft_delete(user: Annotated[models.User, Depends(middlewares.auth_admin_user_via_token)], invoice_id: str):
    modified = mongo_storage.update_doc(
        INVOICES_CN, invoice_id, content={"deleted": True})
    if not modified:
        raise HTTPException(
            status_code=404, detail="Invoice not found or already deleted")
    return models.OperationSuccessful()


@router.post(ACL["queue_invoices"]["endpoint"], response_model=models.JobCreationResponse, summary=ACL["queue_invoices"]["summary"])
async def queue_invoices(request: models.QueueInvoicesRequest, background_tasks: BackgroundTasks, user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    account_lock.enforce_submission_allowed(user)
    client_id = None
    validated_invoice_ids = []

    # 1. Concurrency Check
    # We must find the client_id first before we can check for active jobs
    first_invoice = mongo_storage.get_doc_by_id(
        INVOICES_CN, request.invoice_ids[0])
    if not first_invoice:
        raise HTTPException(
            status_code=404, detail=f"Invoice with ID {request.invoice_ids[0]} not found.")
    client_id = first_invoice["client_id"]

    active_job = mongo_storage.find_one_doc(
        SUBMISSION_JOBS_CN, {"client_id": client_id, "status": "in_progress"})
    if active_job:
        raise HTTPException(
            status_code=409, detail="A submission job for this client is already in progress. Please wait for it to complete.")

    # 2. Initial Validation of all invoices
    for invoice_id in request.invoice_ids:
        invoice = mongo_storage.get_doc_by_id(INVOICES_CN, invoice_id)
        if not invoice:
            raise HTTPException(
                status_code=404, detail=f"Invoice with ID '{invoice_id}' not found.")
        if invoice.get("deleted", False):
            raise HTTPException(
                status_code=400, detail=f"Invoice '{invoice_id}' is deleted and cannot be submitted.")
        if invoice.get("status") != "final_review":
            raise HTTPException(
                status_code=400, detail=f"Invoice '{invoice_id}' is not in 'final_review' status.")
        if invoice.get("client_id") != client_id:
            raise HTTPException(
                status_code=400, detail=f"Invoice '{invoice_id}' does not belong to the same client as the others.")
        validated_invoice_ids.append(invoice_id)

    # 3. Create the Job in MongoDB
    job_doc = {
        "_id": utils.random_uuid(),
        "client_id": client_id,
        "status": models.JobStatus.PENDING,
        "created_at": datetime.utcnow(),
        "total_invoices": len(validated_invoice_ids),
        "invoice_ids": validated_invoice_ids,  # Store the list to be processed
        "submitted_by": user.id
    }
    mongo_storage.save_as_new_doc(SUBMISSION_JOBS_CN, job_doc)

    # 4. Add the worker to background tasks
    background_tasks.add_task(process_submission_job, job_id=job_doc["_id"])

    # 5. Return immediate response
    return {"message": "Job created and queued for processing.", "job_id": job_doc["_id"]}


@router.get(ACL["get_submission_job_status"]["endpoint"], response_model=models.SubmissionJob, summary=ACL["get_submission_job_status"]["summary"])
async def get_submission_job_status(job_id: str, user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    job = mongo_storage.get_doc_by_id(SUBMISSION_JOBS_CN, job_id)
    doc = mongo_storage.find_admin_by_id(job["submitted_by"])
    submitting_user = {"name": 'unknown',
                       "role": 'unknown', "contact-info": 'unknown'}
    if doc:
        submitting_user['name'] = f"{doc['firstName']} {doc['lastName']}"
        submitting_user['role'] = f"{doc['adminType']}"
        submitting_user['contact_info'] = f"{doc['cellNumber1']}"

    job["submitting_user"] = submitting_user
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get(ACL["get_client_submission_jobs"]["endpoint"], response_model=List[models.SubmissionJob], summary=ACL["get_client_submission_jobs"]["summary"])
async def get_client_submission_jobs(client_id: str, user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    jobs = mongo_storage.find_docs(SUBMISSION_JOBS_CN, {
                                   "client_id": client_id}, sort_by="created_at", ascending=False)
    return jobs


@router.get(ACL["get_active_submission_jobs"]["endpoint"], response_model=List[models.SubmissionJob], summary=ACL["get_active_submission_jobs"]["summary"])
async def get_active_submission_jobs(user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    jobs = mongo_storage.find_docs(
        SUBMISSION_JOBS_CN, {"status": "in_progress"})
    return jobs


# --- #1: Get Client's Customers ---
@router.get(ACL["get_client_customers"]["endpoint"], response_model=List[models.Customer], summary=ACL["get_client_customers"]["summary"], tags=["REPORTING"])
def get_client_customers(client_id: str, user: models.User = Depends(middlewares.auth_admin_user_via_token)):
    """
    Uses the aggregation pipeline to efficiently find and return a unique
    list of buyers for a given client.
    """
    pipeline = [
        # Stage 1: Filter documents for the specific client
        {"$match": {"client_id": client_id}},
        # Stage 2: Group by buyer details to get unique pairs
        {"$group": {
            "_id": {
                "ntn": "$invoice_data.buyerNTNCNIC",
                "name": "$invoice_data.buyerBusinessName"
            }
        }},
        # Stage 3: Reshape the output to match the Pydantic model
        {"$project": {
            "ntn": "$_id.ntn",
            "name": "$_id.name",
            "_id": 0
        }},
        # Stage 4: Sort alphabetically by name for a user-friendly dropdown
        {"$sort": {"name": 1}}
    ]

    customers = mongo_storage.run_aggregation(INVOICES_CN, pipeline)
    return customers


# --- #2: Sales Tax Applicable Report ---
@router.post(ACL["get_sales_tax_report"]["endpoint"], response_model=List[models.CustomerReportResult], summary=ACL["get_sales_tax_report"]["summary"], tags=["REPORTING"])
def get_sales_tax_report(
        request: models.ReportRequest,
        client_id: str = Query(...,
                               description="The client for whom the report is generated."),
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    sum_expression = {"$sum": {"$ifNull": [
        "$invoice_data.items.salesTaxApplicable", 0]}}
    pipeline = _build_base_report_pipeline(client_id, request, sum_expression)
    results = mongo_storage.run_aggregation(INVOICES_CN, pipeline)
    return results


# --- #3: Withholding Tax Report ---
@router.post(ACL["get_withholding_tax_report"]["endpoint"], response_model=List[models.CustomerReportResult], summary=ACL["get_withholding_tax_report"]["summary"], tags=["REPORTING"])
def get_withholding_tax_report(
        request: models.ReportRequest,
        client_id: str = Query(...,
                               description="The client for whom the report is generated."),
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    sum_expression = {"$sum": {"$ifNull": [
        "$invoice_data.items.salesTaxWithheldAtSource", 0]}}
    pipeline = _build_base_report_pipeline(client_id, request, sum_expression)
    results = mongo_storage.run_aggregation(INVOICES_CN, pipeline)
    return results


# --- #4: Comprehensive Sales Report ---
@router.post(ACL["get_comprehensive_sales_report"]["endpoint"], response_model=List[models.ComprehensiveCustomerReportResult], summary=ACL["get_comprehensive_sales_report"]["summary"], tags=["REPORTING"])
def get_comprehensive_sales_report(
        request: models.ReportRequest,
        client_id: str = Query(...,
                               description="The client for whom the report is generated."),
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    """
    Builds a dedicated aggregation pipeline to sum multiple fields independently for each customer.
    """
    pipeline = [
        # Stage 1: Match documents based on client, date range, and customer list
        {"$match": {
            "client_id": client_id,
            "invoice_data.invoiceDate": {"$gte": request.start_date, "$lte": request.end_date},
            "invoice_data.buyerNTNCNIC": {"$in": request.customers}
        }},
        # Stage 2: Deconstruct the 'items' array
        {"$unwind": "$invoice_data.items"},
        # Stage 3: Group by customer and create FOUR separate sum accumulators
        {"$group": {
            "_id": {
                "ntn": "$invoice_data.buyerNTNCNIC",
                "name": "$invoice_data.buyerBusinessName"
            },
            # Sum each field independently, handling null/missing values
            "sumValueSalesExcludingST": {"$sum": {"$ifNull": ["$invoice_data.items.valueSalesExcludingST", 0]}},
            "sumSalesTaxApplicable": {"$sum": {"$ifNull": ["$invoice_data.items.salesTaxApplicable", 0]}},
            "sumTotalValues": {"$sum": {"$ifNull": ["$invoice_data.items.totalValues", 0]}},
            "sumFurtherTax": {"$sum": {"$ifNull": ["$invoice_data.items.furtherTax", 0]}}
        }},
        # Stage 4: Project the final shape to match the new Pydantic model
        {"$project": {
            "customer_ntn": "$_id.ntn",
            "customer_name": "$_id.name",
            "sum_value_sales_excluding_st": "$sumValueSalesExcludingST",
            "sum_sales_tax_applicable": "$sumSalesTaxApplicable",
            "sum_total_values": "$sumTotalValues",
            "sum_further_tax": "$sumFurtherTax",
            "_id": 0
        }}
    ]

    results = mongo_storage.run_aggregation(INVOICES_CN, pipeline)
    return results


# --- API #5: Comprehensive HS Code Report ---
@router.post(ACL["get_comprehensive_hs_code_report"]["endpoint"], response_model=List[models.ComprehensiveHSCodeReportResult], summary=ACL["get_comprehensive_hs_code_report"]["summary"], tags=["REPORTING"])
def get_comprehensive_hs_code_report(
        request: models.HSCodeReportRequest,
        client_id: str = Query(...,
                               description="The client for whom the report is generated."),
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    """
    Builds an aggregation pipeline to sum multiple sales fields, but groups the
    results by HS Code instead of by customer.
    """
    pipeline = [
        # Stage 1: Initial match on client and date range.
        {"$match": {
            "client_id": client_id,
            "invoice_data.invoiceDate": {"$gte": request.start_date, "$lte": request.end_date}
        }},
        # Stage 2: Deconstruct the 'items' array.
        {"$unwind": "$invoice_data.items"},
        # Stage 3: Second match, this time on the HS Codes within the unwound items.
        # This is more efficient than matching inside the array.
        {"$match": {
            "invoice_data.items.hsCode": {"$in": request.hscodes}
        }},
        # Stage 4: Group by the HS Code.
        {"$group": {
            "_id": "$invoice_data.items.hsCode",
            # Sum each field independently
            "sumValueSalesExcludingST": {"$sum": {"$ifNull": ["$invoice_data.items.valueSalesExcludingST", 0]}},
            "sumSalesTaxApplicable": {"$sum": {"$ifNull": ["$invoice_data.items.salesTaxApplicable", 0]}},
            "sumTotalValues": {"$sum": {"$ifNull": ["$invoice_data.items.totalValues", 0]}},
            "sumFurtherTax": {"$sum": {"$ifNull": ["$invoice_data.items.furtherTax", 0]}}
        }},
        # Stage 5: Project the final shape to match the Pydantic model.
        {"$project": {
            "hs_code": "$_id",
            "sum_value_sales_excluding_st": "$sumValueSalesExcludingST",
            "sum_sales_tax_applicable": "$sumSalesTaxApplicable",
            "sum_total_values": "$sumTotalValues",
            "sum_further_tax": "$sumFurtherTax",
            "_id": 0
        }}
    ]

    results = mongo_storage.run_aggregation(INVOICES_CN, pipeline)
    return results


# --- API #6: Customer-wise Ledger Report ---
@router.post(ACL["get_customer_wise_ledger_report"]["endpoint"], response_model=List[models.CustomerLedgerResult], summary=ACL["get_customer_wise_ledger_report"]["summary"], tags=["REPORTING"])
def get_customer_wise_ledger_report(
    request: models.ReportRequest,
    client_id: str = Query(...,
                           description="The client for whom the report is generated."),
        user: models.User = Depends(middlewares.auth_admin_user_via_token)
):
    """
    Builds an aggregation pipeline that returns a list of detailed item records (a ledger),
    grouped by each customer.
    """
    pipeline = [
        # Stage 1: Match documents based on client, date range, and customer list.
        {"$match": {
            "client_id": client_id,
            "invoice_data.invoiceDate": {"$gte": request.start_date, "$lte": request.end_date},
            "invoice_data.buyerNTNCNIC": {"$in": request.customers}
        }},
        # Stage 2: Deconstruct the 'items' array to create a doc for each item.
        {"$unwind": "$invoice_data.items"},
        # Stage 3: Group the unwound items by customer.
        {"$group": {
            "_id": {
                "ntn": "$invoice_data.buyerNTNCNIC",
                "name": "$invoice_data.buyerBusinessName"
            },
            # Use $push to collect the desired fields from each item into a 'data' array.
            "data": {
                "$push": {
                    "invoice_date": "$invoice_data.invoiceDate",
                    "value_sales_excluding_st": {"$ifNull": ["$invoice_data.items.valueSalesExcludingST", 0]},
                    "sales_tax_applicable": {"$ifNull": ["$invoice_data.items.salesTaxApplicable", 0]},
                    "total_values": {"$ifNull": ["$invoice_data.items.totalValues", 0]},
                    "further_tax": {"$ifNull": ["$invoice_data.items.furtherTax", 0]}
                }
            }
        }},
        # Stage 4: Project the final shape to match the new Pydantic models.
        {"$project": {
            "customer_ntn": "$_id.ntn",
            "customer_name": "$_id.name",
            "data": "$data",
            "_id": 0
        }}
    ]

    results = mongo_storage.run_aggregation(INVOICES_CN, pipeline)
    return results


# --- API #7: Get Client's HS Codes ---
@router.get(ACL["get_client_hs_codes"]["endpoint"], response_model=List[str], summary=ACL["get_client_hs_codes"]["summary"], tags=["REPORTING"])
def get_client_hs_codes(
        client_id: str
):
    """
    Uses an aggregation pipeline to efficiently find, de-duplicate, and sort all
    HS Codes used in invoices for a specific client.
    """
    pipeline = [
        # Stage 1: Filter documents to only those for the specific client.
        {"$match": {
            "client_id": client_id
        }},
        # Stage 2: Deconstruct the 'items' array, creating a separate stream
        # entry for each item in every matched invoice.
        {"$unwind": "$invoice_data.items"},
        # Stage 3: Group all entries by the HS Code to get a unique set.
        # The '_id' field of the group stage will contain the unique values.
        {"$group": {
            "_id": "$invoice_data.items.hsCode"
        }},
        # Stage 4: Sort the unique HS Codes alphabetically/numerically.
        {"$sort": {
            "_id": 1
        }}
    ]

    # Run the aggregation
    aggregation_result = mongo_storage.run_aggregation(INVOICES_CN, pipeline)

    # The result will be a list of documents like: [{'_id': '0101'}, {'_id': '0102'}, ...]
    # We use a list comprehension to extract just the string value from each document.
    unique_hs_codes = [doc["_id"] for doc in aggregation_result if doc["_id"]]

    return unique_hs_codes


# ---------------- Helper Functions -------------------- #

def get_client_details(client_id: str) -> models.Client:
    client_doc = mongo_storage.get_doc_by_id(
        collection_name=CLIENTS_CN, doc_id=client_id)
    if not client_doc:
        raise HTTPException(status_code=400, detail="No client found")

    return models.Client.transform(self=client_doc)


# --- Helper Function for Report APIs ---
def _build_base_report_pipeline(client_id: str, request: models.ReportRequest, sum_expression: dict) -> List[dict]:
    """Helper to construct the common pipeline for aggregation reports."""
    return [
        # Stage 1: Match documents based on client, date range, and customer list
        {"$match": {
            "client_id": client_id,
            "invoice_data.invoiceDate": {"$gte": request.start_date, "$lte": request.end_date},
            "invoice_data.buyerNTNCNIC": {"$in": request.customers}
        }},
        # Stage 2: Deconstruct the 'items' array to process each item individually
        {"$unwind": "$invoice_data.items"},
        # Stage 3: Group by customer and calculate the sum
        {"$group": {
            "_id": {
                "ntn": "$invoice_data.buyerNTNCNIC",
                "name": "$invoice_data.buyerBusinessName"
            },
            "total_sum": sum_expression
        }},
        # Stage 4: Project the final shape
        {"$project": {
            "customer_ntn": "$_id.ntn",
            "customer_name": "$_id.name",
            # Ensure total_sum is never null
            "total_sum": {"$ifNull": ["$total_sum", 0]},
            "_id": 0
        }}
    ]
