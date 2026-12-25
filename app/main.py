from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from asyncpg import PostgresError
from fastapi import Depends, FastAPI, Header, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BeforeValidator
from sqlalchemy import text
from sqlalchemy.exc import (
    DataError,
    IntegrityError,
    InterfaceError,
    OperationalError,
    SQLAlchemyError,
)
from starlette.exceptions import HTTPException

from app import db, services
from app.errors import AppError, require
from app.schemas import (
    ActionData,
    Actions,
    Article,
    ArticleCreate,
    ArticleList,
    ErrorResponse,
    Health,
    HistoryEntry,
    Status,
)
from app.states import ACTION_ROLES

app = FastAPI(
    title="Редакция онлайн-издания",
    responses={code: {"model": ErrorResponse} for code in (422, 500, 503)},
)
BASE = "/api/v1/articles"
ITEM = BASE + "/{id}"


def error_response(status, code, detail):
    return JSONResponse(status_code=status, content={"error": code, "detail": detail})


@app.exception_handler(AppError)
async def application_error(request, exc):
    return error_response(exc.status_code, exc.error, exc.detail)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return error_response(422, "VALIDATION_ERROR", exc.errors()[0]["msg"])


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error_response(exc.status_code, f"HTTP_{exc.status_code}", str(exc.detail))


@app.exception_handler(IntegrityError)
@app.exception_handler(DataError)
async def invalid_value(request, exc):
    return error_response(422, "VALIDATION_ERROR", "Недопустимое значение поля")


@app.exception_handler(PostgresError)
@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(OSError)
async def database_error(request, exc):
    return error_response(503, "DB_UNAVAILABLE", "База данных недоступна")


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    return error_response(500, "INTERNAL_ERROR", "Внутренняя ошибка приложения")


def get_role(role: str = Header(alias="X-Role")):
    if role not in ACTION_ROLES.values():
        raise AppError(403, "FORBIDDEN", "Неизвестная роль")
    return role


def get_actor(actor: str = Header(alias="X-Actor")):
    actor = actor.strip()
    try:
        actor = actor.encode("latin-1").decode("utf-8")
    except UnicodeError:
        pass
    require(actor, "Укажите имя исполнителя в X-Actor")
    return actor


def parse_date(value):
    if not isinstance(value, str):
        return value
    return date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value)


DateFilter = Annotated[date | datetime, BeforeValidator(parse_date)]
Role = Annotated[str, Depends(get_role)]
Actor = Annotated[str, Depends(get_actor)]


@app.post(BASE, status_code=201, response_model=Article,
          responses={403: {"model": ErrorResponse}})
async def create_article(data: ArticleCreate, role: Role, actor: Actor):
    return await services.create_article(data, role, actor)


@app.get(ITEM, response_model=Article, responses={404: {"model": ErrorResponse}})
async def get_article(id: UUID):
    return await services.get_article(id)


@app.get(BASE, response_model=ArticleList)
async def list_articles(
    status: Annotated[list[Status] | None, Query()] = None,
    author: Annotated[str | None, Query(min_length=1)] = None,
    created_from: DateFilter | None = None,
    created_to: DateFilter | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return await services.list_articles(status, author, created_from, created_to, limit, offset)


@app.get(ITEM + "/actions", response_model=Actions,
         responses={code: {"model": ErrorResponse} for code in (403, 404)})
async def get_actions(id: UUID, role: Role):
    return await services.get_actions(id, role)


@app.post(ITEM + "/actions/{action}", response_model=Article,
          responses={code: {"model": ErrorResponse} for code in (403, 404, 409)})
async def perform_action(
    id: UUID, action: str, role: Role, actor: Actor,
    data: ActionData | None = None,
):
    return await services.perform_action(id, action, role, actor, data or ActionData())


@app.get(ITEM + "/history", response_model=list[HistoryEntry],
         responses={404: {"model": ErrorResponse}})
async def get_history(id: UUID):
    return await services.get_history(id)


@app.get("/health", response_model=Health)
async def health():
    try:
        async with db.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, PostgresError, OSError):
        raise AppError(503, "DB_UNAVAILABLE", "База данных недоступна") from None
    return {"status": "ok", "db": "ok"}
