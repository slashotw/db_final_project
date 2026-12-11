"""B2　GET /schedules：查詢車次。"""

from dataclasses import asdict

from fastapi import APIRouter

from app.requests.trip import parse_schedule_query
from app.services.schedule_service import ScheduleService

router = APIRouter(tags=["車次"])
schedule_service = ScheduleService()


# 參數都先宣告成「選填字串」，由 parse_schedule_query 自己檢查必填與格式，
# 這樣錯誤回應才會是規格要求的 422 INVALID_PARAMETER 格式。
@router.get("/schedules")
def search_schedules(
    date: str | None = None,
    from_station_id: str | None = None,
    to_station_id: str | None = None,
    departure_time_from: str | None = None,
    departure_time_to: str | None = None,
):
    query = parse_schedule_query(
        date, from_station_id, to_station_id, departure_time_from, departure_time_to
    )
    schedules = schedule_service.search(query)
    return [asdict(schedule) for schedule in schedules]
