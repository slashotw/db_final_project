from fastapi import FastAPI

from app.api.bookings import router as bookings_router
from app.api.schedules import router as schedules_router
from app.api.seats import router as seats_router
from app.api.stations import router as stations_router
from app.api.users import router as users_router


def register_routers(app: FastAPI) -> None:
    """把所有 API 路由註冊到 FastAPI app。

    每個檔案是一組相關的路由（APIRouter），所有端點都直接掛在根路徑下，
    例如 GET http://localhost:8000/users（規格第四節）。
    新增 API 時：建立新的 router 檔案，然後在這裡 include_router。
    """
    app.include_router(users_router)
    app.include_router(stations_router)
    app.include_router(schedules_router)
    app.include_router(seats_router)
    app.include_router(bookings_router)
