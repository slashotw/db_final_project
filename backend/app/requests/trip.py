"""GET /schedules 與 GET /seats 的查詢參數。"""

from dataclasses import dataclass
from datetime import date
from typing import Any

from app.core.errors import InvalidParameter
from app.core.validation import parse_date, parse_optional_time, require_text


def check_different_stations(from_station_id: str, to_station_id: str) -> None:
    """起站與迄站不可相同（規格：起迄站相同回傳 422）。"""
    if from_station_id == to_station_id:
        raise InvalidParameter("起站與迄站不可相同")


@dataclass
class ScheduleQuery:
    """GET /schedules 的參數：查某天從 A 站到 B 站的班次。"""

    travel_date: date
    from_station_id: str
    to_station_id: str
    departure_time_from: str | None  # 最早出發時間（含），None 代表不限
    departure_time_to: str | None  # 最晚出發時間（含），None 代表不限


def parse_schedule_query(
    date_text: Any,
    from_station_id: Any,
    to_station_id: Any,
    departure_time_from: Any,
    departure_time_to: Any,
) -> ScheduleQuery:
    query = ScheduleQuery(
        travel_date=parse_date(date_text, "date"),
        from_station_id=require_text(from_station_id, "from_station_id"),
        to_station_id=require_text(to_station_id, "to_station_id"),
        departure_time_from=parse_optional_time(departure_time_from, "departure_time_from"),
        departure_time_to=parse_optional_time(departure_time_to, "departure_time_to"),
    )
    check_different_stations(query.from_station_id, query.to_station_id)
    return query


@dataclass
class SeatQuery:
    """GET /seats 的參數：查某班次在某區間的可用座位。"""

    train_no: str
    travel_date: date
    from_station_id: str
    to_station_id: str


def parse_seat_query(
    train_no: Any, date_text: Any, from_station_id: Any, to_station_id: Any
) -> SeatQuery:
    query = SeatQuery(
        train_no=require_text(train_no, "train_no"),
        travel_date=parse_date(date_text, "date"),
        from_station_id=require_text(from_station_id, "from_station_id"),
        to_station_id=require_text(to_station_id, "to_station_id"),
    )
    check_different_stations(query.from_station_id, query.to_station_id)
    return query
