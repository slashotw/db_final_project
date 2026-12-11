"""GET /users：使用者列表，供前端下拉選單切換目前使用者。"""

from dataclasses import asdict

from fastapi import APIRouter

from app.services.user_service import UserService

router = APIRouter(tags=["使用者"])
user_service = UserService()


# 用一般的 def（不是 async def）：FastAPI 會把它放到執行緒池裡執行，
# 多個請求可以同時處理，而且資料庫的等待（例如等鎖）不會卡住整個伺服器。
@router.get("/users")
def list_users():
    users = user_service.list_users()
    return [asdict(user) for user in users]
