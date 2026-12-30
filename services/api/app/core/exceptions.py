from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "app_error"

    def __init__(self, message: str, *, details: dict | None = None):
        self.message = message
        self.details = details or {}
        super().__init__(message)


class SignupRequiredError(AppError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "signup_required"


class SignupExpiredError(AppError):
    code = "signup_expired"


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class PermissionDeniedError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "permission_denied"


class UnauthorizedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "unauthorized"


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class UnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "unavailable"


class InvalidTransitionError(ConflictError):
    code = "invalid_trip_transition"


class FarFromDropoffError(ConflictError):
    code = "far_from_dropoff"


class SelfieRequiredError(ConflictError):
    code = "selfie_required"


class FraudRejectedError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "fraud_rejected"


class RateLimitedError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "rate_limited"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_bad_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]
        own = next((e["msg"] for e in errors if e["type"] == "value_error"), None)
        fields = [str(e["loc"][-1]) for e in errors if e["loc"]]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": own.removeprefix("Value error, ")
                    if own
                    else "Thông tin chưa đủ hoặc chưa đúng, bạn kiểm tra lại giúp nhé",
                    "details": {"fields": fields},
                },
                "detail": errors,
            },
        )

    @app.exception_handler(Exception)
    async def _handle_crash(request: Request, exc: Exception) -> JSONResponse:
        from app.core import alerts

        route = getattr(request.scope.get("route"), "path", None) or "đường dẫn lạ"
        request_id = getattr(request.state, "request_id", None)
        alerts.report(exc, f"{request.method} {route}", request_id)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "GoAn đang gặp trục trặc, bạn thử lại sau ít phút nhé",
                    "details": {"request_id": request_id} if request_id else {},
                }
            },
        )
