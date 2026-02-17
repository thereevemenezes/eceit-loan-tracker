# SQLAlchemy models
# Move User, Item, Loan, LoanItem here
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship
from db import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(200), unique=True, nullable=False)
    role = Column(String(50), default="borrower")  # borrower, staff, admin

class Item(Base):
    __tablename__ = "items"
    id = Column(Integer, primary_key=True)
    asset_tag = Column(String(80), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    category = Column(String(120), default="misc")
    description = Column(Text, default="")
    is_consumable = Column(Boolean, default=False)
    quantity_total = Column(Integer, default=1)
    quantity_available = Column(Integer, default=1)
    condition = Column(String(50), default="good")
    is_active = Column(Boolean, default=True)

class Loan(Base):
    __tablename__ = "loans"
    id = Column(Integer, primary_key=True)
    borrower_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    issued_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    issued_by_name = Column(String(120), nullable=False)

    checkout_time = Column(DateTime, default=datetime.utcnow)
    due_time = Column(DateTime, nullable=False)
    return_time = Column(DateTime, nullable=True)

    received_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(50), default="checked_out")
    notes = Column(Text, default="")

    borrower = relationship("User", foreign_keys=[borrower_id])
    issued_by = relationship("User", foreign_keys=[issued_by_id])
    received_by = relationship("User", foreign_keys=[received_by_id])
    items = relationship("LoanItem", back_populates="loan", cascade="all, delete-orphan")

class LoanItem(Base):
    __tablename__ = "loan_items"
    id = Column(Integer, primary_key=True)
    loan_id = Column(Integer, ForeignKey("loans.id"), nullable=False)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)

    qty = Column(Integer, default=1)
    checkout_condition = Column(String(50), default="good")
    return_condition = Column(String(50), nullable=True)
    damage_notes = Column(Text, default="")

    loan = relationship("Loan", back_populates="items")
    item = relationship("Item")
