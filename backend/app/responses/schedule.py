from dataclasses import dataclass


@dataclass
class ScheduleResponse:
    """GET /schedules 的每一筆資料（一個班次）。"""

    train_no: str
    date: str  # "YYYY-MM-DD"
    departure_time: str  # 起站出發時刻 "HH:MM"
    arrival_time: str  # 迄站抵達時刻 "HH:MM"
    remain_seats: int  # 這個區間還能賣的座位數（0 也要顯示）
