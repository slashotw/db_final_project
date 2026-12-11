"""訂單相關 API 的參數：POST /bookings、GET /bookings、POST /bookings/{id}/cancel。"""

from dataclasses import dataclass
from datetime import date
from typing import Any

from app.core import config
from app.core.errors import InvalidParameter
from app.core.validation import (
    parse_date,
    parse_int_in_range,
    parse_optional_bool,
    require_text,
)
from app.requests.trip import check_different_stations


@dataclass
class BookingRequest:
    """POST /bookings 的 JSON body（已檢查過格式）。"""

    user_id: str
    train_no: str
    travel_date: date
    from_station_id: str
    to_station_id: str
    seat_count: int
    preference: str | None  # "window"、"aisle" 或 None（不指定）
    adjacent: bool  # True = 要求連號


def parse_booking_request(body: dict[str, Any]) -> BookingRequest:
    """檢查建立訂單的 JSON 欄位，不合法就回 422（規格附錄 C 第 5 節的判斷規則）。"""
    request = BookingRequest(
        user_id=require_text(body.get("user_id"), "user_id"),
        train_no=require_text(body.get("train_no"), "train_no"),
        travel_date=parse_date(body.get("date"), "date"),
        from_station_id=require_text(body.get("from_station_id"), "from_station_id"),
        to_station_id=require_text(body.get("to_station_id"), "to_station_id"),
        seat_count=parse_int_in_range(
            body.get("seat_count"),
            "seat_count",
            config.MIN_SEATS_PER_BOOKING,
            config.MAX_SEATS_PER_BOOKING,
        ),
        preference=parse_preference(body.get("preference")),
        adjacent=parse_optional_bool(body.get("adjacent"), "adjacent"),
    )
    check_different_stations(request.from_station_id, request.to_station_id)

    # 組合規則：偏好只適用 1 張票，連號只適用 2 張以上
    if request.preference is not None and request.seat_count > 1:
        raise InvalidParameter("preference 只適用於單張票（seat_count = 1）")
    if request.adjacent and request.seat_count == 1:
        raise InvalidParameter("adjacent 只適用於 2 張以上的訂單")

    return request


def parse_preference(value: Any) -> str | None:
    """preference 只能是 window、aisle 或 null（省略）。"""
    if value is None:
        return None
    if value not in config.VALID_PREFERENCES:
        raise InvalidParameter("preference 只能是 window、aisle 或 null")
    return value


@dataclass
class BookingsQuery:
    """GET /bookings 的參數。"""

    user_id: str
    booking_id: str | None  # None 代表查詢該使用者的全部訂單


def parse_bookings_query(user_id: Any, booking_id: Any) -> BookingsQuery:
    # booking_id 是選填；空字串也當成「沒有指定」
    if isinstance(booking_id, str) and booking_id.strip() == "":
        booking_id = None
    return BookingsQuery(
        user_id=require_text(user_id, "user_id"),
        booking_id=booking_id.strip() if booking_id is not None else None,
    )


@dataclass
class CancelRequest:
    """POST /bookings/{booking_id}/cancel 的參數。"""

    booking_id: str  # 路徑上的訂單編號，例如 "B000001"
    user_id: str  # body 裡的使用者，用來核對訂單是否屬於他


def parse_cancel_request(booking_id: str, body: dict[str, Any]) -> CancelRequest:
    return CancelRequest(
        booking_id=booking_id,
        user_id=require_text(body.get("user_id"), "user_id"),
    )
