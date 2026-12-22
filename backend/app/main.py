from contextlib import asynccontextmanager
from pathlib import Path

import fastapi_offline
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.common import DB
from app.config import database_path
from app.database import make_engine
from app.lock import exclusive
from app.migrations import head
from app.routers import lessons, reports, semesters, students
from app.schemas import Error

ORIGINS = [f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (5173, 8000)]


def error(status: int, message: str):
    return JSONResponse(status_code=status, content={"detail": message})


def create_app(path: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        target = path or database_path()
        if not target.is_file():
            raise RuntimeError("Сначала выполните alembic upgrade head")
        with exclusive(target):
            engine = make_engine(target)
            app.state.engine = engine
            try:
                with engine.connect() as connection:
                    if connection.scalar(text("select version_num from alembic_version")) != head():
                        raise RuntimeError("Требуется обновить базу через alembic upgrade head")
                yield
            finally:
                engine.dispose()

    app = FastAPI(
        title="MAI Pilates Manager",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        responses={code: {"model": Error} for code in (404, 409, 422, 503)},
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ORIGINS,
        allow_headers=["Content-Type"],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    )

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.url.hostname not in ("localhost", "127.0.0.1") or (
            origin and origin not in ORIGINS
        ):
            return error(403, "Разрешён только локальный доступ")
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        fields = sorted(
            {
                str(e["loc"][1])
                if len(e["loc"]) > 1
                and e["loc"][1]
                in {
                    "semester_id",
                    "group",
                    "course",
                    "full_name",
                    "points",
                    "starts_on",
                    "ends_on",
                    "status",
                    "institute",
                    "marks",
                }
                else str(e["loc"][0])
                for e in exc.errors()
                if e["loc"]
            }
        )
        return error(422, "Проверьте входные данные. Поля " + ", ".join(fields))

    @app.exception_handler(IntegrityError)
    async def conflict(_, exc):
        return error(409, "Нарушена уникальность или связь записей")

    @app.exception_handler(SQLAlchemyError)
    async def db_error(_, exc):
        return error(503, "Ошибка локальной базы. Проверьте доступ и свободное место")

    assets = Path(fastapi_offline.__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=assets), name="static")

    @app.get("/docs", include_in_schema=False)
    def docs():
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="MAI Pilates API",
            swagger_js_url="/static/swagger-ui-bundle.js",
            swagger_css_url="/static/swagger-ui.css",
            swagger_favicon_url="/static/favicon.png",
            swagger_ui_parameters={"validatorUrl": None},
        )

    @app.get("/health")
    def health(db: DB) -> dict[str, str]:
        db.execute(text("select 1"))
        return {"status": "ok"}

    app.include_router(students.router)
    app.include_router(reports.router)
    app.include_router(semesters.router)
    app.include_router(lessons.router)
    return app


app = create_app()
