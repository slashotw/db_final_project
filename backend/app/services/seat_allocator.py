"""配位邏輯：從「可用座位」中，依訂單需求挑出要給的座位。

這裡是純 Python 邏輯，不碰資料庫：
輸入的 available_seats 已經是「整段區間都沒人坐」的座位（由 SeatRepository 查出），
每個座位是 dict：{car_no, row_no, seat_letter, seat_type, col_pos}，
並且已經依 車廂、排、字母 排好序。

判斷順序（規格附錄 C 第 5 節「座位條件依序判斷」）：
  1. 可用座位總數不足                       → 409 NO_SEAT
  2. 有指定偏好，但沒有符合偏好的座位        → 409 NO_PREFERENCE
  3. 有要求連號，但找不到一組連號座位        → 409 NO_ADJACENT_SEATS
  4. 都沒指定 → 給排在最前面的座位
"""

from collections import defaultdict
from typing import Any

from app.core.errors import Conflict, ErrorCode

Seat = dict[str, Any]


def allocate_seats(
    available_seats: list[Seat],
    seat_count: int,
    preference: str | None,
    adjacent: bool,
) -> list[Seat]:
    """回傳要分配的座位（長度 = seat_count）；做不到就 raise Conflict（409）。"""
    # 1. 總數不足
    if len(available_seats) < seat_count:
        raise Conflict(ErrorCode.NO_SEAT, "指定區間沒有足夠座位")

    # 2. 座位偏好（只會出現在 1 張票的訂單，參數檢查時已經確認過）
    if preference is not None:
        matching = [seat for seat in available_seats if seat["seat_type"] == preference]
        if len(matching) < seat_count:
            raise Conflict(ErrorCode.NO_PREFERENCE, f"沒有符合偏好（{preference}）的座位")
        return matching[:seat_count]

    # 3. 連號（只會出現在 2 張以上的訂單）
    if adjacent:
        group = find_adjacent_group(available_seats, seat_count)
        if group is None:
            raise Conflict(ErrorCode.NO_ADJACENT_SEATS, f"找不到 {seat_count} 個連號座位")
        return group

    # 4. 沒有特別需求：給最前面的座位
    return available_seats[:seat_count]


def find_adjacent_group(available_seats: list[Seat], seat_count: int) -> list[Seat] | None:
    """找出一組「同車廂、同排、字母連續」的座位；找不到回傳 None。

    連號的定義（規格第三節）：同一車廂、同一排，座位字母連續；
    走道不算間隔，所以 C、D 相鄰。
    我們用 seat_letters.col_pos（A=1、B=2、C=3、D=4、E=5）判斷是否連續。

    例：某排可用座位的 col_pos 是 [1, 3, 4, 5]、要 3 個連號
        → 依序檢查 [1,3,4]（不連續）、[3,4,5]（連續）→ 回傳 C、D、E
    """
    # 先把可用座位依 (車廂, 排) 分組
    seats_by_row: dict[tuple[int, int], list[Seat]] = defaultdict(list)
    for seat in available_seats:
        seats_by_row[(seat["car_no"], seat["row_no"])].append(seat)

    # 依車廂、排的順序逐排檢查，找到第一組就回傳
    for row_key in sorted(seats_by_row):
        seats_in_row = sorted(seats_by_row[row_key], key=lambda seat: seat["col_pos"])
        # 在這一排裡滑動一個長度為 seat_count 的視窗
        for start in range(len(seats_in_row) - seat_count + 1):
            window = seats_in_row[start : start + seat_count]
            # 同一排的 col_pos 不會重複，所以「頭尾相差 seat_count - 1」就代表中間沒有空缺
            if window[-1]["col_pos"] - window[0]["col_pos"] == seat_count - 1:
                return window
    return None
