"""設定值：從環境變數（或專案根目錄的 .env）讀取，集中放在這裡方便修改。"""

import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv  # 把 .env 的內容載入成環境變數

# ---------------------------------------------------------------- 路徑
# backend/ 資料夾
BACKEND_DIR = Path(__file__).resolve().parents[2]
# 專案根目錄（docker 容器內是 /app）
ROOT_DIR = BACKEND_DIR.parent
# 建表 SQL
SCHEMA_FILE = ROOT_DIR / "schema" / "schema.sql"
# 助教提供的 CSV 資料夾
DATA_DIR = ROOT_DIR / "data"

# 載入專案根目錄的 .env（不存在也沒關係）。
# 已經存在的環境變數（例如 docker-compose.yml 設定的）優先，不會被 .env 蓋掉。
load_dotenv(ROOT_DIR / ".env")

# ---------------------------------------------------------------- 一般設定
# 除錯模式：本機開發時程式碼改了會自動重新載入
DEBUG = os.environ.get("DEBUG", "false").lower() == "true"
# 最低顯示的 log 等級：DEBUG、INFO、WARNING、ERROR
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

# ---------------------------------------------------------------- 資料庫連線
DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
DB_PORT = int(os.environ.get("DB_PORT", "3307"))
DB_NAME = os.environ.get("DB_NAME", "mini_thsr")
DB_USER = os.environ.get("DB_USER", "thsr")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "thsr_password")

# ---------------------------------------------------------------- 業務規則（規格書）
# 營運期間（附錄 A）：匯入時只會為這段期間產生班次（train_runs）
OPERATION_START = date.fromisoformat(os.environ.get("OPERATION_START", "2026-12-01"))
OPERATION_END = date.fromisoformat(os.environ.get("OPERATION_END", "2027-01-31"))

# 每節車廂的排數（附錄 A：每節車廂 1 至 4 排）
ROWS_PER_CAR = 4

# 一筆訂單最多幾張票（第三節進階功能：1 至 5 張）
MIN_SEATS_PER_BOOKING = 1
MAX_SEATS_PER_BOOKING = 5

# 可接受的座位偏好（A3）：window = 靠窗（A、E），aisle = 靠走道（C、D）
# 每個字母屬於哪一種，記錄在資料表 seat_letters
VALID_PREFERENCES = ("window", "aisle")
