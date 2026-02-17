# Move your UserCreate, ItemCreate, LoanCreate, etc. here. Keep them unchanged.
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

class UserCreate(BaseModel):
    name: str
    email: str
    role: str = "borrower"

class ItemCreate(BaseModel):
    asset_tag: Optional[str] = None
    name: str
    category: str = "misc"
    description: str = ""
    is_consumable: bool = False
    quantity_total: int = 1
    quantity_available: int = 1
    condition: str = "good"

class LoanItemIn(BaseModel):
    asset_tag: str
    qty: int = 1
    checkout_condition: str = "good"

class LoanCreate(BaseModel):
    borrower_email: str
    issued_by_name: str
    due_time: datetime
    items: List[LoanItemIn]
    notes: str = ""

class ReturnItemIn(BaseModel):
    asset_tag: str
    return_condition: str = "good"
    damage_notes: str = ""

class LoanReturn(BaseModel):
    received_by_email: str
    items: List[ReturnItemIn]
    status: str = Field(default="returned", pattern="^(returned|damaged|lost)$")
    notes: str = ""
