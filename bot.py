import requests
import time

import config
from config import BOT_TOKEN, API_URL
import database

BASE_URL = API_URL

SESSION = requests.Session()
SESSION.headers.update({
    "Content-Type": "application/json"
})


JOIN_CACHE = {}
JOIN_CACHE_TTL = 60


def is_join_cached(user_id):
    cached_time = JOIN_CACHE.get(user_id)

    if cached_time is None:
        return False

    if time.monotonic() - cached_time < JOIN_CACHE_TTL:
        return True

    JOIN_CACHE.pop(user_id, None)

    return False


def cache_join(user_id):
    JOIN_CACHE[user_id] = time.monotonic()


def clear_join_cache(user_id):
    JOIN_CACHE.pop(user_id, None)


def api_request(method, data=None):

    url = f"{BASE_URL}/{method}"

    try:

        response = SESSION.post(
            url,
            json=data or {},
            timeout=(5, 35)
        )

        response.raise_for_status()

        return response.json()

    except requests.RequestException as error:

        print(f"API Error [{method}]: {error}")

        return None

    except ValueError:

        print(f"API JSON Error [{method}]")

        return None


def answer_callback(callback_id, text=None, show_alert=False):

    if not callback_id:
        return None

    data = {
        "callback_query_id": callback_id
    }

    if text:
        data["text"] = text

    if show_alert:
        data["show_alert"] = True

    return api_request(
        "answerCallbackQuery",
        data
    )


def get_updates(offset=None):

    data = {
        "timeout": 25,
        "limit": 100,
        "allowed_updates": [
            "message",
            "callback_query"
        ]
    }

    if offset is not None:
        data["offset"] = offset

    return api_request(
        "getUpdates",
        data
    )


def send_message(
    chat_id,
    text,
    reply_markup=None,
    reply_to_message_id=None
):

    data = {
        "chat_id": chat_id,
        "text": text
    }

    if reply_markup is not None:
        data["reply_markup"] = reply_markup

    if reply_to_message_id is not None:
        data["reply_to_message_id"] = reply_to_message_id

    return api_request(
        "sendMessage",
        data
    )


def edit_message(
    chat_id,
    message_id,
    text,
    reply_markup=None
):

    # اصلاح \n های متنی که به‌صورت بک‌اسلش و n وارد تابع شده‌اند
    if isinstance(text, str):
        text = text.replace("\\n", "\n")

    data = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text
    }

    if reply_markup is not None:

        if isinstance(reply_markup, list):

            data["reply_markup"] = {
                "inline_keyboard": reply_markup
            }

        else:

            data["reply_markup"] = reply_markup

    return api_request(
        "editMessageText",
        data
    )

def send_photo(
    chat_id,
    photo,
    caption=None,
    reply_markup=None
):
    data = {
        "chat_id": chat_id,
        "photo": photo
    }

    if caption is not None:
        data["caption"] = caption

    if reply_markup is not None:
        data["reply_markup"] = reply_markup

    return api_request("sendPhoto", data)


def edit_message_caption(
    chat_id,
    message_id,
    caption,
    reply_markup=None
):
    data = {
        "chat_id": chat_id,
        "message_id": message_id,
        "caption": caption
    }

    if reply_markup is not None:
        data["reply_markup"] = reply_markup

    return api_request("editMessageCaption", data)


# =========================================================
# Modules
# =========================================================

modules = []


def register_module(module):

    if module not in modules:
        modules.append(module)

    print(
        f"Module loaded: {module.__name__}"
    )


# =========================================================
# Start
# =========================================================

import military
import start

start.setup(
    send_message,
    edit_message,
    military.calculate_defense_power
)

register_module(start)


# =========================================================
# Referral Rewards
# =========================================================

import referrals


def get_bot_username():
    result = api_request("getMe")
    if result and result.get("ok"):
        username = (result.get("result") or {}).get("username")
        if username:
            return username
    return getattr(config, "BOT_USERNAME", "")


referrals.setup(
    send_message,
    edit_message,
    get_bot_username
)


# =========================================================
# Reports
# =========================================================

import reports

reports.setup(
    send_message
)


# =========================================================
# Shop
# =========================================================

import shop

shop.setup(
    send_message,
    edit_message
)

register_module(shop)


# =========================================================
# Paid Shop
# =========================================================

import paid_shop

paid_shop.setup(
    send_message,
    edit_message,
    api_request
)

register_module(paid_shop)


# =========================================================
# Export / Import
# =========================================================

import export_import

export_import.setup(
    send_message,
    edit_message,
    shop.find_item
)

register_module(export_import)


# =========================================================
# Attack
# =========================================================

import attack

attack.setup(
    send_message,
    edit_message,
    start.show_main_menu
)

register_module(attack)


# =========================================================
# Statement
# =========================================================

import statement

statement.setup(
    send_message,
    edit_message,
    send_photo,
    edit_message_caption
)

register_module(statement)


# =========================================================
# Country Admin
# =========================================================

import country_admin

country_admin.setup(
    send_message,
    edit_message
)

register_module(country_admin)


# =========================================================
# Admin Panel
# =========================================================

import admin_panel
import settings
import online_users
import maintenance

online_users.setup(start.refresh_main_menu)

admin_panel.setup(
    send_message,
    edit_message
)


# =========================================================
# Broadcast
# =========================================================

import broadcast

broadcast.setup(
    send_message,
    edit_message
)


# =========================================================
# Join Required
# =========================================================

import join_required

join_required.setup(
    send_message,
    edit_message,
    api_request
)

register_module(join_required)


# =========================================================
# Mine Income
# =========================================================

import mine_income

mine_income.setup(
    send_message
)

register_module(mine_income)


# =========================================================
# Alliance
# =========================================================

import alliance

def delete_message(chat_id, message_id):
    return api_request("deleteMessage", {
        "chat_id": chat_id,
        "message_id": message_id
    })


alliance.setup(
    send_message,
    edit_message,
    send_photo,
    delete_message
)

register_module(alliance)


# =========================================================
# International Companies
# =========================================================

import companies

companies.setup(
    send_message,
    edit_message
)

register_module(companies)


# =========================================================
# Database
# =========================================================

database.init_db()


# =========================================================
# Database Backup
# =========================================================

import backup

backup.setup(
    send_message
)

register_module(backup)


# =========================================================
# ذخیره اطلاعات کاربر
# =========================================================

def save_user_info(update):

    if "message" in update:
        user = update["message"].get("from") or {}
    elif "callback_query" in update:
        user = update["callback_query"].get("from") or {}
    else:
        return

    user_id = user.get("id")
    if user_id is None:
        return

    username = user.get("username")
    if username:
        username = username.strip()

    referrer_id = None
    if "message" in update:
        start_text = (update["message"].get("text") or "").strip().split()
        if len(start_text) > 1 and start_text[0].split("@")[0] == "/start":
            payload = start_text[1]
            if payload.startswith("ref_") and payload[4:].isdigit():
                referrer_id = int(payload[4:])

    database.touch_user(
        user_id,
        username,
        referrer_id
    )


# =========================================================
# بررسی بن بودن کاربر
# =========================================================

def check_user_banned(update):

    if "message" in update:
        message = update["message"]
        chat = message.get("chat") or {}
        user = message.get("from") or {}
        chat_id = chat.get("id")
        user_id = user.get("id")

        if chat.get("type") != "private":
            return True

    elif "callback_query" in update:
        callback = update["callback_query"]
        user = callback.get("from") or {}
        message = callback.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        user_id = user.get("id")

        if chat and chat.get("type") != "private":
            return True

    else:
        return True

    if user_id is None:
        return True

    ban_info = database.get_ban_info(user_id)
    if ban_info is None:
        return True

    reason = ban_info.get("reason") or "دلیلی ثبت نشده است."
    notice = (
        "🚫 شما از بازی بن شده‌اید.\n\n"
        "❌ دسترسی شما به بازی مسدود شده است.\n\n"
        f"📄 دلیل بن:\n{reason}"
    )

    if "callback_query" in update:
        answer_callback(
            update["callback_query"].get("id"),
            "🚫 دسترسی شما به بازی مسدود است.",
            True
        )
    elif chat_id is not None:
        send_message(chat_id, notice)

    return False


# =========================================================
# Join Required Check
# =========================================================

def check_join_required(update):

    if not settings.is_enabled("join_required_enabled"):
        return True

    if "message" in update:

        message = update["message"]

        chat = message.get(
            "chat",
            {}
        )

        user = message.get(
            "from",
            {}
        )

        chat_id = chat.get("id")
        user_id = user.get("id")

        text = message.get(
            "text",
            ""
        ).strip()

        chat_type = chat.get("type")

        if chat_type != "private":
            return True

        start_parts = text.strip().split(maxsplit=1)
        if start_parts and start_parts[0].split("@")[0] == "/start":

            clear_join_cache(
                user_id
            )

            allowed = join_required.handle_start(
                chat_id,
                user_id
            )

            if allowed:
                cache_join(
                    user_id
                )

            return allowed

        if is_join_cached(user_id):
            return True

        if not join_required.is_user_joined(
            user_id
        ):

            join_required.send_join_required(
                chat_id
            )

            return False

        cache_join(
            user_id
        )

        return True


    if "callback_query" in update:

        callback = update["callback_query"]

        callback_id = callback.get("id")

        user = callback.get(
            "from",
            {}
        )

        user_id = user.get("id")

        message = callback.get("message")

        answer_callback(
            callback_id
        )

        if message is None:
            return False

        chat = message.get(
            "chat",
            {}
        )

        chat_id = chat.get("id")

        chat_type = chat.get("type")

        if chat_type != "private":
            return True

        if is_join_cached(user_id):
            return True

        if not join_required.is_user_joined(
            user_id
        ):

            join_required.send_join_required(
                chat_id
            )

            return False

        cache_join(user_id)

        return True

    return True


# =========================================================
# Run Bot
# =========================================================

def run_bot():

    print("================================")
    print("World War Bot")
    print("Bot is starting...")
    print("================================")

    online_users.start_worker()

    offset = None

    while True:

        try:

            result = get_updates(
                offset
            )

            try:

                mine_income.check_payout()

            except Exception as error:

                print(
                    f"Mine Income Error: {error}"
                )


            if not result:
                time.sleep(1)
                continue


            if not result.get("ok"):

                print(
                    "API Error:",
                    result
                )

                time.sleep(1)

                continue


            updates = result.get(
                "result",
                []
            )


            if not updates:
                continue


            for update in updates:

                offset = (
                    update["update_id"] + 1
                )


                try:

                    # =============================================
                    # ذخیره اطلاعات کاربر
                    # =============================================

                    save_user_info(
                        update
                    )

                    # =============================================
                    # بررسی بن بودن
                    # فقط برای /start
                    # =============================================

                    if not check_user_banned(
                        update
                    ):
                        continue

                    # =============================================
                    # بررسی عضویت
                    # =============================================

                    allowed = check_join_required(
                        update
                    )

                    if not allowed:
                        continue

                    # فعالیت پیام یا کلیک در حافظه ثبت می‌شود؛ بدون کوئری دیتابیس.
                    online_users.mark_activity(update)

                except Exception as error:

                    print(
                        f"Join Required Error: {error}"
                    )

                    continue


                # =================================================
                # فقط پیوی
                # =================================================

                if "message" in update:

                    chat_type = (
                        update["message"]
                        .get("chat", {})
                        .get("type")
                    )

                    if chat_type != "private":
                        continue


                if "callback_query" in update:

                    callback_message = (
                        update["callback_query"]
                        .get("message")
                    )

                    if callback_message is not None:

                        chat_type = (
                            callback_message
                            .get("chat", {})
                            .get("type")
                        )

                        if chat_type != "private":
                            continue


                # =================================================
                # مدیریت نمایش منوی آنلاین
                # با خروج از منوی اصلی، پیام دیگر در فهرست رفرش نیست.
                # =================================================

                if "callback_query" in update:
                    callback = update["callback_query"]
                    callback_data = callback.get("data") or ""
                    if callback_data != "back_main_menu":
                        callback_user_id = (callback.get("from") or {}).get("id")
                        if callback_user_id is not None:
                            online_users.remove_menu(callback_user_id)

                # =================================================
                # Admin Panel
                # =================================================

                if "callback_query" in update:

                    callback = update["callback_query"]

                    callback_data = callback.get(
                        "data",
                        ""
                    )

                    admin_callbacks = [
                        "admin_panel",
                        "admin_stats",
                        "admin_broadcast",
                        "admin_users",
                        "admin_banned",
                        "admin_admins",
                        "admin_settings",
                        "back_admin_panel",

                        # Broadcast
                        "broadcast_send",
                        "broadcast_cancel"
                    ]

                    if callback_data in admin_callbacks or callback_data.startswith("settings_"):

                        message = callback.get(
                            "message"
                        )

                        if message is not None:

                            chat_id = message.get(
                                "chat",
                                {}
                            ).get("id")

                            message_id = message.get(
                                "message_id"
                            )

                            admin_panel.handle_callback(
                                chat_id,
                                message_id,
                                callback_data
                            )

                        continue


                # =================================================
                # بررسی تعمیرات؛ فقط اعضا محدود می‌شوند
                # =================================================
                if maintenance.block_update(update, send_message, answer_callback):
                    continue


                # =================================================
                # Broadcast Message
                # =================================================

                if "message" in update:

                    message = update["message"]

                    user = message.get(
                        "from",
                        {}
                    )

                    chat = message.get(
                        "chat",
                        {}
                    )

                    chat_id = chat.get("id")
                    user_id = user.get("id")

                    if user_id is not None:

                        if admin_panel.handle_message(user_id, message):
                            continue

                        if broadcast.handle_message(
                            user_id,
                            message
                        ):
                            continue


                # =================================================
                # Main menu navigation is handled only by start.py.
                # Avoid the duplicate handling in shop.py.
                # =================================================

                if "callback_query" in update:
                    callback_data = (
                        update["callback_query"].get("data") or ""
                    )
                    if callback_data == "back_main_menu":
                        start.handle_update(update)
                        continue

                # =================================================
                # Send update to modules
                # =================================================

                for module in modules:

                    try:

                        module.handle_update(
                            update
                        )

                    except Exception as error:

                        print(
                            f"Error in "
                            f"{module.__name__}: "
                            f"{error}"
                        )


        except KeyboardInterrupt:

            print(
                "\nBot stopped."
            )

            break


        except Exception as error:

            print(
                f"Main Error: {error}"
            )

            time.sleep(1)


# =========================================================
# Main
# =========================================================

if __name__ == "__main__":
    run_bot()
