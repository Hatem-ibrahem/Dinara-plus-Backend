import logging
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError
from starlette.exceptions import HTTPException

log = logging.getLogger("dinara")


class AppError(Exception):
    def __init__(self, status: int, message: str, code: str = "error"):
        self.status, self.message, self.code = status, message, code


def not_found(message="العنصر غير موجود"):
    return AppError(404, message, "not_found")


def forbidden(message="ليس لديك صلاحية لتنفيذ هذا الإجراء"):
    return AppError(403, message, "forbidden")


def conflict(message):
    return AppError(409, message, "conflict")


def bad_request(message):
    return AppError(400, message, "bad_request")


def _body(status, message, code, errors=None, headers=None):
    content = {"success": False, "message": message, "code": code, "data": None}
    if errors is not None:
        content["errors"] = errors
    return JSONResponse(status_code=status, content=content, headers=headers)


def register_handlers(app: FastAPI):
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError):
        return _body(exc.status, exc.message, exc.code)

    @app.exception_handler(RequestValidationError)
    async def validation(_: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return _body(422, "البيانات المدخلة غير صحيحة", "validation_error", jsonable_encoder(errors))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return _body(exc.status_code, str(exc.detail), "http_error", headers=exc.headers)

    @app.exception_handler(IntegrityError)
    async def integrity(_: Request, exc: IntegrityError):
        log.warning("integrity error: %s", type(exc.orig).__name__)
        return _body(409, "العملية تتعارض مع بيانات موجودة أو مرتبطة", "conflict")

    @app.exception_handler(DataError)
    async def data_error(_: Request, exc: DataError):
        return _body(422, "قيمة غير صالحة", "validation_error")

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("unhandled error")
        return _body(500, "حدث خطأ غير متوقع", "server_error")
