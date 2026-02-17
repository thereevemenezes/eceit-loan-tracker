# routers/items.py
import os
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session

from db import get_db
from models import Item, LoanItem, Loan
from schemas import ItemCreate

router = APIRouter()

def get_item_by_tag(db: Session, tag: str):
    return db.query(Item).filter(Item.asset_tag == tag).first()

@router.post("/items")
def create_item(payload: ItemCreate, db: Session = Depends(get_db)):
    tag = (payload.asset_tag or "").strip() or None
    if not tag:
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

@router.get("/items")
def list_items(db: Session = Depends(get_db)):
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

@router.delete("/items/{asset_tag}")
def delete_item(asset_tag: str, db: Session = Depends(get_db)):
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
