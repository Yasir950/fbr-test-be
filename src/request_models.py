from enum import Enum
from typing import Optional, List, Union

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class AdminAddUserRequest(BaseModel):
    username: str
    password: str
    firstName: str
    lastName: str
    cellNumber1: str
    adminType: str
    address: str
    cellNumber2: Optional[str] = None


class AdminEditUserRequest(BaseModel):
    user_id: str
    username: str
    password: str
    firstName: str
    lastName: str
    cellNumber1: str
    adminType: str
    address: str
    cellNumber2: Optional[str] = None


class ClientCreateRequest(BaseModel):
    sellerNTNCNIC: str = Field(..., description="Seller NTN/CNIC number")
    sellerBusinessName: str = Field(..., description="Business name of the seller")
    sellerProvince: str = Field(..., description="Province of the seller")
    sellerAddress: str = Field(..., description="Address of the seller")
    ip: Optional[str] = Field(None, description="Optional IP address of the seller")
    sandboxToken: str = Field(..., description="Sandbox token for the client")
    productionToken: Optional[str] = Field(None, description="Optional production token for the client")


class SandboxTokenUpdateRequest(BaseModel):
    sandboxToken: str = Field(..., description="New sandbox token")


class ProductionTokenUpdateRequest(BaseModel):
    productionToken: str = Field(..., description="New production token")


class IpUpdateRequest(BaseModel):
    ip: str = Field(..., description="New IP address")


class SellerBusinessNameUpdateRequest(BaseModel):
    sellerBusinessName: str = Field(..., description="New business name")


class SellerProvinceUpdateRequest(BaseModel):
    sellerProvince: str = Field(..., description="New province")


class SellerAddressUpdateRequest(BaseModel):
    sellerAddress: str = Field(..., description="New address")


# ---- Invoice domain models ----

class InvoiceStatus(str, Enum):
    initial_review = "initial_review"
    final_review = "final_review"
    rejected = "rejected"
    submitted = "submitted"


class InvoiceItem(BaseModel):
    hsCode: str = Field(..., description="HS code for the item")
    productDescription: Optional[str] = Field(..., description="Description of the product")
    rate: Optional[str] = Field(..., description="Tax rate or fixed amount (e.g., '0%' or 'Rs.250')")
    uoM: Optional[str] = Field(..., description="Unit of Measure")
    quantity: Optional[float] = Field(..., description="Quantity of the item")
    totalValues: Optional[float] = Field(..., description="Total values")
    valueSalesExcludingST: Optional[float] = Field(..., description="Value of sales excluding sales tax")
    fixedNotifiedValueOrRetailPrice: Optional[float] = Field(..., description="Fixed notified value or retail price")
    salesTaxApplicable: Optional[float] = Field(..., description="Sales tax applicable")
    salesTaxWithheldAtSource: Optional[float] = Field(..., description="Sales tax withheld at source")
    extraTax: Union[str, float] = ""
    furtherTax: Optional[float] = Field(..., description="Further tax")
    fedPayable: Optional[float] = Field(..., description="FED payable")
    discount: Optional[float] = Field(..., description="Discount")
    saleType: str = Field(..., description="Sale type")
    sroScheduleNo: Optional[str] = Field(..., description="SRO schedule number")
    sroItemSerialNo: Optional[str] = Field(..., description="SRO item serial number")


class SBInvoiceData(BaseModel):
    invoiceType: str = Field(..., description="Type of invoice")
    invoiceDate: str = Field(..., description="Invoice date (YYYY-MM-DD)")
    sellerNTNCNIC: str = Field(..., description="Seller NTN/CNIC")
    sellerBusinessName: str = Field(..., description="Seller business name")
    sellerProvince: str = Field(..., description="Seller province")
    sellerAddress: str = Field(..., description="Seller address")
    buyerNTNCNIC: str = Field(..., description="Buyer NTN/CNIC")
    buyerBusinessName: str = Field(..., description="Buyer business name")
    buyerProvince: str = Field(..., description="Buyer province")
    buyerAddress: str = Field(..., description="Buyer address")
    buyerRegistrationType: str = Field(..., description="Buyer registration type")
    invoiceRefNo: Optional[str] = Field(..., description="Invoice reference number (can be empty string)")
    items: List[InvoiceItem] = Field(..., description="List of invoice line items")
    scenarioId: Optional[str] = Field(None, description="Optional scenario id")
    reason: Optional[str] = Field(None, description="Optional reason for debit note")


# Create: body will be exactly the invoice JSON payload
class SaveSBInvoiceRequest(SBInvoiceData):
    pass


class InvoiceData(BaseModel):
    invoiceType: str = Field(..., description="Type of invoice")
    invoiceDate: str = Field(..., description="Invoice date (YYYY-MM-DD)")
    sellerNTNCNIC: str = Field(..., description="Seller NTN/CNIC")
    sellerBusinessName: str = Field(..., description="Seller business name")
    sellerProvince: str = Field(..., description="Seller province")
    sellerAddress: str = Field(..., description="Seller address")
    buyerNTNCNIC: str = Field(..., description="Buyer NTN/CNIC")
    buyerBusinessName: str = Field(..., description="Buyer business name")
    buyerProvince: str = Field(..., description="Buyer province")
    buyerAddress: str = Field(..., description="Buyer address")
    buyerRegistrationType: str = Field(..., description="Buyer registration type")
    invoiceRefNo: Optional[str] = Field(..., description="Invoice reference number (can be empty string)")
    items: List[InvoiceItem] = Field(..., description="List of invoice line items")
    reason: Optional[str] = Field(None, description="Optional reason for debit note"),
    csvInvoiceId: str = Field(None, description="Optional CSV invoice id for bulk upload reference"),


# Create: body will be exactly the invoice JSON payload
class SaveInvoiceRequest(InvoiceData):
    pass


# Edit: we replace entire invoice_data with a fresh payload (same shape)
class EditInvoiceDataRequest(InvoiceData):
    pass


# Status change payload
class InvoiceStatusUpdateRequest(BaseModel):
    status: InvoiceStatus = Field(..., description="New invoice status")
    comments: Optional[str] = Field("", description="Reviewer comments for history entry")


class ClientManagersUpdateRequest(BaseModel):
    managers: List[str]


class OtherExpense(BaseModel):
    expenseAmount: float = Field(..., description="Amount of the expense")
    expenseDescription: str = Field(..., description="Description of the expense")


class ClientBillRequest(BaseModel):
    amount: float
    costPerInvoice: float
    totalInvoices: int
    otherExpenses: List[OtherExpense] = []
    totalChargeableAmount: float


class ClientBillStatusUpdateRequest(BaseModel):
    status: str = Field(..., description="PAID or UNPAID")
