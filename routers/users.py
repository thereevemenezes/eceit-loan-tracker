# routers/users.py
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session

from db import get_db
from models import User
from schemas import UserCreate

router = APIRouter()

def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()

@router.post("/users")
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()

    if get_user_by_email(db, email):
        raise HTTPException(400, "User already exists")

    u = User(
        name=payload.name.strip(),
        email=email,
        role=(payload.role or "borrower").strip(),
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return {"id": u.id, "email": u.email}
