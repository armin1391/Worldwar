# -*- coding: utf-8 -*-
"""سیستم بازطراحی‌شده اتحادهای World War."""

import time
import threading
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import config
import database
import settings
import shop

TEHRAN = ZoneInfo("Asia/Tehran")
ALLIANCE_CREATE_COST = 200_000_000_000
MAX_LEVEL = 100
MAX_CAPACITY = 30
CANCEL_TEXTS = {"لغو", "انصراف", "cancel", "/cancel"}

send_message = None
edit_message = None
send_photo = None
waiting = {}
challenge_worker_started = False
last_challenge_cycle = None


def setup(send_message_function, edit_message_function, send_photo_function=None, delete_message_function=None):
    global send_message, edit_message, send_photo, delete_message, challenge_worker_started
    send_message = send_message_function
    edit_message = edit_message_function
    send_photo = send_photo_function
    delete_message = delete_message_function
    init_alliance_tables()
    if not challenge_worker_started:
        threading.Thread(target=challenge_timer_worker, daemon=True, name="AllianceChallengeTimer").start()
        challenge_worker_started = True

delete_message = None
profile_photo_messages = set()


def challenge_timer_worker():
    while True:
        time.sleep(15)
        try:
            if settings.is_enabled("alliances_enabled"):
                refresh_challenge_cycles()
        except Exception as error:
            print(f"Alliance Challenge Timer Error: {error}")


def refresh_challenge_cycles():
    """در نیمه‌شب تهران، چالش‌های روزانه/ساعتی و شنبه‌ها هفتگی را تازه می‌کند."""
    global last_challenge_cycle
    current_keys = cycle_keys()
    if current_keys == last_challenge_cycle:
        return
    conn = database.get_connection()
    try:
        alliance_ids = [row[0] for row in conn.execute(
            "SELECT id FROM alliances WHERE status='active'"
        ).fetchall()]
    finally:
        conn.close()
    for alliance_id in alliance_ids:
        ensure_challenges(alliance_id)
    last_challenge_cycle = current_keys


def now():
    return int(time.time())


def gregorian_to_jalali(gy, gm, gd):
    g_days = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        - 80
        + gd
        + g_days[gm - 1]
    )
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def persian_digits(value):
    return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def iran_datetime(timestamp):
    dt = datetime.fromtimestamp(int(timestamp), TEHRAN)
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return persian_digits(f"{jy:04d}/{jm:02d}/{jd:02d} - {dt:%H:%M:%S}")


def money(value):
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "0"


def digits(value):
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return str(value).translate(table)


def parse_positive_int(value):
    raw = digits(value).replace(",", "").replace("،", "").replace("٬", "").replace(" ", "")
    if not raw.isdigit():
        return None
    number = int(raw)
    return number if number > 0 else None


def inline(rows):
    return {"inline_keyboard": rows}


def btn(label, data):
    return {"text": str(label), "callback_data": str(data)}


def edit_or_send(chat_id, message_id, text, markup=None):
    if message_id is not None and message_id in profile_photo_messages:
        try:
            if delete_message:
                delete_message(chat_id, message_id)
        except Exception as error:
            print(f"Alliance Profile Photo Delete Error: {error}")
        profile_photo_messages.discard(message_id)
        return send_message(chat_id, text, markup) if send_message else None
    if message_id is not None and edit_message:
        return edit_message(chat_id, message_id, text, markup)
    if send_message:
        return send_message(chat_id, text, markup)
    return None


def sent_id(result):
    if isinstance(result, dict):
        payload = result.get("result")
        if isinstance(payload, dict):
            return payload.get("message_id")
        return result.get("message_id")
    return None


def prompt(chat_id, text, placeholder=None):
    markup = {"force_reply": True, "selective": True}
    if placeholder:
        markup["input_field_placeholder"] = str(placeholder)[:64]
    return send_message(chat_id, text, markup) if send_message else None


def set_waiting(user_id, action, message_id=None, extra=None):
    waiting[user_id] = {"action": action, "message_id": message_id, "extra": extra or {}}


def clear_waiting(user_id):
    waiting.pop(user_id, None)


def is_cancel(text):
    return str(text).strip().lower() in CANCEL_TEXTS


def init_alliance_tables():
    conn = database.get_connection()
    cur = conn.cursor()
    try:
        cur.execute("PRAGMA foreign_keys = ON")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                leader_id INTEGER NOT NULL,
                treasury INTEGER NOT NULL DEFAULT 0 CHECK(treasury >= 0),
                status TEXT NOT NULL DEFAULT 'active',
                created_at INTEGER NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_members (
                alliance_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                role TEXT NOT NULL DEFAULT 'member',
                joined_at INTEGER NOT NULL,
                PRIMARY KEY (alliance_id, user_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_warehouse (
                alliance_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
                PRIMARY KEY (alliance_id, item_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alliance_id INTEGER NOT NULL,
                user_id INTEGER,
                tx_type TEXT NOT NULL,
                amount INTEGER NOT NULL DEFAULT 0,
                item_id TEXT,
                quantity INTEGER NOT NULL DEFAULT 0,
                note TEXT,
                created_at INTEGER NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_requests (
                alliance_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                PRIMARY KEY(alliance_id, user_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_creation_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                alliance_name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                username TEXT,
                country TEXT,
                amount INTEGER NOT NULL,
                requested_at INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                reviewed_by INTEGER,
                reviewed_at INTEGER
            )
        """)
        cur.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_pending_alliance_creation_user
            ON alliance_creation_requests(user_id) WHERE status='pending'
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_challenges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alliance_id INTEGER NOT NULL,
                period TEXT NOT NULL,
                cycle_key TEXT NOT NULL,
                code TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                event_type TEXT NOT NULL,
                target INTEGER NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                xp_reward INTEGER NOT NULL,
                money_reward INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                completed_at INTEGER,
                created_at INTEGER NOT NULL,
                UNIQUE(alliance_id, period, cycle_key, code)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_challenge_participants (
                challenge_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                started_at INTEGER NOT NULL,
                contribution INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(challenge_id, user_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alliance_challenge_events (
                challenge_id INTEGER NOT NULL,
                event_key TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                UNIQUE(challenge_id, event_key)
            )
        """)
        columns = {row[1] for row in cur.execute("PRAGMA table_info(alliances)").fetchall()}
        migrations = {
            "xp": "INTEGER NOT NULL DEFAULT 0",
            "description": "TEXT NOT NULL DEFAULT ''",
            "photo_file_id": "TEXT",
            "join_mode": "TEXT NOT NULL DEFAULT 'approval'",
        }
        for name, definition in migrations.items():
            if name not in columns:
                cur.execute(f"ALTER TABLE alliances ADD COLUMN {name} {definition}")
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_one_alliance_per_user ON alliance_members(user_id)")
        cur.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_alliance_name
            ON alliances(name) WHERE status = 'active'
        """)
        cur.execute("DROP INDEX IF EXISTS idx_active_alliance_tag")
        if "tag" in columns:
            try:
                cur.execute("ALTER TABLE alliances DROP COLUMN tag")
            except Exception:
                pass
        challenge_columns = {row[1] for row in cur.execute("PRAGMA table_info(alliance_challenges)").fetchall()}
        challenge_migrations = {
            "started_at": "INTEGER",
            "expires_at": "INTEGER",
            "started_by": "INTEGER",
            "duration_seconds": "INTEGER NOT NULL DEFAULT 0",
        }
        for name, definition in challenge_migrations.items():
            if name not in challenge_columns:
                cur.execute(f"ALTER TABLE alliance_challenges ADD COLUMN {name} {definition}")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_alliance_challenges_cycle ON alliance_challenges(alliance_id, period, cycle_key)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_alliance_challenges_running ON alliance_challenges(alliance_id, status, expires_at)")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def add_tx(cur, alliance_id, user_id, tx_type, amount=0, item_id=None, quantity=0, note=""):
    cur.execute("""
        INSERT INTO alliance_transactions
        (alliance_id, user_id, tx_type, amount, item_id, quantity, note, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (alliance_id, user_id, tx_type, amount, item_id, quantity, str(note), now()))


def build_level_xp_requirements():
    """نیاز XP سطوح را یک‌بار با ترتیب ثابت می‌سازد؛ در ری‌استارت تغییر نمی‌کند."""
    rng = random.Random(27122026)
    requirements = {1: 5_000}
    for level in range(2, MAX_LEVEL):
        low, high = (1_500, 2_500) if level == 2 else (1_500, 2_400)
        increase = rng.randint(low, high)
        while increase % 100 == 0:
            increase = rng.randint(low, high)
        requirements[level] = requirements[level - 1] + increase
    return requirements


LEVEL_XP_REQUIREMENTS = build_level_xp_requirements()


def xp_needed_for_next_level(level):
    level = max(1, min(MAX_LEVEL, int(level)))
    return LEVEL_XP_REQUIREMENTS.get(level, 0)


def treasury_reward_for_reached_level(level):
    """پاداش خزانه برای رسیدن به سطح مشخص؛ از سطح ۲ با ۵۰۰ میلیون آغاز می‌شود."""
    level = int(level)
    if level < 2 or level > MAX_LEVEL:
        return 0
    return 500_000_000 + (level - 2) * 200_000_000


def level_info(xp):
    xp = max(0, int(xp or 0))
    level = 1
    used = 0
    while level < MAX_LEVEL:
        needed = xp_needed_for_next_level(level)
        if xp < used + needed:
            return level, xp - used, needed
        used += needed
        level += 1
    return MAX_LEVEL, 0, 0


def capacity_for_level(level):
    level = max(1, min(MAX_LEVEL, int(level)))
    if level == 1:
        return 3
    if level == 2:
        return 5
    if level == 3:
        return 7
    return min(MAX_CAPACITY, 10 + (level - 4) * 2)


def user_label(user_id):
    if is_global_admin(user_id):
        return "سازمان ملل"
    user = database.get_user(user_id)
    if user and user.get("country"):
        return user["country"]
    return f"بازیکن {user_id}"


def get_user_alliance(user_id):
    conn = database.get_connection()
    try:
        row = conn.execute("""
            SELECT a.id, a.name, a.leader_id, a.treasury, a.status,
                   a.created_at, a.xp, a.description, a.photo_file_id,
                   a.join_mode, m.role
            FROM alliance_members m JOIN alliances a ON a.id=m.alliance_id
            WHERE m.user_id=? AND a.status='active' LIMIT 1
        """, (user_id,)).fetchone()
        if not row:
            return None
        level, progress, needed = level_info(row[6])
        return {
            "id":row[0],"name":row[1],"leader_id":row[2],"treasury":row[3],
            "status":row[4],"created_at":row[5],"xp":row[6],"description":row[7] or "",
            "photo_file_id":row[8],"join_mode":row[9],"role":row[10],
            "level":level,"level_progress":progress,"level_needed":needed,
            "capacity":capacity_for_level(level),
        }
    finally:
        conn.close()

def get_alliance(alliance_id):
    conn = database.get_connection()
    try:
        row = conn.execute("""
            SELECT id,name,leader_id,treasury,status,created_at,xp,description,photo_file_id,join_mode
            FROM alliances WHERE id=? AND status='active'
        """, (alliance_id,)).fetchone()
        if not row:
            return None
        level, progress, needed = level_info(row[6])
        return {
            "id":row[0],"name":row[1],"leader_id":row[2],"treasury":row[3],
            "status":row[4],"created_at":row[5],"xp":row[6],"description":row[7] or "",
            "photo_file_id":row[8],"join_mode":row[9],"level":level,
            "level_progress":progress,"level_needed":needed,"capacity":capacity_for_level(level),
        }
    finally:
        conn.close()

def get_members(alliance_id):
    conn = database.get_connection()
    try:
        rows = conn.execute("""
            SELECT m.user_id, m.role, m.joined_at, u.country
            FROM alliance_members m
            LEFT JOIN users u ON u.user_id = m.user_id
            WHERE m.alliance_id = ?
            ORDER BY CASE m.role WHEN 'leader' THEN 0 WHEN 'deputy' THEN 1 ELSE 2 END,
                     m.joined_at ASC
        """, (alliance_id,)).fetchall()
        return [{"user_id": r[0], "role": r[1], "joined_at": r[2],
                 "country": "سازمان ملل" if r[1] == "admin" else r[3]} for r in rows]
    finally:
        conn.close()


def member_count(alliance_id):
    conn = database.get_connection()
    try:
        return conn.execute("SELECT COUNT(*) FROM alliance_members WHERE alliance_id=?", (alliance_id,)).fetchone()[0]
    finally:
        conn.close()

def capacity_member_count(alliance_id):
    """ظرفیت فقط با اعضای عادی پر می‌شود؛ سازمان ملل ظرفیت رزرو نمی‌کند."""
    conn = database.get_connection()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM alliance_members WHERE alliance_id=? AND role!='admin'",
            (alliance_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def is_global_admin(user_id):
    try:
        return int(user_id) in {int(value) for value in getattr(config, "ADMINS", [])}
    except (TypeError, ValueError):
        return False


def is_leader(user_id):
    alliance = get_user_alliance(user_id)
    return bool(alliance and (
        (alliance["leader_id"] == user_id and alliance["role"] == "leader")
        or (alliance["role"] == "admin" and is_global_admin(user_id))
    ))


def can_manage(user_id):
    alliance = get_user_alliance(user_id)
    return bool(alliance and (
        alliance["role"] in ("leader", "deputy")
        or (alliance["role"] == "admin" and is_global_admin(user_id))
    ))


def get_attack_exclusions(attacker_id):
    """اعضای اتحاد مهاجم و رهبران همه اتحادها از فهرست هدف حذف می‌شوند."""
    if not settings.is_enabled("alliances_enabled"):
        return set()
    conn = database.get_connection()
    try:
        rows = conn.execute("""
            SELECT m.user_id, a.id, a.leader_id
            FROM alliance_members m
            JOIN alliances a ON a.id = m.alliance_id
            WHERE a.status = 'active'
        """).fetchall()
        attacker_alliance_id = None
        protected = set()
        for member_id, alliance_id, leader_id in rows:
            if leader_id is not None:
                protected.add(int(leader_id))
            if int(member_id) == int(attacker_id):
                attacker_alliance_id = int(alliance_id)
        if attacker_alliance_id is not None:
            for member_id, alliance_id, leader_id in rows:
                if int(alliance_id) == attacker_alliance_id:
                    protected.add(int(member_id))
        protected.discard(int(attacker_id))
        return protected
    finally:
        conn.close()


def warehouse(alliance_id):
    conn=database.get_connection()
    try:
        rows=conn.execute("""
            SELECT item_id,quantity FROM alliance_warehouse
            WHERE alliance_id=? AND quantity>0 ORDER BY item_id
        """,(alliance_id,)).fetchall()
        return {r[0]:r[1] for r in rows if safe_shop_item(r[0])}
    finally:
        conn.close()

def safe_shop_item(item_id):
    # فروشگاه اتحاد فقط کالاهای اقتصادی و غیررزمی را می‌پذیرد.
    for category in ("civilian", "mines"):
        for item in shop.SHOP_ITEMS.get(category, []):
            if item.get("id") == item_id:
                return item
    return None


def item_name(item_id):
    item = shop.find_item(item_id)
    return item.get("name", item_id) if item else str(item_id)


def warehouse_text(alliance_id):
    stock = warehouse(alliance_id)
    if not stock:
        return "انبار اتحاد خالی است."
    return "\n".join(f"• {item_name(item_id)} × {money(qty)}" for item_id, qty in stock.items())


def notify_members(alliance_id, text, only_ids=None):
    ids = only_ids if only_ids is not None else [m["user_id"] for m in get_members(alliance_id)]
    if not send_message:
        return
    for user_id in ids:
        try:
            send_message(user_id, text)
        except Exception as error:
            print(f"Alliance Notify Error: {error}")


def random_challenge_xp(period, code):
    """پاداش تصادفیِ غیررُند؛ چالش سخت‌تر در بازه بالاتری قرار می‌گیرد."""
    if period == "daily":
        hard = {
            "daily_treasury_50m", "daily_shop_quantity", "daily_distribution",
            "daily_recruit", "daily_active_members", "daily_donors",
        }
        medium = {"daily_victory_1", "daily_shop_purchase", "daily_donation_2"}
        low_range, mid_range, high_range = (1001, 1250), (1251, 1500), (1501, 1699)
    elif period == "weekly":
        hard = {
            "weekly_treasury_500m", "weekly_shop_quantity", "weekly_recruit_4",
            "weekly_active_10", "weekly_challenges_5",
        }
        medium = {"weekly_attack_60", "weekly_victory_8", "weekly_shop_8", "weekly_distribution_15"}
        low_range, mid_range, high_range = (3001, 4300), (4301, 5600), (5601, 6999)
    elif period == "hourly":
        hard = {"hourly_treasury_100m"}
        medium = {"hourly_shop_3"}
        low_range, mid_range, high_range = (501, 750), (751, 950), (951, 1199)
    else:
        return None

    bounds = high_range if code in hard else mid_range if code in medium else low_range
    value = random.randint(*bounds)
    while value % 100 == 0:
        value = random.randint(*bounds)
    return value


def daily_templates():
    return [
        ("daily_attack_5","۵ حمله موفق ثبت کنید","اعضای شرکت‌کننده در مجموع ۵ حمله موفق در بازی ثبت کنند.","attack",5,1200,200_000_000,0),
        ("daily_victory_1","در یک نبرد پیروز شوید","یک پیروزی موفق توسط اعضای شرکت‌کننده ثبت شود.","victory",1,1800,250_000_000,0),
        ("daily_donation_2","دو بار خزانه را شارژ کنید","اعضای شرکت‌کننده دست‌کم دو بار به خزانه اتحاد کمک مالی کنند.","donation",2,1400,200_000_000,0),
        ("daily_treasury_50m","۵۰ میلیون به خزانه اضافه کنید","مجموع کمک‌های مالی ثبت‌شده به ۵۰ میلیون برسد.","treasury_amount",50_000_000,2200,300_000_000,0),
        ("daily_shop_purchase","یک خرید گروهی انجام دهید","یک خرید موفق از فروشگاه اتحاد ثبت شود.","shop_purchase",1,1600,250_000_000,0),
        ("daily_shop_quantity","۱۰ قلم برای انبار تهیه کنید","مجموع تعداد کالاهای خریداری‌شده برای انبار به ۱۰ برسد.","shop_quantity",10,2500,350_000_000,0),
        ("daily_distribution","منابع را بین اعضا توزیع کنید","دو عملیات توزیع از انبار اتحاد انجام شود.","distribution",2,2000,300_000_000,0),
        ("daily_recruit","یک عضو تازه جذب کنید","یک بازیکن جدید به عضویت اتحاد درآید.","member_join",1,2800,400_000_000,0),
        ("daily_active_members","سه عضو را فعال کنید","سه عضو متفاوت در مأموریت‌ها مشارکت کنند.","active_members",3,3000,450_000_000,0),
        ("daily_donors","از دو عضو کمک بگیرید","دو عضو متفاوت به خزانه کمک مالی کنند.","donation_members",2,2600,400_000_000,0),
    ]

def weekly_templates():
    return [
        ("weekly_attack_60","۶۰ حمله موفق ثبت کنید","مجموع حملات موفق اعضای شرکت‌کننده در طول هفته به ۶۰ برسد.","attack",60,30000,500_000_000,0),
        ("weekly_victory_8","۸ پیروزی به دست آورید","اعضای شرکت‌کننده در مجموع ۸ پیروزی ثبت کنند.","victory",8,45000,650_000_000,0),
        ("weekly_donation_15","۱۵ کمک مالی به خزانه انجام دهید","در طول هفته ۱۵ واریز جداگانه به خزانه ثبت شود.","donation",15,35000,550_000_000,0),
        ("weekly_treasury_500m","۵۰۰ میلیون به خزانه اضافه کنید","مجموع کمک‌های مالی این مأموریت به ۵۰۰ میلیون برسد.","treasury_amount",500_000_000,60000,800_000_000,0),
        ("weekly_shop_8","۸ خرید از فروشگاه اتحاد انجام دهید","هشت خرید موفق و جداگانه برای انبار اتحاد ثبت شود.","shop_purchase",8,55000,750_000_000,0),
        ("weekly_shop_quantity","۱۰۰ قلم کالا تهیه کنید","تعداد کل کالاهای خریداری‌شده برای انبار به ۱۰۰ برسد.","shop_quantity",100,75000,900_000_000,0),
        ("weekly_distribution_15","۱۵ بار از انبار پشتیبانی کنید","۱۵ عملیات توزیع از انبار اتحاد انجام شود.","distribution",15,65000,850_000_000,0),
        ("weekly_recruit_4","چهار عضو جدید جذب کنید","چهار بازیکن جدید در طول هفته به اتحاد بپیوندند.","member_join",4,80000,1_000_000_000,0),
        ("weekly_active_10","۱۰ عضو متفاوت را فعال کنید","ده عضو متفاوت در مأموریت‌ها مشارکت کنند.","active_members",10,90000,1_000_000_000,0),
        ("weekly_challenges_5","پنج مأموریت دیگر را کامل کنید","اتحاد باید پنج مأموریت روزانه یا هفتگی دیگر را با موفقیت به پایان برساند.","challenge_completed",5,100000,1_000_000_000,0),
    ]

def hourly_templates():
    return [
        ("hourly_donation_3","۳ کمک مالی به خزانه انجام دهید","اعضای اتحاد باید در مجموع سه کمک مالی جداگانه به خزانه انجام دهند. شروع فقط با رهبر اتحاد است.","donation",3,3_500,350_000_000,0),
        ("hourly_treasury_100m","۱۰۰ میلیون به خزانه اضافه کنید","اعضای اتحاد باید در مجموع ۱۰۰ میلیون به خزانه اتحاد اضافه کنند. شروع فقط با رهبر اتحاد است.","treasury_amount",100_000_000,4_250,450_000_000,0),
        ("hourly_shop_3","۳ خرید گروهی انجام دهید","اعضای اتحاد باید سه خرید موفق از فروشگاه اتحاد ثبت کنند. شروع فقط با رهبر اتحاد است.","shop_purchase",3,4_750,550_000_000,0),
    ]


def cycle_keys():
    current = datetime.now(TEHRAN)
    daily = current.strftime("%Y-%m-%d")
    # هفته بازی از شنبه آغاز می‌شود.
    days_since_saturday = (current.weekday() + 2) % 7
    saturday = (current - timedelta(days=days_since_saturday)).date()
    weekly = saturday.strftime("%Y-%m-%d")
    return daily, weekly

def ensure_challenges(alliance_id):
    daily_key,weekly_key=cycle_keys()
    conn=database.get_connection()
    try:
        # با شروع چرخه جدید، چالش‌های چرخه قبلی و مشارکت‌هایشان پاک می‌شوند.
        stale_rows = conn.execute("""
            SELECT id FROM alliance_challenges
            WHERE alliance_id=? AND (
                (period IN ('daily','hourly') AND cycle_key<>?) OR
                (period='weekly' AND cycle_key<>?)
            )
        """, (alliance_id, daily_key, weekly_key)).fetchall()
        for (old_id,) in stale_rows:
            conn.execute("DELETE FROM alliance_challenge_events WHERE challenge_id=?", (old_id,))
            conn.execute("DELETE FROM alliance_challenge_participants WHERE challenge_id=?", (old_id,))
            conn.execute("DELETE FROM alliance_challenges WHERE id=?", (old_id,))

        # حذف چالش‌های ساعتی قدیمیِ دارای محدودیت زمانی از چرخه امروز.
        legacy_hourly = conn.execute("""
            SELECT id FROM alliance_challenges
            WHERE alliance_id=? AND period='hourly' AND cycle_key=?
              AND code IN ('hourly_no_country_destroy','hourly_no_attack','hourly_treasury')
        """, (alliance_id, daily_key)).fetchall()
        for (old_id,) in legacy_hourly:
            conn.execute("DELETE FROM alliance_challenge_events WHERE challenge_id=?", (old_id,))
            conn.execute("DELETE FROM alliance_challenge_participants WHERE challenge_id=?", (old_id,))
            conn.execute("DELETE FROM alliance_challenges WHERE id=?", (old_id,))

        # حذف الگوهای تکراری قدیمی.
        legacy_rows=conn.execute("""
            SELECT id FROM alliance_challenges
            WHERE alliance_id=? AND code IN ('daily_attacks','daily_victories','weekly_attacks','weekly_victories')
        """,(alliance_id,)).fetchall()
        for (legacy_id,) in legacy_rows:
            conn.execute("DELETE FROM alliance_challenge_events WHERE challenge_id=?",(legacy_id,))
            conn.execute("DELETE FROM alliance_challenge_participants WHERE challenge_id=?",(legacy_id,))
            conn.execute("DELETE FROM alliance_challenges WHERE id=?",(legacy_id,))
        groups=(("daily",daily_key,daily_templates()),("weekly",weekly_key,weekly_templates()),("hourly",daily_key,hourly_templates()))
        for period,key,templates in groups:
            for code,title,description,event_type,target,xp_reward,money_reward,duration_seconds in templates:
                conn.execute("""
                    INSERT OR IGNORE INTO alliance_challenges
                    (alliance_id,period,cycle_key,code,title,description,event_type,target,
                     xp_reward,money_reward,status,created_at,duration_seconds)
                    VALUES(?,?,?,?,?,?,?,?,?,?,'active',?,?)
                """,(alliance_id,period,key,code,title,description,event_type,target,
                     random_challenge_xp(period, code),
                     money_reward,now(),duration_seconds))

        # ردیف‌های همین چرخه که قبل از این نسخه ساخته شده‌اند نیز فقط یک‌بار
        # به بازه XP جدید منتقل می‌شوند؛ مقادیر تصادفی معتبر دست‌نخورده می‌مانند.
        old_daily = conn.execute("""
            SELECT id,code FROM alliance_challenges
            WHERE alliance_id=? AND period='daily' AND cycle_key=?
              AND (xp_reward<1001 OR xp_reward>1699 OR xp_reward%100=0)
        """,(alliance_id,daily_key)).fetchall()
        for challenge_id, code in old_daily:
            conn.execute("UPDATE alliance_challenges SET xp_reward=? WHERE id=?",
                         (random_challenge_xp("daily",code),challenge_id))

        old_weekly = conn.execute("""
            SELECT id,code FROM alliance_challenges
            WHERE alliance_id=? AND period='weekly' AND cycle_key=?
              AND (xp_reward<3001 OR xp_reward>6999 OR xp_reward%100=0)
        """,(alliance_id,weekly_key)).fetchall()
        for challenge_id, code in old_weekly:
            conn.execute("UPDATE alliance_challenges SET xp_reward=? WHERE id=?",
                         (random_challenge_xp("weekly",code),challenge_id))

        old_hourly = conn.execute("""
            SELECT id,code FROM alliance_challenges
            WHERE alliance_id=? AND period='hourly' AND cycle_key=?
              AND (xp_reward<501 OR xp_reward>1199 OR xp_reward%100=0)
        """,(alliance_id,daily_key)).fetchall()
        for challenge_id, code in old_hourly:
            conn.execute("UPDATE alliance_challenges SET xp_reward=? WHERE id=?",
                         (random_challenge_xp("hourly",code),challenge_id))

        conn.commit()
    finally:
        conn.close()

def current_challenges(alliance_id,period=None):
    ensure_challenges(alliance_id)
    check_timed_challenges(alliance_id)
    daily_key,weekly_key=cycle_keys()
    conn=database.get_connection()
    try:
        if period=="daily":
            rows=conn.execute("SELECT * FROM alliance_challenges WHERE alliance_id=? AND period='daily' AND cycle_key=? ORDER BY id",(alliance_id,daily_key)).fetchall()
        elif period=="weekly":
            rows=conn.execute("SELECT * FROM alliance_challenges WHERE alliance_id=? AND period='weekly' AND cycle_key=? ORDER BY id",(alliance_id,weekly_key)).fetchall()
        elif period=="hourly":
            rows=conn.execute("SELECT * FROM alliance_challenges WHERE alliance_id=? AND period='hourly' AND cycle_key=? ORDER BY id",(alliance_id,daily_key)).fetchall()
        else:
            rows=conn.execute("""
                SELECT * FROM alliance_challenges WHERE alliance_id=? AND
                ((period='daily' AND cycle_key=?) OR (period='weekly' AND cycle_key=?) OR (period='hourly' AND cycle_key=?))
                ORDER BY CASE period WHEN 'daily' THEN 0 WHEN 'weekly' THEN 1 ELSE 2 END,id
            """,(alliance_id,daily_key,weekly_key,daily_key)).fetchall()
        names=["id","alliance_id","period","cycle_key","code","title","description","event_type",
               "target","progress","xp_reward","money_reward","status","completed_at","created_at",
               "started_at","expires_at","started_by","duration_seconds"]
        return [dict(zip(names,row)) for row in rows]
    finally:
        conn.close()

def challenge_participant(challenge_id, user_id):
    conn = database.get_connection()
    try:
        return conn.execute("""
            SELECT started_at, contribution FROM alliance_challenge_participants
            WHERE challenge_id=? AND user_id=?
        """, (challenge_id, user_id)).fetchone()
    finally:
        conn.close()


def start_challenge(user_id,challenge_id):
    alliance=get_user_alliance(user_id)
    if not alliance: return False,"برای شرکت در مأموریت باید عضو اتحاد باشید."
    ensure_challenges(alliance["id"])
    conn=database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("""
            SELECT alliance_id,status,cycle_key,period,duration_seconds,title
            FROM alliance_challenges WHERE id=?
        """,(challenge_id,)).fetchone()
        if not row or row[0]!=alliance["id"]:
            conn.rollback(); return False,"این مأموریت برای اتحاد شما نیست."
        daily_key,weekly_key=cycle_keys()
        expected_key = weekly_key if row[3]=="weekly" else daily_key
        if row[2]!=expected_key:
            conn.rollback(); return False,"چرخه این مأموریت به پایان رسیده است."

        # در هر دسته فقط یک چالش برای کل اتحاد اجرا می‌شود؛ همه اعضا روی همان کار می‌کنند.
        running = conn.execute("""
            SELECT id,title FROM alliance_challenges
            WHERE alliance_id=? AND period=? AND cycle_key=? AND status='running'
            LIMIT 1
        """,(alliance["id"],row[3],expected_key)).fetchone()
        if running:
            if int(running[0]) == int(challenge_id):
                started = now()
                conn.execute("""
                    INSERT OR IGNORE INTO alliance_challenge_participants
                    (challenge_id,user_id,started_at,contribution)
                    SELECT ?,user_id,?,0 FROM alliance_members WHERE alliance_id=?
                """,(challenge_id,started,alliance["id"]))
                conn.commit()
                return True,f"مأموریت «{row[5]}» در حال اجراست و همه اعضای اتحاد در آن شرکت دارند."
            conn.rollback()
            return False,f"مأموریت «{running[1]}» هنوز تمام نشده است. اعضا باید ابتدا همان مأموریت را کامل کنند."

        if row[1]!="active":
            conn.rollback(); return False,"این مأموریت قبلاً تکمیل شده یا دیگر قابل انتخاب نیست."

        if row[3]=="hourly":
            if not is_leader(user_id):
                conn.rollback()
                return False,"شما نمی‌توانید این مأموریت را آغاز کنید؛ فقط رهبر اتحاد می‌تواند مأموریت‌های ساعتی را آغاز کند."
            running=conn.execute("SELECT 1 FROM alliance_challenges WHERE alliance_id=? AND period='hourly' AND cycle_key=? AND status='running' LIMIT 1",(alliance["id"],expected_key)).fetchone()
            if running:
                conn.rollback(); return False,"یک مأموریت ساعتی در حال اجراست."
            started=now()
            changed=conn.execute("UPDATE alliance_challenges SET status='running',started_at=?,expires_at=NULL,started_by=?,duration_seconds=0 WHERE id=? AND status='active'",(started,user_id,challenge_id))
            if changed.rowcount!=1:
                conn.rollback(); return False,"آغاز مأموریت انجام نشد."
            conn.execute("""
                INSERT OR IGNORE INTO alliance_challenge_participants(challenge_id,user_id,started_at,contribution)
                SELECT ?,user_id,?,0 FROM alliance_members WHERE alliance_id=?
            """,(challenge_id,started,alliance["id"]))
            conn.commit()
            return True,f"مأموریت ساعتی «{row[5]}» آغاز شد و همه اعضای فعلی اتحاد در آن شرکت دارند."
        started=now()
        changed=conn.execute("""
            UPDATE alliance_challenges
            SET status='running',started_at=?,started_by=?,expires_at=NULL,duration_seconds=0
            WHERE id=? AND status='active'
        """,(started,user_id,challenge_id))
        if changed.rowcount!=1:
            conn.rollback(); return False,"آغاز مأموریت انجام نشد."
        conn.execute("""
            INSERT OR IGNORE INTO alliance_challenge_participants(challenge_id,user_id,started_at,contribution)
            SELECT ?,user_id,?,0 FROM alliance_members WHERE alliance_id=?
        """,(challenge_id,started,alliance["id"]))
        conn.commit()
        return True,"مأموریت آغاز شد؛ همه اعضای اتحاد در آن شرکت می‌کنند و فعالیت‌های بعد از شروع محاسبه می‌شوند."
    except Exception as error:
        conn.rollback(); print(f"Alliance Challenge Start Error: {error}")
        return False,"آغاز مأموریت انجام نشد."
    finally:
        conn.close()

def apply_challenge_reward(cur,alliance_id,actor_id,challenge_id,xp_reward,money_reward,title):
    row = cur.execute(
        "SELECT xp FROM alliances WHERE id=? AND status='active'",
        (alliance_id,)
    ).fetchone()
    if not row:
        return

    old_xp = max(0, int(row[0] or 0))
    old_level = level_info(old_xp)[0]
    new_xp = old_xp + max(0, int(xp_reward))
    new_level = level_info(new_xp)[0]

    level_rewards = [
        (level, treasury_reward_for_reached_level(level))
        for level in range(old_level + 1, new_level + 1)
    ]
    level_bonus = sum(amount for _, amount in level_rewards)
    total_treasury_addition = int(money_reward) + level_bonus

    cur.execute(
        "UPDATE alliances SET xp=?,treasury=treasury+? WHERE id=? AND status='active'",
        (new_xp, total_treasury_addition, alliance_id)
    )
    add_tx(
        cur, alliance_id, actor_id, "challenge_reward",
        amount=int(money_reward),
        note=f"challenge_id={challenge_id};xp={int(xp_reward)};{title}"
    )
    for reached_level, amount in level_rewards:
        add_tx(
            cur, alliance_id, actor_id, "level_up_reward",
            amount=amount,
            note=f"پاداش ارتقای اتحاد به سطح {reached_level}"
        )


def check_timed_challenges(alliance_id=None):
    # چالش‌ها دیگر زمان انقضا ندارند؛ چرخه روزانه/هفتگی آن‌ها را ریست می‌کند.
    return


def record_challenge_event(user_id,event_type,event_key,amount=1):
    if not settings.is_enabled("alliances_enabled"):
        return
    alliance=get_user_alliance(user_id)
    if not alliance:
        return
    timestamp=now()
    amount=max(1,int(amount or 1))
    daily_key,weekly_key=cycle_keys()
    completed=[]; failed=[]
    event_map={
        "attack":["attack","active_members"],
        "victory":["victory","active_members"],
        "donation":["donation","treasury_amount","donation_members","active_members"],
        "shop_purchase":["shop_purchase","shop_quantity","shop_buyers","active_members"],
        "distribution":["distribution","active_members"],
        "member_join":["member_join","active_members"],
        "challenge_completed":["challenge_completed"],
    }
    mapped=event_map.get(event_type,[])
    conn=database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        for challenge_event_type in mapped:
            rows=conn.execute("""
                SELECT id,target,progress,xp_reward,money_reward,title
                FROM alliance_challenges
                WHERE alliance_id=? AND period IN ('daily','weekly','hourly')
                  AND ((period IN ('daily','hourly') AND cycle_key=?) OR (period='weekly' AND cycle_key=?))
                  AND event_type=? AND status='running'
            """,(alliance["id"],daily_key,weekly_key,challenge_event_type)).fetchall()
            for cid,target,progress,xp,money_reward,title in rows:
                participant=conn.execute("""
                    SELECT started_at FROM alliance_challenge_participants WHERE challenge_id=? AND user_id=?
                """,(cid,user_id)).fetchone()
                if participant and int(participant[0])>timestamp:
                    continue
                if not participant:
                    conn.execute("""
                        INSERT OR IGNORE INTO alliance_challenge_participants
                        (challenge_id,user_id,started_at,contribution)
                        VALUES(?,?,?,0)
                    """,(cid,user_id,timestamp))
                unique_types=("active_members","donation_members","shop_buyers")
                dedupe=f"{challenge_event_type}:{user_id}" if challenge_event_type in unique_types else str(event_key)
                inserted=conn.execute("""
                    INSERT OR IGNORE INTO alliance_challenge_events(challenge_id,event_key,user_id,created_at)
                    VALUES(?,?,?,?)
                """,(cid,dedupe,user_id,timestamp))
                if inserted.rowcount==0:
                    continue
                delta=amount if challenge_event_type in ("treasury_amount","shop_quantity") else 1
                new_progress=min(int(target),int(progress)+delta)
                if participant:
                    conn.execute("UPDATE alliance_challenge_participants SET contribution=contribution+? WHERE challenge_id=? AND user_id=?",(delta,cid,user_id))
                conn.execute("UPDATE alliance_challenges SET progress=? WHERE id=? AND status IN ('active','running')",(new_progress,cid))
                if new_progress>=int(target):
                    changed=conn.execute("UPDATE alliance_challenges SET status='completed',completed_at=? WHERE id=? AND status IN ('active','running')",(timestamp,cid))
                    if changed.rowcount==1:
                        apply_challenge_reward(conn,alliance["id"],user_id,cid,xp,money_reward,title)
                        completed.append((cid,title,xp,money_reward))
        conn.commit()
    except Exception as error:
        conn.rollback(); print(f"Alliance Challenge Event Error: {error}")
    finally:
        conn.close()

    for title in failed:
        notify_members(alliance["id"],f"❌ مأموریت ساعتی ناموفق شد.\n\n{title}\nشرط مأموریت نقض شد؛ پاداشی تعلق نگرفت.")
    for cid,title,xp,money_reward in completed:
        notify_members(alliance["id"],f"🏆 مأموریت اتحاد تکمیل شد!\n\n{title}\n✨ پاداش اتحاد: {money(xp)} XP\n💰 پاداش خزانه: {money(money_reward)}")
        if event_type!="challenge_completed":
            record_challenge_event(user_id,"challenge_completed",f"completed:{cid}")

def challenge_period_label(period):
    return {"daily": "روزانه", "weekly": "هفتگی", "hourly": "ساعتی"}.get(period, "اتحاد")


def mission_number(index):
    return persian_digits(f"{index:02d}")


def show_challenges(chat_id, user_id, message_id, period=None, page=0):
    alliance = get_user_alliance(user_id)
    if not alliance:
        edit_or_send(chat_id, message_id, "شما عضو هیچ اتحادی نیستید.", inline([[btn("بازگشت", "alliance")]]))
        return

    if period is None:
        body = (
            f"🏆 مأموریت‌های اتحاد «{alliance['name']}»\n"
            f"⭐ سطح {persian_digits(alliance['level'])}  |  ✨ {money(alliance['xp'])} XP\n\n"
            "بازه مأموریت را انتخاب کنید:"
        )
        rows = [
            [btn("📅 روزانه", "alliance_challenges_daily"),
             btn("🗓 هفتگی", "alliance_challenges_weekly")],
            [btn("⏱ ساعتی", "alliance_challenges_hourly")],
            [btn("🔙 بازگشت", "alliance_my")],
        ]
        edit_or_send(chat_id, message_id, body, inline(rows))
        return

    challenges = current_challenges(alliance["id"], period)
    per_page = 5
    total_pages = max(1, (len(challenges) + per_page - 1) // per_page)
    try:
        page = max(0, min(int(page), total_pages - 1))
    except (TypeError, ValueError):
        page = 0

    first_index = page * per_page
    page_challenges = challenges[first_index:first_index + per_page]
    lines = [
        f"🏆 مأموریت‌های {challenge_period_label(period)}",
        f"اتحاد: {alliance['name']}",
        f"📄 صفحه {persian_digits(page + 1)} از {persian_digits(total_pages)}",
        ""
    ]
    rows = []
    mission_buttons = []

    for offset, item in enumerate(page_challenges):
        index = first_index + offset + 1
        progress = min(int(item["progress"] or 0), int(item["target"] or 0))
        target = int(item["target"] or 0)
        marker = (
            "🔵" if item["status"] == "running"
            else "🔴" if item["status"] in ("completed", "failed")
            else "⚪"
        )
        lines.append(
            f"{marker} Mission {persian_digits(index)}  ·  "
            f"{persian_digits(money(progress))} / {persian_digits(money(target))}  ·  "
            f"⭐ {persian_digits(money(item['xp_reward']))} XP"
        )

        button = {
            "text": f"Mission {index} · {persian_digits(money(item['xp_reward']))} XP",
            "callback_data": f"alliance_challenge_{item['id']}_{page}",
        }
        if item["status"] == "running":
            button["text"] = f"🔵 {button['text']}"
            button["style"] = "primary"
        elif item["status"] in ("completed", "failed"):
            button["text"] = f"🔴 {button['text']}"
            button["style"] = "danger"
        mission_buttons.append(button)

    if not challenges:
        lines.append("در این بازه مأموریتی ثبت نشده است.")

    for offset in range(0, len(mission_buttons), 3):
        rows.append(mission_buttons[offset:offset + 3])

    if page > 0:
        previous_button = btn("◀️ صفحه قبل", f"alliance_challenges_page_{period}_{page - 1}")
    else:
        previous_button = {"text": "◀️ صفحه قبل", "disabled": {}}

    if page < total_pages - 1:
        next_button = btn("صفحه بعد ▶️", f"alliance_challenges_page_{period}_{page + 1}")
    else:
        next_button = {"text": "صفحه بعد ▶️", "disabled": {}}

    # نشانگر صفحه همیشه غیرفعال و بدون رنگ است؛ مشابه انتخاب کشور.
    page_button = {"text": f"{page + 1} / {total_pages}", "disabled": {}}
    rows.append([previous_button, page_button, next_button])

    rows.append([
        btn("🔙 بازه‌های مأموریت", "alliance_challenges"),
        btn("بازگشت به اتحاد", "alliance_my"),
    ])
    edit_or_send(chat_id, message_id, "\n".join(lines), inline(rows))


def show_challenge_detail(chat_id, user_id, message_id, challenge_id, page=0):
    alliance = get_user_alliance(user_id)
    if not alliance:
        return
    all_challenges = current_challenges(alliance["id"])
    challenge = next(
        (item for item in all_challenges if item["id"] == challenge_id),
        None
    )
    if not challenge:
        edit_or_send(
            chat_id, message_id, "این مأموریت دیگر در دسترس نیست.",
            inline([[btn("مأموریت‌ها", "alliance_challenges")]])
        )
        return

    conn = database.get_connection()
    try:
        people = conn.execute(
            "SELECT user_id,contribution FROM alliance_challenge_participants "
            "WHERE challenge_id=? ORDER BY contribution DESC",
            (challenge_id,)
        ).fetchall()
    finally:
        conn.close()

    progress = min(int(challenge["progress"] or 0), int(challenge["target"] or 0))
    target = int(challenge["target"] or 0)
    lines = [
        f"🏆 {challenge['title']}",
        f"بازه: {challenge_period_label(challenge['period'])}",
        "",
        challenge["description"],
        "",
        f"📊 پیشرفت: {persian_digits(money(progress))} / {persian_digits(money(target))}",
        f"✨ پاداش اتحاد: {persian_digits(money(challenge['xp_reward']))} XP",
        f"💰 پاداش خزانه: {money(challenge['money_reward'])}",
        f"👥 مشارکت‌کنندگان: {persian_digits(len(people))} نفر",
    ]

    for member_id, contribution in people[:10]:
        lines.append(f"• {user_label(member_id)}: {money(contribution)}")

    # اگر مأموریت دیگری از همین بازه در حال اجرا باشد، شروع این یکی ممنوع است.
    period_running = next(
        (item for item in all_challenges
         if item["period"] == challenge["period"] and item["status"] == "running"),
        None
    )

    rows = []
    if challenge["status"] == "completed":
        lines.append("\n🔴 این مأموریت تکمیل شده است.")
    elif challenge["status"] == "failed":
        lines.append("\n🔴 این مأموریت به پایان رسیده است.")
    elif challenge["status"] == "running":
        lines.append("\n🔵 این مأموریت در حال اجراست.")
    elif period_running:
        lines.append("\nیک مأموریت دیگر از این بازه در حال اجراست؛ پس از پایان آن می‌توانید این مأموریت را آغاز کنید.")
    else:
        label = "▶️ آغاز مأموریت (فقط رهبر)" if challenge["period"] == "hourly" else "▶️ آغاز مأموریت"
        rows.append([btn(label, f"alliance_ch_start_{challenge_id}_{challenge['period']}_{page}")])

    rows.append([
        btn("🔙 بازگشت",
            f"alliance_challenges_page_{challenge['period']}_{page}")
    ])
    edit_or_send(chat_id, message_id, "\n".join(lines), inline(rows))

def list_alliances(page=0, per_page=6):
    conn=database.get_connection()
    try:
        total=conn.execute("SELECT COUNT(*) FROM alliances WHERE status='active'").fetchone()[0]
        rows=conn.execute("""
            SELECT a.id,a.name,a.leader_id,a.xp,a.join_mode,
                   (SELECT COUNT(*) FROM alliance_members m WHERE m.alliance_id=a.id)
            FROM alliances a WHERE a.status='active'
            ORDER BY a.xp DESC,a.created_at ASC LIMIT ? OFFSET ?
        """,(per_page,page*per_page)).fetchall()
        items=[]
        for r in rows:
            level,_,_=level_info(r[3])
            items.append({"id":r[0],"name":r[1],"leader_id":r[2],"xp":r[3],"level":level,
                          "join_mode":r[4],"members":r[5],"capacity":capacity_for_level(level)})
        return items,total
    finally:
        conn.close()

def alliance_menu_keyboard(alliance=None):
    if alliance:
        rows = [
            [btn("🤝 پروفایل اتحاد من", "alliance_my")],
            [btn("🏆 مأموریت‌های اتحاد", "alliance_challenges")],
            [btn("💰 خزانه", "alliance_treasury"), btn("📦 انبار", "alliance_warehouse")],
            [btn("👥 اعضا و مدیریت", "alliance_manage")],
            [btn("🔎 اتحادهای دیگر", "alliance_list_0")],
        ]
        if alliance["role"] in ("leader", "deputy", "admin"):
            rows.insert(3, [btn("🛒 فروشگاه اتحاد", "alliance_shop")])
    else:
        rows = [
            [btn("🏰 ساخت اتحاد", "alliance_create")],
            [btn("🔎 مشاهده اتحادها", "alliance_list_0")],
        ]
    rows.append([btn("🔙 بازگشت به منوی اصلی", "back_main_menu")])
    return inline(rows)


def show_alliance_menu(chat_id, user_id, message_id=None):
    alliance = get_user_alliance(user_id)
    if alliance:
        body = (
            f"🏰 منوی اتحاد\n\n"
            f"اتحاد: {alliance['name']}\n"
            f"👤 نقش شما: {role_name(alliance['role'])}\n"
            f"⭐ سطح: {alliance['level']} | 👥 ظرفیت: {member_count(alliance['id'])}/{alliance['capacity']}\n"
            f"✨ XP: {money(alliance['xp'])}\n\nگزینه موردنظر را انتخاب کنید:"
        )
    else:
        body = "🏰 منوی اتحادها\n\nشما عضو هیچ اتحادی نیستید. می‌توانید اتحاد بسازید یا پروفایل اتحادهای موجود را ببینید."
    edit_or_send(chat_id, message_id, body, alliance_menu_keyboard(alliance))


def role_name(role):
    return {"leader": "👑 مالک اتحاد", "admin": "🌐 سازمان ملل (ادمین)", "deputy": "🛡️ نایب‌سالار", "member": "👤 عضو عادی"}.get(role, "👤 عضو")


def profile_text(alliance):
    members=member_count(alliance["id"])
    join_text="عضویت آزاد" if alliance["join_mode"]=="open" else "عضویت با تأیید مالک"
    level,progress,needed=level_info(alliance["xp"])
    xp_line=f"✨ XP: {money(alliance['xp'])}"
    if level<MAX_LEVEL:
        xp_line+=f" ({money(progress)} از {money(needed)} تا سطح بعدی)"
    return (
        f"🏰 {alliance['name']}\n"
        f"👑 مالک: {user_label(alliance['leader_id'])}\n"
        f"⭐ سطح اتحاد: {level}/100\n"
        f"👥 اعضا: {members}/{capacity_for_level(level)}\n"
        f"{xp_line}\n"
        f"🔐 وضعیت عضویت: {join_text}\n\n"
        f"📜 توضیحات:\n{alliance.get('description') or 'توضیحی ثبت نشده است.'}"
    )

def show_profile(chat_id, user_id, message_id, alliance_id, show_join=True, custom_rows=None):
    alliance = get_alliance(alliance_id)
    if not alliance:
        edit_or_send(chat_id, message_id, "این اتحاد وجود ندارد.", inline([[btn("بازگشت", "alliance_list_0")]]))
        return
    current = get_user_alliance(user_id)
    rows = []
    if custom_rows is not None:
        rows = custom_rows
    else:
        if current and current["id"] == alliance_id:
            rows.append([btn("⚙️ تنظیم پروفایل اتحاد", "alliance_profile_settings")])
            rows.append([btn("🏆 مأموریت‌ها", "alliance_challenges")])
        elif current is None and show_join:
            conn = database.get_connection()
            try:
                pending = conn.execute("SELECT 1 FROM alliance_requests WHERE alliance_id=? AND user_id=?", (alliance_id, user_id)).fetchone()
            finally:
                conn.close()
            if pending:
                rows.append([btn("⏳ درخواست شما در انتظار بررسی است", "alliance_noop")])
            else:
                rows.append([btn("🤝 درخواست عضویت", f"alliance_join_{alliance_id}")])
        rows.append([btn("👥 مشاهده اعضا", f"alliance_public_members_{alliance_id}")])
        rows.append([btn("🔙 بازگشت", "alliance_list_0")])
    markup = inline(rows)
    caption = profile_text(alliance)
    if alliance.get("photo_file_id") and send_photo:
        try:
            sent = send_photo(chat_id, alliance["photo_file_id"], caption, markup)
            new_message_id = sent_id(sent)
            if new_message_id:
                profile_photo_messages.add(new_message_id)
                if message_id is not None:
                    try:
                        if delete_message:
                            delete_message(chat_id, message_id)
                        profile_photo_messages.discard(message_id)
                    except Exception as error:
                        print(f"Alliance Previous Message Delete Error: {error}")
                return
            print("Alliance Profile Photo Error: sendPhoto returned no message_id")
        except Exception as error:
            print(f"Alliance Profile Photo Error: {error}")
    edit_or_send(chat_id, message_id, caption, markup)


def show_alliance_list(chat_id, user_id, message_id, page=0):
    items, total = list_alliances(page)
    if not items:
        edit_or_send(chat_id, message_id, "هنوز اتحادی ساخته نشده است.", inline([[btn("ساخت اتحاد", "alliance_create")], [btn("بازگشت", "alliance")]]))
        return
    lines = ["🔎 فهرست اتحادها", ""]
    rows = []
    for item in items:
        mode = "آزاد" if item["join_mode"] == "open" else "با تأیید"
        lines.append(
            f"🏰 {item['name']} | سطح {item['level']}\n"
            f"👥 {item['members']}/{item['capacity']} | عضویت: {mode}\n"
        )
        rows.append([btn(f"مشاهده {item['name']}", f"alliance_view_{item['id']}")])
    nav = []
    if page > 0:
        nav.append(btn("⬅️ قبلی", f"alliance_list_{page-1}"))
    if (page + 1) * 6 < total:
        nav.append(btn("بعدی ➡️", f"alliance_list_{page+1}"))
    if nav:
        rows.append(nav)
    rows.append([btn("🔙 بازگشت", "alliance")])
    edit_or_send(chat_id, message_id, "\n".join(lines), inline(rows))


def show_my_alliance(chat_id, user_id, message_id):
    alliance = get_user_alliance(user_id)
    if not alliance:
        show_alliance_menu(chat_id, user_id, message_id)
        return
    # پروفایل شخصی هم دقیقاً با یک پیام عکس + کپشن نمایش داده می‌شود.
    rows = [
        [btn("🏆 مأموریت‌های اتحاد", "alliance_challenges")],
        [btn("👥 اعضا و مدیریت", "alliance_manage")],
        [btn("💰 خزانه", "alliance_treasury"), btn("📦 انبار", "alliance_warehouse")],
        [btn("🔙 منوی اتحاد", "alliance")],
    ]
    if is_leader(user_id):
        rows.insert(1, [btn("⚙️ تنظیمات پروفایل", "alliance_profile_settings")])
    show_profile(chat_id, user_id, message_id, alliance["id"], show_join=False, custom_rows=rows)


def show_members(chat_id, user_id, message_id, alliance_id, manage=False):
    alliance = get_alliance(alliance_id)
    if not alliance:
        return
    members = get_members(alliance_id)
    lines = [f"👥 اعضای اتحاد «{alliance['name']}»", ""]
    rows = []
    for member in members:
        lines.append(f"{role_name(member['role'])}: {member['country'] or user_label(member['user_id'])}")
        if manage and user_id != member["user_id"]:
            if is_leader(user_id) or (get_user_alliance(user_id) and get_user_alliance(user_id)["role"] == "deputy" and member["role"] == "member"):
                rows.append([btn(f"مدیریت {member['country'] or member['user_id']}", f"alliance_member_{member['user_id']}")])
    rows.append([btn("🔙 بازگشت", "alliance_manage" if manage else "alliance_my")])
    edit_or_send(chat_id, message_id, "\n".join(lines), inline(rows))


def show_manage(chat_id, user_id, message_id):
    alliance = get_user_alliance(user_id)
    if not alliance:
        edit_or_send(chat_id, message_id, "شما عضو هیچ اتحادی نیستید.", inline([[btn("بازگشت", "alliance")]]))
        return
    members = get_members(alliance["id"])
    lines = [
        f"👥 مدیریت اتحاد «{alliance['name']}»",
        f"نقش شما: {role_name(alliance['role'])}",
        "",
    ]
    rows = []
    if is_leader(user_id):
        rows.append([btn("📥 درخواست‌های عضویت", "alliance_requests")])
        rows.append([btn("👑 انتقال مالکیت", "alliance_transfer_list")])
        rows.append([btn("🔐 تغییر روش عضویت", "alliance_toggle_join")])
        if is_global_admin(user_id) or member_count(alliance["id"]) == 1:
            rows.append([btn("🗑 انحلال اتحاد", "alliance_disband_ask")])
    for member in members:
        lines.append(f"• {role_name(member['role'])} — {member['country'] or user_label(member['user_id'])}")
        if member["user_id"] == user_id:
            continue
        if is_leader(user_id) or (alliance["role"] == "deputy" and member["role"] == "member"):
            rows.append([btn(f"مدیریت {member['country'] or member['user_id']}", f"alliance_member_{member['user_id']}")])
    rows.extend([
        [btn("⚙️ تنظیم پروفایل", "alliance_profile_settings")] if is_leader(user_id) else [],
        [btn("🚪 خروج از اتحاد", "alliance_leave_ask")],
        [btn("🔙 بازگشت", "alliance_my")],
    ])
    rows = [r for r in rows if r]
    edit_or_send(chat_id, message_id, "\n".join(lines), inline(rows))


def show_member_management(chat_id, user_id, message_id, target_id):
    alliance = get_user_alliance(user_id)
    if not alliance:
        return
    members = get_members(alliance["id"])
    target = next((m for m in members if m["user_id"] == target_id), None)
    if not target:
        edit_or_send(chat_id, message_id, "این عضو دیگر در اتحاد نیست.", inline([[btn("بازگشت", "alliance_manage")]]))
        return
    if target_id == alliance["leader_id"]:
        edit_or_send(chat_id, message_id, "مدیریت مالک اتحاد از این بخش ممکن نیست.", inline([[btn("بازگشت", "alliance_manage")]]))
        return
    if alliance["role"] == "deputy" and target["role"] != "member":
        edit_or_send(chat_id, message_id, "نایب‌سالار فقط می‌تواند اعضای عادی را اخراج کند.", inline([[btn("بازگشت", "alliance_manage")]]))
        return
    rows = []
    if is_leader(user_id):
        if target["role"] == "member":
            rows.append([btn("🛡️ ارتقا به نایب‌سالار", f"alliance_rank_deputy_{target_id}")])
        elif target["role"] == "deputy":
            rows.append([btn("⬇️ تنزل به عضو عادی", f"alliance_rank_member_{target_id}")])
        rows.append([btn("👑 انتقال مالکیت به این عضو", f"alliance_transfer_{target_id}")])
    rows.append([btn("🚫 اخراج عضو", f"alliance_kick_{target_id}")])
    rows.append([btn("🔙 بازگشت", "alliance_manage")])
    edit_or_send(
        chat_id, message_id,
        f"مدیریت عضو:\n{user_label(target_id)}\nنقش فعلی: {role_name(target['role'])}",
        inline(rows)
    )


def show_profile_settings(chat_id, user_id, message_id):
    if not is_leader(user_id):
        edit_or_send(chat_id, message_id, "فقط مالک اتحاد می‌تواند پروفایل را تغییر دهد.", inline([[btn("بازگشت", "alliance_my")]]))
        return
    alliance = get_user_alliance(user_id)
    mode = "آزاد" if alliance["join_mode"] == "open" else "با تأیید مالک"
    rows = [
        [btn("✏️ تغییر نام اتحاد", "alliance_profile_name")],
        [btn("📝 تغییر توضیحات", "alliance_profile_description")],
        [btn("🖼 تغییر عکس اتحاد", "alliance_profile_photo")],
        [btn("🗑 حذف عکس اتحاد", "alliance_profile_photo_remove")],
        [btn(f"🔐 روش عضویت: {mode}", "alliance_toggle_join")],
        [btn("🔙 بازگشت", "alliance_my")],
    ]
    edit_or_send(chat_id, message_id, "⚙️ تنظیمات پروفایل اتحاد\n\nمی‌توانید نام، توضیحات، عکس و روش عضویت را تغییر دهید.", inline(rows))


def show_requests(chat_id, user_id, message_id):
    alliance = get_user_alliance(user_id)
    if not alliance or not is_leader(user_id):
        edit_or_send(chat_id, message_id, "فقط مالک اتحاد می‌تواند درخواست‌ها را بررسی کند.", inline([[btn("بازگشت", "alliance_manage")]]))
        return
    conn = database.get_connection()
    try:
        rows = conn.execute("""
            SELECT user_id FROM alliance_requests WHERE alliance_id=? ORDER BY created_at
        """, (alliance["id"],)).fetchall()
    finally:
        conn.close()
    if not rows:
        edit_or_send(chat_id, message_id, "درخواست عضویت در انتظار وجود ندارد.", inline([[btn("بازگشت", "alliance_manage")]]))
        return
    buttons = []
    lines = ["📥 درخواست‌های عضویت", ""]
    for (member_id,) in rows:
        lines.append(f"• {user_label(member_id)}")
        buttons.append([btn(f"بررسی {user_label(member_id)}", f"alliance_request_view_{member_id}")])
    buttons.append([btn("بازگشت", "alliance_manage")])
    edit_or_send(chat_id, message_id, "\n".join(lines), inline(buttons))


def show_request(chat_id, user_id, message_id, target_id):
    alliance = get_user_alliance(user_id)
    if not alliance or not is_leader(user_id):
        return
    conn = database.get_connection()
    try:
        exists = conn.execute("SELECT 1 FROM alliance_requests WHERE alliance_id=? AND user_id=?", (alliance["id"], target_id)).fetchone()
    finally:
        conn.close()
    if not exists:
        edit_or_send(chat_id, message_id, "این درخواست دیگر وجود ندارد.", inline([[btn("بازگشت", "alliance_requests")]]))
        return
    rows = [
        [btn("✅ پذیرش درخواست", f"alliance_request_accept_{target_id}")],
        [btn("❌ رد درخواست", f"alliance_request_reject_{target_id}")],
        [btn("بازگشت", "alliance_requests")],
    ]
    edit_or_send(chat_id, message_id, f"درخواست عضویت {user_label(target_id)} را بررسی کنید.", inline(rows))


def join_alliance(user_id, alliance_id):
    database.get_or_create_user(user_id)
    admin_join = is_global_admin(user_id)
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute("""
            SELECT a.name FROM alliance_members m JOIN alliances a ON a.id=m.alliance_id
            WHERE m.user_id=? AND a.status='active' LIMIT 1
        """, (user_id,)).fetchone()
        if current:
            conn.rollback()
            return False, f"شما عضو اتحاد «{current[0]}» هستید."
        alliance = conn.execute("""
            SELECT id, name, leader_id, join_mode, xp FROM alliances
            WHERE id=? AND status='active'
        """, (alliance_id,)).fetchone()
        if not alliance:
            conn.rollback()
            return False, "این اتحاد وجود ندارد."
        level, _, _ = level_info(alliance[4])
        cap = capacity_for_level(level)
        count = conn.execute(
            "SELECT COUNT(*) FROM alliance_members WHERE alliance_id=? AND role!='admin'",
            (alliance_id,)
        ).fetchone()[0]
        if not admin_join and count >= cap:
            conn.rollback()
            return False, "ظرفیت این اتحاد تکمیل شده است."
        if admin_join or alliance[3] == "open":
            role = "admin" if admin_join else "member"
            conn.execute("""
                INSERT INTO alliance_members(alliance_id,user_id,role,joined_at)
                VALUES(?,?,?,?)
            """, (alliance_id, user_id, role, now()))
            add_tx(conn, alliance_id, user_id, "admin_join" if admin_join else "join",
                   note="ورود سازمان ملل" if admin_join else "عضویت آزاد")
            conn.commit()
            if not admin_join:
                record_challenge_event(user_id, "member_join", f"member_join:{alliance_id}:{user_id}:{time.time_ns()}")
            if admin_join:
                notify_members(
                    alliance_id,
                    f"🌐 سازمان ملل وارد اتحادیه «{alliance[1]}» شد تا بررسی‌های لازم را انجام دهد.\n\n"
                    "جای نگرانی نیست؛ حضور سازمان ملل برای نظارت و اطمینان از روند امور است."
                )
            else:
                notify_members(
                    alliance_id,
                    f"🎉 کشور «{user_label(user_id)}» به اتحاد «{alliance[1]}» پیوست!\n"
                    "به عضو جدید خوش‌آمد بگویید. 🤝",
                    only_ids=[m["user_id"] for m in get_members(alliance_id) if m["user_id"] != user_id]
                )
            return True, ("joined", alliance[1])
        conn.execute("""
            INSERT OR REPLACE INTO alliance_requests(alliance_id,user_id,created_at)
            VALUES(?,?,?)
        """, (alliance_id, user_id, now()))
        conn.commit()
        if send_message:
            send_message(alliance[2], f"📥 درخواست عضویت جدید\n\nکشور «{user_label(user_id)}» درخواست عضویت در اتحاد «{alliance[1]}» را ارسال کرده است.", inline([[btn("بررسی درخواست", "alliance_requests")]]))
        return True, ("requested", alliance[1])
    except Exception as error:
        conn.rollback()
        print(f"Alliance Join Error: {error}")
        return False, "درخواست عضویت انجام نشد."
    finally:
        conn.close()

def review_join_request(leader_id, target_id, accept):
    alliance = get_user_alliance(leader_id)
    if not alliance or not is_leader(leader_id):
        return False, "فقط مالک اتحاد می‌تواند درخواست را بررسی کند."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        exists = conn.execute("""
            SELECT 1 FROM alliance_requests WHERE alliance_id=? AND user_id=?
        """, (alliance["id"], target_id)).fetchone()
        if not exists:
            conn.rollback()
            return False, "درخواست پیدا نشد."
        if accept:
            current = conn.execute("SELECT 1 FROM alliance_members WHERE user_id=?", (target_id,)).fetchone()
            if current:
                conn.execute("DELETE FROM alliance_requests WHERE alliance_id=? AND user_id=?", (alliance["id"], target_id))
                conn.commit()
                return False, "این بازیکن عضو اتحاد دیگری شده است."
            count = conn.execute(
                "SELECT COUNT(*) FROM alliance_members WHERE alliance_id=? AND role!='admin'",
                (alliance["id"],)
            ).fetchone()[0]
            if count >= alliance["capacity"]:
                conn.rollback()
                return False, "ظرفیت اتحاد تکمیل شده است."
            conn.execute("INSERT INTO alliance_members(alliance_id,user_id,role,joined_at) VALUES(?,?, 'member',?)", (alliance["id"], target_id, now()))
            add_tx(conn, alliance["id"], leader_id, "accept_request", note=str(target_id))
        conn.execute("DELETE FROM alliance_requests WHERE alliance_id=? AND user_id=?", (alliance["id"], target_id))
        conn.commit()
        if accept:
            if not is_global_admin(target_id):
                record_challenge_event(target_id, "member_join", f"member_join:{alliance['id']}:{target_id}:{time.time_ns()}")
            notify_members(
                alliance["id"],
                f"🎉 کشور «{user_label(target_id)}» به اتحاد «{alliance['name']}» پیوست!\n"
                "به عضو جدید خوش‌آمد بگویید. 🤝",
                only_ids=[m["user_id"] for m in get_members(alliance["id"]) if m["user_id"] != target_id]
            )
        if send_message:
            if accept:
                send_message(target_id, f"✅ درخواست شما برای عضویت در اتحاد «{alliance['name']}» پذیرفته شد.")
            else:
                send_message(target_id, f"❌ درخواست عضویت شما در اتحاد «{alliance['name']}» رد شد.")
        return True, "درخواست بررسی شد."
    except Exception as error:
        conn.rollback()
        print(f"Alliance Request Review Error: {error}")
        return False, "بررسی درخواست انجام نشد."
    finally:
        conn.close()


def submit_alliance_creation_request(user_id, name, description):
    name = " ".join(str(name).strip().split())
    description = str(description or "").strip()
    if not 3 <= len(name) <= 32:
        return False, "نام اتحاد باید بین ۳ تا ۳۲ کاراکتر باشد."
    if len(description) > 500:
        return False, "توضیحات اتحاد نباید بیشتر از ۵۰۰ کاراکتر باشد."

    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        user = conn.execute(
            "SELECT country, budget, username FROM users WHERE user_id=?",
            (user_id,)
        ).fetchone()
        if not user:
            conn.rollback()
            return False, "کاربر پیدا نشد."
        country, budget, username = user
        if not country:
            conn.rollback()
            return False, "ابتدا باید یک کشور انتخاب کنید."
        if conn.execute(
            "SELECT 1 FROM alliance_members WHERE user_id=?",
            (user_id,)
        ).fetchone():
            conn.rollback()
            return False, "شما از قبل عضو یک اتحاد هستید."
        if int(budget or 0) < ALLIANCE_CREATE_COST:
            conn.rollback()
            return False, (
                f"بودجه کافی نیست.\nهزینه ساخت: {money(ALLIANCE_CREATE_COST)} دلار"
                f"\nبودجه شما: {money(budget)} دلار"
            )
        pending = conn.execute(
            "SELECT id FROM alliance_creation_requests WHERE user_id=? AND status='pending'",
            (user_id,)
        ).fetchone()
        if pending:
            conn.rollback()
            return False, "درخواست ساخت اتحاد شما از قبل در انتظار تأیید ادمین است."

        requested_at = now()
        cur = conn.execute("""
            INSERT INTO alliance_creation_requests
            (user_id, alliance_name, description, username, country, amount, requested_at, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
        """, (
            user_id, name, description, username, country,
            ALLIANCE_CREATE_COST, requested_at
        ))
        request_id = cur.lastrowid
        conn.commit()
    except Exception as error:
        conn.rollback()
        print(f"Alliance Creation Request Error: {error}")
        return False, "ثبت درخواست ساخت اتحاد انجام نشد."
    finally:
        conn.close()

    username_text = f"@{username}" if username else "ثبت نشده"
    admin_text = (
        "🛡 درخواست جدید تأیید ساخت اتحاد\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🏰 نام اتحاد: {name}\n"
        f"👤 شناسه عددی کاربر: {user_id}\n"
        f"🔗 نام کاربری: {username_text}\n"
        f"🌍 کشور کاربر: {country}\n"
        f"💰 مبلغ ساخت: {money(ALLIANCE_CREATE_COST)} دلار\n"
        f"📅 تاریخ و ساعت ایران: {iran_datetime(requested_at)}\n"
        f"📝 توضیحات: {description or 'بدون توضیحات'}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "با تأیید شما هزینه کسر و اتحاد ساخته می‌شود."
    )
    markup = inline([[
        btn("✅ تأیید و ساخت اتحاد", f"alliance_admin_approve_{request_id}"),
        btn("❌ رد درخواست", f"alliance_admin_reject_{request_id}")
    ]])
    admin_ids = getattr(config, "ADMINS", [])
    sent_to_admin = False
    for admin_id in admin_ids:
        try:
            result = send_message(admin_id, admin_text, markup) if send_message else None
            if isinstance(result, dict) and result.get("ok"):
                sent_to_admin = True
        except Exception as error:
            print(f"Alliance Admin Request Send Error [{admin_id}]: {error}")

    if not sent_to_admin:
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE alliance_creation_requests SET status='delivery_failed' WHERE id=? AND status='pending'",
                (request_id,)
            )
            conn.commit()
        finally:
            conn.close()
        if send_message:
            try:
                send_message(user_id, "❌ درخواست ثبت شد، اما پیام به ادمین‌ها نرسید. لطفاً کمی بعد دوباره تلاش کنید.")
            except Exception:
                pass
        print(f"Alliance creation request {request_id} saved but no admin message was confirmed.")
        return False, "ارسال درخواست به ادمین‌ها ناموفق بود؛ دوباره تلاش کنید."
    return True, request_id


def review_alliance_creation_request(admin_id, request_id, approve):
    if admin_id not in getattr(config, "ADMINS", []):
        return False, "شما اجازه بررسی این درخواست را ندارید."

    conn = database.get_connection()
    created = None
    requester_id = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        request = conn.execute("""
            SELECT user_id, alliance_name, description, country, amount, status
            FROM alliance_creation_requests WHERE id=?
        """, (request_id,)).fetchone()
        if not request:
            conn.rollback()
            return False, "درخواست پیدا نشد."
        requester_id, name, description, country, amount, status = request
        if status != "pending":
            conn.rollback()
            return False, "این درخواست قبلاً بررسی شده است."

        if not approve:
            conn.execute("""
                UPDATE alliance_creation_requests
                SET status='rejected', reviewed_by=?, reviewed_at=?
                WHERE id=? AND status='pending'
            """, (admin_id, now(), request_id))
            conn.commit()
            if send_message:
                send_message(requester_id, f"❌ درخواست ساخت اتحاد «{name}» توسط ادمین رد شد.")
            return True, "درخواست ساخت اتحاد رد شد."

        user = conn.execute(
            "SELECT budget, country FROM users WHERE user_id=?",
            (requester_id,)
        ).fetchone()
        if not user or not user[1] or user[1] != country:
            conn.execute("""
                UPDATE alliance_creation_requests
                SET status='failed', reviewed_by=?, reviewed_at=?
                WHERE id=?
            """, (admin_id, now(), request_id))
            conn.commit()
            if send_message:
                send_message(requester_id, "❌ درخواست ساخت اتحاد انجام نشد؛ کشور کاربر در دسترس نیست.")
            return False, "کشور کاربر در دسترس نیست."
        if conn.execute(
            "SELECT 1 FROM alliance_members WHERE user_id=?",
            (requester_id,)
        ).fetchone():
            conn.execute("""
                UPDATE alliance_creation_requests
                SET status='failed', reviewed_by=?, reviewed_at=?
                WHERE id=?
            """, (admin_id, now(), request_id))
            conn.commit()
            if send_message:
                send_message(requester_id, "❌ درخواست ساخت اتحاد انجام نشد؛ شما در این فاصله عضو یک اتحاد شده‌اید.")
            return False, "کاربر در این فاصله عضو اتحاد دیگری شده است."
        if int(user[0] or 0) < int(amount):
            conn.execute("""
                UPDATE alliance_creation_requests
                SET status='failed', reviewed_by=?, reviewed_at=?
                WHERE id=?
            """, (admin_id, now(), request_id))
            conn.commit()
            if send_message:
                send_message(requester_id, "❌ درخواست ساخت اتحاد انجام نشد؛ بودجه شما دیگر کافی نیست.")
            return False, "بودجه کاربر برای ساخت اتحاد کافی نیست."

        changed = conn.execute("""
            UPDATE users SET budget=budget-?
            WHERE user_id=? AND budget>=?
        """, (amount, requester_id, amount))
        if changed.rowcount != 1:
            conn.rollback()
            return False, "کسر هزینه ساخت انجام نشد؛ دوباره بررسی کنید."

        cur = conn.execute("""
            INSERT INTO alliances(name, leader_id, treasury, status, created_at, xp, description, join_mode)
            VALUES (?, ?, 0, 'active', ?, 0, ?, 'approval')
        """, (name, requester_id, now(), description))
        alliance_id = cur.lastrowid
        conn.execute("""
            INSERT INTO alliance_members(alliance_id, user_id, role, joined_at)
            VALUES (?, ?, 'leader', ?)
        """, (alliance_id, requester_id, now()))
        add_tx(conn, alliance_id, requester_id, "create", amount=amount, note="ساخت اتحاد با تأیید ادمین")
        conn.execute("""
            UPDATE alliance_creation_requests
            SET status='approved', reviewed_by=?, reviewed_at=?
            WHERE id=? AND status='pending'
        """, (admin_id, now(), request_id))
        conn.commit()
        created = (alliance_id, name, country, description)
    except Exception as error:
        conn.rollback()
        print(f"Alliance Creation Approval Error: {error}")
        return False, "ساخت اتحاد انجام نشد؛ ممکن است نام اتحاد تکراری باشد."
    finally:
        conn.close()

    if created:
        try:
            ensure_challenges(created[0])
        except Exception as error:
            print(f"Alliance Challenge Initialization Error: {error}")
        if send_message:
            try:
                send_message(requester_id, f"✅ درخواست شما تأیید شد و اتحاد «{name}» ساخته شد.\n👑 شما مالک اتحاد هستید.\n⭐ سطح ۱ | ظرفیت ۳ کشور")
            except Exception as error:
                print(f"Alliance Creation User Notify Error: {error}")
        publish_alliance_announcement(name, country, description)
        return True, f"اتحاد «{name}» ساخته و اعلام شد."
    return False, "درخواست ساخت اتحاد بررسی نشد."


def publish_alliance_announcement(name, country, description):
    announcement = (
        "🤝 اتحاد جدیدی تشکیل شد!\n\n"
        f"🌍 نام اتحاد: {name}\n"
        f"👑 بنیان‌گذار: {country}\n"
        f"📝 توضیحات: {description or 'بدون توضیحات'}\n\n"
        "یک اتحاد جدید در جهان ورلد وار تشکیل شده است!\n\n"
        "📢 کشورهای جهان می‌توانند از طریق بخش «اتحادها» در ربات، "
        "این اتحاد را پیدا کنند و برای عضویت در آن اقدام کنند.\n\n"
        "⚔️ با پیوستن به اتحادها، قدرت همکاری و رقابت خود را افزایش دهید!\n\n"
        "🌐 World War | اتحادهای جهان"
    )
    destinations = []
    for key in ("STATEMENT_CHANNEL_ID", "STATEMENT_GROUP_ID"):
        destination = getattr(config, key, None)
        if destination and destination not in destinations:
            destinations.append(destination)
    for destination in destinations:
        try:
            result = send_message(destination, announcement) if send_message else None
            if not isinstance(result, dict) or not result.get("ok"):
                print(f"Alliance Announcement Error: failed to send to {destination}.")
        except Exception as error:
            print(f"Alliance Announcement Error [{destination}]: {error}")


def create_alliance(user_id,name):
    name=" ".join(str(name).strip().split())
    if not 3<=len(name)<=32:
        return False,"نام اتحاد باید بین ۳ تا ۳۲ کاراکتر باشد."
    conn=database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM alliance_members WHERE user_id=?",(user_id,)).fetchone():
            conn.rollback(); return False,"شما از قبل عضو یک اتحاد هستید."
        row=conn.execute("SELECT budget FROM users WHERE user_id=?",(user_id,)).fetchone()
        if not row:
            conn.rollback(); return False,"کاربر پیدا نشد."
        if row[0]<ALLIANCE_CREATE_COST:
            conn.rollback(); return False,f"بودجه کافی نیست.\nهزینه ساخت: {money(ALLIANCE_CREATE_COST)}\nبودجه شما: {money(row[0])}"
        changed=conn.execute("UPDATE users SET budget=budget-? WHERE user_id=? AND budget>=?",(ALLIANCE_CREATE_COST,user_id,ALLIANCE_CREATE_COST))
        if changed.rowcount!=1:
            conn.rollback(); return False,"پرداخت هزینه ساخت انجام نشد."
        cur=conn.execute("""
            INSERT INTO alliances(name,leader_id,treasury,status,created_at,xp,description,join_mode)
            VALUES(?,?,0,'active',?,0,'','approval')
        """,(name,user_id,now()))
        aid=cur.lastrowid
        conn.execute("INSERT INTO alliance_members(alliance_id,user_id,role,joined_at) VALUES(?,?, 'leader',?)",(aid,user_id,now()))
        add_tx(conn,aid,user_id,"create",amount=ALLIANCE_CREATE_COST,note="ساخت اتحاد")
        conn.commit()
        ensure_challenges(aid)
        return True,name
    except Exception as error:
        conn.rollback(); print(f"Alliance Create Error: {error}")
        return False,"ساخت اتحاد انجام نشد؛ ممکن است نام اتحاد تکراری باشد."
    finally:
        conn.close()

def leave_alliance(user_id):
    alliance = get_user_alliance(user_id)
    if not alliance:
        return False, "شما عضو هیچ اتحادی نیستید."
    if alliance["role"] == "leader" and alliance["leader_id"] == user_id:
        return False, "مالک نمی‌تواند خارج شود؛ ابتدا مالکیت را منتقل کنید یا اتحاد را منحل کنید."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        deleted = conn.execute(
            "DELETE FROM alliance_members WHERE alliance_id=? AND user_id=?",
            (alliance["id"], user_id)
        )
        if deleted.rowcount != 1:
            conn.rollback()
            return False, "عضویت پیدا نشد."
        add_tx(conn, alliance["id"], user_id, "leave", note="خروج از اتحاد")
        conn.commit()
        if not is_global_admin(user_id):
            notify_members(
                alliance["id"],
                f"⚠️ کشور «{user_label(user_id)}» از اتحاد «{alliance['name']}» خارج شد.\n"
                "بهتر است از این پس وضعیت آن را با دقت بیشتری زیر نظر داشته باشیم؛ "
                "احتمال نفوذی بودن وجود دارد."
            )
        return True, alliance["name"]
    except Exception as error:
        conn.rollback()
        print(f"Alliance Leave Error: {error}")
        return False, "خروج از اتحاد انجام نشد."
    finally:
        conn.close()


def disband_alliance(user_id):
    alliance = get_user_alliance(user_id)
    if not alliance or not is_leader(user_id):
        return False, "فقط مالک می‌تواند اتحاد را منحل کند."
    if member_count(alliance["id"]) > 1 and not is_global_admin(user_id):
        return False, "برای انحلال، ابتدا باید اعضای دیگر از اتحاد خارج شوند."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE alliances SET status='disbanded' WHERE id=? AND status='active'", (alliance["id"],))
        add_tx(conn, alliance["id"], user_id, "disband", amount=alliance["treasury"], note="انحلال اتحاد")
        conn.execute("DELETE FROM alliance_members WHERE alliance_id=?", (alliance["id"],))
        conn.commit()
        return True, alliance["name"]
    except Exception as error:
        conn.rollback()
        print(f"Alliance Disband Error: {error}")
        return False, "انحلال اتحاد انجام نشد."
    finally:
        conn.close()


def transfer_leadership(leader_id, new_leader_id):
    alliance = get_user_alliance(leader_id)
    if not alliance or not is_leader(leader_id):
        return False, "فقط مالک می‌تواند مالکیت را منتقل کند."
    if leader_id == new_leader_id:
        return False, "این بازیکن مالک فعلی است."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute("SELECT role FROM alliance_members WHERE alliance_id=? AND user_id=?", (alliance["id"], new_leader_id)).fetchone()
        if not target:
            conn.rollback()
            return False, "بازیکن انتخاب‌شده عضو اتحاد نیست."
        conn.execute("UPDATE alliance_members SET role='member' WHERE alliance_id=? AND role='deputy'", (alliance["id"],))
        if not is_global_admin(leader_id):
            conn.execute("UPDATE alliance_members SET role='deputy' WHERE alliance_id=? AND user_id=?", (alliance["id"], leader_id))
        conn.execute("UPDATE alliance_members SET role='leader' WHERE alliance_id=? AND user_id=?", (alliance["id"], new_leader_id))
        conn.execute("UPDATE alliances SET leader_id=? WHERE id=?", (new_leader_id, alliance["id"]))
        add_tx(conn, alliance["id"], leader_id, "transfer_leader", note=str(new_leader_id))
        conn.commit()
        return True, alliance["name"]
    except Exception as error:
        conn.rollback()
        print(f"Alliance Transfer Error: {error}")
        return False, "انتقال مالکیت انجام نشد."
    finally:
        conn.close()


def change_role(leader_id, target_id, role):
    if role not in ("member", "deputy"):
        return False, "رتبه انتخابی معتبر نیست."
    alliance = get_user_alliance(leader_id)
    if not alliance or not is_leader(leader_id):
        return False, "فقط مالک می‌تواند رتبه اعضا را تغییر دهد."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute("SELECT role FROM alliance_members WHERE alliance_id=? AND user_id=?", (alliance["id"], target_id)).fetchone()
        if not target or target_id == leader_id:
            conn.rollback()
            return False, "عضو انتخاب‌شده معتبر نیست."
        if role == "deputy":
            conn.execute("UPDATE alliance_members SET role='member' WHERE alliance_id=? AND role='deputy'", (alliance["id"],))
        conn.execute("UPDATE alliance_members SET role=? WHERE alliance_id=? AND user_id=?", (role, alliance["id"], target_id))
        add_tx(conn, alliance["id"], leader_id, "rank_change", note=f"{target_id}:{role}")
        conn.commit()
        return True, "رتبه عضو تغییر کرد."
    except Exception as error:
        conn.rollback()
        print(f"Alliance Rank Error: {error}")
        return False, "تغییر رتبه انجام نشد."
    finally:
        conn.close()


def kick_member(actor_id, target_id, reason):
    alliance = get_user_alliance(actor_id)
    if not alliance or not can_manage(actor_id):
        return False, "شما اجازه اخراج عضو را ندارید."
    if target_id == alliance["leader_id"] or target_id == actor_id:
        return False, "این عضو قابل اخراج نیست."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT role FROM alliance_members WHERE alliance_id=? AND user_id=?", (alliance["id"], target_id)).fetchone()
        if not row:
            conn.rollback()
            return False, "این بازیکن دیگر عضو اتحاد نیست."
        if alliance["role"] == "deputy" and row[0] != "member":
            conn.rollback()
            return False, "نایب‌سالار فقط می‌تواند عضو عادی را اخراج کند."
        conn.execute("DELETE FROM alliance_members WHERE alliance_id=? AND user_id=?", (alliance["id"], target_id))
        add_tx(conn, alliance["id"], actor_id, "kick", note=f"{target_id}|{reason}")
        conn.commit()
        if send_message:
            send_message(target_id, f"🚫 شما از اتحاد «{alliance['name']}» اخراج شدید.\n\n📄 دلیل:\n{reason}\n\nدر صورت تمایل، می‌توانید دوباره درخواست عضویت ارسال کنید.")
        return True, alliance["name"]
    except Exception as error:
        conn.rollback()
        print(f"Alliance Kick Error: {error}")
        return False, "اخراج عضو انجام نشد."
    finally:
        conn.close()


def donate_to_treasury(user_id, amount):
    if amount <= 0:
        return False, "مبلغ نامعتبر است."
    alliance = get_user_alliance(user_id)
    if not alliance:
        return False, "شما عضو اتحاد نیستید."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT budget FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not row or row[0] < amount:
            conn.rollback()
            return False, "موجودی کشور شما کافی نیست."
        changed = conn.execute("UPDATE users SET budget=budget-? WHERE user_id=? AND budget>=?", (amount, user_id, amount))
        if changed.rowcount != 1:
            conn.rollback()
            return False, "کسر موجودی انجام نشد."
        conn.execute("UPDATE alliances SET treasury=treasury+? WHERE id=? AND status='active'", (amount, alliance["id"]))
        add_tx(conn, alliance["id"], user_id, "donate", amount=amount, note="کمک به خزانه")
        conn.commit()
        record_challenge_event(user_id, "donation", f"donate:{user_id}:{time.time_ns()}", amount=amount)
        # طبق درخواست، کمک مالی اعضا برای سایر اعضا اعلان نمی‌شود.
        return True, {"name": alliance["name"], "amount": amount}
    except Exception as error:
        conn.rollback()
        print(f"Alliance Donate Error: {error}")
        return False, "واریز به خزانه انجام نشد."
    finally:
        conn.close()


def payout_from_treasury(actor_id, target_id, amount, all_members=False):
    alliance = get_user_alliance(actor_id)
    if not alliance or not can_manage(actor_id):
        return False, "فقط مالک یا نایب‌سالار می‌تواند از خزانه پرداخت کند."
    if amount <= 0:
        return False, "مبلغ باید بیشتر از صفر باشد."
    conn = database.get_connection()
    recipients = []
    try:
        conn.execute("BEGIN IMMEDIATE")
        if all_members:
            recipients = [r[0] for r in conn.execute("SELECT user_id FROM alliance_members WHERE alliance_id=? ORDER BY joined_at", (alliance["id"],)).fetchall()]
        else:
            exists = conn.execute("SELECT 1 FROM alliance_members WHERE alliance_id=? AND user_id=?", (alliance["id"], target_id)).fetchone()
            if not exists:
                conn.rollback()
                return False, "کشور انتخاب‌شده عضو اتحاد نیست."
            recipients = [target_id]
        total = amount * len(recipients)
        row = conn.execute("SELECT treasury FROM alliances WHERE id=? AND status='active'", (alliance["id"],)).fetchone()
        if not row or row[0] < total:
            conn.rollback()
            return False, f"موجودی خزانه کافی نیست.\nهزینه کل: {money(total)}\nموجودی خزانه: {money(row[0] if row else 0)}"
        changed = conn.execute("UPDATE alliances SET treasury=treasury-? WHERE id=? AND treasury>=?", (total, alliance["id"], total))
        if changed.rowcount != 1:
            conn.rollback()
            return False, "پرداخت از خزانه انجام نشد."
        for recipient in recipients:
            conn.execute("UPDATE users SET budget=budget+? WHERE user_id=?", (amount, recipient))
        add_tx(conn, alliance["id"], actor_id, "treasury_payout_all" if all_members else "treasury_payout", amount=total, note=f"per_member={amount};recipients={','.join(map(str, recipients))}")
        conn.commit()
    except Exception as error:
        conn.rollback()
        print(f"Alliance Payout Error: {error}")
        return False, "پرداخت از خزانه انجام نشد."
    finally:
        conn.close()
    actor_role = "مالک" if alliance["role"] in ("leader", "admin") else "نایب‌سالار"
    for recipient in recipients:
        if send_message:
            try:
                if all_members:
                    send_message(recipient, f"💰 پرداخت از خزانه اتحاد\n\n{actor_role} اتحاد «{alliance['name']}» از خزانه به شما مبلغ {money(amount)} دلار پرداخت کرد.")
                else:
                    send_message(recipient, f"💰 پرداخت از خزانه اتحاد\n\n{actor_role} اتحاد «{alliance['name']}» به کشور شما مبلغ {money(amount)} دلار پرداخت کرد.")
            except Exception as error:
                print(f"Alliance Payout Notify Error: {error}")
    return True, {"name": alliance["name"], "amount": amount, "count": len(recipients), "total": total}


def buy_alliance_item(user_id,item_id,quantity):
    if quantity<=0 or quantity>100000:
        return False,"تعداد واردشده معتبر نیست."
    alliance=get_user_alliance(user_id)
    if not alliance or not can_manage(user_id):
        return False,"فقط مالک یا نایب‌سالار می‌تواند از خزانه خرید کند."
    item=safe_shop_item(item_id)
    if not item:
        return False,"این کالا در فروشگاه اقتصادی اتحاد موجود نیست."
    cost=int(item["price"])*int(quantity)
    if cost<=0:
        return False,"قیمت کالا معتبر نیست."
    conn=database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("SELECT treasury FROM alliances WHERE id=? AND status='active'",(alliance["id"],)).fetchone()
        if not row or row[0]<cost:
            conn.rollback()
            return False,f"موجودی خزانه کافی نیست.\nهزینه: {money(cost)}\nخزانه: {money(row[0] if row else 0)}"
        changed=conn.execute("UPDATE alliances SET treasury=treasury-? WHERE id=? AND treasury>=?",(cost,alliance["id"],cost))
        if changed.rowcount!=1:
            conn.rollback()
            return False,"خرید انجام نشد."
        conn.execute("""
            INSERT INTO alliance_warehouse(alliance_id,item_id,quantity) VALUES(?,?,?)
            ON CONFLICT(alliance_id,item_id) DO UPDATE SET quantity=quantity+excluded.quantity
        """,(alliance["id"],item_id,quantity))
        add_tx(conn,alliance["id"],user_id,"shop_buy",amount=cost,item_id=item_id,quantity=quantity,note="خرید از فروشگاه اقتصادی اتحاد")
        conn.commit()
    except Exception as error:
        conn.rollback()
        print(f"Alliance Shop Buy Error: {error}")
        return False,"خرید انجام نشد."
    finally:
        conn.close()
    record_challenge_event(user_id,"shop_purchase",f"alliance_shop:{user_id}:{time.time_ns()}",amount=quantity)
    return True,{"name":item["name"],"quantity":quantity,"cost":cost}

def distribute_items(actor_id, item_id, quantity, target_id=None):
    alliance = get_user_alliance(actor_id)
    if not alliance or not can_manage(actor_id):
        return False, "فقط مالک یا نایب‌سالار می‌تواند تجهیزات انبار را توزیع کند."
    if quantity <= 0:
        return False, "تعداد باید بیشتر از صفر باشد."
    if not safe_shop_item(item_id):
        return False, "توزیع این کالا از طریق اتحاد مجاز نیست."
    conn = database.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        members = [r[0] for r in conn.execute("SELECT user_id FROM alliance_members WHERE alliance_id=? ORDER BY joined_at", (alliance["id"],)).fetchall()]
        if target_id is not None:
            if target_id not in members:
                conn.rollback()
                return False, "کشور انتخاب‌شده عضو اتحاد نیست."
            shares = {target_id: quantity}
        else:
            shares = {}
            base, remainder = divmod(quantity, len(members))
            for index, member_id in enumerate(members):
                shares[member_id] = base + (1 if index < remainder else 0)
        row = conn.execute("SELECT quantity FROM alliance_warehouse WHERE alliance_id=? AND item_id=?", (alliance["id"], item_id)).fetchone()
        available = row[0] if row else 0
        if available < quantity:
            conn.rollback()
            return False, f"موجودی انبار کافی نیست.\nموجود: {money(available)}\nدرخواستی: {money(quantity)}"
        changed = conn.execute("UPDATE alliance_warehouse SET quantity=quantity-? WHERE alliance_id=? AND item_id=? AND quantity>=?", (quantity, alliance["id"], item_id, quantity))
        if changed.rowcount != 1:
            conn.rollback()
            return False, "کاهش موجودی انبار انجام نشد."
        for member_id, share in shares.items():
            if share > 0:
                conn.execute("""
                    INSERT INTO inventory(user_id,item_id,quantity) VALUES(?,?,?)
                    ON CONFLICT(user_id,item_id) DO UPDATE SET quantity=quantity+excluded.quantity
                """, (member_id, item_id, share))
        conn.execute("DELETE FROM alliance_warehouse WHERE alliance_id=? AND item_id=? AND quantity<=0", (alliance["id"], item_id))
        add_tx(conn, alliance["id"], actor_id, "distribute", item_id=item_id, quantity=quantity, note=f"target={target_id or 'all'}")
        conn.commit()
        record_challenge_event(actor_id, "distribution", f"distribution:{actor_id}:{time.time_ns()}", amount=quantity)
        return True, shares
    except Exception as error:
        conn.rollback()
        print(f"Alliance Distribute Error: {error}")
        return False, "توزیع تجهیزات انجام نشد."
    finally:
        conn.close()


def show_treasury(chat_id, user_id, message_id):
    alliance = get_user_alliance(user_id)
    if not alliance:
        edit_or_send(chat_id, message_id, "شما عضو هیچ اتحادی نیستید.", inline([[btn("بازگشت", "alliance")]]))
        return
    rows = [
        [btn("💸 کمک به خزانه", "alliance_donate")],
        [btn("📜 تاریخچه تراکنش‌ها", "alliance_history")],
    ]
    if can_manage(user_id):
        rows.extend([
            [btn("🎁 پرداخت به اعضا از خزانه", "alliance_payout")],
            [btn("🛒 خرید از فروشگاه بازی", "alliance_shop")],
        ])
    rows.append([btn("🔙 بازگشت", "alliance_my")])
    edit_or_send(chat_id, message_id, f"💰 خزانه اتحاد «{alliance['name']}»\n\nموجودی: {money(alliance['treasury'])} دلار\n\nکمک اعضا محرمانه می‌ماند و برای دیگر اعضا اعلان ارسال نمی‌شود.", inline(rows))


def show_history(chat_id, user_id, message_id):
    alliance = get_user_alliance(user_id)
    if not alliance:
        return
    conn = database.get_connection()
    try:
        rows = conn.execute("""
            SELECT tx_type, amount, item_id, quantity, note, created_at
            FROM alliance_transactions WHERE alliance_id=?
            ORDER BY id DESC LIMIT 15
        """, (alliance["id"],)).fetchall()
    finally:
        conn.close()
    labels = {
        "create": "ساخت اتحاد", "donate": "کمک به خزانه", "shop_buy": "خرید فروشگاه",
        "distribute": "توزیع تجهیزات", "treasury_payout": "پرداخت خزانه",
        "treasury_payout_all": "پرداخت به همه اعضا", "kick": "اخراج عضو",
        "rank_change": "تغییر رتبه", "transfer_leader": "انتقال مالکیت",
        "join": "عضویت", "leave": "خروج", "accept_request": "پذیرش درخواست",
        "level_up_reward": "پاداش ارتقای سطح اتحاد",
    }
    lines = ["📜 تاریخچه خزانه و مدیریت", ""]
    for tx_type, amount, item_id, quantity, note, created_at in rows:
        date = datetime.fromtimestamp(created_at, TEHRAN).strftime("%Y/%m/%d %H:%M")
        extra = f" | {item_name(item_id)} × {quantity}" if item_id else ""
        lines.append(f"• {labels.get(tx_type, tx_type)} | {money(amount)}{extra}\n  {date}")
    edit_or_send(chat_id, message_id, "\n".join(lines), inline([[btn("بازگشت", "alliance_treasury")]]))


def show_warehouse(chat_id, user_id, message_id):
    alliance = get_user_alliance(user_id)
    if not alliance:
        return
    stock = warehouse(alliance["id"])
    rows = []
    for item_id, quantity in stock.items():
        rows.append([btn(f"{item_name(item_id)} × {quantity}", f"alliance_wh_item_{item_id}")])
    if not stock:
        body = "📦 انبار اتحاد خالی است."
    else:
        body = f"📦 انبار اتحاد «{alliance['name']}»\n\n{warehouse_text(alliance['id'])}"
    rows.append([btn("🛒 خرید از فروشگاه بازی", "alliance_shop")]) if can_manage(user_id) else None
    rows.append([btn("🔙 بازگشت", "alliance_my")])
    edit_or_send(chat_id, message_id, body, inline(rows))


def show_shop_categories(chat_id,user_id,message_id):
    if not can_manage(user_id):
        edit_or_send(chat_id,message_id,"فقط مالک یا نایب‌سالار می‌تواند از خزانه خرید کند.",inline([[btn("بازگشت","alliance_treasury")]]))
        return
    rows=[]
    for category in ("civilian","mines"):
        if shop.SHOP_ITEMS.get(category,[]):
            rows.append([btn(shop.CATEGORY_NAMES.get(category,category),f"alliance_shop_cat_{category}")])
    rows.append([btn("📦 مشاهده انبار","alliance_warehouse")])
    rows.append([btn("🔙 بازگشت","alliance_treasury")])
    alliance=get_user_alliance(user_id)
    edit_or_send(chat_id,message_id,
        f"🛒 فروشگاه اقتصادی اتحاد\n\nخریدها از موجودی خزانه انجام می‌شوند.\n💰 موجودی خزانه: {money(alliance['treasury'])}",
        inline(rows))

def show_shop_category(chat_id,user_id,message_id,category):
    if not can_manage(user_id) or category not in ("civilian","mines"):
        return
    rows=[]
    for item in shop.SHOP_ITEMS.get(category,[]):
        rows.append([btn(f"{item['name']} | {money(item['price'])}",f"alliance_shop_item_{item['id']}")])
    rows.append([btn("🔙 دسته‌بندی‌ها","alliance_shop")])
    edit_or_send(chat_id,message_id,f"🛒 {shop.CATEGORY_NAMES.get(category,category)}\n\nکالای موردنظر را انتخاب کنید:",inline(rows))


def show_shop_item(chat_id,user_id,message_id,item_id):
    if not can_manage(user_id):
        return
    item=safe_shop_item(item_id)
    if not item:
        edit_or_send(chat_id,message_id,"این کالا در فروشگاه اقتصادی اتحاد موجود نیست.",inline([[btn("بازگشت","alliance_shop")]]))
        return
    rows=[
        [btn("خرید ۱ عدد",f"alliance_shop_buy_{item_id}_1"),btn("خرید ۵ عدد",f"alliance_shop_buy_{item_id}_5")],
        [btn("خرید ۱۰ عدد",f"alliance_shop_buy_{item_id}_10"),btn("تعداد دلخواه",f"alliance_shop_custom_{item_id}")],
        [btn("🔙 بازگشت","alliance_shop")],
    ]
    alliance=get_user_alliance(user_id)
    edit_or_send(chat_id,message_id,
        f"{item['name']}\n\nقیمت واحد: {money(item['price'])} دلار\nموجودی خزانه: {money(alliance['treasury'])}\n\nپس از خرید، کالا وارد انبار اتحاد می‌شود.",
        inline(rows))


def show_warehouse_item(chat_id,user_id,message_id,item_id):
    alliance=get_user_alliance(user_id)
    if not alliance: return
    qty=warehouse(alliance["id"]).get(item_id,0)
    rows=[]
    if can_manage(user_id) and qty>0 and safe_shop_item(item_id):
        rows.append([btn("🎁 توزیع بین همه اعضا",f"alliance_distribute_all_{item_id}")])
        rows.append([btn("👤 انتخاب یک عضو",f"alliance_distribute_one_{item_id}")])
    rows.append([btn("🔙 بازگشت","alliance_warehouse")])
    edit_or_send(chat_id,message_id,f"📦 {item_name(item_id)}\n\nموجودی انبار: {money(qty)}",inline(rows))

def show_payout_targets(chat_id, user_id, message_id):
    alliance = get_user_alliance(user_id)
    if not alliance or not can_manage(user_id):
        return
    rows = [[btn("👥 پرداخت به تمام اعضا", "alliance_payout_all")]]
    for member in get_members(alliance["id"]):
        rows.append([btn(f"🌍 {member['country'] or user_label(member['user_id'])}", f"alliance_payout_member_{member['user_id']}")])
    rows.append([btn("🔙 بازگشت", "alliance_treasury")])
    edit_or_send(chat_id, message_id, "🎁 دریافت‌کننده کمک مالی از خزانه را انتخاب کنید.\n\nدر حالت پرداخت به همه، مبلغ واردشده به هر عضو پرداخت می‌شود.", inline(rows))


def show_requests_and_members(chat_id, user_id, message_id):
    show_manage(chat_id, user_id, message_id)


def start_create(chat_id, user_id, message_id):
    user = database.get_user(user_id)
    if get_user_alliance(user_id):
        edit_or_send(chat_id, message_id, "شما از قبل عضو یک اتحاد هستید.", inline([[btn("بازگشت", "alliance")]]))
        return
    if not user or not user.get("country"):
        edit_or_send(chat_id, message_id, "برای درخواست ساخت اتحاد، ابتدا باید یک کشور انتخاب کنید.", inline([[btn("بازگشت", "alliance")]]))
        return
    if int(user.get("budget") or 0) < ALLIANCE_CREATE_COST:
        edit_or_send(chat_id, message_id, f"بودجه کافی نیست.\nهزینه ساخت: {money(ALLIANCE_CREATE_COST)} دلار", inline([[btn("بازگشت", "alliance")]]))
        return
    conn = database.get_connection()
    try:
        pending = conn.execute(
            "SELECT 1 FROM alliance_creation_requests WHERE user_id=? AND status='pending'",
            (user_id,)
        ).fetchone()
    finally:
        conn.close()
    if pending:
        edit_or_send(chat_id, message_id, "درخواست ساخت اتحاد شما در انتظار تأیید ادمین است.", inline([[btn("بازگشت", "alliance")]]))
        return
    sent = prompt(chat_id, "🏰 نام اتحاد را ارسال کنید (۳ تا ۳۲ کاراکتر):", "نام اتحاد")
    set_waiting(user_id, "create_name", sent_id(sent) or message_id)


def show_create_confirmation(chat_id, user_id, message_id, name, description):
    user = database.get_or_create_user(user_id)
    body = (
        "🏰 بررسی درخواست ساخت اتحاد\n\n"
        f"نام: {name}\n"
        f"توضیحات: {description or 'بدون توضیحات'}\n"
        f"هزینه ساخت: {money(ALLIANCE_CREATE_COST)} دلار\n"
        f"بودجه شما: {money(user['budget'])} دلار\n\n"
        "پس از ارسال، درخواست برای ادمین‌ها فرستاده می‌شود و فقط با تأیید آن‌ها اتحاد ساخته خواهد شد."
    )
    set_waiting(user_id, "create_confirm", message_id, {"name": name, "description": description})
    edit_or_send(chat_id, message_id, body, inline([[btn("📨 ارسال درخواست به ادمین", "alliance_create_confirm"), btn("❌ لغو", "alliance_cancel")]]))

def handle_waiting_text(chat_id, user_id, text, message_id=None):
    session = waiting.get(user_id)
    if not session:
        return False
    action = session["action"]
    extra = session.get("extra") or {}
    old_message_id = session.get("message_id") or message_id
    if is_cancel(text):
        clear_waiting(user_id)
        show_alliance_menu(chat_id, user_id, old_message_id)
        return True

    if action == "create_name":
        name = " ".join(str(text).strip().split())
        if not 3 <= len(name) <= 32:
            sent = prompt(chat_id, "❌ نام باید بین ۳ تا ۳۲ کاراکتر باشد. دوباره ارسال کنید:", "نام اتحاد")
            set_waiting(user_id, action, sent_id(sent) or old_message_id)
            return True
        sent = prompt(chat_id, "📝 توضیحات اتحاد را ارسال کنید (حداکثر ۵۰۰ کاراکتر). برای بدون توضیحات، «ندارد» بنویسید:", "توضیحات اتحاد")
        set_waiting(user_id, "create_description", sent_id(sent) or old_message_id, {"name": name})
        return True

    if action == "create_description":
        description = str(text).strip()
        if len(description) > 500:
            sent = prompt(chat_id, "❌ توضیحات نباید بیشتر از ۵۰۰ کاراکتر باشد. دوباره ارسال کنید:", "توضیحات اتحاد")
            set_waiting(user_id, action, sent_id(sent) or old_message_id, extra)
            return True
        if description.lower() in ("ندارد", "بدون توضیحات", "none"):
            description = ""
        show_create_confirmation(chat_id, user_id, old_message_id, extra.get("name", ""), description)
        return True

    if action == "donate":
        amount = parse_positive_int(text)
        if amount is None:
            sent = prompt(chat_id, "❌ مبلغ معتبر نیست. مبلغ را به عدد وارد کنید:", "مبلغ")
            set_waiting(user_id, action, sent_id(sent) or old_message_id)
            return True
        ok, result = donate_to_treasury(user_id, amount)
        clear_waiting(user_id)
        if ok:
            edit_or_send(chat_id, old_message_id, f"✅ مبلغ {money(amount)} دلار به خزانه اتحاد واریز شد.\n\n🔕 هیچ اعلانی برای سایر اعضا ارسال نشد.", inline([[btn("خزانه", "alliance_treasury")]]))
        else:
            edit_or_send(chat_id, old_message_id, f"❌ {result}", inline([[btn("تلاش دوباره", "alliance_donate")], [btn("بازگشت", "alliance_treasury")]]))
        return True

    if action in ("profile_name", "profile_description"):
        alliance = get_user_alliance(user_id)
        if not alliance or not is_leader(user_id):
            clear_waiting(user_id)
            return True
        value = " ".join(str(text).strip().split())
        if action == "profile_name":
            if not 3 <= len(value) <= 32:
                sent = prompt(chat_id, "نام باید بین ۳ تا ۳۲ کاراکتر باشد. دوباره ارسال کنید:", "نام اتحاد")
                set_waiting(user_id, action, sent_id(sent) or old_message_id)
                return True
            sql = "UPDATE alliances SET name=? WHERE id=?"
        else:
            if len(value) > 500:
                sent = prompt(chat_id, "توضیحات حداکثر ۵۰۰ کاراکتر است. دوباره ارسال کنید:", "توضیحات")
                set_waiting(user_id, action, sent_id(sent) or old_message_id)
                return True
            sql = "UPDATE alliances SET description=? WHERE id=?"
        conn = database.get_connection()
        try:
            conn.execute(sql, (value, alliance["id"]))
            conn.commit()
        except Exception:
            conn.rollback()
            edit_or_send(chat_id, old_message_id, "❌ ذخیره انجام نشد؛ ممکن است نام تکراری باشد.", inline([[btn("بازگشت", "alliance_profile_settings")]]))
            return True
        finally:
            conn.close()
        clear_waiting(user_id)
        edit_or_send(chat_id, old_message_id, "✅ اطلاعات پروفایل اتحاد به‌روزرسانی شد.", inline([[btn("پروفایل", "alliance_my")]]))
        return True

    if action == "kick_reason":
        reason = " ".join(str(text).strip().split())
        if not 3 <= len(reason) <= 300:
            sent = prompt(chat_id, "دلیل باید بین ۳ تا ۳۰۰ کاراکتر باشد. دوباره بنویسید:", "دلیل اخراج")
            set_waiting(user_id, action, sent_id(sent) or old_message_id, extra)
            return True
        extra["reason"] = reason
        set_waiting(user_id, "kick_confirm", old_message_id, extra)
        edit_or_send(chat_id, old_message_id, f"⚠️ تأیید اخراج عضو\n\nعضو: {user_label(extra['target_id'])}\nدلیل: {reason}\n\nآیا اخراج انجام شود؟", inline([[btn("✅ تأیید اخراج", f"alliance_kick_confirm_{extra['target_id']}"), btn("لغو", "alliance_kick_cancel")]]))
        return True

    if action == "payout_amount":
        amount = parse_positive_int(text)
        if amount is None:
            sent = prompt(chat_id, "مبلغ معتبر نیست؛ عددی بزرگ‌تر از صفر وارد کنید:", "مبلغ پرداخت")
            set_waiting(user_id, action, sent_id(sent) or old_message_id, extra)
            return True
        extra["amount"] = amount
        set_waiting(user_id, "payout_confirm", old_message_id, extra)
        target_label = "تمام اعضا" if extra.get("all") else user_label(extra.get("target_id"))
        count = member_count(get_user_alliance(user_id)["id"]) if extra.get("all") else 1
        edit_or_send(chat_id, old_message_id, f"💰 تأیید پرداخت از خزانه\n\nدریافت‌کننده: {target_label}\nمبلغ برای هر کشور: {money(amount)}\nتعداد دریافت‌کنندگان: {count}\nهزینه کل: {money(amount*count)}\n\nپرداخت انجام شود؟", inline([[btn("✅ تأیید پرداخت", "alliance_payout_confirm"), btn("لغو", "alliance_payout_cancel")]]))
        return True

    if action == "shop_qty":
        quantity = parse_positive_int(text)
        if quantity is None:
            sent = prompt(chat_id, "تعداد معتبر نیست. یک عدد بزرگ‌تر از صفر وارد کنید:", "تعداد")
            set_waiting(user_id, action, sent_id(sent) or old_message_id, extra)
            return True
        ok, result = buy_alliance_item(user_id, extra["item_id"], quantity)
        clear_waiting(user_id)
        if ok:
            edit_or_send(chat_id, old_message_id, f"✅ خرید انجام شد.\n{result['name']} × {result['quantity']}\nهزینه: {money(result['cost'])}\nکالا به انبار اتحاد اضافه شد.", inline([[btn("انبار اتحاد", "alliance_warehouse")], [btn("فروشگاه", "alliance_shop")]]))
        else:
            edit_or_send(chat_id, old_message_id, f"❌ {result}", inline([[btn("فروشگاه", "alliance_shop")]]))
        return True

    if action == "distribute_qty":
        quantity = parse_positive_int(text)
        if quantity is None:
            sent = prompt(chat_id, "تعداد معتبر نیست. دوباره وارد کنید:", "تعداد")
            set_waiting(user_id, action, sent_id(sent) or old_message_id, extra)
            return True
        extra["quantity"] = quantity
        set_waiting(user_id, "distribute_confirm", old_message_id, extra)
        target_label = "تمام اعضا" if extra.get("target_id") is None else user_label(extra["target_id"])
        edit_or_send(chat_id, old_message_id, f"🎁 تأیید توزیع\n\nکالا: {item_name(extra['item_id'])}\nتعداد: {quantity}\nدریافت‌کننده: {target_label}\n\nتوزیع انجام شود؟", inline([[btn("تأیید توزیع", "alliance_distribute_confirm"), btn("لغو", "alliance_distribute_cancel")]]))
        return True
    return False


def handle_photo_message(chat_id, user_id, message):
    session = waiting.get(user_id)
    if not session or session.get("action") != "profile_photo":
        return False
    alliance = get_user_alliance(user_id)
    if not alliance or not is_leader(user_id):
        clear_waiting(user_id)
        return True
    photos = message.get("photo") or []
    if not photos:
        return False
    file_id = photos[-1].get("file_id")
    if not file_id:
        return False
    conn = database.get_connection()
    try:
        conn.execute("UPDATE alliances SET photo_file_id=? WHERE id=?", (file_id, alliance["id"]))
        conn.commit()
    finally:
        conn.close()
    clear_waiting(user_id)
    if send_message:
        send_message(chat_id, "✅ عکس اتحاد ذخیره شد.")
    return True


def safe_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def handle_update(update):
    if not isinstance(update, dict):
        return
    message = update.get("message")
    if message:
        chat = message.get("chat") or {}
        user = message.get("from") or {}
        chat_id = chat.get("id")
        user_id = user.get("id") or chat_id
        if chat_id and user_id:
            if not settings.is_enabled("alliances_enabled"):
                clear_waiting(user_id)
            else:
                if handle_photo_message(chat_id, user_id, message):
                    return
                text = message.get("text")
                if text and handle_waiting_text(chat_id, user_id, text, message.get("message_id")):
                    return
    callback = update.get("callback_query")
    if not callback:
        return
    data = callback.get("data") or ""
    if data != "alliance" and not data.startswith("alliance_"):
        return
    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    message_id = message.get("message_id")
    user_id = (callback.get("from") or {}).get("id")
    if not chat_id or not message_id or not user_id:
        return

    if data.startswith("alliance_admin_"):
        if user_id not in getattr(config, "ADMINS", []):
            return
        approve = data.startswith("alliance_admin_approve_")
        prefix = "alliance_admin_approve_" if approve else "alliance_admin_reject_"
        request_id = safe_int(data[len(prefix):])
        if request_id is None:
            return
        ok, result = review_alliance_creation_request(user_id, request_id, approve)
        edit_or_send(
            chat_id,
            message_id,
            ("✅ " if ok else "❌ ") + result,
            inline([[btn("این درخواست بررسی شد", "alliance_noop")]])
        )
        return

    if not settings.is_enabled("alliances_enabled"):
        if send_message:
            send_message(chat_id, "⛔ سیستم اتحادها غیرفعال است.")
        return

    if data == "alliance_noop":
        return
    if data == "alliance":
        show_alliance_menu(chat_id, user_id, message_id)
        return
    if data == "alliance_cancel":
        clear_waiting(user_id)
        show_alliance_menu(chat_id, user_id, message_id)
        return
    if data == "alliance_create":
        start_create(chat_id, user_id, message_id)
        return
    if data == "alliance_create_confirm":
        session = waiting.get(user_id)
        if not session or session.get("action") != "create_confirm":
            edit_or_send(chat_id, message_id, "جلسه ساخت اتحاد منقضی شده است.", inline([[btn("ساخت اتحاد", "alliance_create")]]))
            return
        extra = session.get("extra") or {}
        ok, result = submit_alliance_creation_request(
            user_id,
            extra.get("name", ""),
            extra.get("description", "")
        )
        clear_waiting(user_id)
        if ok:
            edit_or_send(
                chat_id,
                message_id,
                "📨 درخواست ساخت اتحاد برای ادمین‌ها ارسال شد.\n"
                "پس از بررسی و تأیید ادمین، هزینه ساخت کسر و اتحاد ایجاد می‌شود.",
                inline([[btn("بازگشت به اتحادها", "alliance")]])
            )
        else:
            edit_or_send(chat_id, message_id, f"❌ {result}", inline([[btn("تلاش دوباره", "alliance_create")], [btn("بازگشت", "alliance")]]))
        return
    if data == "alliance_my":
        show_my_alliance(chat_id, user_id, message_id)
        return
    if data.startswith("alliance_list_"):
        page = safe_int(data[len("alliance_list_"):])
        show_alliance_list(chat_id, user_id, message_id, max(0, page or 0))
        return
    if data.startswith("alliance_view_"):
        alliance_id = safe_int(data[len("alliance_view_"):])
        if alliance_id is not None:
            show_profile(chat_id, user_id, message_id, alliance_id)
        return
    if data.startswith("alliance_join_"):
        alliance_id = safe_int(data[len("alliance_join_"):])
        if alliance_id is None:
            return
        ok, result = join_alliance(user_id, alliance_id)
        if not ok:
            edit_or_send(chat_id, message_id, f"❌ {result}", inline([[btn("بازگشت", f"alliance_view_{alliance_id}")]]))
        elif result[0] == "joined":
            edit_or_send(chat_id, message_id, f"✅ شما عضو اتحاد «{result[1]}» شدید.", inline([[btn("اتحاد من", "alliance_my")]]))
        else:
            edit_or_send(chat_id, message_id, f"📨 درخواست عضویت شما برای اتحاد «{result[1]}» ارسال شد. پس از بررسی مالک نتیجه به شما اعلام می‌شود.", inline([[btn("اتحادها", "alliance_list_0")]]))
        return
    if data == "alliance_manage":
        show_manage(chat_id, user_id, message_id)
        return
    if data == "alliance_requests":
        show_requests(chat_id, user_id, message_id)
        return
    if data.startswith("alliance_request_view_"):
        target_id = safe_int(data[len("alliance_request_view_"):])
        if target_id is not None:
            show_request(chat_id, user_id, message_id, target_id)
        return
    if data.startswith("alliance_request_accept_") or data.startswith("alliance_request_reject_"):
        accept = data.startswith("alliance_request_accept_")
        prefix = "alliance_request_accept_" if accept else "alliance_request_reject_"
        target_id = safe_int(data[len(prefix):])
        if target_id is not None:
            ok, result = review_join_request(user_id, target_id, accept)
            edit_or_send(chat_id, message_id, ("✅ " if ok else "❌ ") + result, inline([[btn("درخواست‌ها", "alliance_requests")]]))
        return
    if data.startswith("alliance_member_"):
        target_id = safe_int(data[len("alliance_member_"):])
        if target_id is not None:
            show_member_management(chat_id, user_id, message_id, target_id)
        return
    if data.startswith("alliance_rank_deputy_") or data.startswith("alliance_rank_member_"):
        deputy = data.startswith("alliance_rank_deputy_")
        prefix = "alliance_rank_deputy_" if deputy else "alliance_rank_member_"
        target_id = safe_int(data[len(prefix):])
        if target_id is not None:
            ok, result = change_role(user_id, target_id, "deputy" if deputy else "member")
            edit_or_send(chat_id, message_id, ("✅ " if ok else "❌ ") + result, inline([[btn("مدیریت اعضا", "alliance_manage")]]))
        return
    if data == "alliance_transfer_list":
        alliance = get_user_alliance(user_id)
        if not alliance or not is_leader(user_id):
            return
        rows = []
        for member in get_members(alliance["id"]):
            if member["user_id"] != user_id:
                rows.append([btn(f"انتقال مالکیت به {member['country'] or member['user_id']}", f"alliance_transfer_{member['user_id']}")])
        rows.append([btn("بازگشت", "alliance_manage")])
        edit_or_send(chat_id, message_id, "👑 انتخاب مالک جدید:", inline(rows))
        return
    if data.startswith("alliance_transfer_"):
        target_id = safe_int(data[len("alliance_transfer_"):])
        if target_id is not None:
            ok, result = transfer_leadership(user_id, target_id)
            edit_or_send(chat_id, message_id, ("✅ مالکیت منتقل شد." if ok else f"❌ {result}"), inline([[btn("اتحاد من", "alliance_my")]]))
        return
    if data.startswith("alliance_kick_") and not data.startswith("alliance_kick_confirm_"):
        target_id = safe_int(data[len("alliance_kick_"):])
        if target_id is None:
            return
        alliance = get_user_alliance(user_id)
        if not alliance or alliance["role"] not in ("leader", "deputy", "admin"):
            return
        sent = prompt(chat_id, f"📄 دلیل اخراج {user_label(target_id)} را بنویسید (۳ تا ۳۰۰ کاراکتر):", "دلیل اخراج")
        set_waiting(user_id, "kick_reason", sent_id(sent) or message_id, {"target_id": target_id})
        return
    if data.startswith("alliance_kick_confirm_"):
        target_id = safe_int(data[len("alliance_kick_confirm_"):])
        session = waiting.get(user_id) or {}
        extra = session.get("extra") or {}
        if target_id is not None and session.get("action") == "kick_confirm" and extra.get("target_id") == target_id:
            ok, result = kick_member(user_id, target_id, extra.get("reason", "دلیلی ثبت نشده"))
            clear_waiting(user_id)
            edit_or_send(chat_id, message_id, ("✅ عضو اخراج شد." if ok else f"❌ {result}"), inline([[btn("مدیریت اتحاد", "alliance_manage")]]))
        return
    if data == "alliance_kick_cancel":
        clear_waiting(user_id)
        show_manage(chat_id, user_id, message_id)
        return
    if data == "alliance_leave_ask":
        edit_or_send(chat_id, message_id, "از خروج از اتحاد مطمئن هستید؟", inline([[btn("بله، خارج می‌شوم", "alliance_leave")], [btn("انصراف", "alliance_my")]]))
        return
    if data == "alliance_leave":
        ok, result = leave_alliance(user_id)
        edit_or_send(chat_id, message_id, ("✅ از اتحاد خارج شدید: " if ok else "❌ ") + str(result), inline([[btn("منوی اتحاد", "alliance")]]))
        return
    if data == "alliance_disband_ask":
        edit_or_send(chat_id, message_id, "اتحاد منحل شود؟ این عملیات قابل بازگشت نیست.", inline([[btn("تأیید انحلال", "alliance_disband")], [btn("انصراف", "alliance_manage")]]))
        return
    if data == "alliance_disband":
        ok, result = disband_alliance(user_id)
        edit_or_send(chat_id, message_id, ("✅ اتحاد منحل شد." if ok else f"❌ {result}"), inline([[btn("منوی اتحاد", "alliance")]]))
        return
    if data == "alliance_profile_settings":
        show_profile_settings(chat_id, user_id, message_id)
        return
    if data == "alliance_profile_name":
        if not is_leader(user_id):
            return
        sent = prompt(chat_id, "نام جدید اتحاد را ارسال کنید:", "نام اتحاد")
        set_waiting(user_id, "profile_name", sent_id(sent) or message_id)
        return
    if data == "alliance_profile_description":
        if not is_leader(user_id):
            return
        sent = prompt(chat_id, "توضیحات جدید اتحاد را ارسال کنید (حداکثر ۵۰۰ کاراکتر):", "توضیحات اتحاد")
        set_waiting(user_id, "profile_description", sent_id(sent) or message_id)
        return
    if data == "alliance_profile_photo":
        if not is_leader(user_id):
            return
        sent = prompt(chat_id, "عکس اتحاد را به صورت تصویر ارسال کنید:", "ارسال عکس")
        set_waiting(user_id, "profile_photo", sent_id(sent) or message_id)
        return
    if data == "alliance_profile_photo_remove":
        alliance = get_user_alliance(user_id)
        if alliance and is_leader(user_id):
            conn = database.get_connection()
            conn.execute("UPDATE alliances SET photo_file_id=NULL WHERE id=?", (alliance["id"],))
            conn.commit()
            conn.close()
            edit_or_send(chat_id, message_id, "عکس اتحاد حذف شد.", inline([[btn("پروفایل", "alliance_my")]]))
        return
    if data == "alliance_toggle_join":
        alliance = get_user_alliance(user_id)
        if not alliance or not is_leader(user_id):
            return
        mode = "approval" if alliance["join_mode"] == "open" else "open"
        conn = database.get_connection()
        conn.execute("UPDATE alliances SET join_mode=? WHERE id=?", (mode, alliance["id"]))
        conn.commit()
        conn.close()
        show_profile_settings(chat_id, user_id, message_id)
        return
    if data.startswith("alliance_public_members_"):
        alliance_id = safe_int(data[len("alliance_public_members_"):])
        if alliance_id is not None:
            show_members(chat_id, user_id, message_id, alliance_id, False)
        return
    if data == "alliance_challenges":
        show_challenges(chat_id, user_id, message_id)
        return
    if data == "alliance_challenges_daily":
        show_challenges(chat_id, user_id, message_id, "daily")
        return
    if data == "alliance_challenges_weekly":
        show_challenges(chat_id, user_id, message_id, "weekly")
        return
    if data == "alliance_challenges_hourly":
        show_challenges(chat_id, user_id, message_id, "hourly")
        return
    if data.startswith("alliance_challenges_page_"):
        parts = data.split("_")
        if len(parts) == 5 and parts[3] in ("daily", "weekly", "hourly"):
            page = safe_int(parts[4])
            if page is not None:
                show_challenges(chat_id, user_id, message_id, parts[3], page)
        return
    if data.startswith("alliance_ch_start_"):
        parts = data[len("alliance_ch_start_"):].split("_")
        if len(parts) == 3:
            challenge_id = safe_int(parts[0])
            period = parts[1] if parts[1] in ("daily", "weekly", "hourly") else "daily"
            page = max(0, safe_int(parts[2]) or 0)
        else:
            challenge_id = safe_int(data[len("alliance_ch_start_"):])
            period = "daily"
            page = 0
        if challenge_id is not None:
            ok, result = start_challenge(user_id, challenge_id)
            edit_or_send(
                chat_id, message_id, ("✅ " if ok else "❌ ") + result,
                inline([
                    [btn("مشاهده مأموریت", f"alliance_challenge_{challenge_id}_{page}")],
                    [btn("مأموریت‌ها", f"alliance_challenges_page_{period}_{page}")]
                ])
            )
        return
    if data.startswith("alliance_challenge_"):
        try:
            challenge_part, page_part = data[len("alliance_challenge_"):].rsplit("_", 1)
            challenge_id = safe_int(challenge_part)
            page = max(0, safe_int(page_part) or 0)
        except ValueError:
            challenge_id = safe_int(data[len("alliance_challenge_"):])
            page = 0
        if challenge_id is not None:
            show_challenge_detail(chat_id, user_id, message_id, challenge_id, page)
        return
    if data == "alliance_treasury":
        show_treasury(chat_id, user_id, message_id)
        return
    if data == "alliance_history":
        show_history(chat_id, user_id, message_id)
        return
    if data == "alliance_donate":
        if not get_user_alliance(user_id):
            return
        sent = prompt(chat_id, "مبلغی که می‌خواهید به خزانه اتحاد واریز کنید را ارسال کنید:", "مبلغ")
        set_waiting(user_id, "donate", sent_id(sent) or message_id)
        return
    if data == "alliance_payout":
        show_payout_targets(chat_id, user_id, message_id)
        return
    if data == "alliance_payout_all" or data.startswith("alliance_payout_member_"):
        all_members = data == "alliance_payout_all"
        target_id = None if all_members else safe_int(data[len("alliance_payout_member_"):])
        if not all_members and target_id is None:
            return
        sent = prompt(chat_id, "مبلغ پرداختی برای هر کشور را وارد کنید:", "مبلغ")
        set_waiting(user_id, "payout_amount", sent_id(sent) or message_id, {"all": all_members, "target_id": target_id})
        return
    if data == "alliance_payout_confirm":
        session = waiting.get(user_id) or {}
        if session.get("action") != "payout_confirm":
            return
        extra = session.get("extra") or {}
        ok, result = payout_from_treasury(user_id, extra.get("target_id"), extra.get("amount", 0), bool(extra.get("all")))
        clear_waiting(user_id)
        edit_or_send(chat_id, message_id, ("✅ پرداخت انجام شد." if ok else f"❌ {result}"), inline([[btn("خزانه", "alliance_treasury")]]))
        return
    if data == "alliance_payout_cancel":
        clear_waiting(user_id)
        show_treasury(chat_id, user_id, message_id)
        return
    if data == "alliance_shop":
        show_shop_categories(chat_id, user_id, message_id)
        return
    if data.startswith("alliance_shop_cat_"):
        show_shop_category(chat_id,user_id,message_id,data[len("alliance_shop_cat_"):])
        return
    if data.startswith("alliance_shop_item_"):
        show_shop_item(chat_id,user_id,message_id,data[len("alliance_shop_item_"):])
        return
    if data.startswith("alliance_shop_buy_"):
        rest=data[len("alliance_shop_buy_"):]
        try:
            item_id,quantity_text=rest.rsplit("_",1)
            quantity=int(quantity_text)
        except Exception:
            return
        ok,result=buy_alliance_item(user_id,item_id,quantity)
        edit_or_send(chat_id,message_id,("✅ خرید انجام شد و به انبار اضافه شد." if ok else f"❌ {result}"),inline([[btn("انبار اتحاد","alliance_warehouse")],[btn("فروشگاه","alliance_shop")]]))
        return
    if data.startswith("alliance_shop_custom_"):
        item_id=data[len("alliance_shop_custom_"):]
        if not safe_shop_item(item_id) or not can_manage(user_id):
            return
        sent=prompt(chat_id,f"تعداد خرید {item_name(item_id)} را وارد کنید:","تعداد")
        set_waiting(user_id,"shop_qty",sent_id(sent) or message_id,{"item_id":item_id})
        return
    if data == "alliance_warehouse":
        show_warehouse(chat_id, user_id, message_id)
        return
    if data.startswith("alliance_wh_item_"):
        show_warehouse_item(chat_id, user_id, message_id, data[len("alliance_wh_item_"):])
        return
    if data.startswith("alliance_distribute_all_"):
        item_id = data[len("alliance_distribute_all_"):]
        sent = prompt(chat_id, f"چه تعداد {item_name(item_id)} بین تمام اعضا توزیع شود؟", "تعداد")
        set_waiting(user_id, "distribute_qty", sent_id(sent) or message_id, {"item_id": item_id, "target_id": None})
        return
    if data.startswith("alliance_distribute_one_"):
        item_id = data[len("alliance_distribute_one_"):]
        alliance = get_user_alliance(user_id)
        if not alliance or not can_manage(user_id):
            return
        rows = []
        for member in get_members(alliance["id"]):
            rows.append([btn(member["country"] or user_label(member["user_id"]), f"alliance_distribute_target_{item_id}_{member['user_id']}")])
        rows.append([btn("بازگشت", f"alliance_wh_item_{item_id}")])
        edit_or_send(chat_id, message_id, "عضوی که تجهیزات را دریافت می‌کند انتخاب کنید:", inline(rows))
        return
    if data.startswith("alliance_distribute_target_"):
        rest = data[len("alliance_distribute_target_"):]
        try:
            item_id, target_text = rest.rsplit("_", 1)
            target_id = int(target_text)
        except Exception:
            return
        sent = prompt(chat_id, f"چه تعداد {item_name(item_id)} به {user_label(target_id)} داده شود؟", "تعداد")
        set_waiting(user_id, "distribute_qty", sent_id(sent) or message_id, {"item_id": item_id, "target_id": target_id})
        return
    if data == "alliance_distribute_confirm":
        session = waiting.get(user_id) or {}
        if session.get("action") != "distribute_confirm":
            return
        extra = session.get("extra") or {}
        ok, result = distribute_items(user_id, extra.get("item_id"), extra.get("quantity", 0), extra.get("target_id"))
        clear_waiting(user_id)
        edit_or_send(chat_id, message_id, ("✅ تجهیزات توزیع شد." if ok else f"❌ {result}"), inline([[btn("انبار اتحاد", "alliance_warehouse")]]))
        return
    if data == "alliance_distribute_cancel":
        clear_waiting(user_id)
        show_warehouse(chat_id, user_id, message_id)
        return
