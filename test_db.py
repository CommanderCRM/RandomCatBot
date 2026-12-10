import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import db


class UserStoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "pusha.db"
        self.assertTrue(hasattr(db, "UserStore"), "SQLite storage needs an explicit entry point")
        self.users = db.UserStore(self.path)

    def test_upserts_into_an_existing_database(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("CREATE TABLE user_ids (user_id TEXT PRIMARY KEY, chat_id TEXT)")
            connection.executemany(
                "INSERT INTO user_ids VALUES (?, ?)", [("7", "12"), ("8", "13")]
            )

        self.users.initialize()
        self.users.save_user(7, -20)
        self.users.save_user(9, -20)
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute("SELECT user_id, chat_id FROM user_ids ORDER BY user_id").fetchall()
        self.assertEqual(rows, [("7", "-20"), ("8", "13"), ("9", "-20")])
        self.assertCountEqual(self.users.list_chat_ids(), ["-20", "13", "-20"])

    def test_concurrent_updates_keep_one_row_per_user(self):
        self.users.initialize()
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(lambda chat_id: self.users.save_user(7, chat_id), range(12)))
        chat_ids = self.users.list_chat_ids()
        self.assertEqual(len(chat_ids), 1)
        self.assertIn(chat_ids[0], {str(chat_id) for chat_id in range(12)})
