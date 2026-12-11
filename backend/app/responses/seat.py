from dataclasses import dataclass

from app.responses.common import SeatResponse


@dataclass
class SeatAvailabilityResponse:
    """GET /seats 的回應：可用座位數與座位列表。"""

    available_seat_count: int
    seats: list[SeatResponse]
