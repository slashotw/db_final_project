"""訂單相關的 SQL：bookings、tickets。"""

from datetime import date
from typing import Any

import pymysql

# 查詢訂單時共用的 SELECT：
# bookings 只存停靠序號（from_seq、to_seq），車站代碼與時刻要 JOIN train_stops 取得
BOOKING_SELECT = """
    SELECT b.booking_id, b.user_id, b.train_no, b.travel_date,
           dep.station_id AS from_station_id,
           arr.station_id AS to_station_id,
           dep.stop_time  AS departure_time,
           arr.stop_time  AS arrival_time,
           b.seat_count, b.preference, b.adjacent, b.status
    FROM bookings b
    JOIN train_stops dep ON dep.train_no = b.train_no AND dep.stop_seq = b.from_seq
    JOIN train_stops arr ON arr.train_no = b.train_no AND arr.stop_seq = b.to_seq
"""


class BookingRepository:
    def __init__(self, conn: pymysql.connections.Connection):
        self.conn = conn

    # ------------------------------------------------------------ 寫入
    def insert_booking(
        self,
        user_id: str,
        train_no: str,
        travel_date: date,
        from_seq: int,
        to_seq: int,
        seat_count: int,
        preference: str | None,
        adjacent: bool,
    ) -> int:
        """新增一筆訂單，回傳資料庫自動產生的 booking_id（整數）。"""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO bookings
                    (user_id, train_no, travel_date, from_seq, to_seq,
                     seat_count, preference, adjacent, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'confirmed')
                """,
                (
                    user_id,
                    train_no,
                    travel_date,
                    from_seq,
                    to_seq,
                    seat_count,
                    preference,
                    adjacent,
                ),
            )
            return cur.lastrowid

    def insert_tickets(self, booking_id: int, train_no: str, seats: list[dict[str, Any]]) -> None:
        """為訂單新增車票，一個座位一張票。"""
        rows = [
            (booking_id, train_no, seat["car_no"], seat["row_no"], seat["seat_letter"])
            for seat in seats
        ]
        with self.conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO tickets (booking_id, train_no, car_no, row_no, seat_letter)
                VALUES (%s, %s, %s, %s, %s)
                """,
                rows,
            )

    def mark_cancelled(self, booking_id: int) -> None:
        """把訂單改成已取消。車票資料保留，供歷史查詢。

        判斷座位是否被占用時只看 status = 'confirmed' 的訂單，
        所以改成 cancelled 之後，這些座位在該區間立刻可以再賣。
        """
        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE bookings
                SET status = 'cancelled', cancelled_at = NOW()
                WHERE booking_id = %s
                """,
                (booking_id,),
            )

    # ------------------------------------------------------------ 查詢
    def lock_booking(self, booking_id: int, user_id: str) -> dict[str, Any] | None:
        """取消訂單前，鎖住「屬於這個使用者」的這筆訂單（必須在交易裡呼叫）。

        FOR UPDATE 讓同一筆訂單同時被取消兩次時，第二個請求會等第一個完成，
        之後讀到的 status 已經是 cancelled，就會回 409 ALREADY_CANCELLED。
        查不到（訂單不存在或不屬於這個使用者）回傳 None。
        """
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT booking_id, status
                FROM bookings
                WHERE booking_id = %s AND user_id = %s
                FOR UPDATE
                """,
                (booking_id, user_id),
            )
            return cur.fetchone()

    def find_by_id(self, booking_id: int) -> dict[str, Any] | None:
        """用訂單編號查一筆訂單。"""
        with self.conn.cursor() as cur:
            cur.execute(BOOKING_SELECT + " WHERE b.booking_id = %s", (booking_id,))
            return cur.fetchone()

    def find_by_user(self, user_id: str, booking_id: int | None = None) -> list[dict[str, Any]]:
        """GET /bookings：某使用者的訂單（含已取消）；有給 booking_id 就只查那一筆。"""
        sql = BOOKING_SELECT + " WHERE b.user_id = %s"
        params: list[Any] = [user_id]
        if booking_id is not None:
            sql += " AND b.booking_id = %s"
            params.append(booking_id)
        sql += " ORDER BY b.booking_id"
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def find_tickets(self, booking_ids: list[int]) -> list[dict[str, Any]]:
        """查多筆訂單的車票（座位），一次查完，避免每筆訂單各查一次。"""
        if not booking_ids:
            return []
        # IN (%s, %s, ...)：佔位符的數量依訂單數產生，值仍然用參數化傳入
        placeholders = ", ".join(["%s"] * len(booking_ids))
        with self.conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT booking_id, car_no, row_no, seat_letter
                FROM tickets
                WHERE booking_id IN ({placeholders})
                ORDER BY booking_id, car_no, row_no, seat_letter
                """,
                booking_ids,
            )
            return cur.fetchall()
