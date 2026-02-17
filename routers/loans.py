# routers/loans.py
from datetime import datetime
from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from db import get_db
from models import User, Item, Loan, LoanItem
from schemas import LoanCreate, LoanReturn
from emailer import send_ecehelp_email, ECEHELP_EMAIL

router = APIRouter()

def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()

def get_item_by_tag(db: Session, tag: str):
    return db.query(Item).filter(Item.asset_tag == tag).first()

@router.post("/loans")
def checkout(payload: LoanCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    borrower_email = payload.borrower_email.strip().lower()

    # 1) Borrower: auto-create if missing
    borrower = get_user_by_email(db, borrower_email)
    if not borrower:
        borrower = User(
            name=borrower_email.split("@")[0],
            email=borrower_email,
            role="borrower",
        )
        db.add(borrower)
        db.commit()
        db.refresh(borrower)

    # 2) Issuer: always ecehelp@vt.edu, name from payload
    issuer = get_user_by_email(db, ECEHELP_EMAIL)
    if not issuer:
        issuer = User(name=payload.issued_by_name.strip(), email=ECEHELP_EMAIL, role="staff")
        db.add(issuer)
        db.commit()
        db.refresh(issuer)
    else:
        # keep issuer name updated
        new_name = (payload.issued_by_name or "").strip()
        if new_name and issuer.name != new_name:
            issuer.name = new_name
            db.commit()

    # 3) Create loan
    loan = Loan(
        borrower_id=borrower.id,
        issued_by_id=issuer.id,
        issued_by_name=payload.issued_by_name.strip(),
        due_time=payload.due_time,
        notes=payload.notes,
        status="checked_out",
    )

    # 4) Reserve items
    lines_for_email = []
    for li in payload.items:
        tag = li.asset_tag.strip()
        item = get_item_by_tag(db, tag)
        if not item or item.is_active is False:
            raise HTTPException(404, f"Item not found: {tag}")
        if item.quantity_available < li.qty:
            raise HTTPException(400, f"Not enough available for {tag}")

        item.quantity_available -= li.qty

        loan.items.append(
            LoanItem(
                item_id=item.id,
                qty=li.qty,
                checkout_condition=li.checkout_condition,
            )
        )

        lines_for_email.append(
            f"- {item.asset_tag} | {item.name} | qty={li.qty} | cond={li.checkout_condition}"
        )

    db.add(loan)
    db.commit()
    db.refresh(loan)

    # 5) Email in background (do not break the checkout if SMTP is misconfigured)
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

    def safe_send():
        try:
            send_ecehelp_email(subject, body)
        except Exception as e:
            # You can replace print() with proper logging later
            print(f"[WARN] Email send failed: {e}")

    background_tasks.add_task(safe_send)

    return {"loan_id": loan.id, "status": loan.status}


@router.post("/loans/{loan_id}/return")
def return_loan(loan_id: int, payload: LoanReturn, db: Session = Depends(get_db)):
    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        raise HTTPException(404, "Loan not found")
    if loan.status != "checked_out":
        raise HTTPException(400, f"Loan is not active (status={loan.status})")

    receiver_email = payload.received_by_email.strip().lower()
    receiver = get_user_by_email(db, receiver_email)
    if not receiver:
        raise HTTPException(400, "Receiver not found")

    # map return info by asset_tag
    ret_map = {x.asset_tag.strip(): x for x in payload.items}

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
    return {
        "loan_id": loan.id,
        "status": loan.status,
        "returned_at": loan.return_time.isoformat(),
    }


@router.get("/loans/active")
def active_loans(db: Session = Depends(get_db)):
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
