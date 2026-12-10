import sqlite3
from contextlib import closing


class UserStore:
    def __init__(self, path="pusha.db"):
        self.path = path

    def initialize(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS user_ids (user_id TEXT PRIMARY KEY, chat_id TEXT)"
            )

    def save_user(self, user_id, chat_id):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                """
                INSERT INTO user_ids (user_id, chat_id) VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET chat_id = excluded.chat_id
                """,
                (user_id, chat_id),
            )

    def list_chat_ids(self):
        with closing(sqlite3.connect(self.path)) as connection:
            return [chat_id for (chat_id,) in connection.execute("SELECT chat_id FROM user_ids")]
