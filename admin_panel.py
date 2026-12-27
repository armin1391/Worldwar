import config
import database
import broadcast
import country_admin
import settings


send_message = None
edit_message = None
settings_pending = {}


# ==============================
# اتصال به bot.py
# ==============================

def setup(send_message_function, edit_message_function):
    global send_message
    global edit_message

    send_message = send_message_function
    edit_message = edit_message_function

    broadcast.setup(
        send_message_function,
        edit_message_function
    )


# ==============================
# بررسی ادمین بودن
# ==============================

def is_admin(user_id):
    return user_id in getattr(config, "ADMINS", [])


# ==============================
# نمایش پنل مدیریت
# ==============================

def show_admin_panel(chat_id, message_id):
    if not is_admin(chat_id):
        return

    text = (
        "⚙️ پنل مدیریت\n\n"
        "یکی از گزینه‌های زیر را انتخاب کنید:"
    )

    keyboard = [
        [
            {
                "text": "📊 آمار ربات",
                "callback_data": "admin_stats"
            }
        ],
        [
            {
                "text": "📢 پیام همگانی",
                "callback_data": "admin_broadcast"
            }
        ],
        [
            {
                "text": "👥 کاربران ربات",
                "callback_data": "admin_users"
            }
        ],
        [
            {
                "text": "🚷 کاربران بن شده",
                "callback_data": "admin_banned"
            }
        ],
        [
            {
                "text": "👑 مدیریت ادمین‌ها",
                "callback_data": "admin_admins"
            }
        ],
        [
            {
                "text": "⚙️ تنظیمات ربات",
                "callback_data": "admin_settings"
            }
        ],
        [
            {
                "text": "🔙 برگشت",
                "callback_data": "back_main_menu"
            }
        ]
    ]

    edit_message(
        chat_id,
        message_id,
        text,
        keyboard
    )


# ==============================
# نمایش آمار ربات
# ==============================

def show_admin_stats(chat_id, message_id):
    if not is_admin(chat_id):
        return

    stats = database.get_bot_stats()

    text = (
        "📊 آمار ربات\n\n"

        "👥 کاربران\n"
        f"├ کل کاربران: {stats['total_users']:,}\n"
        f"├ امروز: {stats['users_today']:,}\n"
        f"├ ۷ روز اخیر: {stats['users_7_days']:,}\n"
        f"└ ۳۰ روز اخیر: {stats['users_30_days']:,}\n\n"

        "🎁 کاربران دعوت‌شده\n"
        f"├ کاربران دعوت‌شده امروز: {stats['referred_users_today']:,}\n"
        f"├ کاربران دعوت‌شده کل: {stats['referred_users_total']:,}\n"
        f"└ کاربران دعوت‌شده این ماه: {stats['referred_users_month']:,}\n\n"

        "🌍 کشورها\n"
        f"├ کشورهای انتخاب‌شده: {stats['selected_countries']:,}\n"
        f"├ بدون کشور: {stats['users_without_country']:,}\n"
        f"└ انتخاب کشور در ۲۴ ساعت اخیر: "
        f"{stats['countries_selected_24h']:,}\n\n"

        "📈 وضعیت کاربران\n"
        f"├ دارای کشور: {stats['selected_countries']:,}\n"
        f"└ بدون کشور: {stats['users_without_country']:,}\n\n"

        "👤 کاربران فعال\n"
        f"├ امروز: {stats['active_today']:,}\n"
        f"└ ۷ روز گذشته: {stats['active_7_days']:,}\n\n"

        "🕐 آخرین بروزرسانی:\n"
        "همین الان"
    )

    keyboard = [
        [
            {
                "text": "🔙 برگشت",
                "callback_data": "back_admin_panel"
            }
        ]
    ]

    edit_message(
        chat_id,
        message_id,
        text,
        keyboard
    )


# ==============================
# پیام همگانی
# ==============================

def show_admin_broadcast(chat_id, message_id):
    if not is_admin(chat_id):
        return

    text = (
        "📢 پیام همگانی\n\n"
        "این بخش برای ارسال پیام به کاربران ربات است."
    )

    keyboard = [
        [
            {
                "text": "🔙 برگشت",
                "callback_data": "back_admin_panel"
            }
        ]
    ]

    edit_message(
        chat_id,
        message_id,
        text,
        keyboard
    )


# ==============================
# کاربران ربات
# ==============================

def show_admin_users(chat_id, message_id):
    if not is_admin(chat_id):
        return

    stats = database.get_bot_stats()

    text = (
        "👥 کاربران ربات\n\n"
        f"کل کاربران: {stats['total_users']:,}\n"
        f"دارای کشور: {stats['selected_countries']:,}\n"
        f"بدون کشور: {stats['users_without_country']:,}\n\n"
        "برای مدیریت کاربران از بخش‌های مربوطه استفاده کنید."
    )

    keyboard = [
        [
            {
                "text": "🔙 برگشت",
                "callback_data": "back_admin_panel"
            }
        ]
    ]

    edit_message(
        chat_id,
        message_id,
        text,
        keyboard
    )


# ==============================
# کاربران بن شده
# ==============================

def show_admin_banned(chat_id, message_id):
    if not is_admin(chat_id):
        return

    # استفاده از همان سیستم کاربران بن شده در country_admin
    country_admin.show_banned_users(
        chat_id,
        message_id
    )


# ==============================
# مدیریت ادمین‌ها
# ==============================

def show_admin_admins(chat_id, message_id):
    if not is_admin(chat_id):
        return

    admins = getattr(config, "ADMINS", [])

    text = (
        "👑 مدیریت ادمین‌ها\n\n"
        f"تعداد ادمین‌ها: {len(admins)}\n\n"
        "ادمین‌های فعلی:\n"
    )

    for admin_id in admins:
        text += f"• {admin_id}\n"

    keyboard = [
        [
            {
                "text": "🔙 برگشت",
                "callback_data": "back_admin_panel"
            }
        ]
    ]

    edit_message(
        chat_id,
        message_id,
        text,
        keyboard
    )


# ==============================
# تنظیمات ربات
# ==============================

SETTINGS_CATEGORIES = {
    "combat": ("⚔️ تنظیمات جنگ", ["war_enabled", "new_country_protection_enabled", "attack_enabled", "attack_cooldown_minutes", "new_country_protection_hours"]),
    "trade": ("📦 تنظیمات تجارت", ["trade_enabled", "export_enabled", "import_enabled"]),
    "statement": ("📢 تنظیمات بیانیه", ["statement_enabled", "statement_auto_approve"]),
    "world": ("🌍 امکانات جهان بازی", ["companies_enabled", "alliances_enabled", "mine_income_enabled", "reports_enabled", "mine_payout_hour", "mine_payout_minute"]),
    "alliance": ("🤝 تنظیمات اتحاد", ["alliance_member_protection_enabled", "alliance_leader_protection_enabled"]),
    "general": ("🔧 تنظیمات عمومی", ["join_required_enabled"]),
    "referral": ("🎁 پاداش دعوت دوستان", ["referral_inviter_reward", "referral_invitee_reward"]),
    "maintenance": ("🛠 تعمیرات", [
        "maintenance_country_enabled",
        "maintenance_arms_market_enabled",
        "maintenance_paid_shop_enabled",
        "maintenance_companies_enabled",
        "maintenance_trade_enabled",
        "maintenance_alliance_enabled",
        "maintenance_statement_enabled",
        "maintenance_war_rules_enabled",
        "maintenance_attack_enabled",
    ])
}

def _setting_label(key):
    return settings.TOGGLES[key] if key in settings.TOGGLES else settings.NUMERIC[key][0]

def _setting_value_text(key):
    value = settings.get(key)
    if key in settings.TOGGLES:
        return "روشن ✅" if value else "خاموش ⛔"
    if key in ("mine_payout_hour", "mine_payout_minute"):
        return f"{value:02d}"
    return f"{value:,}"

def show_attack_protection_settings(chat_id, message_id):
    if not is_admin(chat_id):
        return
    protected = settings.get_protected_attack_users()
    lines = ["🛡️ محافظت اختصاصی کشورها", "", f"تعداد کاربران: {len(protected)}", ""]
    keyboard = [[{"text": "➕ افزودن کاربر", "callback_data": "settings_attack_protection_add"}]]
    for protected_id, custom_message in sorted(protected.items()):
        preview = custom_message.replace("\\n", " ")[:45]
        lines.append(f"👤 {protected_id}\n💬 {preview}")
        keyboard.append([
            {"text": f"✏️ پیام {protected_id}", "callback_data": f"settings_attack_protection_edit_{protected_id}"},
            {"text": f"🗑 حذف {protected_id}", "callback_data": f"settings_attack_protection_delete_{protected_id}"}
        ])
    keyboard.append([{"text": "🔙 برگشت به تنظیمات جنگ", "callback_data": "settings_cat_combat"}])
    edit_message(chat_id, message_id, "\\n".join(lines), keyboard)

def show_admin_settings(chat_id, message_id):
    if not is_admin(chat_id):
        return
    text = (
        "⚙️ تنظیمات کامل ربات\n\n"
        "امکانات و زمان‌بندی‌های بازی را از بخش‌های زیر مدیریت کن.\n"
        "تغییرات ذخیره می‌شوند و بدون ری‌استارت اعمال خواهند شد."
    )
    keyboard = [[{"text": title, "callback_data": "settings_cat_" + key}]
                for key, (title, _) in SETTINGS_CATEGORIES.items()]
    keyboard.append([{"text": "🔙 برگشت", "callback_data": "back_admin_panel"}])
    edit_message(chat_id, message_id, text, keyboard)

def show_settings_category(chat_id, message_id, category):
    if not is_admin(chat_id) or category not in SETTINGS_CATEGORIES:
        return
    title, keys = SETTINGS_CATEGORIES[category]
    lines = [title, "", "وضعیت فعلی تنظیمات:"]
    keyboard = []
    for key in keys:
        label = _setting_label(key)
        value = _setting_value_text(key)
        lines.append(f"• {label}: {value}")
        if key in settings.TOGGLES:
            enabled = settings.get(key)
            action = "خاموش کردن" if enabled else "روشن کردن"
            keyboard.append([{"text": f"{'🟢' if enabled else '🔴'} {action} {label}", "callback_data": "settings_toggle_" + key}])
        else:
            keyboard.append([{"text": f"✏️ تغییر {label}", "callback_data": "settings_edit_" + key}])
    if category == "combat":
        keyboard.append([{"text": "🛡️ محافظت اختصاصی کشورها", "callback_data": "settings_attack_protection"}])
    keyboard.append([{"text": "🔙 برگشت به تنظیمات", "callback_data": "settings_home"}])
    edit_message(chat_id, message_id, "\n".join(lines), keyboard)

def handle_settings_message(user_id, message):
    pending = settings_pending.get(user_id)
    if pending and pending.get("kind") in ("protected_add_id", "protected_add_message", "protected_edit_message"):
        if not is_admin(user_id):
            settings_pending.pop(user_id, None)
            return False
        raw = (message.get("text") or "").strip()
        kind = pending["kind"]
        if kind == "protected_add_id":
            try:
                target_id = int(raw)
                if target_id <= 0:
                    raise ValueError
            except ValueError:
                send_message(user_id, "❌ شناسه نامعتبر است. فقط عدد مثبت بفرست.")
                return True
            settings_pending[user_id] = {"kind": "protected_add_message", "target_id": target_id}
            send_message(user_id, f"💬 پیام اختصاصی برای کاربر {target_id} را بفرست.")
            return True
        target_id = int(pending["target_id"])
        try:
            settings.set_protected_attack_user(target_id, raw)
        except ValueError:
            send_message(user_id, "❌ پیام نمی‌تواند خالی باشد. دوباره بفرست.")
            return True
        settings_pending.pop(user_id, None)
        send_message(user_id, f"✅ محافظت اختصاصی برای کاربر {target_id} ذخیره شد.")
        return True

    pending = settings_pending.get(user_id)
    if not pending:
        return False
    if not is_admin(user_id):
        settings_pending.pop(user_id, None)
        return False
    key = pending["key"]
    raw = (message.get("text") or "").strip().replace(",", "").replace("٬", "")
    try:
        if not raw.isdigit():
            raise ValueError
        value = settings.set_value(key, int(raw))
    except (ValueError, KeyError):
        label, minimum, maximum = settings.NUMERIC[key]
        send_message(user_id, f"❌ مقدار نامعتبر است.\n\n{label} باید عددی بین {minimum:,} و {maximum:,} باشد.\nدوباره مقدار را بفرست یا /cancel بزن.")
        return True
    settings_pending.pop(user_id, None)
    send_message(user_id, f"✅ {settings.NUMERIC[key][0]} با موفقیت روی {value:,} تنظیم شد.")
    return True

def handle_settings_callback(chat_id, message_id, callback_data):
    if not is_admin(chat_id):
        return False
    if callback_data == "settings_attack_protection":
        settings_pending.pop(chat_id, None)
        show_attack_protection_settings(chat_id, message_id)
        return True
    if callback_data == "settings_attack_protection_add":
        settings_pending[chat_id] = {"kind": "protected_add_id"}
        send_message(chat_id, "🆔 شناسه عددی کاربر موردنظر را بفرست.\\nبرای لغو /cancel را بزن.")
        return True
    if callback_data.startswith("settings_attack_protection_edit_"):
        try:
            target_id = int(callback_data.rsplit("_", 1)[1])
        except ValueError:
            return True
        settings_pending[chat_id] = {"kind": "protected_edit_message", "target_id": target_id}
        send_message(chat_id, f"💬 پیام جدید برای کاربر {target_id} را بفرست.")
        return True
    if callback_data.startswith("settings_attack_protection_delete_"):
        try:
            target_id = int(callback_data.rsplit("_", 1)[1])
            settings.remove_protected_attack_user(target_id)
        except (ValueError, TypeError):
            pass
        show_attack_protection_settings(chat_id, message_id)
        return True
    if callback_data == "settings_home":
        settings_pending.pop(chat_id, None)
        show_admin_settings(chat_id, message_id)
        return True
    if callback_data.startswith("settings_cat_"):
        settings_pending.pop(chat_id, None)
        show_settings_category(chat_id, message_id, callback_data[len("settings_cat_"):])
        return True
    if callback_data.startswith("settings_toggle_"):
        settings_pending.pop(chat_id, None)
        key = callback_data[len("settings_toggle_"):]
        if key not in settings.TOGGLES:
            return True
        settings.set_value(key, not settings.get(key))
        category = next((name for name, (_, keys) in SETTINGS_CATEGORIES.items() if key in keys), None)
        if category:
            show_settings_category(chat_id, message_id, category)
        return True
    if callback_data.startswith("settings_edit_"):
        key = callback_data[len("settings_edit_"):]
        if key not in settings.NUMERIC:
            return True
        settings_pending[chat_id] = {"key": key}
        label, minimum, maximum = settings.NUMERIC[key]
        send_message(chat_id, f"✏️ مقدار جدید برای «{label}» را ارسال کن.\n\nمقدار فعلی: {_setting_value_text(key)}\nمحدوده مجاز: {minimum:,} تا {maximum:,}\n\nبرای لغو /cancel را بفرست.")
        return True
    return False

# ==============================
# مدیریت Callback پنل
# ==============================

def handle_callback(chat_id, message_id, callback_data):

    if not is_admin(chat_id):
        return False

    if handle_settings_callback(chat_id, message_id, callback_data):
        return True

    # پنل اصلی
    if callback_data == "admin_panel":
        show_admin_panel(chat_id, message_id)
        return True

    # آمار
    if callback_data == "admin_stats":
        show_admin_stats(chat_id, message_id)
        return True

    # پیام همگانی
    if broadcast.handle_callback(chat_id, message_id, callback_data):
        return True

    if callback_data == "admin_broadcast":
        show_admin_broadcast(chat_id, message_id)
        return True

    # کاربران
    if callback_data == "admin_users":
        show_admin_users(chat_id, message_id)
        return True

    # کاربران بن شده
    if callback_data == "admin_banned":
        show_admin_banned(chat_id, message_id)
        return True

    # مدیریت ادمین‌ها
    if callback_data == "admin_admins":
        show_admin_admins(chat_id, message_id)
        return True

    # تنظیمات
    if callback_data == "admin_settings":
        show_admin_settings(chat_id, message_id)
        return True

    # برگشت از بخش‌های پنل به پنل اصلی
    if callback_data == "back_admin_panel":
        settings_pending.pop(chat_id, None)
        show_admin_panel(chat_id, message_id)
        return True

    return False


def handle_message(user_id, message):
    if (message.get("text") or "").strip() == "/cancel" and user_id in settings_pending:
        settings_pending.pop(user_id, None)
        send_message(user_id, "درخواست تغییر تنظیمات لغو شد.")
        return True
    return handle_settings_message(user_id, message)
