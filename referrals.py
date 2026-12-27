# -*- coding: utf-8 -*-
"""Referral links and one-time country-selection rewards for World War."""
import config
import database
import settings

send_message = None
edit_message = None
get_bot_username = None


def setup(send_message_function, edit_message_function, username_function=None):
    global send_message, edit_message, get_bot_username
    send_message = send_message_function
    edit_message = edit_message_function
    get_bot_username = username_function


def _keyboard():
    return {
        "inline_keyboard": [[
            {"text": "🎁 دعوت دوستان", "callback_data": "referral_open"}
        ]]
    }


def show_invite_page(chat_id, message_id, user_id):
    username = ""
    if get_bot_username is not None:
        try:
            username = get_bot_username() or ""
        except Exception as error:
            print(f"Referral Username Error: {error}")
    username = str(username or getattr(config, "BOT_USERNAME", "")).strip().lstrip("@")

    stats = database.get_referral_stats(user_id)
    if username:
        invite_link = f"https://ble.ir/{username}?start=ref_{user_id}"
        link_text = f"🔗 لینک اختصاصی دعوت شما:\n{invite_link}"
    else:
        link_text = "⚠️ نام کاربری ربات دریافت نشد؛ کمی بعد دوباره تلاش کن."

    text = (
        "🎁 دعوت دوستان و دریافت جایزه\n\n"
        "لینک اختصاصی زیر را برای دوستانت بفرست.\n"
        "وقتی دوستت برای اولین بار از طریق لینک وارد شود، پیام اطلاع‌رسانی می‌گیری.\n"
        "پس از انتخاب موفق کشور توسط او، پاداش هر دوی شما واریز می‌شود.\n\n"
        f"{link_text}\n\n"
        f"👥 دعوت‌های موفق: {stats['successful']:,}\n"
        f"⏳ در انتظار انتخاب کشور: {stats['pending']:,}\n"
        f"💰 مجموع پاداش دریافتی شما: {stats['earned']:,}"
    )
    keyboard_rows = []
    if username:
        keyboard_rows.append([
            {
                "text": "📋 کپی کردن لینک دعوت",
                "copy_text": {"text": invite_link}
            }
        ])
    keyboard_rows.append([
        {"text": "🔙 منوی اصلی", "callback_data": "back_main_menu"}
    ])
    keyboard = {"inline_keyboard": keyboard_rows}
    if edit_message is not None:
        edit_message(chat_id, message_id, text, keyboard)
    else:
        send_message(chat_id, text, keyboard)


def notify_inviter_joined(invitee_id):
    inviter_id = database.mark_referral_notified(invitee_id)
    if inviter_id is None or send_message is None:
        return False
    send_message(
        inviter_id,
        "👥 یک کاربر از طرف شما وارد ربات شد!\n\n"
        "از کاربر واردشده بخواهید تا کشور خود را انتخاب کند "
        "تا هم او پاداشش را بگیرد و هم شما پاداشتان را دریافت کنید.\n\n"
        "⚠️ توجه داشته باشید پاداش شما فقط پس از انتخاب کشور "
        "توسط کاربر دعوت‌شده واریز می‌شود.",
        _keyboard()
    )
    return True


def reward_after_country_selection(invitee_id):
    if send_message is None:
        return False
    inviter_amount = settings.get("referral_inviter_reward")
    invitee_amount = settings.get("referral_invitee_reward")
    reward = database.complete_referral(
        invitee_id,
        inviter_amount,
        invitee_amount
    )
    if reward is None:
        return False

    inviter_id = reward["inviter_id"]
    invitee_amount = reward["invitee_amount"]
    inviter_amount = reward["inviter_amount"]

    send_message(
        inviter_id,
        "🎉 کاربری که از طریق لینک شما وارد ربات شده بود، کشورش را انتخاب کرد!\n\n"
        f"💰 مبلغ {inviter_amount:,} پول بازی به کشور شما اضافه شد.\n\n"
        "برای دعوت دوستان بیشتر و گرفتن جوایز بیشتر، روی دکمه زیر بزنید.",
        _keyboard()
    )
    send_message(
        invitee_id,
        "🎉 به دلیل اینکه از طریق لینک دعوت دوستت وارد شدی، "
        f"مبلغ {invitee_amount:,} پول بازی به کشورت اضافه شد!\n\n"
        "برای دعوت دوستان و گرفتن پاداش، روی دکمه زیر بزن.",
        _keyboard()
    )
    return True
