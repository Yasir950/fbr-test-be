from typing import Union, List, Generic, TypeVar, Optional
from pydantic import BaseModel, Field, validator

from src import mongo_storage
from src.constants import INVOICES_CN
from src.encryption import decrypt
from datetime import datetime
from enum import Enum
import re


class Error(BaseModel):
    detail: str


class OperationSuccessful(BaseModel):
    detail: str = "Operation is successful."


class User(BaseModel):
    id: Union[str, None] = None
    username: Union[str, None] = None
    password: Union[str, None] = None
    token: Union[str, None] = None
    firstName: Union[str, None] = None
    lastName: Union[str, None] = None
    picture: Union[str, None] = None
    cellNumber1: Union[str, None] = None
    cellNumber2: Union[str, None] = None
    address: Union[str, None] = None
    adminType: Union[str, None] = None
    clientId: Union[str, None] = None
    active: Union[bool, None] = True
    verified: Union[bool, None] = True
    deleted: Union[bool, None] = False
    deleteable: Union[bool, None] = True

    def transform(self: dict):
        user = User(id=self.get("_id"))
        if self.get("username", None) is not None:
            user.username = self.get("username")
        if self.get("password", None) is not None:
            user.password = decrypt(self.get("password"))
        if self.get("firstName", None) is not None:
            user.firstName = self.get('firstName', "")
        if self.get("lastName", None) is not None:
            user.lastName = self.get('lastName', "")
        if self.get("token", None) is not None:
            user.token = self.get("token")
        if self.get("active", None) is not None:
            user.active = self.get('active', None)
        if self.get("cellNumber1", None) is not None:
            user.cellNumber1 = self.get('cellNumber1', None)
        if self.get("cellNumber2", None) is not None:
            user.cellNumber2 = self.get('cellNumber2', None)
        if self.get("address", None) is not None:
            user.address = self.get('address', None)
        if self.get("adminType", None) is not None:
            user.adminType = self.get('adminType', None)
        if self.get("clientId", None) is not None:
            user.clientId = self.get('clientId', None)
        if self.get("active", None) is not None:
            user.active = self.get('active', None)
        if self.get("verified", None) is not None:
            user.verified = self.get('verified', None)
        if self.get("deleted", None) is not None:
            user.deleted = self.get('deleted', None)
        if self.get("deleteable", None) is not None:
            user.deleteable = self.get('deleteable', None)

        return user

    def forAdminList(self):
        user = User(id=self.get("_id"))
        if self.get("username", None) is not None:
            user.username = self.get("username")
        if self.get("firstName", None) is not None:
            user.firstName = self.get('firstName', "")
        if self.get("lastName", None) is not None:
            user.lastName = self.get('lastName', "")
        if self.get("cellNumber1", None) is not None:
            user.cellNumber1 = self.get('cellNumber1', None)
        if self.get("cellNumber2", None) is not None:
            user.cellNumber2 = self.get('cellNumber2', None)
        if self.get("adminType", None) is not None:
            user.adminType = self.get('adminType', None)
        if self.get("deleteable", None) is not None:
            user.deleteable = self.get('deleteable', None)
        if self.get("clientId", None) is not None:
            user.clientId = self.get('clientId', None)

        return user

    def forClientUsersList(self):
        user = User(id=self.get("_id"))
        if self.get("username", None) is not None:
            user.username = self.get("username")
        if self.get("password", None) is not None:
            user.password = decrypt(self.get("password"))
        if self.get("adminType", None) is not None:
            user.adminType = self.get('adminType', None)
        if self.get("clientId", None) is not None:
            user.clientId = self.get('clientId', None)

        return user


class ClientList(BaseModel):
    id: str
    sellerNTNCNIC: Union[str, None] = None
    sellerBusinessName: Union[str, None] = None
    sellerProvince: Union[str, None] = None
    sellerAddress: Union[str, None] = None
    initialReview: int = 0
    finalReview: int = 0
    rejected: int = 0
    pending: int = 0
    managers: Union[list, None] = None


class Client(BaseModel):
    id: str
    sellerNTNCNIC: Union[str, None] = None
    sellerBusinessName: Union[str, None] = None
    sellerProvince: Union[str, None] = None
    sellerAddress: Union[str, None] = None
    ip: Union[str, None] = None
    sandboxToken: Union[str, None] = None
    productionToken: Union[str, None] = None
    active: bool = True
    deleted: bool = False
    deleteable: bool = True
    verified: bool = True
    initialReview: int = 0
    finalReview: int = 0
    rejected: int = 0
    pending: int = 0
    managers: Union[list, None] = None

    def transform(self):
        client = Client(id=self.get("_id"))
        if self.get("sellerNTNCNIC", None) is not None:
            client.sellerNTNCNIC = self.get("sellerNTNCNIC")
        if self.get("sellerBusinessName", None) is not None:
            client.sellerBusinessName = self.get("sellerBusinessName")
        if self.get("sellerProvince", None) is not None:
            client.sellerProvince = self.get("sellerProvince")
        if self.get("sellerAddress", None) is not None:
            client.sellerAddress = self.get("sellerAddress")
        if self.get("ip", None) is not None:
            client.ip = self.get("ip")
        if self.get("sandboxToken", None) is not None:
            client.sandboxToken = self.get("sandboxToken")
        if self.get("productionToken", None) is not None:
            client.productionToken = self.get("productionToken")
        if self.get("active", None) is not None:
            client.active = self.get("active")
        if self.get("deleted", None) is not None:
            client.deleted = self.get("deleted")
        if self.get("deleteable", None) is not None:
            client.deleteable = self.get("deleteable")
        if self.get("verified", None) is not None:
            client.verified = self.get("verified")
        if self.get("managers", None) is not None:
            client.managers = self.get("managers")
        return client

    def forList(self):
        client = Client(id=self.get("_id"))
        if self.get("sellerNTNCNIC", None) is not None:
            client.sellerNTNCNIC = self.get("sellerNTNCNIC")
        if self.get("sellerBusinessName", None) is not None:
            client.sellerBusinessName = self.get("sellerBusinessName")
        if self.get("sellerProvince", None) is not None:
            client.sellerProvince = self.get("sellerProvince")
        if self.get("managers", None) is not None:
            client.managers = self.get("managers")

        coll = mongo_storage.db.get_collection(INVOICES_CN)
        base_filter = {"client_id": client.id, "deleted": False}

        result = {"initial_review": coll.count_documents({**base_filter, "status": "initial_review"}), "final_review": coll.count_documents({**base_filter, "status": "final_review"}), "rejected": coll.count_documents({**base_filter, "status": "rejected"})}
        result["pending"] = result["initial_review"] + result["final_review"] + result["rejected"]
        client.initialReview = result.get("initial_review")
        client.finalReview = result.get("final_review")
        client.rejected = result.get("rejected")
        client.pending = result.get("pending")

        return client


class LoginSuccessful(BaseModel):
    detail: str = "Login is successful."
    token: str
    user: User


T = TypeVar('T')


class Provinces(BaseModel):
    code: int
    value: str


class Doctypes(BaseModel):
    id: int
    value: str


class HsCode(BaseModel):
    code: str
    description: str


class SroCode(BaseModel):
    id: int
    description: str


class PagedList(BaseModel, Generic[T]):
    offset: int = Field(description="Provided offset parameter")
    limit: int = Field(description="Provided limit parameter")
    count: int = Field(description="Actual count of data items being returned")
    total: int = Field(description="Total count of data items available for page through")
    list: List[T] = Field(description="Actual data list")


class InvoicesList(BaseModel):
    id: str
    buyerNTNCNIC: Union[str, None] = None
    buyerBusinessName: Union[str, None] = None
    status: str = None
    invoice_date: str


class JobStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class QueueInvoicesRequest(BaseModel):
    invoice_ids: List[str] = Field(..., min_items=1, description="A non-empty list of invoice IDs to be submitted.")


class BulkInvoicesRequest(BaseModel):
    invoice_ids: List[str] = Field(..., min_items=1, description="A non-empty list of invoice _ids to update.")


class JobCreationResponse(BaseModel):
    message: str
    job_id: str


class FailedInvoiceInfo(BaseModel):
    invoice_id: str
    error_message: str
    timestamp: datetime


class SubmittingUser(BaseModel):
    name: str
    role: str
    contact_info: str


class SubmissionJob(BaseModel):
    id: str = Field(..., alias="_id")
    client_id: str
    status: JobStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    total_invoices: int
    processed_count: int = 0
    successful_invoices: List[str] = []
    failed_invoices: List[FailedInvoiceInfo] = []
    submitted_by: str
    submitting_user: Optional[SubmittingUser] = None

    class Config:
        orm_mode = True
        allow_population_by_field_name = True


class Customer(BaseModel):
    name: str
    ntn: str


class ReportRequest(BaseModel):
    customers: List[str] = Field(..., min_items=1, description="A non-empty list of buyer NTN/CNICs.")
    start_date: str = Field(..., description="Start date in YYYY-MM-DD format.")
    end_date: str = Field(..., description="End date in YYYY-MM-DD format.")

    def validate_date_format(self, v):
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', v):
            raise ValueError('Date must be in YYYY-MM-DD format')
        return v


class CustomerReportResult(BaseModel):
    customer_ntn: str
    customer_name: str
    total_sum: float = 0.0


class ComprehensiveCustomerReportResult(BaseModel):
    customer_ntn: str
    customer_name: str
    sum_value_sales_excluding_st: float = 0.0
    sum_sales_tax_applicable: float = 0.0
    sum_total_values: float = 0.0
    sum_further_tax: float = 0.0


class HSCodeReportRequest(BaseModel):
    hscodes: List[str] = Field(..., min_items=1, description="A non-empty list of HS Codes.")
    start_date: str = Field(..., description="Start date in YYYY-MM-DD format.")
    end_date: str = Field(..., description="End date in YYYY-MM-DD format.")

    def validate_date_format(self, v):
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', v):
            raise ValueError('Date must be in YYYY-MM-DD format')
        return v


class ComprehensiveHSCodeReportResult(BaseModel):
    hs_code: str
    sum_value_sales_excluding_st: float = 0.0
    sum_sales_tax_applicable: float = 0.0
    sum_total_values: float = 0.0
    sum_further_tax: float = 0.0


class LedgerItemResult(BaseModel):
    invoice_date: str
    value_sales_excluding_st: float = 0.0
    sales_tax_applicable: float = 0.0
    total_values: float = 0.0
    further_tax: float = 0.0


class LedgerItem(BaseModel):
    invoice_date: str
    value_sales_excluding_st: float = 0.0
    sales_tax_applicable: float = 0.0
    total_values: float = 0.0
    further_tax: float = 0.0


# This is the new top-level model for the response list.
class CustomerLedgerResult(BaseModel):
    customer_ntn: str
    customer_name: str
    data: List[LedgerItem] = []
