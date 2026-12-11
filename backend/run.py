"""後端進入點：用 uvicorn 啟動 FastAPI，監聽 http://0.0.0.0:8000。

本機開發：在 backend/ 執行 `uv run python run.py`
"""

import uvicorn

from app import create_app
from app.core import config

# 建立 FastAPI app（uvicorn 會用 "run:app" 找到它）
app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        "run:app",
        host="0.0.0.0",  # 接受容器外部的連線
        port=8000,  # 規格要求後端在 http://localhost:8000
        reload=config.DEBUG,  # 除錯模式：程式碼改了自動重新啟動
        log_level=config.LOG_LEVEL.lower(),
    )
