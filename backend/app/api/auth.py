"""Activate accounts, sign in, and sign out."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from app.accounts.invites import activate_first_director, activate_invited_user
from app.accounts.sessions import login, logout, start_session
from app.accounts.tokens import SESSION_TTL
from app.api.deps import pool_of
from app.identity import SESSION_COOKIE

router = APIRouter()

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ActivateSetupRequest(BaseModel):
    code: str = Field(min_length=1)
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class ActivateInviteRequest(BaseModel):
    username: str = Field(min_length=1)
    key: str = Field(min_length=1)
    password: str = Field(min_length=1)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class ActivatedUser(BaseModel):
    id: UUID
    username: str


def _activated(user_id: UUID, username: str) -> ActivatedUser:
    return ActivatedUser(id=user_id, username=username.strip())


# shortcut(M1): without HTTPS the cookie is refused beyond localhost; M1 serves HTTPS in compose
def _cookie_secure(request: Request) -> bool:
    host = (request.url.hostname or "").lower()
    return host not in LOCAL_HOSTS


def _set_session_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
        path="/",
    )


def _clear_session_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
    )


def _sign_in_response(
    request: Request, response: Response, user_id: UUID, username: str
) -> ActivatedUser:
    token = start_session(pool_of(request), user_id)
    _set_session_cookie(request, response, token)
    return _activated(user_id, username)


@router.post("/api/activate/setup")
def activate_setup(
    request: Request, response: Response, body: ActivateSetupRequest
) -> ActivatedUser:
    try:
        user_id = activate_first_director(
            pool_of(request),
            code=body.code,
            username=body.username,
            password=body.password,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    except UniqueViolation as error:
        raise HTTPException(409, "That username is already taken.") from error
    return _sign_in_response(request, response, user_id, body.username)


@router.post("/api/activate/invite")
def activate_invite(
    request: Request, response: Response, body: ActivateInviteRequest
) -> ActivatedUser:
    try:
        user_id = activate_invited_user(
            pool_of(request),
            username=body.username,
            key=body.key,
            password=body.password,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return _sign_in_response(request, response, user_id, body.username)


@router.post("/api/login")
def sign_in(request: Request, response: Response, body: LoginRequest) -> ActivatedUser:
    try:
        user_id, username, token = login(
            pool_of(request), username=body.username, password=body.password
        )
    except ValueError as error:
        raise HTTPException(401, str(error)) from error
    _set_session_cookie(request, response, token)
    return ActivatedUser(id=user_id, username=username)


@router.post("/api/logout")
def sign_out(request: Request, response: Response) -> dict[str, str]:
    logout(pool_of(request), request.cookies.get(SESSION_COOKIE, ""))
    _clear_session_cookie(request, response)
    return {"status": "ok"}
