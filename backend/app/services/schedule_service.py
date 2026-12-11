from app.core.database import get_connection
from app.repositories.seat_repository import SeatRepository
from app.repositories.train_repository import TrainRepository
from app.requests.trip import ScheduleQuery
from app.responses.common import format_time
from app.responses.schedule import ScheduleResponse
from app.services.trip_service import ensure_stations_exist


class ScheduleService:
    """車次查詢（B2）。"""

    def search(self, query: ScheduleQuery) -> list[ScheduleResponse]:
        """GET /schedules：某天從起站到迄站的班次，含該區間剩餘座位數。

        日期不在營運期間時，train_runs 查不到資料，自然回傳空列表（規格要求）。
        """
        with get_connection() as conn:
            # 車站不存在 → 422
            ensure_stations_exist(conn, query.from_station_id, query.to_station_id)

            runs = TrainRepository(conn).find_runs_between(
                query.travel_date,
                query.from_station_id,
                query.to_station_id,
                query.departure_time_from,
                query.departure_time_to,
            )

            # 每個班次各算一次剩餘座位數。
            # 和 GET /seats、訂票共用同一個「可用座位」查詢，判斷規則只寫在一個地方。
            seat_repo = SeatRepository(conn)
            results = []
            for run in runs:
                available = seat_repo.find_available_seats(
                    run["train_no"], query.travel_date, run["from_seq"], run["to_seq"]
                )
                results.append(
                    ScheduleResponse(
                        train_no=run["train_no"],
                        date=query.travel_date.isoformat(),
                        departure_time=format_time(run["departure_time"]),
                        arrival_time=format_time(run["arrival_time"]),
                        remain_seats=len(available),
                    )
                )
        return results
