# app.py
from datetime import datetime
from typing import List, Optional
import os
import smtplib
from email.message import EmailMessage

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import (
    create_engine, Column, Integer, String, DateTime, Boolean, ForeignKey, Text
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship


# -----------------------------
# App + CORS
# -----------------------------
app = FastAPI(title="ECE-IT Loan Tracker")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# DB setup
# -----------------------------
DB_URL = "sqlite:///./eceit_loans.db"
engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {}
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

# -----------------------------
# Email config
# -----------------------------
ECEHELP_EMAIL = "ecehelp@vt.edu"

def send_ecehelp_email(subject: str, body: str):
    """
    Configure via env vars:
      SMTP_HOST   (required)
      SMTP_PORT   (default 587)
      SMTP_USER   (optional if server doesn't need auth)
      SMTP_PASS   (optional)
      SMTP_FROM   (default SMTP_USER)
    """
    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER")
    pw = os.getenv("SMTP_PASS")
    sender = os.getenv("SMTP_FROM") or user

    if not host or not sender:
        # Raise explicit error so you notice misconfig early in dev
        raise RuntimeError("SMTP not configured: set SMTP_HOST and SMTP_FROM (or SMTP_USER).")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ECEHELP_EMAIL
    msg.set_content(body)

    with smtplib.SMTP(host, port) as s:
        s.ehlo()
        s.starttls()
        s.ehlo()
        if user and pw:
            s.login(user, pw)
        s.send_message(msg)


# -----------------------------
# Models
# -----------------------------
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
    condition = Column(String(50), default="good")  # new/good/worn/bad

    # Soft delete flag (keeps loan history intact)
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
    status = Column(String(50), default="checked_out")  # checked_out/returned/damaged/lost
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


Base.metadata.create_all(bind=engine)


# -----------------------------
# Pydantic schemas
# -----------------------------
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
    issued_by_name: str  # <-- issuer email forced to ecehelp@vt.edu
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


# -----------------------------
# Helpers
# -----------------------------
def get_user_by_email(db, email: str) -> Optional[User]:
    return db.query(User).filter(User.email == email).first()


def get_item_by_tag(db, tag: str) -> Optional[Item]:
    return db.query(Item).filter(Item.asset_tag == tag).first()


# -----------------------------
# Routes: Users
# -----------------------------
@app.post("/users")
def create_user(payload: UserCreate):
    db = SessionLocal()
    try:
        if get_user_by_email(db, payload.email):
            raise HTTPException(400, "User already exists")
        u = User(name=payload.name, email=payload.email, role=payload.role)
        db.add(u)
        db.commit()
        db.refresh(u)
        return {"id": u.id, "email": u.email}
    finally:
        db.close()


# -----------------------------
# Routes: Items
# -----------------------------
@app.post("/items")
def create_item(payload: ItemCreate):
    db = SessionLocal()
    try:
        tag = (payload.asset_tag or "").strip() or None

        if not tag:
            # AUTO tags like: AUTO-20260204-143355-4821
            tag = f"AUTO-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"

        if get_item_by_tag(db, tag):
            raise HTTPException(400, "asset_tag already exists")

        data = payload.model_dump()
        data["asset_tag"] = tag

        it = Item(**data, is_active=True)
        db.add(it)
        db.commit()
        db.refresh(it)
        return {"id": it.id, "asset_tag": it.asset_tag}
    finally:
        db.close()

@app.get("/items")
def list_items():
    db = SessionLocal()
    try:
        items = db.query(Item).filter(Item.is_active == True).all()
        return [
            {
                "asset_tag": i.asset_tag,
                "name": i.name,
                "category": i.category,
                "available": i.quantity_available,
                "total": i.quantity_total,
                "condition": i.condition,
            }
            for i in items
        ]
    finally:
        db.close()


@app.delete("/items/{asset_tag}")
def delete_item(asset_tag: str):
    """
    Soft-delete:
      - Blocks deletion if item is currently checked out on an active loan.
      - Keeps history intact.
    """
    db = SessionLocal()
    try:
        item = get_item_by_tag(db, asset_tag)
        if not item or item.is_active is False:
            raise HTTPException(404, "Item not found")

        active_ref = (
            db.query(LoanItem)
            .join(Loan, LoanItem.loan_id == Loan.id)
            .filter(Loan.status == "checked_out", LoanItem.item_id == item.id)
            .first()
        )
        if active_ref:
            raise HTTPException(400, "Item is currently checked out on an active loan")

        item.is_active = False
        db.commit()
        return {"asset_tag": asset_tag, "deleted": True}
    finally:
        db.close()


# -----------------------------
# Routes: Loans
# -----------------------------
@app.post("/loans")
def checkout(payload: LoanCreate, background_tasks: BackgroundTasks):
    db = SessionLocal()
    try:
        borrower = get_user_by_email(db, payload.borrower_email)
        if not borrower:
            # Auto-create borrower (minimal info)
            borrower = User(
                name=payload.borrower_email.split("@")[0],  # or "Borrower"
                email=payload.borrower_email,
                role="borrower",
            )
            db.add(borrower)
            db.commit()
            db.refresh(borrower)


        # Force issuer to ecehelp@vt.edu, name comes from payload
        issuer = get_user_by_email(db, ECEHELP_EMAIL)
        if not issuer:
            issuer = User(name=payload.issued_by_name, email=ECEHELP_EMAIL, role="staff")
            db.add(issuer)
            db.commit()
            db.refresh(issuer)
        else:
            # Keep issuer name updated (optional but useful)
            if payload.issued_by_name and issuer.name != payload.issued_by_name:
                issuer.name = payload.issued_by_name
                db.commit()

        loan = Loan(
            borrower_id=borrower.id,
            issued_by_id=issuer.id,          # always ecehelp@vt.edu
            issued_by_name=payload.issued_by_name,  # the human
            due_time=payload.due_time,
            notes=payload.notes,
            status="checked_out",
        )


        # reserve items
        lines_for_email = []
        for li in payload.items:
            item = get_item_by_tag(db, li.asset_tag)
            if not item or item.is_active is False:
                raise HTTPException(404, f"Item not found: {li.asset_tag}")
            if item.quantity_available < li.qty:
                raise HTTPException(400, f"Not enough available for {li.asset_tag}")

            item.quantity_available -= li.qty
            loan.items.append(
                LoanItem(item_id=item.id, qty=li.qty, checkout_condition=li.checkout_condition)
            )

            lines_for_email.append(
                f"- {item.asset_tag} | {item.name} | qty={li.qty} | cond={li.checkout_condition}"
            )

        db.add(loan)
        db.commit()
        db.refresh(loan)

        # Email ecehelp@vt.edu in background
        subject = f"[Loan Issued] Loan #{loan.id} to {borrower.email}"
        body = "\n".join([
            f"Loan ID: {loan.id}",
            f"Borrower: {borrower.name} <{borrower.email}>",
            f"Issued by: {issuer.name} <{issuer.email}>",
            f"Checkout time (UTC): {loan.checkout_time.isoformat()}",
            f"Due time (UTC): {loan.due_time.isoformat()}",
            "",
            "Items:",
            *lines_for_email,
            "",
            f"Notes: {payload.notes or ''}",
        ])

        background_tasks.add_task(send_ecehelp_email, subject, body)

        return {"loan_id": loan.id, "status": loan.status}
    finally:
        db.close()


@app.post("/loans/{loan_id}/return")
def return_loan(loan_id: int, payload: LoanReturn):
    db = SessionLocal()
    try:
        loan = db.query(Loan).filter(Loan.id == loan_id).first()
        if not loan:
            raise HTTPException(404, "Loan not found")
        if loan.status != "checked_out":
            raise HTTPException(400, f"Loan is not active (status={loan.status})")

        receiver = get_user_by_email(db, payload.received_by_email)
        if not receiver:
            raise HTTPException(400, "Receiver not found")

        # map return info by asset_tag
        ret_map = {x.asset_tag: x for x in payload.items}

        # update each loan item + restore availability
        for loan_item in loan.items:
            item = loan_item.item
            tag = item.asset_tag
            if tag not in ret_map:
                raise HTTPException(400, f"Missing return info for asset_tag={tag}")
            r = ret_map[tag]
            loan_item.return_condition = r.return_condition
            loan_item.damage_notes = r.damage_notes
            item.quantity_available += loan_item.qty

        loan.return_time = datetime.utcnow()
        loan.received_by_id = receiver.id
        loan.status = payload.status
        loan.notes = (loan.notes or "") + ("\n" + payload.notes if payload.notes else "")

        db.commit()
        return {"loan_id": loan.id, "status": loan.status, "returned_at": loan.return_time.isoformat()}
    finally:
        db.close()


@app.get("/loans/active")
def active_loans():
    db = SessionLocal()
    try:
        loans = db.query(Loan).filter(Loan.status == "checked_out").all()
        out = []
        for L in loans:
            out.append({
                "loan_id": L.id,
                "borrower": L.borrower.email,
                "issued_by": L.issued_by.email,
                "issued_by_name": L.issued_by_name,
                "checkout_time": L.checkout_time.isoformat(),
                "due_time": L.due_time.isoformat(),
                "items": [{"asset_tag": li.item.asset_tag, "qty": li.qty} for li in L.items],
                "notes": L.notes,
            })
        return out
    finally:
        db.close()
