from sqlalchemy import select
from sqlalchemy.orm import Session

from src.auth.models import User
from src.auth.schemas import UserCreate
from src.auth.security import hash_password, verify_password


class EmailAlreadyRegistered(Exception):
    pass


class UsernameAlreadyTaken(Exception):
    pass


class InvalidCredentials(Exception):
    pass


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def register_user(db: Session, data: UserCreate) -> User:
    if get_user_by_email(db, data.email):
        raise EmailAlreadyRegistered()
    if get_user_by_username(db, data.username):
        raise UsernameAlreadyTaken()

    user = User(
        email=data.email,
        username=data.username,
        password_hash=hash_password(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentials()
    return user
