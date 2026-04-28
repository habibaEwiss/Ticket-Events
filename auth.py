from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, validator
import uuid
import re

from database import SessionLocal
from sqlalchemy import text

router = APIRouter()

# token storage (temporary)
tokens = {}

# =========================
# Models
# =========================

class SignupUser(BaseModel):
    name: str = Field(..., min_length=3, max_length=50)
    email: str
    phone: str = Field(..., min_length=11, max_length=11)
    password: str = Field(..., min_length=6)
    role: str = Field(..., pattern="^(customer|organizer)$")

    @validator('phone')
    def phone_must_be_digits(cls, v):
        if not v.isdigit():
            raise ValueError('Phone must be digits only')
        return v

    @validator('email')
    def validate_email_format(cls, v):
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v


class LoginUser(BaseModel):
    email: str
    password: str

# =========================
# Signup
# =========================

@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(user: SignupUser):

    db = SessionLocal()

    # check if email exists
    existing_user = db.execute(
        text("SELECT * FROM Users WHERE email = :email"),
        {"email": user.email}
    ).fetchone()

    if existing_user:
        db.close()
        raise HTTPException(
            status_code=400,
            detail="Email already exists "
        )

    # insert new user
    db.execute(text("""
        INSERT INTO Users (name, email, phone, password, role)
        VALUES (:name, :email, :phone, :password, :role)
    """), {
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "password": user.password,
        "role": user.role
    })

    db.commit()
    db.close()

    return {
        "message": "User created successfully "
    }

# =========================
# Login
# =========================

@router.post("/login")
def login(user: LoginUser):

    db = SessionLocal()

    result = db.execute(text("""
        SELECT * FROM Users 
        WHERE email = :email AND password = :password
    """), {
        "email": user.email,
        "password": user.password
    }).fetchone()

    if not result:
        db.close()
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    # generate token
    token = str(uuid.uuid4())
    tokens[token] = result.email

    db.close()

    return {
        "message": "Login successful ",
        "token": token,
        "user_role": result.role
    }