import logging
import os
import random
from dataclasses import dataclass
from functools import partial
from io import BytesIO
from time import sleep

import praw
import requests
import telebot
from apscheduler.schedulers.background import BackgroundScheduler
from telebot.types import InputFile, KeyboardButton, ReplyKeyboardMarkup

from db import UserStore
from reddit_media import PHOTO_MAX_AGE_DAYS, photo_suffix, recent_photo_urls

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Category:
    label: str
    subreddits: tuple[str, ...]


CATEGORIES = {
    "generic": Category("Generic🐱", ("cats", "calicokittys", "catpics")),
    "belly": Category("Belly🐈", ("catbellies",)),
    "loaf": Category("Loaf🍞", ("catloaf",)),
    "eyes": Category("Eyes👀", ("cattoeyes",)),
    "curled": Category("Curled paws🐾", ("curledfeetsies",)),
    "black": Category("Black🐈‍⬛", ("blackcats",)),
    "siamese": Category("Siamese😼", ("Siamesecats",)),
    "bengal": Category("Bengal🐆", ("bengalcats",)),
    "mainecoon": Category("Maine Coon🐈", ("mainecoons",)),
    "tucked": Category("Tucked in🦢", ("tuckedinkitties",)),
}
KEYBOARD_ROWS = (
    ("generic", "belly"),
    ("loaf", "curled"),
    ("black", "siamese"),
    ("bengal", "mainecoon"),
    ("eyes", "tucked"),
    ("random",),
)
# Belly has twice the chance of any other category, as in the original bot.
RANDOM_CHOICES = (*CATEGORIES, "belly")
DAILY_SUBREDDITS = (
    "cats", "calicokittys", "catpics", "catloaf", "cattoeyes", "catswhosqueak",
    "curledfeetsies", "bengalcats", "blackcats", "mainecoons", "tuckedinkitties", "Siamesecats",
)


def send_photo(bot, chat_id, url, *, daily=False):
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    with BytesIO(response.content) as data:
        image = InputFile(data, file_name=f"reddit-cat{photo_suffix(url)}")
        if daily:
            bot.send_message(chat_id, "Daily dose of cats")
        bot.send_photo(chat_id, image)


def register_handlers(bot, reddit, users):
    button_labels = {command: category.label for command, category in CATEGORIES.items()}
    button_labels["random"] = "Random category🔄"

    def handle_start(message):
        bot.reply_to(
            message,
            "Hello and welcome to Random Cat Bot (meow)! Choose between different categories "
            "with commands (such as /belly, /loaf, /random) and get random pics of cats!",
        )
        users.save_user(message.from_user.id, message.chat.id)
        keyboard = ReplyKeyboardMarkup(resize_keyboard=True)
        for row in KEYBOARD_ROWS:
            keyboard.row(*(KeyboardButton(text=button_labels[command]) for command in row))
        bot.send_message(message.chat.id, "You can also choose with buttons", reply_markup=keyboard)

    def send_category(message, command):
        if command == "random":
            command = random.choice(RANDOM_CHOICES)
            bot.reply_to(message, f"{command.capitalize()}!")
        urls = recent_photo_urls(reddit, CATEGORIES[command].subreddits)
        if not urls:
            bot.reply_to(
                message, f"No photos from the last {PHOTO_MAX_AGE_DAYS} days in this category."
            )
            return
        send_photo(bot, message.chat.id, random.choice(urls))

    def handle_command(message, command):
        users.save_user(message.from_user.id, message.chat.id)
        send_category(message, command)

    def handle_text(message):
        users.save_user(message.from_user.id, message.chat.id)
        for command, label in button_labels.items():
            if label in message.text:
                send_category(message, command)
                return
        bot.reply_to(message, "Something is wrong! Try using command from the bot menu")

    bot.register_message_handler(handle_start, commands=["start"])
    for command in button_labels:
        bot.register_message_handler(partial(handle_command, command=command), commands=[command])
    bot.register_message_handler(handle_text, content_types=["text"])


def daily_dose_of_cats(bot, reddit, users):
    chat_ids = users.list_chat_ids()
    if not chat_ids:
        return

    urls = recent_photo_urls(reddit, DAILY_SUBREDDITS)
    if not urls:
        return

    for chat_id in chat_ids:
        try:
            send_photo(bot, chat_id, random.choice(urls), daily=True)
        except Exception:
            logger.exception("Could not deliver a daily cat photo")
        sleep(5)


def main():
    logging.basicConfig(level=logging.INFO)
    bot = telebot.TeleBot(os.environ["BOT_API"])
    reddit = praw.Reddit(
        client_id=os.environ["CLIENT_ID"],
        client_secret=os.environ["SECRET"],
        user_agent="telegram:RandomCatBot:v.1.0.0 (by u/CommanderCRM)",
    )

    users = UserStore()
    users.initialize()
    register_handlers(bot, reddit, users)

    scheduler = BackgroundScheduler(timezone="Europe/Moscow")
    scheduler.add_job(daily_dose_of_cats, "cron", hour=5, args=(bot, reddit, users))
    scheduler.start()
    try:
        bot.infinity_polling()
    finally:
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    main()
