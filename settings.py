# -*- coding: utf-8 -*-
"""Persistent runtime settings for World War bot.

All values are stored in SQLite so admin changes survive restarts.
"""
import time

import database

_table_ready = False

DEFAULTS = {
    "war_enabled": True,
    "new_country_protection_enabled": True,
    "alliance_member_protection_enabled": True,
    "alliance_leader_protection_enabled": True,
    "attack_enabled": True,
    "attack_cooldown_minutes": 5,
    "new_country_protection_hours": 1,
    "trade_enabled": True,
    "export_enabled": True,
    "import_enabled": True,
    "statement_enabled": True,
    "statement_auto_approve": None,
    "companies_enabled": True,
    "alliances_enabled": True,
    "mine_income_enabled": True,
    "join_required_enabled": True,
    "reports_enabled": True,
    "maintenance_country_enabled": True,
    "maintenance_arms_market_enabled": True,
    "maintenance_paid_shop_enabled": True,
    "maintenance_companies_enabled": True,
    "maintenance_trade_enabled": True,
    "maintenance_alliance_enabled": True,
    "maintenance_statement_enabled": True,
    "maintenance_war_rules_enabled": True,
    "maintenance_attack_enabled": True,
    "mine_payout_hour": 0,
    "mine_payout_minute": 0,
    "referral_inviter_reward": None,
    "referral_invitee_reward": None,
}

TOGGLES = {
    "war_enabled": "سیستم جنگ",
    "new_country_protection_enabled": "محافظت کشور تازه‌تأسیس",
    "alliance_member_protection_enabled": "مخفی‌سازی اعضای هم‌اتحادی",
    "alliance_leader_protection_enabled": "مخفی‌سازی رهبران اتحادها",
    "attack_enabled": "حمله نظامی",
    "trade_enabled": "سیستم تجارت",
    "export_enabled": "صادرات",
    "import_enabled": "واردات",
    "statement_enabled": "صدور بیانیه",
    "statement_auto_approve": "تأیید خودکار بیانیه",
    "companies_enabled": "شرکت‌ها",
    "alliances_enabled": "اتحادها",
    "mine_income_enabled": "درآمد معادن",
    "join_required_enabled": "عضویت اجباری",
    "reports_enabled": "گزارش‌ها",
    "maintenance_country_enabled": "دسترسی کشور من برای اعضا",
    "maintenance_arms_market_enabled": "دسترسی بازار تسلیحات برای اعضا",
    "maintenance_paid_shop_enabled": "دسترسی فروشگاه ویژه برای اعضا",
    "maintenance_companies_enabled": "دسترسی شرکت‌ها برای اعضا",
    "maintenance_trade_enabled": "دسترسی صادرات و واردات برای اعضا",
    "maintenance_alliance_enabled": "دسترسی اتحاد برای اعضا",
    "maintenance_statement_enabled": "دسترسی صدور بیانیه برای اعضا",
    "maintenance_war_rules_enabled": "دسترسی قوانین جنگ برای اعضا",
    "maintenance_attack_enabled": "دسترسی حمله نظامی برای اعضا",
}

NUMERIC = {
    "attack_cooldown_minutes": ("فاصله بین حمله‌ها (دقیقه)", 1, 10080),
    "new_country_protection_hours": ("محافظت کشور تازه‌تأسیس (ساعت)", 0, 720),
    "mine_payout_hour": ("ساعت واریز درآمد معادن (۰ تا ۲۳)", 0, 23),
    "mine_payout_minute": ("دقیقه واریز درآمد معادن (۰ تا ۵۹)", 0, 59),
    "referral_inviter_reward": ("پاداش دعوت‌کننده (پول بازی)", 0, 1000000000000000),
    "referral_invitee_reward": ("پاداش دعوت‌شده (پول بازی)", 0, 1000000000000000),
}

def _config_default(key):
    import config
    mapping = {
        "statement_auto_approve": ("AUTO_APPROVE_STATEMENTS", True),
        "referral_inviter_reward": ("REFERRAL_INVITER_REWARD", 1000000000),
        "referral_invitee_reward": ("REFERRAL_INVITEE_REWARD", 200000000),
    }
    name, fallback = mapping.get(key, (None, None))
    return getattr(config, name, fallback) if name else fallback

def _ensure_table():
    global _table_ready
    if _table_ready:
        return
    conn = database.get_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS runtime_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            )
        """)
        conn.commit()
    finally:
        conn.close()
    _table_ready = True

def get(key):
    if key not in DEFAULTS:
        raise KeyError("Unknown setting: " + str(key))
    _ensure_table()
    conn = database.get_connection()
    try:
        row = conn.execute(
            "SELECT setting_value FROM runtime_settings WHERE setting_key = ?",
            (key,)
        ).fetchone()
    finally:
        conn.close()
    if row is not None:
        raw = row[0]
        if key in TOGGLES or key.endswith("_enabled"):
            return raw == "1"
        try:
            return int(raw)
        except (TypeError, ValueError):
            return DEFAULTS[key] if DEFAULTS[key] is not None else _config_default(key)
    value = DEFAULTS[key]
    return _config_default(key) if value is None else value

def set_value(key, value):
    if key not in DEFAULTS:
        raise KeyError("Unknown setting: " + str(key))
    if key in TOGGLES:
        if not isinstance(value, bool):
            raise ValueError("Toggle value must be boolean")
        stored = "1" if value else "0"
    else:
        if isinstance(value, bool):
            raise ValueError("Numeric value required")
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            raise ValueError("Invalid number")
        minimum, maximum = NUMERIC[key][1:]
        if number < minimum or number > maximum:
            raise ValueError("Value out of range")
        stored = str(number)
    _ensure_table()
    conn = database.get_connection()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO runtime_settings(setting_key, setting_value, updated_at) "
            "VALUES (?, ?, ?)",
            (key, stored, int(time.time()))
        )
        conn.commit()
    finally:
        conn.close()
    return get(key)

def is_enabled(key):
    return bool(get(key))

def all_values():
    return {key: get(key) for key in DEFAULTS}

# ==============================
# کشورهای دارای محافظت اختصاصی حمله
# ==============================

def _ensure_attack_protection_table():
    _ensure_table()
    conn = database.get_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS protected_attack_users (
                user_id INTEGER PRIMARY KEY,
                message TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS protected_attack_user_disabled (
                user_id INTEGER PRIMARY KEY,
                disabled_at INTEGER NOT NULL
            )
        """)
        conn.commit()
    finally:
        conn.close()

def get_protected_attack_users():
    """ترکیب تنظیمات محلی config.py با فهرست قابل مدیریت از پنل."""
    import config
    configured = getattr(config, "PROTECTED_ATTACK_USERS", {}) or {}
    result = {}
    if isinstance(configured, dict):
        for raw_id, message in configured.items():
            try:
                user_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            if user_id > 0:
                result[user_id] = str(message or "شما نمی‌توانید به این کشور حمله کنید.")
    elif isinstance(configured, (list, tuple, set)):
        for raw_id in configured:
            try:
                user_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            if user_id > 0:
                result[user_id] = "شما نمی‌توانید به این کشور حمله کنید."
    _ensure_attack_protection_table()
    conn = database.get_connection()
    try:
        disabled_rows = conn.execute(
            "SELECT user_id FROM protected_attack_user_disabled"
        ).fetchall()
        disabled_ids = {int(row[0]) for row in disabled_rows}
        result = {user_id: message for user_id, message in result.items() if user_id not in disabled_ids}
        rows = conn.execute(
            "SELECT user_id, message FROM protected_attack_users"
        ).fetchall()
        for user_id, message in rows:
            result[int(user_id)] = str(message)
    finally:
        conn.close()
    return result

def set_protected_attack_user(user_id, message):
    user_id = int(user_id)
    message = str(message or "").strip()
    if user_id <= 0 or not message:
        raise ValueError("شناسه و پیام معتبر الزامی است.")
    _ensure_attack_protection_table()
    conn = database.get_connection()
    try:
        conn.execute("DELETE FROM protected_attack_user_disabled WHERE user_id = ?", (user_id,))
        conn.execute(
            "INSERT OR REPLACE INTO protected_attack_users(user_id, message, updated_at) VALUES (?, ?, ?)",
            (user_id, message[:3500], int(time.time()))
        )
        conn.commit()
    finally:
        conn.close()
    return True

def remove_protected_attack_user(user_id):
    _ensure_attack_protection_table()
    conn = database.get_connection()
    try:
        target_id = int(user_id)
        cur = conn.execute(
            "DELETE FROM protected_attack_users WHERE user_id = ?",
            (target_id,)
        )
        conn.execute(
            "INSERT OR REPLACE INTO protected_attack_user_disabled(user_id, disabled_at) VALUES (?, ?)",
            (target_id, int(time.time()))
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()

