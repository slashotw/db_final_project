"""stations 資料表的 SQL。"""

from typing import Any

import pymysql


class StationRepository:
    def __init__(self, conn: pymysql.connections.Connection):
        self.conn = conn

    def list_all(self) -> list[dict[str, Any]]:
        """GET /stations：全部車站，依南下順序（由北到南）排列。"""
        with self.conn.cursor() as cur:
            cur.execute("SELECT station_id, name, seq FROM stations ORDER BY seq")
            return cur.fetchall()

    def exists(self, station_id: str) -> bool:
        """這個車站是否存在。"""
        with self.conn.cursor() as cur:
            cur.execute("SELECT 1 FROM stations WHERE station_id = %s", (station_id,))
            return cur.fetchone() is not None
