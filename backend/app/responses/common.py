"""多個回應共用的格式與轉換函式。"""

from dataclasses import dataclass
from datetime import time, timedelta
from typing import Any


def format_time(value: timedelta | time) -> str:
    """把資料庫的 TIME 轉成 "HH:MM"。

    PyMySQL 會把 MySQL 的 TIME 欄位讀成 timedelta（從 00:00 起算經過多久），
    例如 06:30 會變成 timedelta(hours=6, minutes=30)。
    """
    if isinstance(value, time):
        return value.strftime("%H:%M")
    total_minutes = int(value.total_seconds()) // 60
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}"


def format_seat_id(car_no: int, row_no: int, seat_letter: str) -> str:
    """座位編號格式「車廂-排座位」，例如第 2 車第 3 排 A 座 → "2-3A"（附錄 B）。"""
    return f"{car_no}-{row_no}{seat_letter}"


@dataclass
class SeatResponse:
    """一個座位，用在 GET /seats 與訂單物件的 seats 欄位。"""

    seat_id: str
    car_no: int
    row_no: int
    seat_letter: str

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "SeatResponse":
        """由資料庫查詢結果（含 car_no、row_no、seat_letter）建立。"""
        return cls(
            seat_id=format_seat_id(row["car_no"], row["row_no"], row["seat_letter"]),
            car_no=row["car_no"],
            row_no=row["row_no"],
            seat_letter=row["seat_letter"],
        )
