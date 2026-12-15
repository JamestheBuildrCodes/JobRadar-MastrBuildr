import logging
import uuid
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("app.errors")

class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details=None):
        self.status, self.code, self.message, self.details = status, code, message, details

def not_found(what: str = "Resource") -> AppError:
    return AppError(404, "not_found", f"{what} not found.")

def body(code: str, message: str, details=None, request_id: str = "") -> dict:
    return {"error": {"code": code, "message": message, "details": details, "request_id": request_id}}

def install_error_handlers(app: FastAPI) -> None:
    rid = lambda r: getattr(r.state, "request_id", "")

    @app.exception_handler(AppError)
    async def _app(request: Request, exc: AppError):
        return JSONResponse(body(exc.code, exc.message, exc.details, rid(request)), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _val(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(body("validation_error", "Request validation failed.", details, rid(request)), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        return JSONResponse(body("http_error", str(exc.detail), None, rid(request)), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _any(request: Request, exc: Exception):
        log.exception("unhandled error", extra={"request_id": rid(request), "path": request.url.path})
        return JSONResponse(body("internal_error", "Something went wrong.", None, rid(request)), status_code=500)
