"""Felles FastAPI-avhengigheter: innstillinger, DB-økt, kø og innlogget bruker."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from api.dispatch import Dispatcher
from core import accounts
from core.config import Settings
from db import repo
from db.models import User
from db.session import get_sessionmaker

COOKIE = "snipt_session"


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_db(request: Request) -> Iterator[Session]:
    session = get_sessionmaker(request.app.state.settings.database_url)()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def get_dispatcher(request: Request) -> Dispatcher:
    dispatcher: Dispatcher = request.app.state.dispatcher
    return dispatcher


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbDep = Annotated[Session, Depends(get_db)]
DispatcherDep = Annotated[Dispatcher, Depends(get_dispatcher)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def current_user(request: Request, db: DbDep) -> User | None:
    settings: Settings = request.app.state.settings
    if not settings.accounts_enabled:
        return None
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 128:
        return None
    return repo.user_for_session(db, accounts.token_hash(token))


UserDep = Annotated[User | None, Depends(current_user)]
