"""Exception nghiệp vụ + handler chuẩn hoá response lỗi."""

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
    """Số điện thoại chưa có tài khoản: app chuyển sang bước đăng ký (họ tên, email, điều khoản).

    OTP chưa bị tiêu, nên app gửi lại đúng mã đó kèm thông tin đăng ký.
    """

    status_code = status.HTTP_400_BAD_REQUEST
    code = "signup_required"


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


class InvalidTransitionError(ConflictError):
    """Chuyển trạng thái chuyến không hợp lệ (SPEC 5.1)."""

    code = "invalid_trip_transition"


class FarFromDropoffError(ConflictError):
    """Bấm kết thúc khi còn xa điểm đến: app hỏi tài xế lý do rồi gửi lại."""

    code = "far_from_dropoff"


class SelfieRequiredError(ConflictError):
    """Còn nợ một lần selfie xác minh: app mở màn hình chụp thay vì chỉ báo lỗi."""

    code = "selfie_required"


class FraudRejectedError(AppError):
    """Bị chặn bởi cơ chế chống gian lận (SPEC 7)."""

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
        """Pydantic báo bằng tiếng Anh ("Field required"). Câu do mình viết trong validator thì giữ nguyên.

        `detail` vẫn trả như khai trong OpenAPI, nhưng bỏ `input`: nó chép lại nguyên thứ người dùng gõ.
        """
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
        """Lỗi không ai lường trước: báo người vận hành, trả người dùng một câu đọc được."""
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
