from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.infrastructure.db.models import User
from app.infrastructure.security import create_access_token, hash_password, verify_password


class EmailAlreadyExistsError(Exception):
    """Raised when registering an email that already exists."""

    pass


class InvalidCredentialsError(Exception):
    """Raised when authentication fails due to bad email or password."""

    pass


class AuthService:
    """Application service for user registration and JWT authentication."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def register_user(self, email: str, display_name: str, password: str) -> User:
        """Register a new user with Argon2 password hash.

        Raises:
            EmailAlreadyExistsError: If email is already registered.
        """
        normalized_email = email.strip().lower()
        stmt = select(User).where(func.lower(User.email) == normalized_email)
        existing = self.db.execute(stmt).scalar_one_or_none()
        if existing is not None:
            raise EmailAlreadyExistsError(f"Email '{normalized_email}' is already registered")

        hashed_pw = hash_password(password)
        user = User(
            email=normalized_email,
            display_name=display_name.strip(),
            password_hash=hashed_pw,
        )
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError as err:
            self.db.rollback()
            raise EmailAlreadyExistsError(
                f"Email '{normalized_email}' is already registered"
            ) from err
        self.db.refresh(user)
        return user

    def authenticate_user(self, email: str, password: str) -> User:
        """Authenticate user by email and password.

        Raises:
            InvalidCredentialsError: If credentials do not match any active user.
        """
        normalized_email = email.strip().lower()
        stmt = select(User).where(func.lower(User.email) == normalized_email)
        user = self.db.execute(stmt).scalar_one_or_none()
        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("Invalid email or password")
        return user

    def create_token_for_user(self, user: User) -> str:
        """Generate a signed JWT access token for the given user."""
        return create_access_token(
            subject=user.id,
            extra_claims={"email": user.email},
        )
