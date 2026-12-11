# 後端映像檔：Python 3.12 + 依 uv.lock 安裝的套件
FROM python:3.12-slim

# 從 uv 官方映像檔複製 uv 執行檔（Python 套件管理工具）
COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /bin/uv

# 工作目錄 /app/backend；schema 與 data 會由 docker-compose 掛載到 /app/schema、/app/data
WORKDIR /app/backend

# PYTHONUNBUFFERED：log 立刻印出來
# UV_PROJECT_ENVIRONMENT：套件直接裝進映像檔的 Python，不建立 .venv
ENV PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/usr/local

# 先只複製套件清單並安裝；套件沒變時這一層會使用快取，重新 build 比較快
#   --frozen：完全照 uv.lock 的版本安裝
#   --no-dev：不安裝開發工具（Ruff）
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --inexact --no-cache

# 複製後端程式碼
COPY . .

EXPOSE 8000

# 預設指令：啟動 FastAPI（db-init 服務會改成執行 python db_init.py）
CMD ["python", "run.py"]
