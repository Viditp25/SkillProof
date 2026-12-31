"""FastAPI routes and Pydantic schemas for the Users sample app."""

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import Base, engine, get_session
from models import User

app = FastAPI(title="Users Service")


class UserCreate(BaseModel):
    """Validated payload for creating a user."""

    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=120)


class UserResponse(BaseModel):
    """Serialized user representation."""

    id: int
    email: str
    full_name: str
    is_active: bool

    model_config = {"from_attributes": True}


def init_db() -> None:
    """Create database tables."""
    Base.metadata.create_all(bind=engine)


@app.get("/users", response_model=list[UserResponse])
def list_users(
    limit: int = 50,
    db: Session = Depends(get_session),
) -> list[User]:
    """Return active users up to the requested limit."""
    if limit <= 0 or limit > 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="limit must be between 1 and 200",
        )
    return db.query(User).filter(User.is_active.is_(True)).limit(limit).all()


@app.get("/users/{user_id}", response_model=UserResponse)
def get_user(user_id: int, db: Session = Depends(get_session)) -> User:
    """Fetch a single user by primary key."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


@app.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Session = Depends(get_session)) -> User:
    """Create a new user account if the email is not already registered."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )
    user = User(email=payload.email, full_name=payload.full_name, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
