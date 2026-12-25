# -*- coding: utf-8 -*-
"""Lightweight in-memory online-user counter and background menu refresher."""

import threading
import time

import config

_lock = threading.RLock()
_active_users = {}
_menu_messages = {}
_refresh_callback = None
_worker_started = False
_stop_event = threading.Event()
_last_online_count = None


def setup(refresh_callback):
    global _refresh_callback
    _refresh_callback = refresh_callback


def _positive_seconds(name, default):
    try:
        value = float(getattr(config, name, default))
        return value if value > 0 else float(default)
    except (TypeError, ValueError):
        return float(default)


def mark_activity(update):
    """Record a private user's message or button click in memory only."""
    user = None
    chat = None
    if isinstance(update, dict):
        message = update.get("message")
        callback = update.get("callback_query")
        if isinstance(message, dict):
            user = message.get("from")
            chat = message.get("chat")
        elif isinstance(callback, dict):
            user = callback.get("from")
            callback_message = callback.get("message")
            if isinstance(callback_message, dict):
                chat = callback_message.get("chat")

    if not isinstance(user, dict) or not isinstance(chat, dict):
        return
    if chat.get("type") != "private":
        return

    user_id = user.get("id")
    if user_id is None:
        return

    with _lock:
        _active_users[user_id] = time.monotonic()


def get_online_count():
    now = time.monotonic()
    timeout = _positive_seconds("ONLINE_ACTIVITY_TIMEOUT", 120)

    with _lock:
        expired = [
            user_id for user_id, last_seen in _active_users.items()
            if now - last_seen >= timeout
        ]
        for user_id in expired:
            _active_users.pop(user_id, None)

        return len(_active_users)


def register_menu(user_id, chat_id, message_id):
    if user_id is None or chat_id is None or message_id is None:
        return
    with _lock:
        _menu_messages[user_id] = (chat_id, message_id)


def remove_menu(user_id):
    with _lock:
        _menu_messages.pop(user_id, None)


def _refresh_loop():
    global _last_online_count

    while not _stop_event.is_set():
        interval = _positive_seconds("ONLINE_REFRESH_INTERVAL", 30)
        if _stop_event.wait(interval):
            break

        online_count = get_online_count()
        with _lock:
            if online_count == _last_online_count:
                continue
            _last_online_count = online_count
            menus = list(_menu_messages.items())

        callback = _refresh_callback
        if callback is None:
            continue

        for user_id, (chat_id, message_id) in menus:
            if _stop_event.is_set():
                break
            try:
                if not callback(chat_id, message_id, user_id, online_count):
                    remove_menu(user_id)
            except Exception as error:
                print(f"Online Menu Refresh Error [{user_id}]: {error}")


def start_worker():
    global _worker_started, _last_online_count

    with _lock:
        if _worker_started:
            return
        _worker_started = True
        _last_online_count = get_online_count()

    thread = threading.Thread(
        target=_refresh_loop,
        name="OnlineMenuRefresher",
        daemon=True
    )
    thread.start()
