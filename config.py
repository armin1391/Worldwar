# ==============================
# World War Bot - Configuration
# ==============================

import os

# توکن ربات بله را فقط در نسخه گوشی خودت در این قسمت قرار بده.
# توکن واقعی را در GitHub منتشر نکن.
BOT_TOKEN = "685363715:D8O87IscZB0X97GWO-4kHrcNMl674pHG21c"

# آیدی عددی ادمین‌ها
ADMINS = [
    595450272,
    143366576
    
]

# آدرس API بله
API_URL = f"https://tapi.bale.ai/bot{BOT_TOKEN}"

# تنظیمات عمومی
BOT_NAME = "World War"

# ==============================
# تنظیمات دیتابیس
# ==============================
# مسیر پیش‌فرض دیتابیس کنار فایل‌های پروژه است.
# در صورت نیاز می‌توان با DATABASE_PATH مسیر دیگری تعیین کرد.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_NAME = os.path.abspath(
    os.environ.get(
        "DATABASE_PATH",
        os.path.join(BASE_DIR, "world_war.db")
    )
)

# ==============================
# تنظیمات صدور بیانیه
# ==============================

# یوزرنیم کانال انتشار بیانیه
STATEMENT_CHANNEL_ID = "@worldd_warr"

# یوزرنیم گروه انتشار بیانیه
STATEMENT_GROUP_ID = "@worlddwarr"

# تایید خودکار بیانیه‌ها
# True  = مستقیم منتشر شود
# False = برای تایید ادمین ارسال شود
AUTO_APPROVE_STATEMENTS = True

# ==============================
# تنظیمات جوین اجباری
# ==============================

REQUIRED_CHANNEL = "@worldd_warr"
REQUIRED_GROUP = "@worlddwarr"


# تنظیمات پرداخت فروشگاه ویژه
CARD_NUMBER = "6219861957767840"
CARDHOLDER = "آرمین گلستانی"

# تنظیمات فروشگاه ویژه
PAID_SHOP_ENABLED = True

# قیمت هر ۱۰۰ میلیون پول بازی به تومان
GAME_MONEY_PRICE_PER_100M = 500

# قیمت تجهیزات ویژه به تومان
PAID_ATOMIC_BOMB_PRICE = 10000
PAID_ATOMIC_DEFENSE_PRICE = 4000

#بازی کنان آنلاین اولی تاین رفرش دومی تایم مدت آنلاین یودن
ONLINE_REFRESH_INTERVAL = 1
ONLINE_ACTIVITY_TIMEOUT = 120

# تنظیمات دعوت دوستان
REFERRAL_INVITER_REWARD = 600000000
REFERRAL_INVITEE_REWARD = 200000000
BOT_USERNAME = ""
