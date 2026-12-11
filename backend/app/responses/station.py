from dataclasses import dataclass


@dataclass
class StationResponse:
    """GET /stations 的每一筆資料。"""

    station_id: str
    name: str
