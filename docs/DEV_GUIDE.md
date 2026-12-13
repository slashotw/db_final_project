# 程式導覽與現場改 code 指南

給組員看的說明：每個檔案在做什麼、每支 API 怎麼判斷、規格的每條規則由誰保證，以及現場改 code 時要改哪裡。

目錄：

1. [檔案地圖](#1-檔案地圖)
2. [一個請求怎麼走：以 POST /bookings 為例](#2-一個請求怎麼走以-post-bookings-為例)
3. [七支 API 的檢查順序](#3-七支-api-的檢查順序)
4. [規格規則與實作位置對照](#4-規格規則與實作位置對照)
5. [交易與鎖定：為什麼不會超賣](#5-交易與鎖定為什麼不會超賣)
6. [現場改 code：常見題型與修改步驟](#6-現場改-code常見題型與修改步驟)
7. [答辯可能的問題與回答要點](#7-答辯可能的問題與回答要點)
8. [除錯技巧](#8-除錯技巧)

---

## 1. 檔案地圖

### 資料庫與初始化

| 檔案 | 做什麼 |
|---|---|
| `schema/schema.sql` | 所有 `CREATE TABLE`（主鍵、外鍵、CHECK、索引），以及座位字母 A～E 的固定資料 |
| `backend/db_init.py` | 啟動時執行：跑 schema.sql → 若尚未匯入，就在一個交易內匯入三份 CSV，並產生 `train_stops`、`train_runs`、`seats` |
| `docker-compose.yml` | 四個服務：`db` → `db-init` → `backend` → `frontend` |

### 後端 `backend/app/`

| 層 | 檔案 | 做什麼 |
|---|---|---|
| core | `config.py` | 設定：資料庫連線、營運期間、每節排數、張數上下限、可用偏好 |
| | `database.py` | `get_connection()` 建立連線（READ COMMITTED）、`transaction()` 明確控制交易 |
| | `errors.py` | 錯誤類別 `InvalidParameter`(422)、`NotFound`(404)、`Conflict`(409)… 與統一錯誤格式 |
| | `validation.py` | 共用的格式檢查：必填字串、日期、時刻、整數範圍、布林 |
| | `booking_id.py` | 訂單編號 `12 ↔ "B000012"` 的轉換 |
| api | `users.py`、`stations.py`、`schedules.py`、`seats.py`、`bookings.py` | 定義網址與參數；呼叫 requests 檢查、services 處理；回傳 JSON |
| | `__init__.py` | `register_routers()`：把所有路由掛到 app |
| requests | `trip.py` | `/schedules`、`/seats` 的參數檢查 |
| | `booking.py` | `POST /bookings`、`GET /bookings`、取消的參數檢查（含偏好／連號的組合規則） |
| services | `trip_service.py` | `resolve_trip()`：檢查「車次＋日期＋起迄站」是否合法，取得停靠序號 |
| | `schedule_service.py` | B2：查班次並計算每班剩餘座位 |
| | `seat_service.py` | B3：查可用座位 |
| | `seat_allocator.py` | 配位邏輯（純 Python）：NO_SEAT → NO_PREFERENCE → NO_ADJACENT_SEATS |
| | `booking_service.py` | B4～B6：建立（交易＋鎖）、查詢、取消（交易＋鎖） |
| | `user_service.py`、`station_service.py` | 使用者、車站列表 |
| repositories | `seat_repository.py` | **`find_available_seats()`：判斷座位能不能賣的唯一 SQL**（區間重疊條件在這裡） |
| | `train_repository.py` | 班次是否存在、`lock_run()`（FOR UPDATE）、停靠站、查班次 |
| | `booking_repository.py` | 新增訂單／車票、`cancel()` 取消、查訂單 |
| | `user_repository.py`、`station_repository.py` | 使用者、車站 |
| responses | `common.py` | `SeatResponse`、時刻格式 `format_time()`、座位編號 `format_seat_id()` |
| | 其他 | 各 API 的回應欄位（dataclass，欄位名稱就是 JSON 的 key） |

### 前端 `frontend/`

| 檔案 | 做什麼 |
|---|---|
| `js/main.js` | 搜尋「組別實作」：載入車站、查車次、訂票頁查空位、訂票、訂單列表、取消 |
| `booking.html` | 新增「Available Seats」區塊（GET /seats） |
| `nginx.conf` | `/users`、`/stations`、`/schedules`、`/seats`、`/bookings…` 轉給 `backend:8000` |

---

## 2. 一個請求怎麼走：以 POST /bookings 為例

```text
POST /bookings  {"user_id":"U001","train_no":"0601","date":"2026-12-07",
                 "from_station_id":"TPE","to_station_id":"TXG","seat_count":2,"adjacent":true}

api/bookings.py            create_booking(body)
  │  FastAPI 先把 body 解析成 dict；JSON 壞掉 → errors.py 回 400 INVALID_JSON
  ▼
requests/booking.py        parse_booking_request(body)
  │  必填、型別、seat_count 1~5、preference、adjacent、組合規則 → 不合法 422
  ▼
services/booking_service.py  BookingService.create_booking(request)
  │  ensure_user_exists()             使用者不存在 → 422
  │  resolve_trip()                   車站不存在 422／當天沒開 404／沒停或順序錯 422
  │  with transaction(conn):          ── BEGIN ──
  │      TrainRepository.lock_run()       SELECT … FROM train_runs … FOR UPDATE（排隊點）
  │      SeatRepository.find_available_seats()   整段區間都空著的座位
  │      allocate_seats()                 409 NO_SEAT／NO_PREFERENCE／NO_ADJACENT_SEATS（→ ROLLBACK）
  │      BookingRepository.insert_booking()
  │      BookingRepository.insert_tickets()
  │                                   ── COMMIT ──
  │  load_booking()                   查出完整訂單物件
  ▼
api/bookings.py            return asdict(booking)  →  200 + 訂單 JSON
```

---

## 3. 七支 API 的檢查順序

依序檢查，遇到第一個錯誤就回傳。

### GET /stations、GET /users
直接查詢。車站依 `stations.seq` 排序（由北到南），使用者依 `user_id` 排序。

### GET /schedules（B2）
1. `date` 必填且為 `YYYY-MM-DD`、合法日期 → 否則 422
2. `from_station_id`、`to_station_id` 必填 → 422
3. `departure_time_from`、`departure_time_to` 選填，格式 `HH:MM` → 422
4. 起迄站相同 → 422
5. 車站不存在 → 422
6. 查詢：當天有開（`train_runs`）、起站停靠序號 < 迄站停靠序號、起站時刻在時間範圍內；依起站時刻、車次排序
7. 每班用 `find_available_seats()` 算剩餘座位數（0 也會列出）

日期不在營運期間時，`train_runs` 沒有資料，自然回傳 `[]`。

### GET /seats（B3）
1. 四個參數必填、日期格式 → 422；起迄站相同 → 422
2. `resolve_trip()`：車站不存在 → 422；當天沒開（含車次不存在、不在營運期間）→ 404；沒停靠或方向相反 → 422
3. `find_available_seats()`，依車廂、排、字母排序

### POST /bookings（B4、A1～A4）
1. JSON 無法解析 → 400；body 不是 JSON 物件 → 422
2. 欄位檢查（`requests/booking.py`）→ 422
   - 必填：`user_id`、`train_no`、`date`、`from_station_id`、`to_station_id`、`seat_count`
   - `seat_count` 必須是整數 1～5（`true`、`"2"`、`1.5` 都不接受）
   - `preference` 只能是 `window`、`aisle`、`null`；`adjacent` 只能是布林或省略
   - `seat_count > 1` 卻帶 `preference`、`seat_count = 1` 卻帶 `adjacent: true` → 422
   - 起迄站相同 → 422
3. 使用者不存在 → 422
4. `resolve_trip()`（同 /seats）
5. 交易：鎖班次 → 查空位 → `allocate_seats()` → 寫入 → COMMIT

### GET /bookings（B5）
1. `user_id` 必填、使用者存在 → 否則 422
2. 有 `booking_id` 時：格式不對或不屬於該使用者 → 200 與 `[]`
3. 回傳列表（含已取消），依訂單編號排序

### POST /bookings/{booking_id}/cancel（B6）
1. JSON 無法解析 → 400；缺少 `user_id` → 422
2. 訂單編號格式不對 → 404
3. 交易：`cancel()` 執行 `UPDATE … WHERE booking_id AND user_id AND status = 'confirmed'`
   - 改到 1 列 → COMMIT，回傳訂單物件（座位保留供查詢）
   - 改到 0 列 → 再查一次：查不到（不存在、不屬於他、使用者不存在）→ 404；查得到代表已取消 → 409 `ALREADY_CANCELLED`

---

## 4. 規格規則與實作位置對照

| 規格規則 | 由誰保證 |
|---|---|
| 同一座位重疊區間不得重複賣出 | `seat_repository.find_available_seats()` 的重疊條件 + 訂票交易的鎖 |
| 相接區間可再賣（臺北→臺中、臺中→左營） | 重疊條件用嚴格小於：`b.from_seq < to_seq AND from_seq < b.to_seq` |
| 多人同時訂票不超賣（B4、A2） | `train_repository.lock_run()`（FOR UPDATE）+ READ COMMITTED |
| 多張票全部成功或全部失敗（A1） | `database.transaction()`：例外就 ROLLBACK |
| 失敗者不留占位 | 配位失敗在 INSERT 之前就 raise，交易 ROLLBACK |
| 偏好：靠窗 A/E、走道 C/D | `seat_letters.seat_type` + `seat_allocator.allocate_seats()` |
| 連號：同車廂同排字母連續，C、D 相鄰 | `seat_letters.col_pos` + `seat_allocator.find_adjacent_group()` |
| 取消後座位立即可再售 | 只看 `status = 'confirmed'` 的訂單 |
| 取消後保留座位供查詢 | 不刪 `tickets`，只改 `bookings.status` |
| 起迄站必須是停靠站、起站在前 | 程式：`trip_service.resolve_trip()`；資料庫：`fk_bookings_from/to` + `chk_bookings_range` |
| 當天必須有開 | 程式：`resolve_trip()`、`lock_run()`；資料庫：`fk_bookings_run` |
| 座位必須在這班車上 | `fk_tickets_seat` + `fk_tickets_booking`（`tickets.train_no` 的刻意冗餘） |
| 張數 1～5、偏好只限單張、連號只限多張 | 程式：`requests/booking.py`；資料庫：`chk_bookings_*` |
| 服務重啟後訂單仍在 | MySQL 資料存在 volume `mysql_data`；`db_init.py` 已匯入過就略過 |
| CSV 不寫死 | `db_init.py` 完全依 CSV 欄位建立；車站欄位從標題列讀取 |

---

## 5. 交易與鎖定：為什麼不會超賣

### 沒有鎖會發生什麼事

某區間只剩 1 席，A、B 同時訂票：

```text
時間   交易 A                         交易 B
t1     查空位 → 看到 1-1A 空著
t2                                    查空位 → 也看到 1-1A 空著
t3     INSERT 1-1A，COMMIT
t4                                    INSERT 1-1A，COMMIT   ← 同一座位賣兩次（超賣）
```

### 我們的做法

```text
時間   交易 A                                     交易 B
t1     BEGIN
t2     SELECT … FROM train_runs                   BEGIN
       WHERE (0603, 2026-12-07) FOR UPDATE ✔ 拿到鎖
t3     查空位 → 1-1A                              SELECT … FOR UPDATE   ⏳ 等 A 放開鎖
t4     INSERT 訂單、車票
t5     COMMIT（放開鎖）
t6                                                ✔ 拿到鎖
t7                                                查空位 → 0 席（看得到 A 剛 COMMIT 的車票）
t8                                                409 NO_SEAT，ROLLBACK
```

- **鎖什麼**：`train_runs` 的一列 = 「某車次在某一天」。同一班次的訂票全部在這裡排隊；不同班次鎖不同列，可以同時進行。
- **為什麼看得到 A 的結果**：查空位那一句寫在 FOR UPDATE 拿到鎖「之後」，而連線設為 READ COMMITTED，每一句 SELECT 都讀最新已 COMMIT 的資料。
  InnoDB 預設的 REPEATABLE READ 會在交易中「第一次普通 SELECT」時建立快照，以目前的語句順序，那句也在拿到鎖之後，所以 RR 其實也會正確。
  選 READ COMMITTED 是為了讓正確性不依賴語句順序：如果之後有人在鎖之前加了一句普通 SELECT，RR 會把快照定在那時候，拿到鎖後仍讀到舊資料而超賣；RC 不會。
- **不會死結**：每筆訂票交易拿的第一個鎖，都是該班次 `train_runs` 那一列的排他鎖。之後的 INSERT 只會對外鍵參照的父列（users、train_runs、train_stops、seats）加共享鎖，以及對自己新插入的列加排他鎖。共享鎖彼此不衝突，新插入的列在 COMMIT 前別人碰不到，所以不會形成「互相等對方」的循環。
- **取消**：用單一 `UPDATE … WHERE status = 'confirmed'`，檢查和修改是同一個動作。兩個取消請求同時到，第二個改到 0 列，再查一次後回 409。

### 自己驗證

```bash
cd backend
uv run python tools/concurrency_test.py --train 0603 --date 2026-12-07 --from TPE --to ZUY
# 區間剩餘 20 席，同時送出 30 筆訂票…
# 成功 20 筆，失敗 10 筆，失敗原因：{'409 NO_SEAT'}
```

可以試著把 `booking_service.py` 裡 `lock_run()` 那段註解掉再跑一次，觀察是否出現超賣（實驗完記得改回來）。

---

## 6. 現場改 code：常見題型與修改步驟

### 改完之後怎麼套用

| 改了什麼 | 指令 |
|---|---|
| 後端 Python 程式 | `docker compose up -d --build backend`（資料保留） |
| 前端 HTML / JS / nginx.conf | `docker compose up -d --build frontend`，瀏覽器重新整理（必要時 Ctrl+Shift+R） |
| `schema.sql` 或 `db_init.py` | `docker compose down -v` 再 `docker compose up -d --build`（資料會清空重新匯入） |

改完先到 <http://localhost:8000/docs> 直接測 API，再用前端操作。

### 題型 1：一筆訂單上限改成 N 張（例如 6 張）
1. `backend/app/core/config.py`：`MAX_SEATS_PER_BOOKING = 6`
2. `schema/schema.sql`：`chk_bookings_seat_count CHECK (seat_count BETWEEN 1 AND 6)`
3. 前端：`frontend/js/main.js` 開頭的 `const MAX_SEATS_PER_BOOKING = 5;` 改成 6。
   前端所有張數檢查都用這個常數：`updateSeatOptions()`、`collectBookingRequest()`，以及訂單詳情頁檢查回應格式的那一段（漏改的話，訂 6 張後詳情頁會顯示格式錯誤）。訂票頁輸入框的 `max` 和說明文字也會由它自動設定，不用改 `booking.html`
4. 因為改了 schema：`docker compose down -v` 再 `up -d --build`

### 題型 2：新增一種座位偏好（例如 middle 中間座）
1. `config.py`：`VALID_PREFERENCES = ("window", "aisle", "middle")`
2. `schema.sql`：`chk_bookings_preference` 加上 `'middle'`
3. 配位不用改：`allocate_seats()` 是用 `seat_type == preference` 比對，B 座的 seat_type 本來就是 middle
4. `down -v` 後重啟

### 題型 3：改變配位策略
都在 `services/seat_allocator.py` 的 `allocate_seats()`：
- 沒有指定需求時「優先給靠窗」：在第 4 步改成先挑 `seat_type == "window"` 的，不夠再補其他座位
- 「從最後一節車廂開始配」：第 4 步改成 `sorted(available_seats, key=lambda s: (-s["car_no"], s["row_no"], s["col_pos"]))[:seat_count]`
- 「連號要盡量靠窗」：`find_adjacent_group()` 找出所有可行組合，再挑含 A 或 E 的

### 題型 4：API 回傳多一個欄位
例：`GET /schedules` 多回傳行車時間 `duration_minutes`。
1. `responses/schedule.py`：`ScheduleResponse` 加 `duration_minutes: int`
2. `services/schedule_service.py`：建立 `ScheduleResponse` 時計算
   `duration_minutes=int((run["arrival_time"] - run["departure_time"]).total_seconds() // 60)`
   （TIME 欄位讀出來是 timedelta，可以直接相減）
3. 若資料要從資料庫拿：在 `repositories/train_repository.py` 的 `find_runs_between()` SELECT 多選一欄
4. 前端要顯示：`index.html` 表頭加一欄，`main.js` 的 `renderSchedules()` 欄位陣列加上 `"duration_minutes"`，`emptyTable(tbody, 5, …)` 的欄數跟著改

### 題型 5：新增一支 API
例：`GET /trains/{train_no}/stops` 列出某車次的停靠站。
1. **repository**：`train_repository.py` 新增方法
   ```python
   def list_stops(self, train_no: str) -> list[dict[str, Any]]:
       with self.conn.cursor() as cur:
           cur.execute(
               """
               SELECT ts.stop_seq, ts.station_id, s.name, ts.stop_time
               FROM train_stops ts JOIN stations s ON s.station_id = ts.station_id
               WHERE ts.train_no = %s
               ORDER BY ts.stop_seq
               """,
               (train_no,),
           )
           return cur.fetchall()
   ```
2. **service**：新增 `services/train_service.py`（或放在現有 service），查不到就 `raise NotFound(...)`，時刻用 `format_time()` 轉成 HH:MM
3. **router**：新增 `api/trains.py`
   ```python
   router = APIRouter(tags=["車次"])

   @router.get("/trains/{train_no}/stops")
   def list_train_stops(train_no: str):
       return train_service.list_stops(train_no)
   ```
4. **註冊**：`api/__init__.py` 加 `app.include_router(trains_router)`
5. **前端要用**：`nginx.conf` 的正規表示式加上 `trains`：`^/(users|stations|schedules|seats|bookings|trains)(/|$)`

### 題型 6：新增業務限制
例：同一使用者不能重複訂同一班次、同一天。
1. `booking_repository.py` 新增查詢：
   ```python
   def user_has_booking(self, user_id, train_no, travel_date) -> bool:
       # SELECT 1 FROM bookings WHERE user_id=%s AND train_no=%s AND travel_date=%s AND status='confirmed'
   ```
2. `booking_service.create_booking()`：在交易內、`lock_run()` 之後檢查（放在鎖之後，才能防止同一人同時送兩筆）
   ```python
   if booking_repo.user_has_booking(request.user_id, trip.train_no, trip.travel_date):
       raise Conflict("DUPLICATE_BOOKING", "已經訂過這班車")
   ```
3. 新的錯誤碼可以加到 `core/errors.py` 的 `ErrorCode`

### 題型 7：資料表加欄位
例：訂單記錄「備註 note」。
1. `schema.sql`：`bookings` 加 `note VARCHAR(100) NULL`
2. `requests/booking.py`：`BookingRequest` 加欄位並檢查（選填字串）
3. `booking_repository.insert_booking()`：INSERT 欄位與參數各加一個；`BOOKING_SELECT` 加 `b.note`
4. `responses/booking.py` 加欄位；`booking_service.build_booking_responses()` 填入
5. `down -v` 後重啟

### 題型 8：新增或調整索引
- 寫在 `schema.sql` 對應的 `CREATE TABLE` 裡面：`INDEX idx_名稱 (欄位1, 欄位2)`（寫在表裡面，重複執行才不會出錯）
- 用 `EXPLAIN` 說明效果（進 MySQL 後）：
  ```sql
  EXPLAIN SELECT * FROM bookings
  WHERE train_no = '0601' AND travel_date = '2026-12-07' AND status = 'confirmed';
  ```
  `key` 欄位顯示用到的索引；`type` 是 `ref` 代表用索引找，`ALL` 代表整張表掃描。

### 題型 9：改排序或篩選
- 車次排序：`train_repository.find_runs_between()` 最後的 `ORDER BY`
- 座位排序：`seat_repository.find_available_seats()` 的 `ORDER BY`
- 訂單排序（例如新的在前）：`booking_repository.find_by_user()` 改成 `ORDER BY b.booking_id DESC`
- 新的查詢條件：仿照 `find_runs_between()` 的寫法，「有給才加 `AND …`」，值一律用 `%(名稱)s` 參數化

### 題型 10：修改營運期間
1. `config.py`：`OPERATION_START`、`OPERATION_END`
2. 前端：`index.html` 日期欄位的 `min`、`max`，`main.js` 的 `isValidTravelDate()`
3. `train_runs` 是匯入時產生的：`down -v` 後重啟

---

## 7. 答辯可能的問題與回答要點

**為什麼要有 `train_runs` 表？它不是可以由行駛日推算出來嗎？**
可以推算，所以這是刻意保留的衍生資料。理由：(1) 訂票時需要一列真正存在的資料當鎖定對象；(2) 查車次、判斷 404 時直接 JOIN，不用每次換算星期幾。時刻表在營運期間不會變，只在匯入時產生一次，不會不一致。

**為什麼鎖 `train_runs` 的一列，而不是鎖座位？**
座位能不能賣取決於「區間有沒有重疊」，不是單一座位列的狀態。如果只鎖查到的空座位，另一筆交易可能挑到別的座位、或在檢查與寫入之間插入新的車票。鎖住整個班次最簡單、正確；每筆訂票的第一個鎖都是班次那一列，之後只有共享鎖和自己新插入的列，不會形成循環等待，所以不會死結。不同班次之間仍然可以並行。

**為什麼用 READ COMMITTED？預設的 REPEATABLE READ 不行嗎？**
正確性來自 FOR UPDATE 的鎖：同一班次的訂票排隊執行。隔離層級只決定「拿到鎖之後查空位，看不看得到前一筆剛 COMMIT 的車票」。
InnoDB 預設 REPEATABLE READ，快照在交易中「第一次普通 SELECT」時建立。我們的查空位寫在拿到鎖之後，所以以目前的寫法，RR 其實也正確。
選 READ COMMITTED 是讓正確性不依賴語句順序：每一句 SELECT 都讀最新已提交的資料，就算有人在鎖之前加一句普通 SELECT，也不會讀到舊快照。READ COMMITTED 也比較少間隙鎖（gap lock），等待較少。
實測（`tools/concurrency_test.py`，30 個請求搶 20 席）：只把隔離層級改成 REPEATABLE READ，仍然剛好 20 筆成功；改成 REPEATABLE READ 並在鎖之前多一句 `SELECT COUNT(*) FROM tickets`，30 筆全部成功，座位被重複賣出。

**多張票怎麼保證「全部成功或全部失敗」？**
訂單和所有車票的 INSERT 都在同一個 `transaction()` 裡。配位失敗時根本不會 INSERT；INSERT 中途出錯會 ROLLBACK，資料庫不會留下任何一張。

**為什麼 `bookings` 存 `from_seq`、`to_seq`，不直接存車站代碼？**
停靠序號依行駛方向編號，南下、北上都是「起點 < 終點」，重疊判斷可以直接比大小。`(train_no, stop_seq)` 是 `train_stops` 的鍵，用外鍵參照，所以不是冗餘；要顯示車站代碼與時刻時再 JOIN `train_stops`。

**`tickets.train_no` 不是可以從 `booking_id` 查到嗎？為什麼還存？**
這是刻意保留的反正規化。外鍵只能參照同一張表的欄位，`tickets` 帶 `train_no` 才能用 `(train_no, car_no, row_no, seat_letter) → seats` 保證座位真的在這班車上；再用 `(booking_id, train_no) → bookings` 保證這份複本一定等於訂單的車次。

**區間重疊條件怎麼來的？**
兩個半開區間 `[a, b)` 與 `[c, d)` 不重疊 ⇔ `b ≤ c` 或 `d ≤ a`；取反就是 `a < d AND c < b`。用嚴格小於，所以 `b = c`（相接）不算重疊。

**每個索引的用途？**
- `bookings(train_no, travel_date, status)`：查某班次已賣出的車票（訂票、查空位、查車次都會用到，最常用）
- `bookings(user_id)`：查某使用者的訂單
- `train_stops(station_id)`：依車站找有停靠的車次；`UNIQUE(train_no, station_id)` 用來查某車次在某站的停靠序號
- `train_runs(travel_date)`：查某天有開的班次
- `tickets` 主鍵 `(booking_id, car_no, row_no, seat_letter)` 的 `booking_id` 前綴：查空位時，先用 `bookings(train_no, travel_date, status)` 找出這班次有效的訂單，再用 `booking_id` 找到它們的車票
- `tickets` 外鍵自動建立的 `(train_no, car_no, row_no, seat_letter)`：給外鍵檢查用。查空位的子查詢沒有 `t.train_no` 條件，所以用不到它

**CHECK 約束擋了什麼？**
`seat_count` 1～5、偏好只限單張、連號只限多張、`from_seq < to_seq`、`status` 只能 confirmed／cancelled、`direction` 只能 S／N、`row_no` 1～4 等。MySQL 8.0.16 之後 CHECK 才會真正執行，所以用 8.4。CHECK 不能跨表，跨表的規則用外鍵。

**取消為什麼不刪資料？**
規格要求保留訂單與原座位供歷史查詢。占位判斷只看 `confirmed`，所以改狀態就等於釋出座位。

**怎麼防 SQL injection？**
所有外部輸入都用 `%s` 或 `%(名稱)s` 佔位符交給 PyMySQL 處理，不把值拼進 SQL 字串。`find_tickets()` 的 `IN (…)` 只是依數量產生 `%s` 的個數，值仍然是參數。

**為什麼 API 函式用 `def` 不用 `async def`？**
PyMySQL 是同步（會阻塞）的驅動。FastAPI 會把一般 `def` 放到執行緒池執行，多個請求可以真正同時處理；若用 `async def` 呼叫阻塞的資料庫操作，會卡住整個事件迴圈。

**為什麼每個請求建立自己的連線？**
交易是綁在連線上的。如果多個請求共用一條連線，A 的 COMMIT 可能把 B 做到一半的操作一起提交，鎖也無法隔開彼此。

**隱藏測資的車站、車次不同，系統怎麼處理？**
`db_init.py` 從 CSV 標題列讀車站欄、依 `stations.csv` 的 `seq` 排停靠順序（北上反過來），依 `cars` 產生座位、依 `days` 產生班次，沒有寫死任何資料。

---

## 8. 除錯技巧

- **API 測試頁**：<http://localhost:8000/docs>，每支 API 都能填參數直接送出
- **看 log**：`docker compose logs -f backend`；未預期的錯誤（500）會印出完整 traceback
- **匯入有沒有成功**：`docker compose logs db-init`
- **直接查資料庫**：`docker compose exec db mysql -u thsr -pthsr_password mini_thsr`
  ```sql
  SHOW TABLES;
  SELECT * FROM train_stops WHERE train_no = '0602' ORDER BY stop_seq;   -- 北上停靠順序
  SELECT b.booking_id, b.status, t.car_no, t.row_no, t.seat_letter, b.from_seq, b.to_seq
  FROM bookings b JOIN tickets t ON t.booking_id = b.booking_id
  WHERE b.train_no = '0601' AND b.travel_date = '2026-12-07';           -- 某班次賣出的座位
  ```
- **前端**：瀏覽器按 F12 → Console 看錯誤、Network 看送出的請求與回應
- **重置**：`docker compose down -v` 再 `docker compose up -d --build`
