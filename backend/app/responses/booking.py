from dataclasses import dataclass

from app.responses.common import SeatResponse


@dataclass
class BookingResponse:
    """共用的訂單物件：建立訂單、取消訂單回傳一個；查詢訂單回傳列表。"""

    booking_id: str  # 例如 "B000001"
    user_id: str
    train_no: str
    date: str  # "YYYY-MM-DD"
    from_station_id: str
    to_station_id: str
    departure_time: str  # "HH:MM"
    arrival_time: str  # "HH:MM"
    seat_count: int
    seats: list[SeatResponse]
    preference: str | None  # "window"、"aisle" 或 None
    preference_met: bool | None  # 未指定偏好為 None；指定且成功為 True
    adjacent_met: bool | None  # 未要求連號為 None；要求且成功為 True
    status: str  # "confirmed" 或 "cancelled"
