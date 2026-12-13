from pydantic import BaseModel, Field, EmailStr
from typing import List, Dict, Any, Optional
from datetime import datetime

class GSTReport(BaseModel):
    client_name: str = "TechCorp Solutions"
    filename: str
    doc_category: str = "purchase"
    rows_processed: int
    status: str
    message: str
    summary: Dict[str, Any] = Field(default_factory=dict)
    findings: List[Dict[str, Any]]
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Client(BaseModel):
    name: str
    gstin: str
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    status: str = "active"
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Reminder(BaseModel):
    client_name: str
    document_type: str
    target_date: str # e.g. "08 Apr 2026"
    status: str # "Overdue", "Due Today", "Complete"
    action_type: str # "WhatsApp", "Email"
    created_at: datetime = Field(default_factory=datetime.utcnow)

class DashboardStat(BaseModel):
    total_clients: int = 0
    returns_filed: int = 0
    pending_mismatches: int = 0
    avg_payable: str = "₹0"
    last_updated: datetime = Field(default_factory=datetime.utcnow)

class Draft3B(BaseModel):
    client_name: str = "TechCorp Solutions"
    month_year: str = "March 2026"
    out_taxable_value: float = 0.0
    out_igst: float = 0.0
    out_cgst: float = 0.0
    out_sgst: float = 0.0
    itc_igst: float = 0.0
    itc_cgst: float = 0.0
    itc_sgst: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)

class User(BaseModel):
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    disabled: Optional[bool] = None

class UserInDB(User):
    hashed_password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None
