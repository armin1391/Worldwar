# -*- coding: utf-8 -*-
"""
فروشگاه ویژه با پرداخت واقعی و تحویل اقلام به موجودی بازی.
"""
import json
import time
import sqlite3

import config
import database
import keyboards
import reports

send_message = None
edit_message = None
api_request = None

# تنظیمات از config.py خوانده می‌شوند؛ همه قیمت‌ها به تومان هستند.
SHOP_ENABLED = bool(getattr(config, "PAID_SHOP_ENABLED", True))
GAME_MONEY_PRICE_PER_100M = max(0, int(getattr(config, "GAME_MONEY_PRICE_PER_100M", 1000)))
SHOP_ITEMS = {
    "equipment": [
        {"id": "paid_atomic_bomb", "name": "☢️ بمب تزار", "price": max(1, int(getattr(config, "PAID_ATOMIC_BOMB_PRICE", 1000)))},
        {"id": "atomic_defense", "name": "🛡️ پدافند اتمی", "price": max(1, int(getattr(config, "PAID_ATOMIC_DEFENSE_PRICE", 1000)))},
    ]
}
CATEGORY_NAMES = {"equipment": "🛡️ خرید تجهیزات"}
carts = {}
waiting_quantity = {}
waiting_money = set()
waiting_receipt = set()
admin_reply_target = {}

STATUS_WAITING_RECEIPT = "awaiting_receipt"
STATUS_RECEIPT_REQUESTED = "receipt_requested"
STATUS_PENDING = "pending_admin"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
STATUS_CANCELLED = "cancelled"


def setup(send_message_function, edit_message_function, api_request_function):
    global send_message, edit_message, api_request
    send_message = send_message_function
    edit_message = edit_message_function
    api_request = api_request_function
    init_paid_tables()


def init_paid_tables():
    conn = database.get_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS paid_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                first_name TEXT,
                username TEXT,
                total_toman INTEGER NOT NULL,
                status TEXT NOT NULL,
                receipt_file_id TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS paid_order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                item_name TEXT NOT NULL,
                unit_price INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                line_total INTEGER NOT NULL,
                FOREIGN KEY(order_id) REFERENCES paid_orders(id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_paid_orders_user ON paid_orders(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_paid_orders_status ON paid_orders(status)")
        conn.commit()
    finally:
        conn.close()


def all_items():
    result = {}
    for category, items in SHOP_ITEMS.items():
        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id", ""))
            name = str(item.get("name", "")).strip()
            price = item.get("price")
            if not item_id or not name or not isinstance(price, int) or price <= 0:
                continue
            result[item_id] = {
                "id": item_id,
                "name": name,
                "price": price,
                "category": category
            }
    return result


def find_item(item_id):
    return all_items().get(item_id)


def total_for(cart):
    return sum(row["price"] * row["quantity"] for row in cart.values())


def normalize_digits(value):
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return str(value).translate(table).replace(",", "").replace("٬", "").replace(" ", "")


def parse_game_amount(value):
    raw = normalize_digits(value)
    if not raw.isdigit():
        return None
    amount = int(raw)
    return amount if amount >= 100_000_000 else None


def game_amount_price(amount):
    # گرد کردن نیم به بالا، بدون محاسبات اعشاری
    numerator = amount * GAME_MONEY_PRICE_PER_100M
    return (numerator + 50_000_000) // 100_000_000


def menu_keyboard():
    rows = [
        [{"text": "💰 خرید پول بازی", "callback_data": "paid_money_start"}],
        [{"text": "🛡️ خرید تجهیزات", "callback_data": "paid_category_equipment"}],
        [{"text": "🛒 سبد خرید من", "callback_data": "paid_cart"}],
        [{"text": "🔙 بازگشت به منوی اصلی", "callback_data": "back_main_menu"}]
    ]
    return {"inline_keyboard": rows}


def show_shop(chat_id, message_id=None):
    if not SHOP_ENABLED:
        body = "⛔ فروشگاه ویژه در حال حاضر غیرفعال است."
        keyboard = {"inline_keyboard": [[{"text": "🔙 بازگشت به منوی اصلی", "callback_data": "back_main_menu"}]]}
    else:
        body = (
            "💎 فروشگاه ویژه\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "این بخش شامل تجهیزات و امکانات پولی است و شما می‌توانید تجهیزات پولی بخرید.\n"
            "💵 تمام مبالغ به تومان هستند.\n\n"
            "دسته‌بندی موردنظر را انتخاب کنید:"
        )
        keyboard = menu_keyboard()
    if message_id:
        edit_message(chat_id, message_id, body, keyboard)
    else:
        send_message(chat_id, body, keyboard)


def show_category(chat_id, message_id, category):
    if category != "equipment":
        return
    rows = []
    for item in SHOP_ITEMS["equipment"]:
        rows.append([{
            "text": f'{item["name"]} | {item["price"]:,} تومان',
            "callback_data": "paid_item_" + item["id"]
        }])
    rows.extend([
        [{"text": "🛒 سبد خرید", "callback_data": "paid_cart"}],
        [{"text": "🔙 دسته‌بندی‌ها", "callback_data": "paid_menu"}]
    ])
    edit_message(chat_id, message_id,
                 "🛡️ خرید تجهیزات\n\n" 
                 "☢️ بمب اتم: در بازی ۵۰٪ از HP کشور هدف کم می‌کند.\n"
                 "🛡️ پدافند اتمی: فقط در برابر بمب اتم عمل می‌کند و ۳۰٪ از آسیب آن را کاهش می‌دهد.\n\n"
                 "تجهیز موردنظر را انتخاب کن:",
                 {"inline_keyboard": rows})


def show_item(chat_id, message_id, item, quantity=1):
    total = item["price"] * quantity
    body = (
        f'{item["name"]}\n\n'
        f'💵 قیمت واحد: {item["price"]:,} تومان\n'
        f'📦 تعداد انتخاب‌شده: {quantity:,}\n'
        f'🧾 جمع این کالا: {total:,} تومان'
    )
    keyboard = {"inline_keyboard": [
        [
            {"text": "➕ ۱", "callback_data": f'paid_add_1_{item["id"]}'},
            {"text": "➕ ۱۰", "callback_data": f'paid_add_10_{item["id"]}'}
        ],
        [
            {"text": "➕ ۱۰۰", "callback_data": f'paid_add_100_{item["id"]}'},
            {"text": "🔢 تعداد دلخواه", "callback_data": f'paid_custom_{item["id"]}'}
        ],
        [{"text": "🛒 مشاهده سبد", "callback_data": "paid_cart"}],
        [{"text": "🔙 بازگشت", "callback_data": "paid_menu"}]
    ]}
    edit_message(chat_id, message_id, body, keyboard)


def add_to_cart(user_id, item_id, quantity):
    item = find_item(item_id)
    if not item or not isinstance(quantity, int) or quantity <= 0 or quantity > 100000:
        return False
    cart = carts.setdefault(user_id, {})
    row = cart.setdefault(item_id, {**item, "quantity": 0})
    if row["quantity"] + quantity > 100000:
        return False
    row["quantity"] += quantity
    return True


def show_cart(chat_id, message_id):
    cart = carts.get(chat_id, {})
    if not cart:
        edit_message(chat_id, message_id, "🛒 سبد خرید\n\nسبد خریدت خالی است.",
                     {"inline_keyboard": [
                         [{"text": "🛍️ فروشگاه", "callback_data": "paid_menu"}],
                         [{"text": "🔙 منوی اصلی", "callback_data": "back_main_menu"}]
                     ]})
        return
    lines = ["🛒 سبد خرید فروشگاه ویژه", "━━━━━━━━━━━━━━━━━━", ""]
    rows = []
    for item in cart.values():
        line_total = item["price"] * item["quantity"]
        lines.append(f'• {item["quantity"]:,} × {item["name"]}')
        lines.append(f'  {line_total:,} تومان')
        rows.append([{"text": f'❌ حذف {item["name"]}', "callback_data": "paid_remove_" + item["id"]}])
    total = total_for(cart)
    lines.extend(["", f"💳 جمع کل: {total:,} تومان", "", "برای ادامه، تسویه را بزن."])
    rows.extend([
        [{"text": "💳 ادامه و پرداخت", "callback_data": "paid_checkout"}],
        [{"text": "🛍️ ادامه خرید", "callback_data": "paid_menu"}],
        [{"text": "🗑️ خالی‌کردن سبد", "callback_data": "paid_clear"}]
    ])
    edit_message(chat_id, message_id, "\n".join(lines), {"inline_keyboard": rows})


def payment_keyboard(total):
    card = str(getattr(config, "CARD_NUMBER", "")).strip()
    rial_amount = str(total * 10)
    return {"inline_keyboard": [
        [{
            "text": "📋 کپی کردن شماره کارت",
            "copy_text": {"text": card},
            "style": "primary"
        }],
        [{
            "text": "📋 کپی کردن مبلغ به ریال",
            "copy_text": {"text": rial_amount},
            "style": "primary"
        }],
        [{"text": "✅ واریز کردم", "callback_data": "paid_claim", "style": "success"}],
        [{"text": "❌ انصراف از سفارش", "callback_data": "paid_cancel_order"}]
    ]}


def create_order(user, cart):
    total = total_for(cart)
    now = int(time.time())
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute("""
            INSERT INTO paid_orders
            (user_id, first_name, username, total_toman, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user["id"], user.get("first_name"), user.get("username"),
              total, STATUS_WAITING_RECEIPT, now, now))
        order_id = cur.lastrowid
        for item in cart.values():
            stored_quantity = item.get("game_amount", item["quantity"])
            line_total = item["price"] * item["quantity"]
            conn.execute("""
                INSERT INTO paid_order_items
                (order_id, item_id, item_name, unit_price, quantity, line_total)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (order_id, item["id"], item["name"], item["price"],
                  stored_quantity, line_total))
        conn.commit()
        return order_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def checkout(chat_id, message_id, user):
    if not SHOP_ENABLED:
        edit_message(chat_id, message_id, "⛔ فروشگاه ویژه در حال حاضر غیرفعال است.")
        return
    cart = carts.get(chat_id, {})
    if not cart:
        show_cart(chat_id, message_id)
        return
    card = str(getattr(config, "CARD_NUMBER", "")).strip()
    holder = str(getattr(config, "CARDHOLDER", "")).strip()
    if not card or not holder:
        edit_message(chat_id, message_id,
                     "⏳ پرداخت فروشگاه هنوز توسط مدیر پیکربندی نشده است.\nلطفاً بعداً مراجعه کن.",
                     {"inline_keyboard": [[{"text": "🔙 بازگشت به سبد", "callback_data": "paid_cart"}]]})
        return
    total = total_for(cart)
    order_user = {
        "id": chat_id,
        "first_name": user.get("first_name") or "",
        "username": user.get("username") or ""
    }
    order_id = create_order(order_user, cart)
    # ثبت snapshot سفارش؛ تغییرات بعدی سبد روی سفارش ساخته‌شده اثر ندارد.
    carts.pop(chat_id, None)
    text = (
        f"🧾 سفارش شماره #{order_id}\n\n"
        f"💰 مبلغ قابل پرداخت: {total:,} تومان\n"
        "⚠️ توجه: مبلغ بالا به تومان است.\n\n"
        f"💳 شماره کارت: {card}\n"
        f"👤 به نام: {holder}\n\n"
        "مبلغ را به کارت بالا واریز کنید و حتماً از رسید پرداخت اسکرین‌شات بگیرید.\n"
        "سپس روی دکمه «واریز کردم» بزنید.\n\n"
        "برای کپی اطلاعات از دکمه‌های زیر استفاده کنید."
    )
    edit_message(chat_id, message_id, text, payment_keyboard(total))


def order_details(order_id):
    conn = database.get_connection()
    try:
        order = conn.execute("""
            SELECT id, user_id, first_name, username, total_toman, status, created_at
            FROM paid_orders WHERE id = ?
        """, (order_id,)).fetchone()
        items = conn.execute("""
            SELECT item_id, item_name, unit_price, quantity, line_total
            FROM paid_order_items WHERE order_id = ? ORDER BY id
        """, (order_id,)).fetchall()
        return order, items
    finally:
        conn.close()


def admin_keyboard(order_id):
    return {"inline_keyboard": [
        [
            {"text": "❌ رد سفارش", "callback_data": f"paid_reject_{order_id}"},
            {"text": "💬 پیام به کاربر", "callback_data": f"paid_message_{order_id}"}
        ],
        [{"text": "✅ تأیید مبلغ و تحویل کالا", "callback_data": f"paid_approve_{order_id}"}]
    ]}


def send_order_to_admins(order_id, photo_id):
    order, items = order_details(order_id)
    if not order:
        return
    lines = [
        f"🧾 سفارش پرداختی #{order[0]}",
        f"👤 نام کاربر: {order[2] or 'ثبت نشده'}",
        f"🆔 شناسه عددی: {order[1]}",
        f"🔹 یوزرنیم: @{order[3]}" if order[3] else "🔹 یوزرنیم: ندارد",
        "",
        "📦 اقلام سفارش:"
    ]
    for item_id, name, unit_price, quantity, line_total in items:
        if item_id == "game_money":
            lines.append(f"• {quantity:,} پول بازی")
        else:
            lines.append(f"• {quantity:,} عدد {name}")
        lines.append(f"  مبلغ این مورد: {line_total:,} تومان")
    lines.extend(["", f"💰 جمع کل سفارش: {order[4]:,} تومان", "💳 مبلغ واریزی: از روی تصویر رسید بررسی شود."])
    details = "\n".join(lines)
    for admin_id in getattr(config, "ADMINS", []):
        api_request("sendPhoto", {
            "chat_id": admin_id,
            "photo": photo_id,
            "caption": f"📸 رسید سفارش #{order_id}"
        })
        send_message(admin_id, details, admin_keyboard(order_id))


def save_receipt(user_id, photo_id):
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT id, status FROM paid_orders WHERE user_id = ? AND status = ? ORDER BY id DESC LIMIT 1",
            (user_id, STATUS_RECEIPT_REQUESTED)
        ).fetchone()
        if not row:
            conn.rollback()
            return None
        order_id = row[0]
        conn.execute("""
            UPDATE paid_orders SET receipt_file_id = ?, status = ?, updated_at = ?
            WHERE id = ? AND status = ?
        """, (photo_id, STATUS_PENDING, int(time.time()), order_id, STATUS_RECEIPT_REQUESTED))
        if conn.total_changes < 1:
            conn.rollback()
            return None
        conn.commit()
        return order_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def approve_order(order_id, admin_id):
    if admin_id not in getattr(config, "ADMINS", []):
        return None
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        order = conn.execute(
            "SELECT user_id, total_toman, status FROM paid_orders WHERE id = ?",
            (order_id,)
        ).fetchone()
        if not order or order[2] != STATUS_PENDING:
            conn.rollback()
            return None
        items = conn.execute(
            "SELECT item_id, quantity, item_name FROM paid_order_items WHERE order_id = ?",
            (order_id,)
        ).fetchall()
        conn.execute(
            "UPDATE paid_orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
            (STATUS_APPROVED, int(time.time()), order_id, STATUS_PENDING)
        )
        if conn.execute("SELECT changes()").fetchone()[0] != 1:
            conn.rollback()
            return None
        for item_id, quantity, _ in items:
            if item_id == "game_money":
                conn.execute(
                    "UPDATE users SET budget = budget + ? WHERE user_id = ?",
                    (quantity, order[0])
                )
            else:
                conn.execute("""
                    INSERT INTO inventory (user_id, item_id, quantity) VALUES (?, ?, ?)
                    ON CONFLICT(user_id, item_id)
                    DO UPDATE SET quantity = inventory.quantity + excluded.quantity
                """, (order[0], item_id, quantity))
        conn.commit()
        return order[0], order[1], items
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def reject_order(order_id, admin_id):
    if admin_id not in getattr(config, "ADMINS", []):
        return None
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE paid_orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
            (STATUS_REJECTED, int(time.time()), order_id, STATUS_PENDING)
        )
        if cur.rowcount != 1:
            conn.rollback()
            return None
        row = conn.execute("SELECT user_id FROM paid_orders WHERE id = ?", (order_id,)).fetchone()
        conn.commit()
        return row[0] if row else None
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def handle_message(message):
    chat = message.get("chat") or {}
    user = message.get("from") or {}
    user_id = user.get("id")
    if not user_id or chat.get("type") != "private":
        return False

    if user_id in waiting_money:
        amount = parse_game_amount(message.get("text") or "")
        if amount is None:
            send_message(user_id, "❌ مقدار معتبر نیست. حداقل خرید ۱۰۰٬۰۰۰٬۰۰۰ پول بازی است. فقط عدد را بفرست؛ مثال: ۳۵۶۵۰۰۰۰۰")
            return True
        price = game_amount_price(amount)
        if price <= 0:
            send_message(user_id, "⛔ قیمت خرید در تنظیمات فروشگاه درست تعیین نشده است.")
            waiting_money.discard(user_id)
            return True
        cart = carts.setdefault(user_id, {})
        previous_amount = cart.get("game_money", {}).get("game_amount", 0)
        combined_amount = previous_amount + amount
        combined_price = game_amount_price(combined_amount)
        cart["game_money"] = {
            "id": "game_money",
            "name": f"💰 {combined_amount:,} پول بازی",
            "price": combined_price,
            "quantity": 1,
            "game_amount": combined_amount,
            "category": "money"
        }
        waiting_money.discard(user_id)
        send_message(user_id,
            "🛒 به سبد خرید اضافه شد!\n\n"
            f"💰 مقدار پول بازی: {amount:,}\n"
            f"💳 مبلغ این مورد: {price:,} تومان\n"
            f"🧾 جمع کل سبد: {total_for(carts[user_id]):,} تومان\n\n"
            "برای بررسی سفارش، وارد سبد خرید شو.",
            {
                "inline_keyboard": [
                    [{"text": "🛒 مشاهده سبد خرید", "callback_data": "paid_cart"}],
                    [{"text": "🛍️ ادامه خرید", "callback_data": "paid_menu"}]
                ]
            })
        return True

    if user_id in admin_reply_target:
        target = admin_reply_target.pop(user_id)
        body = message.get("text")
        if not body:
            send_message(user_id, "لطفاً پیام متنی ارسال کن.")
            admin_reply_target[user_id] = target
            return True
        send_message(target, "💬 پیام مدیریت:\n\n" + body)
        send_message(user_id, "✅ پیام برای کاربر ارسال شد.")
        return True

    conn = database.get_connection()
    try:
        active_receipt_order = conn.execute(
            "SELECT id FROM paid_orders WHERE user_id = ? AND status = ? ORDER BY id DESC LIMIT 1",
            (user_id, STATUS_RECEIPT_REQUESTED)
        ).fetchone()
    finally:
        conn.close()

    if user_id in waiting_receipt or active_receipt_order:
        photos = message.get("photo") or []
        if not photos:
            send_message(user_id, "لطفاً تصویر اسکرین‌شات رسید واریز را به‌صورت عکس ارسال کن.")
            return True
        photo_id = photos[-1].get("file_id")
        if not photo_id:
            send_message(user_id, "تصویر دریافت نشد؛ لطفاً دوباره ارسال کن.")
            return True
        order_id = save_receipt(user_id, photo_id)
        waiting_receipt.discard(user_id)
        if not order_id:
            send_message(user_id, "سفارشی برای ثبت رسید پیدا نشد. از فروشگاه دوباره اقدام کن.")
            return True
        send_message(user_id, f"✅ رسید سفارش #{order_id} دریافت شد.\nلطفاً صبور باش؛ پس از بررسی مدیر، نتیجه اعلام می‌شود.")
        send_order_to_admins(order_id, photo_id)
        return True

    if user_id in waiting_quantity:
        item_id = waiting_quantity.pop(user_id)
        try:
            quantity = int((message.get("text") or "").strip())
        except ValueError:
            waiting_quantity[user_id] = item_id
            send_message(user_id, "لطفاً تعداد را فقط به‌صورت عدد صحیح بفرست.")
            return True
        if not add_to_cart(user_id, item_id, quantity):
            waiting_quantity[user_id] = item_id
            send_message(user_id, "تعداد واردشده معتبر نیست؛ عددی بین ۱ تا ۱۰۰٬۰۰۰ بفرست.")
            return True
        send_message(user_id, "✅ به سبد خرید اضافه شد.", {
            "inline_keyboard": [
                [{"text": "🛒 مشاهده سبد", "callback_data": "paid_cart"}],
                [{"text": "🛍️ ادامه خرید", "callback_data": "paid_menu"}]
            ]
        })
        return True
    return False


def handle_update(update):
    message = update.get("message")
    if message and handle_message(message):
        return

    callback = update.get("callback_query")
    if not callback:
        return
    data = callback.get("data") or ""
    actor = callback.get("from") or {}
    user_id = actor.get("id")
    msg = callback.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    if not user_id:
        return

    if data == "paid_shop":
        if chat_id and message_id:
            show_shop(chat_id, message_id)
        return
    if data == "paid_money_start":
        if not SHOP_ENABLED:
            send_message(user_id, "⛔ فروشگاه ویژه غیرفعال است.")
            return
        waiting_money.add(user_id)
        send_message(user_id,
            f"💰 خرید پول بازی\n\nهر ۱۰۰ میلیون پول بازی: {GAME_MONEY_PRICE_PER_100M:,} تومان\n"
            "حداقل مقدار خرید: ۱۰۰٬۰۰۰٬۰۰۰\n\n"
            "مقدار پول بازی موردنظرت را فقط به‌صورت عدد وارد کن.\nمثال: ۳۵۶۵۰۰۰۰۰")
        return
    if data == "paid_menu":
        waiting_money.discard(user_id)
        if chat_id and message_id:
            show_shop(chat_id, message_id)
        return
    if data == "paid_cart":
        if chat_id and message_id:
            show_cart(chat_id, message_id)
        return
    if data == "paid_clear":
        carts.pop(user_id, None)
        if chat_id and message_id:
            show_cart(chat_id, message_id)
        return
    if data == "paid_checkout":
        if chat_id and message_id:
            checkout(chat_id, message_id, actor)
        return
    if data == "paid_claim":
        conn = database.get_connection()
        try:
            pending = conn.execute(
                "SELECT id FROM paid_orders WHERE user_id = ? AND status = ? ORDER BY id DESC LIMIT 1",
                (user_id, STATUS_WAITING_RECEIPT)
            ).fetchone()
        finally:
            conn.close()
        if not pending:
            send_message(user_id, "سفارش منتظر رسیدی پیدا نشد. اگر تازه پرداخت را شروع کرده‌ای، دوباره سبد را تسویه کن.")
        else:
            conn = database.get_connection()
            try:
                conn.execute(
                    "UPDATE paid_orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
                    (STATUS_RECEIPT_REQUESTED, int(time.time()), pending[0], STATUS_WAITING_RECEIPT)
                )
                conn.commit()
            finally:
                conn.close()
            waiting_receipt.add(user_id)
            send_message(user_id, "📸 لطفاً اسکرین‌شات رسید واریز را به‌صورت عکس ارسال کن.")
        return
    if data == "paid_cancel_order":
        waiting_receipt.discard(user_id)
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE paid_orders SET status = ?, updated_at = ? WHERE user_id = ? AND status IN (?, ?)",
                (STATUS_CANCELLED, int(time.time()), user_id, STATUS_WAITING_RECEIPT, STATUS_RECEIPT_REQUESTED)
            )
            conn.commit()
        finally:
            conn.close()
        send_message(user_id, "درخواست پرداخت این سفارش لغو شد.")
        return
    if data.startswith("paid_category_"):
        if not SHOP_ENABLED:
            send_message(user_id, "⛔ فروشگاه ویژه غیرفعال است.")
            return
        category = data[len("paid_category_"):]
        if chat_id and message_id:
            show_category(chat_id, message_id, category)
        return
    if data.startswith("paid_item_"):
        if not SHOP_ENABLED:
            send_message(user_id, "⛔ فروشگاه ویژه غیرفعال است.")
            return
        item = find_item(data[len("paid_item_"):])
        if item and chat_id and message_id:
            show_item(chat_id, message_id, item)
        return
    if data.startswith("paid_add_"):
        parts = data.split("_", 3)
        if len(parts) == 4:
            try:
                amount = int(parts[2])
            except ValueError:
                return
            item_id = parts[3]
            item = find_item(item_id)
            if item and add_to_cart(user_id, item_id, amount) and chat_id and message_id:
                show_item(chat_id, message_id, item, carts[user_id][item_id]["quantity"])
        return
    if data.startswith("paid_custom_"):
        item_id = data[len("paid_custom_"):]
        if find_item(item_id):
            waiting_quantity[user_id] = item_id
            send_message(user_id, "🔢 تعداد موردنظر را ارسال کن:")
        return
    if data.startswith("paid_remove_"):
        item_id = data[len("paid_remove_"):]
        carts.get(user_id, {}).pop(item_id, None)
        if not carts.get(user_id):
            carts.pop(user_id, None)
        if chat_id and message_id:
            show_cart(chat_id, message_id)
        return

    # عملیات مدیریتی؛ شناسه مدیر از روی callback فرستنده بررسی می‌شود.
    if data.startswith(("paid_approve_", "paid_reject_", "paid_message_")):
        if user_id not in getattr(config, "ADMINS", []):
            return
        try:
            order_id = int(data.rsplit("_", 1)[1])
        except ValueError:
            return
        if data.startswith("paid_approve_"):
            result = approve_order(order_id, user_id)
            if not result:
                send_message(user_id, "این سفارش قبلاً بررسی شده یا معتبر نیست.")
                return
            buyer_id, total, items = result
            delivered = "\n".join(
                f"• {qty:,} پول بازی به بودجه اضافه شد" if item_id == "game_money"
                else f"• {qty:,} عدد {name} به موجودی اضافه شد"
                for item_id, qty, name in items
            )
            buyer_data = database.get_user(buyer_id)
            if buyer_data and buyer_data.get("country"):
                reports.send_purchase_report(
                    buyer_data["country"],
                    {item_id: qty for item_id, qty, _ in items},
                    total
                )
            send_message(buyer_id, f"🎉 پرداخت سفارش #{order_id} تأیید شد!\n\n📦 موارد تحویل‌شده:\n{delivered}\n\n💰 مبلغ تأییدشده: {total:,} تومان")
            if chat_id and message_id:
                edit_message(chat_id, message_id, f"✅ سفارش #{order_id} تأیید شد و کالاها فقط یک‌بار به موجودی اضافه شدند.")
            return
        if data.startswith("paid_reject_"):
            buyer_id = reject_order(order_id, user_id)
            if buyer_id:
                send_message(buyer_id, f"❌ سفارش #{order_id} تأیید نشد. برای پیگیری با مدیریت تماس بگیر.")
                if chat_id and message_id:
                    edit_message(chat_id, message_id, f"❌ سفارش #{order_id} رد شد.")
            else:
                send_message(user_id, "این سفارش قبلاً بررسی شده یا معتبر نیست.")
            return
        if data.startswith("paid_message_"):
            order, _ = order_details(order_id)
            if order and order[5] == STATUS_PENDING:
                admin_reply_target[user_id] = order[1]
                send_message(user_id, f"پیام خود را برای کاربر سفارش #{order_id} ارسال کن:")
            else:
                send_message(user_id, "این سفارش در انتظار بررسی نیست.")
            return
