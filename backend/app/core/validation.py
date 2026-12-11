"""通用的參數檢查函式。

每個函式負責「檢查一個值的格式」，不合法就 raise InvalidParameter（422）。
各 API 的參數規則（哪些必填、組合是否合法）寫在 app/requests/ 裡，會呼叫這些函式。
"""

import re
from datetime import date
from typing import Any

from app.core.errors import InvalidParameter

# 日期格式 YYYY-MM-DD，時刻格式 HH:MM（附錄 B）
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def require_text(value: Any, field: str) -> str:
    """必填的字串參數：必須是字串，去掉前後空白後不可為空。"""
    if value is None:
        raise InvalidParameter(f"缺少必要參數 {field}")
    if not isinstance(value, str):
        raise InvalidParameter(f"{field} 必須是字串")
    text = value.strip()
    if text == "":
        raise InvalidParameter(f"缺少必要參數 {field}")
    return text


def parse_date(value: Any, field: str = "date") -> date:
    """必填的日期參數，格式 YYYY-MM-DD，且必須是日曆上存在的日期。"""
    text = require_text(value, field)
    if not DATE_PATTERN.match(text):
        raise InvalidParameter(f"{field} 格式必須是 YYYY-MM-DD")
    try:
        # fromisoformat 會擋掉 2026-02-30 這種不存在的日期
        return date.fromisoformat(text)
    except ValueError:
        raise InvalidParameter(f"{field} 不是合法的日期") from None


def parse_optional_time(value: Any, field: str) -> str | None:
    """選填的時刻參數，格式 HH:MM（00:00 ~ 23:59）。沒給就回傳 None。"""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if not isinstance(value, str) or not TIME_PATTERN.match(value.strip()):
        raise InvalidParameter(f"{field} 格式必須是 HH:MM")
    return value.strip()


def parse_int_in_range(value: Any, field: str, minimum: int, maximum: int) -> int:
    """必填的整數參數，必須介於 minimum ~ maximum（包含兩端）。"""
    if value is None:
        raise InvalidParameter(f"缺少必要參數 {field}")
    # Python 的 True/False 也算 int，要特別排除；"3" 這種字串也不接受
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidParameter(f"{field} 必須是整數")
    if not minimum <= value <= maximum:
        raise InvalidParameter(f"{field} 必須介於 {minimum} 到 {maximum}")
    return value


def parse_optional_bool(value: Any, field: str) -> bool:
    """選填的布林參數，省略（或 null）視為 False。"""
    if value is None:
        return False
    if not isinstance(value, bool):
        raise InvalidParameter(f"{field} 必須是 true 或 false")
    return value
