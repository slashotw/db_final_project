"""車次相關資料表的 SQL：trains、train_stops、train_runs。"""

from datetime import date
from typing import Any

import pymysql


class TrainRepository:
    def __init__(self, conn: pymysql.connections.Connection):
        self.conn = conn

    def run_exists(self, train_no: str, travel_date: date) -> bool:
        """這個車次在這一天有沒有開（train_runs 有沒有這一列）。"""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM train_runs WHERE train_no = %s AND travel_date = %s",
                (train_no, travel_date),
            )
            return cur.fetchone() is not None

    def lock_run(self, train_no: str, travel_date: date) -> bool:
        """鎖住某班次（某車次在某一天），必須在交易裡呼叫。

        SELECT ... FOR UPDATE 會對這一列加「排他鎖」，直到交易 COMMIT 或 ROLLBACK 才放開。
        同一班次的其他訂票交易執行到這一句時會停下來排隊，
        所以同一班次的配位一次只會有一筆在進行，不會超賣。
        不同班次鎖的是不同列，互不影響。

        回傳 False 代表當天沒有這班車。
        """
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT train_no
                FROM train_runs
                WHERE train_no = %s AND travel_date = %s
                FOR UPDATE
                """,
                (train_no, travel_date),
            )
            return cur.fetchone() is not None

    def find_stop(self, train_no: str, station_id: str) -> dict[str, Any] | None:
        """查某車次在某站的停靠資料（停靠序號、時刻）。沒停這站就回傳 None。"""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT stop_seq, stop_time
                FROM train_stops
                WHERE train_no = %s AND station_id = %s
                """,
                (train_no, station_id),
            )
            return cur.fetchone()

    def find_runs_between(
        self,
        travel_date: date,
        from_station_id: str,
        to_station_id: str,
        departure_time_from: str | None,
        departure_time_to: str | None,
    ) -> list[dict[str, Any]]:
        """GET /schedules：某天有開、而且「先停起站、再停迄站」的班次。

        dep = 起站的停靠資料，arr = 迄站的停靠資料。
        dep.stop_seq < arr.stop_seq 代表依行駛方向先到起站，所以南下、北上都適用。
        出發時間篩選看的是「起站」的時刻，不是始發站。
        """
        sql = """
            SELECT r.train_no,
                   dep.stop_seq  AS from_seq,
                   arr.stop_seq  AS to_seq,
                   dep.stop_time AS departure_time,
                   arr.stop_time AS arrival_time
            FROM train_runs r
            JOIN train_stops dep
              ON dep.train_no = r.train_no AND dep.station_id = %(from_station_id)s
            JOIN train_stops arr
              ON arr.train_no = r.train_no AND arr.station_id = %(to_station_id)s
            WHERE r.travel_date = %(travel_date)s
              AND dep.stop_seq < arr.stop_seq
        """
        params: dict[str, Any] = {
            "travel_date": travel_date,
            "from_station_id": from_station_id,
            "to_station_id": to_station_id,
        }
        # 選填的時間條件：有給才加進 WHERE（仍然使用參數化，不直接把值拼進 SQL）
        if departure_time_from is not None:
            sql += " AND dep.stop_time >= %(departure_time_from)s"
            params["departure_time_from"] = departure_time_from
        if departure_time_to is not None:
            sql += " AND dep.stop_time <= %(departure_time_to)s"
            params["departure_time_to"] = departure_time_to
        # 依起站出發時間排序；同時間再依車次排序
        sql += " ORDER BY dep.stop_time, r.train_no"

        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()
