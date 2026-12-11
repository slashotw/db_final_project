from app.core.database import get_connection
from app.repositories.seat_repository import SeatRepository
from app.requests.trip import SeatQuery
from app.responses.common import SeatResponse
from app.responses.seat import SeatAvailabilityResponse
from app.services.trip_service import resolve_trip


class SeatService:
    """座位可用性查詢（B3）。"""

    def get_available_seats(self, query: SeatQuery) -> SeatAvailabilityResponse:
        """GET /seats：某班次在乘車區間內「整段都沒人坐」的座位。"""
        with get_connection() as conn:
            # 檢查區間是否合法：車站不存在 422、當天沒開 404、沒停或順序錯 422
            trip = resolve_trip(
                conn,
                query.train_no,
                query.travel_date,
                query.from_station_id,
                query.to_station_id,
            )
            rows = SeatRepository(conn).find_available_seats(
                trip.train_no, trip.travel_date, trip.from_seq, trip.to_seq
            )

        seats = [SeatResponse.from_row(row) for row in rows]
        return SeatAvailabilityResponse(available_seat_count=len(seats), seats=seats)
