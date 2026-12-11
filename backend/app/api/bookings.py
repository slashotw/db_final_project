"""訂單相關 API。

B4、A1~A4　POST /bookings                      建立訂單並自動配位
B5        GET  /bookings                      查詢使用者的訂單
B6        POST /bookings/{booking_id}/cancel  取消整筆訂單
"""

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Body

from app.requests.booking import (
    parse_booking_request,
    parse_bookings_query,
    parse_cancel_request,
)
from app.services.booking_service import BookingService

router = APIRouter(tags=["訂單"])
booking_service = BookingService()

# /docs 測試頁面上預先填好的範例
CREATE_EXAMPLES = {
    "單張票": {
        "value": {
            "user_id": "U001",
            "train_no": "0601",
            "date": "2026-12-07",
            "from_station_id": "TPE",
            "to_station_id": "TXG",
            "seat_count": 1,
            "preference": "window",
        }
    },
    "多張連號": {
        "value": {
            "user_id": "U001",
            "train_no": "0601",
            "date": "2026-12-07",
            "from_station_id": "TPE",
            "to_station_id": "TXG",
            "seat_count": 3,
            "preference": None,
            "adjacent": True,
        }
    },
}


# body 宣告成「任意 JSON 物件」：
#   - JSON 格式壞掉 → FastAPI 丟出 json_invalid，errors.py 轉成 400 INVALID_JSON
#   - 欄位的必填、型別、範圍 → 由 parse_booking_request 自己檢查，回 422
@router.post("/bookings")
def create_booking(body: dict[str, Any] = Body(..., openapi_examples=CREATE_EXAMPLES)):
    request = parse_booking_request(body)
    booking = booking_service.create_booking(request)
    return asdict(booking)


@router.get("/bookings")
def list_bookings(user_id: str | None = None, booking_id: str | None = None):
    query = parse_bookings_query(user_id, booking_id)
    bookings = booking_service.list_bookings(query)
    # 查單筆也回傳列表格式（規格要求）
    return [asdict(booking) for booking in bookings]


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(
    booking_id: str,
    body: dict[str, Any] = Body(..., examples=[{"user_id": "U001"}]),
):
    request = parse_cancel_request(booking_id, body)
    booking = booking_service.cancel_booking(request)
    return asdict(booking)
