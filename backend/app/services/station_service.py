from app.core.database import get_connection
from app.repositories.station_repository import StationRepository
from app.responses.station import StationResponse


class StationService:
    """車站相關功能（B1）。"""

    def list_stations(self) -> list[StationResponse]:
        """GET /stations：全部車站，由北向南排列。"""
        with get_connection() as conn:
            rows = StationRepository(conn).list_all()
        return [StationResponse(station_id=row["station_id"], name=row["name"]) for row in rows]
