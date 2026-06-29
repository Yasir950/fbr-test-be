import re
from datetime import datetime
from typing import Tuple, List, Any
import pymongo
from pymongo.cursor import Cursor
from pymongo.collation import Collation

from src.configs import MongoDbConfig, logger
import src.utils as utils
from src.constants import ADMINS_CN, SUBMISSION_JOBS_CN

from pymongo import DESCENDING
from typing import Optional, Dict

mongo_client = pymongo.MongoClient(host=f"{MongoDbConfig.CONNECTION_STRING}")
db = mongo_client.get_database(MongoDbConfig.DATABASE)
logs_db = mongo_client.get_database(MongoDbConfig.LOGS_DATABASE)


def new_document(_id: str = None):
    if _id is None:
        _id = utils.random_uuid()
    return {"_id": _id,
            "created_at": datetime.utcnow()}


def update_doc(collection_name: str, doc_id: str, content: dict = None, update: dict = None):
    coll = db.get_collection(collection_name)

    if content:
        content["updated_at"] = datetime.utcnow()
        result = coll.update_one(filter={"_id": doc_id}, update={"$set": content})
    elif update:
        result = coll.update_one(filter={"_id": doc_id}, update=update)
        if result.modified_count > 0:
            coll.update_one(filter={"_id": doc_id}, update={"$set": {"updated_at": datetime.utcnow()}})
    else:
        # Nothing to update, so return zero
        return 0

    return result.modified_count


def save_as_new_doc(collection_name: str, content: dict):
    new_doc = new_document()
    new_doc.update(content)
    coll = db.get_collection(collection_name)
    result = coll.insert_one(new_doc)
    return result.inserted_id


def delete_doc(collection_name: str, doc_id: str):
    coll = db.get_collection(collection_name)
    coll.delete_one({"_id": doc_id})


def get_doc_by_id(collection_name: str, doc_id: str):
    coll = db.get_collection(collection_name)
    return coll.find_one({"_id": doc_id})


def get_doc_by_filter(collection_name: str, _filter=None):
    if _filter is None:
        _filter = {}
    coll = db.get_collection(collection_name)
    return coll.find_one(_filter)


def list_coll(collection_name: str, filter=None, limit: int = 0, offset: int = 0, sorting=None) -> Cursor:
    if sorting is None:
        sorting = {}
    if filter is None:
        filter = {}
    coll = db.get_collection(collection_name)
    logger.debug(f"coll={collection_name}, filter={filter}, sorting={sorting}")
    return coll.find(filter=filter, limit=limit, skip=offset, sort=sorting).collation(Collation(locale="en_US"))


def count_coll(collection_name: str, filter=None) -> int:
    if filter is None:
        filter = {}
    coll = db.get_collection(collection_name)
    return coll.count_documents(filter=filter)


def find_user_by_field(collection: str, match: str, field: str):
    users_coll = db.get_collection(collection)
    db_user = users_coll.find_one({field: {"$regex": f"^{re.escape(match)}$", "$options": "i"}})
    return db_user


def find_admin_by_id(_id: str):
    users_coll = db.get_collection(ADMINS_CN)
    db_user = users_coll.find_one({"_id": {"$regex": f"^{re.escape(_id)}$", "$options": "i"}})
    return db_user


def create_user_profile(content: dict) -> str:
    return save_as_new_doc(collection_name="users", content=content)


def save_user_profile(user_id: str, content: dict) -> None:
    update_doc(collection_name="users", doc_id=user_id, content=content)


def get_latest_address_by_ntn(ntn: str) -> Optional[Dict[str, str]]:
    """
    Returns province and address for the given NTN from the latest invoice.
    If NTN matches sellerNTNCNIC -> returns seller info
    If NTN matches buyerNTNCNIC  -> returns buyer info
    If no match -> returns None
    """

    doc = db.get_collection("invoices").find_one(
        {
            "$or": [
                {"invoice_data.sellerNTNCNIC": ntn},
                {"invoice_data.buyerNTNCNIC": ntn}
            ]
        },
        sort=[("created_at", DESCENDING)]
    )

    if not doc:
        return {
            "province": "",
            "address": "",
            "name": ""
        }

    invoice = doc.get("invoice_data", {})

    if invoice.get("sellerNTNCNIC") == ntn:
        return {
            "province": invoice.get("sellerProvince"),
            "address": invoice.get("sellerAddress"),
            "name": invoice.get("sellerBusinessName")
        }

    if invoice.get("buyerNTNCNIC") == ntn:
        return {
            "province": invoice.get("buyerProvince"),
            "address": invoice.get("buyerAddress"),
            "name": invoice.get("buyerBusinessName")
        }

    return {
        "province": "",
        "address": "",
        "name": ""
    }


def save_many_docs(collection_name: str, list_of_docs: List[Dict[str, Any]]):
    """
    (Sync) Saves a list of document dictionaries to a specified collection using insert_many.

    Args:
        collection_name (str): The name of the MongoDB collection.
        list_of_docs (List[Dict[str, Any]]): A list of dictionaries, where each is a document to be inserted.

    Returns:
        List[ObjectId]: A list of the inserted document ObjectIds.
    """
    if not list_of_docs:
        return []  # Return empty list if there are no documents to save

    collection = db[collection_name]  # Assuming 'db' is your connected pymongo database instance
    result = collection.insert_many(list_of_docs)
    return result.inserted_ids


def find_one_doc(collection_name: str, query: dict):
    """(Sync) Finds a single document matching the query."""
    collection = db[collection_name]
    return collection.find_one(query)


def find_docs(collection_name: str, query: dict, sort_by: str = None, ascending: bool = True):
    """(Sync) Finds all documents matching the query, with optional sorting."""
    collection = db[collection_name]
    cursor = collection.find(query)
    if sort_by:
        from pymongo import ASCENDING, DESCENDING
        sort_order = ASCENDING if ascending else DESCENDING
        cursor = cursor.sort(sort_by, sort_order)
    return list(cursor)


def update_job_progress(job_id: str, success_id: str = None, failed_info: dict = None):
    """(Sync) Atomically updates the progress of a submission job."""
    collection = db[SUBMISSION_JOBS_CN]
    update_op = {"$inc": {"processed_count": 1}}
    if success_id:
        update_op["$push"] = {"successful_invoices": success_id}
    if failed_info:
        update_op["$push"] = {"failed_invoices": failed_info}

    collection.update_one({"_id": job_id}, update_op)


def update_many_docs(collection_name: str, filter_query: dict, update_query: dict) -> int:
    """
    (Sync) Updates all documents matching the filter query using a single update_many command.

    Args:
        collection_name (str): The name of the MongoDB collection.
        filter_query (dict): The MongoDB filter to select documents to update.
        update_query (dict): The MongoDB update operation (e.g., using $set, $push).

    Returns:
        int: The number of documents that were modified.
    """
    collection = db[collection_name]
    result = collection.update_many(filter_query, update_query)
    return result.modified_count


def run_aggregation(collection_name: str, pipeline: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    (Sync) Executes a MongoDB aggregation pipeline on a specified collection.

    Args:
        collection_name (str): The name of the MongoDB collection.
        pipeline (List[Dict[str, Any]]): The aggregation pipeline to execute.

    Returns:
        List[Dict[str, Any]]: The result of the aggregation.
    """
    collection = db[collection_name]  # Assuming 'db' is your pymongo database instance
    result = collection.aggregate(pipeline)
    return list(result)
