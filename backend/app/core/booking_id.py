"""訂單編號的格式轉換。

資料庫裡 booking_id 是自動遞增的整數（1, 2, 3 ...），
API 對外顯示成字串 "B000001"（規格允許各組自訂格式，只要唯一）。
"""

import re

BOOKING_ID_PATTERN = re.compile(r"^B(\d+)$")


def format_booking_id(number: int) -> str:
    """資料庫的整數編號 → API 顯示的字串，例如 12 → "B000012"。"""
    return f"B{number:06d}"


def parse_booking_id(text: str) -> int | None:
    """API 收到的字串 → 資料庫的整數編號；格式不對就回傳 None（代表查無此訂單）。"""
    match = BOOKING_ID_PATTERN.match(text.strip())
    if match is None:
        return None
    number = int(match.group(1))
    # 確認是我們自己產生的格式（例如 "B12" 不等於 "B000012"），避免同一筆訂單有兩種寫法
    if format_booking_id(number) != text.strip():
        return None
    return number
