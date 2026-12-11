"""訂單相關功能：建立訂單（B4、A1~A4）、查詢訂單（B5）、取消訂單（B6）。"""

from collections import defaultdict
from typing import Any

import pymysql

from app.core.booking_id import format_booking_id, parse_booking_id
from app.core.database import get_connection, transaction
from app.core.errors import Conflict, ErrorCode, InvalidParameter, NotFound
from app.repositories.booking_repository import BookingRepository
from app.repositories.seat_repository import SeatRepository
from app.repositories.train_repository import TrainRepository
from app.repositories.user_repository import UserRepository
from app.requests.booking import BookingRequest, BookingsQuery, CancelRequest
from app.responses.booking import BookingResponse
from app.responses.common import SeatResponse, format_time
from app.services.seat_allocator import allocate_seats
from app.services.trip_service import resolve_trip


class BookingService:
    # ============================================================ 建立訂單
    def create_booking(self, request: BookingRequest) -> BookingResponse:
        """POST /bookings：建立訂單並自動配位。

        流程：
          (交易外) 檢查使用者、乘車區間是否合法 → 不合法回 422 / 404
          (交易內) 1. 鎖住班次                SELECT ... FOR UPDATE
                   2. 查可用座位
                   3. 配位                     不成功回 409（交易 ROLLBACK，不留任何資料）
                   4. 新增訂單與車票
                   5. COMMIT
        """
        with get_connection() as conn:
            ensure_user_exists(conn, request.user_id)
            trip = resolve_trip(
                conn,
                request.train_no,
                request.travel_date,
                request.from_station_id,
                request.to_station_id,
            )

            booking_repo = BookingRepository(conn)
            with transaction(conn):
                # 1. 鎖住這個班次。同一班次的其他訂票請求會在這裡排隊，
                #    等我們 COMMIT 之後才能繼續，所以不會兩筆訂單同時拿到同一個座位。
                #    （resolve_trip 已確認班次存在，這裡的檢查只是保險）
                if not TrainRepository(conn).lock_run(trip.train_no, trip.travel_date):
                    raise NotFound(f"車次 {trip.train_no} 在 {trip.travel_date} 沒有行駛")

                # 2. 拿到鎖之後才查可用座位，一定會看到前一筆訂單剛賣掉的座位
                available = SeatRepository(conn).find_available_seats(
                    trip.train_no, trip.travel_date, trip.from_seq, trip.to_seq
                )

                # 3. 配位：座位不夠、沒有符合偏好或連號時會 raise Conflict（409），
                #    transaction() 收到例外會自動 ROLLBACK
                chosen_seats = allocate_seats(
                    available, request.seat_count, request.preference, request.adjacent
                )

                # 4. 寫入訂單與車票（多張票在同一個交易內，全部成功或全部失敗）
                booking_id = booking_repo.insert_booking(
                    user_id=request.user_id,
                    train_no=trip.train_no,
                    travel_date=trip.travel_date,
                    from_seq=trip.from_seq,
                    to_seq=trip.to_seq,
                    seat_count=request.seat_count,
                    preference=request.preference,
                    adjacent=request.adjacent,
                )
                booking_repo.insert_tickets(booking_id, trip.train_no, chosen_seats)
            # 5. 離開 with transaction 時已經 COMMIT

            return load_booking(conn, booking_id)

    # ============================================================ 查詢訂單
    def list_bookings(self, query: BookingsQuery) -> list[BookingResponse]:
        """GET /bookings：某使用者的全部訂單（含已取消）；有給 booking_id 就只查那一筆。

        訂單不存在或不屬於這個使用者 → 200 與空列表（規格要求）。
        """
        with get_connection() as conn:
            ensure_user_exists(conn, query.user_id)
            booking_repo = BookingRepository(conn)

            if query.booking_id is None:
                rows = booking_repo.find_by_user(query.user_id)
            else:
                booking_number = parse_booking_id(query.booking_id)
                if booking_number is None:
                    return []  # 編號格式不對，一定查不到
                rows = booking_repo.find_by_user(query.user_id, booking_number)

            return build_booking_responses(conn, rows)

    # ============================================================ 取消訂單
    def cancel_booking(self, request: CancelRequest) -> BookingResponse:
        """POST /bookings/{booking_id}/cancel：取消整筆訂單。

        - 訂單不存在，或不屬於這個使用者 → 404
        - 已經取消過                     → 409 ALREADY_CANCELLED
        - 成功：status 改為 cancelled，原本的座位立刻可以再賣

        使用者不存在時也回 404：規格對取消只定義了「找不到符合使用者的訂單 → 404」，
        不存在的使用者一定沒有任何訂單，所以歸在這一類（缺少 user_id 才是 422）。
        """
        with get_connection() as conn:
            booking_number = parse_booking_id(request.booking_id)
            if booking_number is None:
                raise NotFound(f"找不到訂單 {request.booking_id}")

            booking_repo = BookingRepository(conn)
            with transaction(conn):
                # 鎖住這筆訂單，避免同時取消兩次
                booking = booking_repo.lock_booking(booking_number, request.user_id)
                if booking is None:
                    raise NotFound(f"找不到使用者 {request.user_id} 的訂單 {request.booking_id}")
                if booking["status"] == "cancelled":
                    raise Conflict(ErrorCode.ALREADY_CANCELLED, "這筆訂單已經取消過了")
                booking_repo.mark_cancelled(booking_number)

            return load_booking(conn, booking_number)


# ================================================================ 共用小工具
def ensure_user_exists(conn: pymysql.connections.Connection, user_id: str) -> None:
    """使用者不存在 → 422（規格：使用者不存在回傳 422）。"""
    if not UserRepository(conn).exists(user_id):
        raise InvalidParameter(f"使用者 {user_id} 不存在")


def load_booking(conn: pymysql.connections.Connection, booking_id: int) -> BookingResponse:
    """用訂單編號查出完整的訂單物件（建立、取消成功後回傳用）。"""
    row = BookingRepository(conn).find_by_id(booking_id)
    return build_booking_responses(conn, [row])[0]


def build_booking_responses(
    conn: pymysql.connections.Connection, rows: list[dict[str, Any]]
) -> list[BookingResponse]:
    """把 bookings 的查詢結果加上車票座位，轉成 API 的訂單物件。"""
    # 一次查出這些訂單的所有車票，再依 booking_id 分組
    tickets = BookingRepository(conn).find_tickets([row["booking_id"] for row in rows])
    seats_by_booking: dict[int, list[SeatResponse]] = defaultdict(list)
    for ticket in tickets:
        seats_by_booking[ticket["booking_id"]].append(SeatResponse.from_row(ticket))

    responses = []
    for row in rows:
        adjacent = bool(row["adjacent"])  # MySQL 的 BOOLEAN 讀出來是 0/1
        responses.append(
            BookingResponse(
                booking_id=format_booking_id(row["booking_id"]),
                user_id=row["user_id"],
                train_no=row["train_no"],
                date=row["travel_date"].isoformat(),
                from_station_id=row["from_station_id"],
                to_station_id=row["to_station_id"],
                departure_time=format_time(row["departure_time"]),
                arrival_time=format_time(row["arrival_time"]),
                seat_count=row["seat_count"],
                seats=seats_by_booking[row["booking_id"]],
                preference=row["preference"],
                # 訂單能建立就代表需求已滿足：有指定 → True，沒指定 → None
                preference_met=True if row["preference"] is not None else None,
                adjacent_met=True if adjacent else None,
                status=row["status"],
            )
        )
    return responses
