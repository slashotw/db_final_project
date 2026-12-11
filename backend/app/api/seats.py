"""B3　GET /seats：查詢某班次在乘車區間內的可用座位。"""

from dataclasses import asdict

from fastapi import APIRouter

from app.requests.trip import parse_seat_query
from app.services.seat_service import SeatService

router = APIRouter(tags=["座位"])
seat_service = SeatService()


@router.get("/seats")
def get_available_seats(
    train_no: str | None = None,
    date: str | None = None,
    from_station_id: str | None = None,
    to_station_id: str | None = None,
):
    query = parse_seat_query(train_no, date, from_station_id, to_station_id)
    result = seat_service.get_available_seats(query)
    return asdict(result)
