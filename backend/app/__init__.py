import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import register_routers
from app.core import config
from app.core.errors import register_error_handlers


def create_app() -> FastAPI:
    """建立並設定 FastAPI app。"""

    # log 格式：「時間 [等級] 模組: 訊息」
    logging.basicConfig(
        level=config.LOG_LEVEL,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    app = FastAPI(
        title="Mini THSR API",
        description="資料庫系統期末專題：Mini THSR 高鐵訂票系統。打開 /docs 可以直接測試每支 API。",
        version="1.0.0",
    )

    # 允許其他來源（例如不同 port 的前端）呼叫 API。
    # 我們的前端透過 Nginx 轉送，屬於同一個來源，不需要也能運作；這裡是為了方便開發。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 統一的錯誤回應格式 {"error": {"code", "message"}}
    register_error_handlers(app)

    # 所有 API 路由（/users、/stations、/schedules、/seats、/bookings）
    register_routers(app)

    return app
