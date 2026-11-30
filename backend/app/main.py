from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.errors import AppError
from app.routers import auth, games, health, me, users

app = FastAPI(
    title="ShowUp API",
    version="0.1.0",
    description="Drop-in sports games with a show-up reputation.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Adding basic security headers to every response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


"""The following handler is written with assistance of AI"""


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Turns any domain error into {"detail": ""} with its status code."""
    headers = exc.headers or ({"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=headers)


app.include_router(health.router)
app.include_router(games.router)
app.include_router(auth.router)
app.include_router(me.router)
app.include_router(users.router)
