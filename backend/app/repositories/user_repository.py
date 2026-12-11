"""users 資料表的 SQL。"""

from typing import Any

import pymysql


class UserRepository:
    def __init__(self, conn: pymysql.connections.Connection):
        # 使用呼叫端傳進來的連線，多個 repository 才能共用同一個交易
        self.conn = conn

    def list_all(self) -> list[dict[str, Any]]:
        """GET /users：全部使用者，依 user_id 排序。"""
        with self.conn.cursor() as cur:
            cur.execute("SELECT user_id, name FROM users ORDER BY user_id")
            return cur.fetchall()

    def exists(self, user_id: str) -> bool:
        """這個使用者是否存在。"""
        with self.conn.cursor() as cur:
            cur.execute("SELECT 1 FROM users WHERE user_id = %s", (user_id,))
            return cur.fetchone() is not None
