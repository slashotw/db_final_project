"""「某班次的某段乘車區間」的共用檢查，GET /seats 與 POST /bookings 都會用到。

給定 車次、日期、起站、迄站，依序檢查：
  1. 起站、迄站存在                       → 不存在回 422
  2. 這個車次在這一天有開                  → 沒開（或車次不存在）回 404
  3. 這班車有停起站和迄站，且先到起站       → 否則回 422
全部通過後，回傳 Trip（包含起迄站的停靠序號與時刻）。
"""

from dataclasses import dataclass
from datetime import date, timedelta

import pymysql

from app.core.errors import InvalidParameter, NotFound
from app.repositories.station_repository import StationRepository
from app.repositories.train_repository import TrainRepository


@dataclass
class Trip:
    """一個合法的乘車區間。"""

    train_no: str
    travel_date: date
    from_station_id: str
    to_station_id: str
    from_seq: int  # 起站的停靠序號
    to_seq: int  # 迄站的停靠序號（一定大於 from_seq）
    departure_time: timedelta  # 起站時刻（資料庫的 TIME 會讀成 timedelta）
    arrival_time: timedelta  # 迄站時刻


def ensure_stations_exist(conn: pymysql.connections.Connection, *station_ids: str) -> None:
    """車站不存在 → 422。"""
    repo = StationRepository(conn)
    for station_id in station_ids:
        if not repo.exists(station_id):
            raise InvalidParameter(f"車站 {station_id} 不存在")


def resolve_trip(
    conn: pymysql.connections.Connection,
    train_no: str,
    travel_date: date,
    from_station_id: str,
    to_station_id: str,
) -> Trip:
    """檢查乘車區間是否合法，合法就回傳 Trip（檢查順序見檔案開頭說明）。"""
    # 1. 車站存在
    ensure_stations_exist(conn, from_station_id, to_station_id)

    # 2. 這一天有這班車（train_runs 只包含營運期間內、行駛日符合的日期）
    train_repo = TrainRepository(conn)
    if not train_repo.run_exists(train_no, travel_date):
        raise NotFound(f"車次 {train_no} 在 {travel_date} 沒有行駛")

    # 3. 有停這兩站，而且依行駛方向先到起站
    from_stop = train_repo.find_stop(train_no, from_station_id)
    to_stop = train_repo.find_stop(train_no, to_station_id)
    if from_stop is None:
        raise InvalidParameter(f"車次 {train_no} 不停靠 {from_station_id}")
    if to_stop is None:
        raise InvalidParameter(f"車次 {train_no} 不停靠 {to_station_id}")
    if from_stop["stop_seq"] >= to_stop["stop_seq"]:
        raise InvalidParameter("起站必須在迄站之前（與車次行駛方向相反）")

    return Trip(
        train_no=train_no,
        travel_date=travel_date,
        from_station_id=from_station_id,
        to_station_id=to_station_id,
        from_seq=from_stop["stop_seq"],
        to_seq=to_stop["stop_seq"],
        departure_time=from_stop["stop_time"],
        arrival_time=to_stop["stop_time"],
    )
