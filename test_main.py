import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, call, patch

import requests
from telebot import TeleBot, types


class ImportTests(unittest.TestCase):
    def test_import_needs_no_credentials_and_creates_no_database(self):
        source = str(Path(__file__).resolve().parent)
        env = {**os.environ, "PYTHONPATH": source}
        for name in ("BOT_API", "CLIENT_ID", "SECRET"):
            env.pop(name, None)
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, "-B", "-c", "import main"],
                cwd=directory, env=env, capture_output=True, text=True, timeout=5,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((Path(directory) / "pusha.db").exists())


class BotTests(unittest.TestCase):
    def setUp(self):
        self.app = importlib.import_module("main")
        self.bot = TeleBot("123:test", threaded=False)
        self.bot.reply_to = Mock()
        self.bot.send_message = Mock()
        self.bot.send_photo = Mock()
        self.users = Mock()
        self.reddit = Mock()
        self.first_url = "https://i.redd.it/first.jpg"
        self.second_url = "https://i.redd.it/second.png"
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.find_photos = stack.enter_context(patch.object(
            self.app, "recent_photo_urls", return_value=[self.first_url]
        ))
        self.download = stack.enter_context(patch.object(
            self.app.requests, "get", return_value=Mock(content=b"image")
        ))

    def deliver(self, text):
        message = types.Message.de_json({
            "message_id": 1, "date": 1,
            "from": {"id": 7, "is_bot": False, "first_name": "Test"},
            "chat": {"id": 20, "type": "private"},
            "text": text,
        })
        self.bot.process_new_messages([message])

    def test_mainecoon_button_and_command_send_photo_and_record_user_once_each(self):
        self.app.register_handlers(self.bot, self.reddit, self.users)
        self.deliver("Maine Coon🐈")
        self.deliver("/mainecoon@RandomPushaBot")
        self.assertEqual(self.find_photos.call_args_list, [
            call(self.reddit, ("mainecoons",)), call(self.reddit, ("mainecoons",)),
        ])
        self.assertEqual(self.users.save_user.call_args_list, [call(7, 20), call(7, 20)])
        self.assertEqual(self.bot.send_photo.call_count, 2)
        self.assertEqual(self.bot.send_photo.call_args.args[0], 20)

    def test_start_keeps_keyboard_order(self):
        self.app.register_handlers(self.bot, self.reddit, self.users)
        self.deliver("/start")
        markup = self.bot.send_message.call_args.kwargs["reply_markup"]
        keyboard = json.loads(markup.to_json())["keyboard"]
        self.assertEqual([[button["text"] for button in row] for row in keyboard], [
            ["Generic🐱", "Belly🐈"], ["Loaf🍞", "Curled paws🐾"],
            ["Black🐈‍⬛", "Siamese😼"], ["Bengal🐆", "Maine Coon🐈"],
            ["Eyes👀", "Tucked in🦢"], ["Random category🔄"],
        ])

    def test_random_command_and_button_use_each_category_once(self):
        self.app.register_handlers(self.bot, self.reddit, self.users)
        expected = (
            "generic", "belly", "loaf", "eyes", "curled", "black",
            "siamese", "bengal", "mainecoon", "tucked",
        )
        for text in ("/random", "Random category🔄"):
            with self.subTest(text=text):
                self.users.reset_mock()
                with patch.object(
                    self.app.random, "choice", side_effect=["belly", self.first_url]
                ) as choose:
                    self.deliver(text)
                self.assertCountEqual(choose.call_args_list[0].args[0], expected)
                self.assertEqual(self.bot.reply_to.call_args.args[1], "Belly!")
                self.users.save_user.assert_called_once_with(7, 20)

    def test_unknown_text_preserves_reply_and_records_user(self):
        self.app.register_handlers(self.bot, self.reddit, self.users)
        self.deliver("hello")
        self.users.save_user.assert_called_once_with(7, 20)
        self.assertIn("Try using command from the bot menu", self.bot.reply_to.call_args.args[1])
        self.find_photos.assert_not_called()

    def test_category_reports_no_recent_photos(self):
        self.app.register_handlers(self.bot, self.reddit, self.users)
        self.find_photos.return_value = []
        self.deliver("/loaf")
        self.assertIn("last 90 days", self.bot.reply_to.call_args.args[1])
        self.bot.send_photo.assert_not_called()

    def test_daily_searches_once_and_continues_after_download_failure(self):
        self.users.list_chat_ids.return_value = ["20", "21"]
        self.find_photos.return_value = [self.first_url, self.second_url]
        self.download.side_effect = [requests.Timeout("simulated failure"), Mock(content=b"image")]
        with patch.object(self.app, "sleep") as pause, patch.object(
            self.app.random, "choice", side_effect=[self.first_url, self.second_url]
        ), self.assertLogs("main", level="WARNING"):
            self.app.daily_dose_of_cats(self.bot, self.reddit, self.users)
        self.find_photos.assert_called_once()
        self.assertEqual(self.download.call_args_list, [
            call(self.first_url, timeout=15), call(self.second_url, timeout=15),
        ])
        self.bot.send_message.assert_called_once_with("21", "Daily dose of cats")
        self.assertEqual(self.bot.send_photo.call_args.args[0], "21")
        self.assertEqual(self.bot.send_photo.call_count, 1)
        self.assertEqual(pause.call_args_list, [call(5), call(5)])

    def test_daily_empty_photo_pool_skips_delivery(self):
        self.users.list_chat_ids.return_value = ["20"]
        self.find_photos.return_value = []
        self.app.daily_dose_of_cats(self.bot, self.reddit, self.users)
        self.bot.send_message.assert_not_called()
        self.bot.send_photo.assert_not_called()
        self.download.assert_not_called()

    def test_main_schedules_daily_job_and_stops_scheduler_after_polling(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = Path(directory.name) / "pusha.db"
        users = self.app.UserStore(database)
        scheduler = self.app.BackgroundScheduler(timezone="Europe/Moscow")

        def poll():
            job, = scheduler.get_jobs()
            self.assertEqual(job.func, self.app.daily_dose_of_cats)
            self.assertEqual((job.next_run_time.hour, job.next_run_time.minute), (5, 0))
            self.assertEqual(str(job.next_run_time.tzinfo), "Europe/Moscow")

        self.bot.infinity_polling = Mock(side_effect=poll)
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {
                "BOT_API": "123:test", "CLIENT_ID": "test", "SECRET": "test",
            }))
            stack.enter_context(patch.object(self.app.telebot, "TeleBot", return_value=self.bot))
            stack.enter_context(patch.object(self.app.praw, "Reddit", return_value=self.reddit))
            stack.enter_context(patch.object(self.app, "UserStore", return_value=users))
            stack.enter_context(patch.object(self.app, "BackgroundScheduler", return_value=scheduler))
            self.app.main()

        self.bot.infinity_polling.assert_called_once_with()
        self.assertFalse(scheduler.running)
        self.assertTrue(database.is_file())
