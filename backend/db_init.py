"""資料庫初始化：建立資料表，並把 data/ 裡的 CSV 匯入資料庫。

docker compose 啟動時，db-init 服務會先執行這支程式，完成後 backend 才會啟動。

流程：
  1. 等資料庫可以連線
  2. 執行 schema/schema.sql 建立資料表（CREATE TABLE IF NOT EXISTS，重複執行沒關係）
  3. 如果 stations 已經有資料 → 代表之前匯入過，略過（重啟服務時訂單不會被清掉）
  4. 否則在「同一個交易」裡匯入：
       users.csv     → users
       stations.csv  → stations
       timetable.csv → trains、train_service_days、train_stops
       另外依規則產生 → train_runs（營運期間內每天有開的班次）、seats（每節 4 排 × A~E）
     任何一步出錯就 ROLLBACK，資料表維持空的，下次啟動會重新匯入。

注意：測試用的 CSV 內容可能和公開資料不同（車站、車次、使用者都可能不同），
     所以這裡完全依 CSV 內容建立資料，不寫死任何車站或車次。
"""

import csv
import logging
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pymysql

from app.core import config
from app.core.database import get_connection, transaction

logger = logging.getLogger("db_init")

# 時刻：H:MM 或 HH:MM，也接受帶秒數的 HH:MM:SS（秒數會被忽略）
TIME_PATTERN = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?$")


# =============================================================================
# 小工具
# =============================================================================
def read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    """讀取 CSV，回傳 (欄位名稱, 資料列)。

    - utf-8-sig：自動去掉 Excel 存檔時加在開頭的 BOM
    - 每個值都去掉前後空白
    - 略過完全空白的列（例如檔案最後的空行）
    """
    if not path.exists():
        raise FileNotFoundError(f"找不到 {path}，請確認 CSV 已放在 data/ 資料夾")
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = [name.strip() for name in next(reader)]
        rows = []
        for row in reader:
            values = [value.strip() for value in row]
            if any(values):
                # 欄位數比標題少時補空字串（例如行尾的空欄位被省略）
                values += [""] * (len(header) - len(values))
                rows.append(values)
    return header, rows


def normalize_time(text: str) -> str:
    """把時刻整理成 HH:MM（例如 6:30 → 06:30、06:30:00 → 06:30）。"""
    if not TIME_PATTERN.match(text):
        raise ValueError(f"時刻格式錯誤：{text!r}，應為 HH:MM")
    parts = [int(part) for part in text.split(":")]
    hours, minutes = parts[0], parts[1]
    seconds = parts[2] if len(parts) == 3 else 0
    if not (0 <= hours <= 23 and 0 <= minutes <= 59 and 0 <= seconds <= 59):
        raise ValueError(f"時刻超出範圍：{text!r}")
    return f"{hours:02d}:{minutes:02d}"


def operation_dates() -> list[date]:
    """營運期間的每一天（設定在 config.py）。"""
    days = []
    current = config.OPERATION_START
    while current <= config.OPERATION_END:
        days.append(current)
        current += timedelta(days=1)
    return days


# =============================================================================
# 建表
# =============================================================================
def split_sql_statements(sql_text: str) -> list[str]:
    """把 schema.sql 切成一句一句（以分號為界），並去掉整行的註解。"""
    lines = [line for line in sql_text.splitlines() if not line.strip().startswith("--")]
    statements = [statement.strip() for statement in "\n".join(lines).split(";")]
    return [statement for statement in statements if statement]


def run_schema(conn: pymysql.connections.Connection) -> None:
    """執行 schema.sql。DDL（CREATE TABLE）在 MySQL 會自動提交，不能包在交易裡。"""
    logger.info("run %s", config.SCHEMA_FILE.name)
    sql_text = config.SCHEMA_FILE.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        for statement in split_sql_statements(sql_text):
            cur.execute(statement)


def is_initialized(conn: pymysql.connections.Connection) -> bool:
    """stations 已經有資料，代表之前已經匯入過。"""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM stations")
        return cur.fetchone()["n"] > 0


# =============================================================================
# 匯入 users.csv、stations.csv
# =============================================================================
def import_users(conn: pymysql.connections.Connection) -> None:
    """users.csv：user_id, name, phone"""
    header, rows = read_csv(config.DATA_DIR / "users.csv")
    col = {name: index for index, name in enumerate(header)}
    data = []
    for row in rows:
        phone = row[col["phone"]] if "phone" in col else ""
        data.append((row[col["user_id"]], row[col["name"]], phone or None))
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO users (user_id, name, phone) VALUES (%s, %s, %s)", data)
    logger.info("import users.csv: %d users", len(data))


def import_stations(conn: pymysql.connections.Connection) -> dict[str, int]:
    """stations.csv：station_id, name, seq。回傳 {車站代碼: 南下順序}，匯入時刻表會用到。"""
    header, rows = read_csv(config.DATA_DIR / "stations.csv")
    col = {name: index for index, name in enumerate(header)}
    station_seq: dict[str, int] = {}
    data = []
    for row in rows:
        station_id = row[col["station_id"]]
        seq = int(row[col["seq"]])
        station_seq[station_id] = seq
        data.append((station_id, row[col["name"]], seq))
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO stations (station_id, name, seq) VALUES (%s, %s, %s)", data)
    logger.info("import stations.csv: %d stations", len(data))
    return station_seq


# =============================================================================
# 匯入 timetable.csv（拆解成多張表）
# =============================================================================
def import_timetable(conn: pymysql.connections.Connection, station_seq: dict[str, int]) -> None:
    """timetable.csv：一列一個車次，前四欄是 train_no, direction, days, cars，
    後面每個車站一欄（欄名是車站代碼），值是時刻，留空代表不停靠。

    例：0603,S,12345,1,07:00,,07:20,,07:58,,08:40,08:55

    拆解成（即期中報告的正規化過程）：
      trains              (0603, S, 1)
      train_service_days  (0603, 1) (0603, 2) ... (0603, 5)
      train_stops         (0603, 1, TPE, 07:00) (0603, 2, TYN, 07:20) ...
    並產生：
      train_runs          營運期間內，星期幾符合 days 的每一天
      seats               car_count 節 × 4 排 × A~E
    """
    header, rows = read_csv(config.DATA_DIR / "timetable.csv")
    col = {name: index for index, name in enumerate(header)}

    # 前四欄以外、有名稱的欄位都是車站欄
    fixed_columns = {"train_no", "direction", "days", "cars"}
    station_columns = [name for name in header if name and name not in fixed_columns]
    for station_id in station_columns:
        if station_id not in station_seq:
            raise ValueError(f"timetable.csv 的車站欄 {station_id} 不在 stations.csv 中")

    # 座位字母 A~E 由 schema.sql 寫入 seat_letters，這裡讀出來使用
    with conn.cursor() as cur:
        cur.execute("SELECT letter FROM seat_letters ORDER BY col_pos")
        seat_letters = [row["letter"] for row in cur.fetchall()]

    all_dates = operation_dates()
    trains, service_days, stops, runs, seats = [], [], [], [], []

    for row in rows:
        train_no = row[col["train_no"]]
        direction = row[col["direction"]].upper()
        car_count = int(row[col["cars"]])
        if direction not in ("S", "N"):
            raise ValueError(f"車次 {train_no} 的 direction 必須是 S 或 N")

        # days：例如 "12345" → {1, 2, 3, 4, 5}
        weekdays = sorted({int(ch) for ch in row[col["days"]] if ch.isdigit()})
        if not weekdays or any(day < 1 or day > 7 for day in weekdays):
            raise ValueError(f"車次 {train_no} 的 days 格式錯誤：{row[col['days']]!r}")

        # 有填時刻的車站欄 = 停靠站
        stop_list = [
            (station_id, normalize_time(row[col[station_id]]))
            for station_id in station_columns
            if row[col[station_id]] != ""
        ]
        if len(stop_list) < 2:
            raise ValueError(f"車次 {train_no} 至少要停靠 2 站")

        # 停靠序號依「行駛方向」：南下依車站順序由小到大，北上由大到小
        stop_list.sort(key=lambda stop: station_seq[stop[0]], reverse=(direction == "N"))

        # 檢查時刻是否隨行駛方向遞增（本專題不含跨午夜班次）
        stop_times = [stop_time for _, stop_time in stop_list]
        if stop_times != sorted(stop_times):
            logger.warning("車次 %s 的時刻沒有依行駛方向遞增：%s", train_no, stop_list)

        trains.append((train_no, direction, car_count))
        service_days += [(train_no, weekday) for weekday in weekdays]
        stops += [
            (train_no, stop_seq, station_id, stop_time)
            for stop_seq, (station_id, stop_time) in enumerate(stop_list, start=1)
        ]
        # date.isoweekday()：週一 = 1 ... 週日 = 7，和 CSV 的 days 相同
        runs += [(train_no, day) for day in all_dates if day.isoweekday() in weekdays]
        seats += [
            (train_no, car_no, row_no, letter)
            for car_no in range(1, car_count + 1)
            for row_no in range(1, config.ROWS_PER_CAR + 1)
            for letter in seat_letters
        ]

    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO trains (train_no, direction, car_count) VALUES (%s, %s, %s)", trains
        )
        cur.executemany(
            "INSERT INTO train_service_days (train_no, weekday) VALUES (%s, %s)", service_days
        )
        cur.executemany(
            "INSERT INTO train_stops (train_no, stop_seq, station_id, stop_time) "
            "VALUES (%s, %s, %s, %s)",
            stops,
        )
        cur.executemany("INSERT INTO train_runs (train_no, travel_date) VALUES (%s, %s)", runs)
        cur.executemany(
            "INSERT INTO seats (train_no, car_no, row_no, seat_letter) VALUES (%s, %s, %s, %s)",
            seats,
        )
    logger.info(
        "import timetable.csv: %d trains, %d stops, %d runs, %d seats",
        len(trains),
        len(stops),
        len(runs),
        len(seats),
    )


# =============================================================================
# 主程式
# =============================================================================
def connect_with_retry(max_attempts: int = 30) -> pymysql.connections.Connection:
    """資料庫剛啟動時可能還連不上，每 2 秒重試一次。"""
    for attempt in range(1, max_attempts + 1):
        try:
            return get_connection()
        except pymysql.err.OperationalError as error:
            logger.info("database not ready (%d/%d): %s", attempt, max_attempts, error)
            time.sleep(2)
    raise RuntimeError("無法連線到資料庫")


def main() -> None:
    logging.basicConfig(
        level=config.LOG_LEVEL,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    with connect_with_retry() as conn:
        run_schema(conn)

        if is_initialized(conn):
            logger.info("database already initialized, skip import")
            return

        # 所有匯入在同一個交易：全部成功才 COMMIT，出錯就 ROLLBACK
        with transaction(conn):
            import_users(conn)
            station_seq = import_stations(conn)
            import_timetable(conn, station_seq)

    logger.info("database initialized")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # 失敗時印出錯誤並以非 0 結束，docker compose 就不會啟動 backend
        logger.exception("database initialization failed")
        sys.exit(1)
