from app.core.database import get_connection
from app.repositories.user_repository import UserRepository
from app.responses.user import UserResponse


class UserService:
    """使用者相關功能。"""

    def list_users(self) -> list[UserResponse]:
        """GET /users：全部使用者。"""
        with get_connection() as conn:
            rows = UserRepository(conn).list_all()
        return [UserResponse(user_id=row["user_id"], name=row["name"]) for row in rows]
