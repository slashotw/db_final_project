"""統一的錯誤回應（規格書附錄 C「共用錯誤回應」）。

所有錯誤都回傳這個格式：

    {"error": {"code": "NO_SEAT", "message": "指定區間沒有足夠座位"}}

程式中任何地方發現錯誤，只要 raise 下面的例外，例如：

    raise InvalidParameter("seat_count 必須是 1 到 5 的整數")
    raise NotFound("班次不存在")
    raise Conflict(ErrorCode.NO_SEAT, "指定區間沒有足夠座位")

register_error_handlers() 會把它們轉成正確的狀態碼與 JSON。
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ErrorCode:
    """規格書定義的 error.code（助教測試依狀態碼與 error.code 判斷）。"""

    INVALID_JSON = "INVALID_JSON"  # 400：請求 JSON 無法解析
    INVALID_PARAMETER = "INVALID_PARAMETER"  # 422：缺少參數、格式錯誤、組合不合法
    NOT_FOUND = "NOT_FOUND"  # 404：班次不存在、取消時找不到訂單
    NO_SEAT = "NO_SEAT"  # 409：可用座位總數不足
    NO_PREFERENCE = "NO_PREFERENCE"  # 409：沒有符合偏好的座位
    NO_ADJACENT_SEATS = "NO_ADJACENT_SEATS"  # 409：沒有足夠的連號座位
    ALREADY_CANCELLED = "ALREADY_CANCELLED"  # 409：重複取消
    # 以下兩個規格沒有定義，只在非預期情況使用
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ApiError(Exception):
    """所有「預期中的錯誤」的父類別：帶有 HTTP 狀態碼、error.code 與訊息。"""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class InvalidJson(ApiError):
    """400：請求的 JSON 無法解析。"""

    def __init__(self, message: str = "請求 JSON 無法解析"):
        super().__init__(400, ErrorCode.INVALID_JSON, message)


class InvalidParameter(ApiError):
    """422：缺少必要參數、格式錯誤，或參數組合不合法。"""

    def __init__(self, message: str):
        super().__init__(422, ErrorCode.INVALID_PARAMETER, message)


class NotFound(ApiError):
    """404：班次不存在；或取消時找不到屬於該使用者的訂單。"""

    def __init__(self, message: str):
        super().__init__(404, ErrorCode.NOT_FOUND, message)


class Conflict(ApiError):
    """409：請求格式正確，但目前狀態無法完成（沒座位、重複取消等）。"""

    def __init__(self, code: str, message: str):
        super().__init__(409, code, message)


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """組出規格要求的錯誤 JSON。"""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def register_error_handlers(app: FastAPI) -> None:
    """把各種例外轉成統一的錯誤格式。"""

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        # 我們自己 raise 的錯誤：直接使用它帶的狀態碼與 code
        return error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # FastAPI 解析請求失敗時會丟出這個例外。
        # 其中 type 為 json_invalid 代表 body 不是合法 JSON → 規格要求 400；
        # 其他（例如 body 不是 JSON 物件、沒有 body）一律當成參數錯誤 → 422。
        if any(error.get("type") == "json_invalid" for error in exc.errors()):
            return error_response(400, ErrorCode.INVALID_JSON, "請求 JSON 無法解析")
        return error_response(422, ErrorCode.INVALID_PARAMETER, "請求內容必須是 JSON 物件")

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # 路徑不存在（404）或方法不對（405）時，也用統一格式回應
        if exc.status_code == 404:
            return error_response(404, ErrorCode.NOT_FOUND, "找不到這個路徑")
        if exc.status_code == 405:
            return error_response(405, ErrorCode.METHOD_NOT_ALLOWED, "不支援這個 HTTP 方法")
        return error_response(exc.status_code, ErrorCode.INTERNAL_ERROR, str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # 程式沒預料到的錯誤：記錄完整錯誤訊息，回傳 500
        logger.exception("Unexpected error on %s %s", request.method, request.url.path)
        return error_response(500, ErrorCode.INTERNAL_ERROR, "伺服器發生未預期的錯誤")
