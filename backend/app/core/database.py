"""資料庫連線與交易工具。

所有 SQL 都由 repositories/ 裡的程式自己撰寫，並用 %s 參數化查詢（不使用 ORM）。

使用方式：

    with get_connection() as conn:          # 離開 with 時自動關閉連線
        rows = UserRepository(conn).list_all()

    with get_connection() as conn:
        with transaction(conn):             # 包在同一個交易裡，全部成功才 COMMIT
            ...                             # 中途出錯會自動 ROLLBACK
"""

from collections.abc import Iterator
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

from app.core import config


def get_connection() -> pymysql.connections.Connection:
    """建立一條新的資料庫連線。

    每個 HTTP 請求都會建立自己的連線，不和其他請求共用，
    這樣同時有多個請求時，各自的交易才不會互相干擾。
    """
    return pymysql.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME,
        charset="utf8mb4",
        # 查詢結果每一列是 dict，可以寫 row["name"]，不用記第幾欄
        cursorclass=DictCursor,
        # autocommit=True：沒有開交易時，每一句 SQL 執行完立刻生效（適合單純查詢）。
        # 需要多句 SQL 一起成功或一起失敗時，用下面的 transaction() 明確開啟交易。
        autocommit=True,
        # 隔離層級設為 READ COMMITTED：每一句 SELECT 都讀到「最新已提交」的資料。
        # InnoDB 預設是 REPEATABLE READ，交易內的普通 SELECT 會讀交易開始時的快照，
        # 可能看不到別人剛訂走的座位。防超賣靠的是 SELECT ... FOR UPDATE 的鎖，
        # 搭配 READ COMMITTED，拿到鎖之後一定看得到前一筆訂單的結果。
        init_command="SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
    )


@contextmanager
def transaction(conn: pymysql.connections.Connection) -> Iterator[None]:
    """明確控制交易：開始 → 成功就 COMMIT，發生任何例外就 ROLLBACK。

    with transaction(conn):
        repo.insert_booking(...)
        repo.insert_tickets(...)
    # 走到這裡代表兩句 INSERT 都已經 COMMIT
    """
    conn.begin()  # 送出 BEGIN，開始交易
    try:
        yield
        conn.commit()  # 區塊內全部成功 → 提交
    except Exception:
        conn.rollback()  # 任何錯誤（包含我們自己丟出的 ApiError）→ 全部取消
        raise  # 把錯誤繼續往外丟，讓 API 層回傳對應的錯誤回應
