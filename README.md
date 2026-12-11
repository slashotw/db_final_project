# Mini THSR 高鐵訂票系統

資料庫系統概論期末專題。提供查詢車次、查詢空位、訂票（1～5 張，可指定靠窗／靠走道或連號）、查詢與取消訂單，並保證多人同時訂票時不會超賣。

| 項目 | 使用 |
|---|---|
| 資料庫 | MySQL 8.4（InnoDB） |
| 後端 | Python 3.12 + FastAPI，資料庫驅動 PyMySQL（自己寫 SQL，不使用 ORM） |
| 前端 | 助教範本（HTML / CSS / JavaScript），由 Nginx 提供，並把 API 請求轉給後端 |
| 部署 | Docker Compose |

程式導覽、每支 API 的流程、現場改 code 的修改位置，請看 [`docs/DEV_GUIDE.md`](docs/DEV_GUIDE.md)。

---

## 環境需求

- Docker Desktop（Windows / macOS），或 Docker Engine + Docker Compose v2（Linux）
- 可執行 `docker compose` 的終端機
- 瀏覽器（Chrome、Edge、Firefox 等）

不需要在電腦上另外安裝 Python 或 MySQL。

啟動前請確認以下連接埠沒有被占用：

| 連接埠 | 服務 |
|---|---|
| `8080` | 前端網頁 |
| `8000` | 後端 API |
| `3307` | MySQL（只開放本機，方便用 DBeaver 等工具查看；可在 `.env` 用 `DB_HOST_PORT` 修改） |

---

## 啟動步驟

1. 把三份 CSV（`stations.csv`、`timetable.csv`、`users.csv`）放進 `data/` 資料夾。
2. 在專案根目錄執行：

   ```bash
   docker compose up --build
   ```

   第一次會下載映像檔並建置，需要幾分鐘。啟動順序：
   `db`（MySQL）→ `db-init`（建表並匯入 CSV，完成後結束）→ `backend`（API）→ `frontend`（網頁）。

3. 看到 backend 啟動後即可使用：
   - 前端網頁：<http://localhost:8080>
   - 後端 API：<http://localhost:8000>，例如 <http://localhost:8000/stations>
   - API 測試頁面（FastAPI 自動產生）：<http://localhost:8000/docs>

不需要 `.env` 也能啟動，會使用 `docker-compose.yml` 裡的預設值。要修改帳號密碼或連接埠時，複製 `.env.example` 成 `.env` 再修改。

## 停止與重置

```bash
# 停止（資料庫資料保留，下次啟動訂單仍在）
docker compose down

# 停止並刪除資料庫資料；下次啟動會重新建表、重新匯入 data/ 的 CSV
docker compose down -v
docker compose up --build
```

更換 CSV 或修改 `schema/schema.sql` 之後，都要用 `down -v` 重置才會生效。

## 常用指令

```bash
docker compose ps -a                  # 各服務狀態（db-init 應為 Exited (0)）
docker compose logs db-init           # 匯入結果，例如 import timetable.csv: 3 trains ...
docker compose logs -f backend        # 後端 log
docker compose up -d --build backend  # 修改後端程式後，只重新建置並重啟後端（資料保留）

# 進入 MySQL 查資料
docker compose exec db mysql -u thsr -pthsr_password mini_thsr
```

---

## 專案結構

```text
.
├── README.md
├── docker-compose.yml        # db、db-init、backend、frontend 四個服務
├── .env.example              # 設定範本（可不建立 .env）
├── schema/schema.sql         # 建表 DDL（主鍵、外鍵、CHECK、索引）
├── data/                     # 助教的 CSV 放這裡（繳交時為空）
├── docs/DEV_GUIDE.md         # 程式導覽、API 流程、現場改 code 指南
├── frontend/                 # 助教前端範本，已串接所有 API（main.js 搜尋「組別實作」）
└── backend/
    ├── run.py                # 啟動 FastAPI（uvicorn，port 8000）
    ├── db_init.py            # 建表 + 匯入 CSV（產生停靠站、班次、座位）
    ├── tools/concurrency_test.py  # 併發訂票測試（驗證不超賣）
    └── app/
        ├── api/              # 路由：定義網址，收參數、回 JSON
        ├── requests/         # 檢查請求參數（格式、必填、組合），不合法回 422
        ├── services/         # 商業邏輯：查詢流程、交易與鎖定、配位
        ├── repositories/     # SQL：所有資料庫存取都在這裡（參數化查詢）
        ├── responses/        # 回應格式（dataclass）
        └── core/             # 設定、資料庫連線與交易、錯誤格式、共用檢查
```

一個請求的流程：

```text
HTTP 請求 → api（路由）→ requests（檢查參數）→ services（邏輯／交易）→ repositories（SQL）→ MySQL
HTTP 回應 ← api（轉 JSON）← responses（回應格式）←───────────┘
錯誤：任何一層 raise ApiError → core/errors.py 轉成 {"error": {"code", "message"}}
```

---

## API 一覽

所有端點掛在 `http://localhost:8000` 根路徑下，格式依規格書附錄 C。

| 方法 | 路徑 | 功能 | 規格編號 |
|---|---|---|---|
| GET | `/users` | 使用者列表 | — |
| GET | `/stations` | 車站列表（由北到南） | B1 |
| GET | `/schedules?date&from_station_id&to_station_id[&departure_time_from&departure_time_to]` | 查詢車次與剩餘座位數 | B2 |
| GET | `/seats?train_no&date&from_station_id&to_station_id` | 查詢整段區間都可用的座位 | B3 |
| POST | `/bookings` | 建立訂單並自動配位（1～5 張、偏好、連號） | B4、A1～A4 |
| GET | `/bookings?user_id[&booking_id]` | 查詢使用者的訂單（含已取消） | B5 |
| POST | `/bookings/{booking_id}/cancel` | 取消整筆訂單 | B6 |

錯誤回應：`{"error": {"code": "...", "message": "..."}}`

| 狀態碼 | error.code | 情況 |
|---|---|---|
| 400 | `INVALID_JSON` | 請求 JSON 無法解析 |
| 422 | `INVALID_PARAMETER` | 缺少參數、格式錯誤、組合不合法、使用者或車站不存在、未停靠或順序錯誤 |
| 404 | `NOT_FOUND` | 班次不存在（含當天不行駛）、取消時找不到屬於該使用者的訂單 |
| 409 | `NO_SEAT` / `NO_PREFERENCE` / `NO_ADJACENT_SEATS` | 沒有足夠座位／沒有符合偏好的座位／沒有連號座位 |
| 409 | `ALREADY_CANCELLED` | 重複取消 |

`booking_id` 格式為 `B` 加 6 位數字，例如 `B000001`。

---

## 設計重點

- **資料表**：`users`、`stations`、`trains`、`train_service_days`、`train_stops`、`train_runs`、`seat_letters`、`seats`、`bookings`、`tickets`，設計與正規化說明見期中報告。
- **乘車區間**：用車次的停靠序號表示成半開區間 `[from_seq, to_seq)`。兩段重疊 ⇔ `a.from_seq < b.to_seq AND b.from_seq < a.to_seq`，所以「臺北→臺中」與「臺中→左營」只是相接，可以賣同一個座位。
- **防超賣**：訂票交易一開始先 `SELECT … FROM train_runs … FOR UPDATE` 鎖住該班次，同一班次的訂票依序執行；拿到鎖之後才查空位、配位、寫入，再 COMMIT。配位失敗或任何錯誤都 ROLLBACK，不留占位。
- **隔離層級**：連線設為 `READ COMMITTED`，拿到鎖之後的查詢一定看得到前一筆剛 COMMIT 的訂單。
- **取消**：只把 `bookings.status` 改成 `cancelled`，車票保留供查詢；判斷占位時只看 `confirmed` 的訂單，所以座位立刻可以再賣。
- **資料匯入**：完全依 `data/` 的 CSV 內容建立車站、車次、停靠站、班次與座位，沒有寫死任何資料；營運期間（2026-12-01～2027-01-31）設定在 `backend/app/core/config.py`。

---

## 測試

**助教公開測資**（<https://github.com/jason-lin-91/mini-thsr-public-tests>）：

```bash
# 方法一：完整流程（與助教評分相同），在測資資料夾執行
bash grade_team.sh DB_Final_GroupXX.zip

# 方法二：系統已啟動，且是剛匯入公開 CSV 的乾淨狀態（先 docker compose down -v 再 up）
bash tests/test.sh http://localhost:8000
```

**併發訂票測試**（系統啟動後，在 `backend/` 執行）：

```bash
uv run python tools/concurrency_test.py --train 0603 --date 2026-12-07 --from TPE --to ZUY
# 或沒有安裝 uv 時：python3 tools/concurrency_test.py ...（只用到 Python 標準函式庫）
```

---

## 本機開發（選用）

修改後端後最簡單的方式是 `docker compose up -d --build backend`。若想在本機直接執行後端（程式碼存檔後自動重新載入）：

```bash
docker compose up -d db db-init      # 只啟動資料庫並完成匯入
cp .env.example .env                 # 本機連 127.0.0.1:3307
cd backend
uv sync                              # 安裝套件（需先安裝 uv：https://docs.astral.sh/uv/）
uv run python run.py                 # 啟動後端 http://localhost:8000
```

---

## 引用來源

- 前端頁面、Docker 設定與後端分層結構以助教提供的範本（DB_FinalProject template）為基礎修改；後端由 Flask + PostgreSQL 改寫為 FastAPI + MySQL。
- 使用的開源套件：FastAPI、Uvicorn、PyMySQL、python-dotenv（版本見 `backend/uv.lock`）。
