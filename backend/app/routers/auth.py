from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import CurrentUser, DbDep
from app.models import User
from app.ratelimit import rate_limit
from app.reputation import player_stats
from app.schemas.auth import (
    LoginRequest,
    ProfileOut,
    SignupOut,
    SignupRequest,
    TokenResponse,
    UserOut,
)
from app.security import DUMMY_HASH, create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=SignupOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("signup", 10, 60))],
)
def signup(body: SignupRequest, db: DbDep):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered") from None
    db.refresh(user)
    return SignupOut(
        **UserOut.model_validate(user).model_dump(),
        access_token=create_access_token(user.id),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("login", 30, 60))],
)
def login(body: LoginRequest, db: DbDep):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    # Always run the hash check, even for an unknown email, so timing does not reveal
    # which emails are registered.
    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not ok:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/me", response_model=ProfileOut)
def me(user: CurrentUser, db: DbDep):
    """The signed-in user with games played, games hosted and the New flag. What the app
    calls after login to fill the profile."""
    stats = player_stats(db, [user.id])[user.id]
    return ProfileOut(**UserOut.model_validate(user).model_dump(), **stats)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(_user: CurrentUser) -> None:
    """Stateless: nothing to revoke server-side. The app discards the token and returns to
    Login, whatever this returns, since an expired token gets a 401 here."""
