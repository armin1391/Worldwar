# -*- coding: utf-8 -*-
"""Member-only maintenance gates for main-menu features."""

import config
import settings


FEATURES = {
    "country": {
        "setting": "maintenance_country_enabled",
        "title": "🌍 کشور من",
        "exact": {"my_country"},
        "prefixes": (),
    },
    "arms_market": {
        "setting": "maintenance_arms_market_enabled",
        "title": "🔫 بازار تسلیحات",
        "exact": {"arms_market"},
        "prefixes": ("shop_",),
    },
    "paid_shop": {
        "setting": "maintenance_paid_shop_enabled",
        "title": "💎 فروشگاه ویژه",
        "exact": {"paid_shop"},
        "prefixes": ("paid_",),
    },
    "companies": {
        "setting": "maintenance_companies_enabled",
        "title": "🏢 شرکت‌های بین‌المللی",
        "exact": {"international_companies", "companies"},
        "prefixes": ("company_",),
    },
    "trade": {
        "setting": "maintenance_trade_enabled",
        "title": "📦 صادرات و واردات",
        "exact": {"trade"},
        "prefixes": ("trade_",),
    },
    "alliance": {
        "setting": "maintenance_alliance_enabled",
        "title": "🏰 اتحاد",
        "exact": {"alliance"},
        "prefixes": ("alliance_",),
    },
    "statement": {
        "setting": "maintenance_statement_enabled",
        "title": "📢 صدور بیانیه",
        "exact": {"statement"},
        "prefixes": ("statement_",),
    },
    "war_rules": {
        "setting": "maintenance_war_rules_enabled",
        "title": "⚔️ قوانین جنگ",
        "exact": {"war_rules"},
        "prefixes": (),
    },
    "attack": {
        "setting": "maintenance_attack_enabled",
        "title": "💥 حمله نظامی",
        "exact": {"attack"},
        "prefixes": ("attack_",),
    },
}

SAFE_EXIT_CALLBACKS = {
    "back_main_menu",
    "shop_cancel",
    "paid_cancel_order",
    "trade_cancel",
    "trade_main_menu",
    "alliance_cancel",
    "statement_cancel",
    "statement_preview_cancel",
    "attack_cancel",
}


def _is_admin(user_id):
    return user_id in getattr(config, "ADMINS", [])


def _feature_for_callback(data):
    if not isinstance(data, str) or data in SAFE_EXIT_CALLBACKS:
        return None
    for feature in FEATURES.values():
        if data in feature["exact"]:
            return feature
        if any(data.startswith(prefix) for prefix in feature["prefixes"]):
            return feature
    return None


def _message_pending_feature(user_id):
    """Detect an active text/photo step without changing or deleting its state."""
    try:
        import shop
        if user_id in getattr(shop, "waiting_custom_quantity", {}):
            return FEATURES["arms_market"]
    except Exception:
        pass

    try:
        import paid_shop
        if (
            user_id in getattr(paid_shop, "waiting_money", set())
            or user_id in getattr(paid_shop, "waiting_quantity", {})
            or user_id in getattr(paid_shop, "waiting_receipt", set())
        ):
            return FEATURES["paid_shop"]
        import database
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT 1 FROM paid_orders WHERE user_id = ? AND status = ? LIMIT 1",
                (user_id, getattr(paid_shop, "STATUS_RECEIPT_REQUESTED", "receipt_requested"))
            ).fetchone()
        finally:
            conn.close()
        if row:
            return FEATURES["paid_shop"]
    except Exception:
        pass

    try:
        import attack
        if user_id in getattr(attack, "attack_sessions", {}):
            return FEATURES["attack"]
    except Exception:
        pass

    try:
        import alliance
        if user_id in getattr(alliance, "waiting", {}):
            return FEATURES["alliance"]
    except Exception:
        pass

    try:
        import statement
        if user_id in getattr(statement, "statement_sessions", {}):
            return FEATURES["statement"]
    except Exception:
        pass

    try:
        import export_import
        if user_id in getattr(export_import, "export_sessions", {}):
            return FEATURES["trade"]
    except Exception:
        pass

    return None


def _send_maintenance_notice(chat_id, feature, send_message):
    if not chat_id or not send_message:
        return
    title = feature["title"]
    text = (
        "🛠️ عملیات آپدیت سامانه\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "⏳ این بخش موقتاً در دسترس نیست.\n\n"
        "🌐 فرمانده گرامی،\n\n"
        f"⚙️ بخش «{title}» در حال آپدیت و توسعه است.\n\n"
        "🚀 تیم توسعه در حال اعمال تغییرات جدید، اضافه‌کردن قابلیت‌های کاربردی و بهبود امکانات این بخش است تا پس از تکمیل آپدیت، تجربه‌ای بهتر و کامل‌تر در اختیار شما قرار بگیرد.\n\n"
        "🙏 از صبوری و همراهی شما سپاسگزاریم.\n\n"
        "💎 به‌زودی با امکانات و قابلیت‌های جدید بازمی‌گردیم!\n\n"
        "تیم توسعه World War"
    )
    send_message(chat_id, text)


def block_update(update, send_message, answer_callback=None):
    """Block disabled main-menu features for members only; admins always bypass."""
    if not isinstance(update, dict):
        return False

    callback = update.get("callback_query")
    if callback:
        user_id = (callback.get("from") or {}).get("id")
        if user_id is None or _is_admin(user_id):
            return False
        feature = _feature_for_callback(callback.get("data") or "")
        if feature and not settings.is_enabled(feature["setting"]):
            message = callback.get("message") or {}
            chat_id = (message.get("chat") or {}).get("id") or user_id
            _send_maintenance_notice(chat_id, feature, send_message)
            return True
        return False

    message = update.get("message")
    if message:
        user_id = (message.get("from") or {}).get("id")
        if user_id is None or _is_admin(user_id):
            return False
        message_text = (message.get("text") or "").strip()
        if message_text == "/start" or message_text == "/cancel":
            return False
        feature = _message_pending_feature(user_id)
        if feature and not settings.is_enabled(feature["setting"]):
            chat_id = (message.get("chat") or {}).get("id") or user_id
            _send_maintenance_notice(chat_id, feature, send_message)
            return True

    return False
