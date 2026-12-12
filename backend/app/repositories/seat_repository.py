"""座位相關的 SQL：seats、seat_letters，以及「哪些座位已被占用」的判斷。"""

from datetime import date
from typing import Any

import pymysql


class SeatRepository:
    def __init__(self, conn: pymysql.connections.Connection):
        self.conn = conn

    def find_available_seats(
        self, train_no: str, travel_date: date, from_seq: int, to_seq: int
    ) -> list[dict[str, Any]]:
        """某班次在乘車區間 [from_seq, to_seq) 內「整段都沒人坐」的座位。

        這是整個系統判斷座位能不能賣的唯一地方，
        GET /seats、GET /schedules（剩餘座位數）、POST /bookings（配位）都呼叫它。

        做法：從這班車的所有座位中，挑出「不存在」占用它的車票的座位（NOT EXISTS）。
        一個座位被占用 = 存在一張車票，它的訂單
          (1) 是同一班車、同一天
          (2) 狀態是 confirmed（已取消的訂單不占位）
          (3) 乘車區間和這次查詢重疊：已售起點 < 查詢終點 且 查詢起點 < 已售終點
              用「嚴格小於」，所以相接的區間（例如 臺北→臺中、臺中→左營）不算重疊

        回傳時順便帶上 seat_type（靠窗/中間/走道）和 col_pos（左右位置），配位時會用到。
        排序：車廂、排、座位字母（規格要求）。
        """
        sql = """
            SELECT s.car_no, s.row_no, s.seat_letter, sl.seat_type, sl.col_pos
            FROM seats s
            JOIN seat_letters sl ON sl.letter = s.seat_letter
            WHERE s.train_no = %(train_no)s
              AND NOT EXISTS (
                    -- 子查詢：占用這個座位、而且區間重疊的有效車票
                    SELECT 1
                    FROM tickets t
                    JOIN bookings b ON b.booking_id = t.booking_id
                    WHERE b.train_no = %(train_no)s
                      AND b.travel_date = %(travel_date)s
                      AND b.status = 'confirmed'
                      AND t.car_no = s.car_no
                      AND t.row_no = s.row_no
                      AND t.seat_letter = s.seat_letter
                      AND b.from_seq < %(to_seq)s
                      AND %(from_seq)s < b.to_seq
                  )
            ORDER BY s.car_no, s.row_no, s.seat_letter
        """
        params = {
            "train_no": train_no,
            "travel_date": travel_date,
            "from_seq": from_seq,
            "to_seq": to_seq,
        }
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()
