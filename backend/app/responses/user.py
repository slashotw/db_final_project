from dataclasses import dataclass


@dataclass
class UserResponse:
    """GET /users 的每一筆資料。"""

    user_id: str
    name: str
