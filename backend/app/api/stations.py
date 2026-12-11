"""B1　GET /stations：車站列表。"""

from dataclasses import asdict

from fastapi import APIRouter

from app.services.station_service import StationService

router = APIRouter(tags=["車站"])
station_service = StationService()


@router.get("/stations")
def list_stations():
    stations = station_service.list_stations()
    return [asdict(station) for station in stations]
