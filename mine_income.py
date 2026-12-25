# ==============================
# World War - Mine Income
# ==============================

from datetime import datetime, timedelta

import database
import settings


# ==============================
# درآمد هر معدن در روز
# ==============================

MINE_RATES = {
    "diamond_mine": 15_000_000,
    "gold_mine": 10_000_000,
    "silver_mine": 5_000_000,
}


# ==============================
# ساعت واریز
# ==============================

PAYOUT_HOUR = 0
PAYOUT_MINUTE = 0


# ==============================
# اختلاف ساعت ایران با UTC
# ==============================

IRAN_UTC_OFFSET = timedelta(hours=3, minutes=30)


_send_message = None


# ==============================
# اتصال به bot.py
# ==============================

def setup(send_message):
    global _send_message
    _send_message = send_message


# ==============================
# زمان ایران
# ==============================

def get_iran_time():

    utc_now = datetime.utcnow()

    return utc_now + IRAN_UTC_OFFSET


# ==============================
# محاسبه درآمد معادن
# ==============================

def calculate_income(user_id):

    if not settings.is_enabled("mine_income_enabled"):
        return 0

    inventory = database.get_inventory(user_id)

    total_income = 0

    for item_id, rate in MINE_RATES.items():

        quantity = inventory.get(item_id, 0)

        total_income += quantity * rate

    return total_income


# ==============================
# دریافت درآمد شرکت
# ==============================

def get_company_income(user_id, today):

    if not settings.is_enabled("companies_enabled"):
        return 0, True

    """
    این بخش کاملاً جدا از درآمد معدن است.

    اگر companies.py خراب باشد،
    درآمد معدن همچنان بدون مشکل کار می‌کند.
    """

    try:

        import companies

        already_paid = companies.get_company_payout_amount(
            user_id,
            today
        )
        if already_paid > 0:
            return already_paid, True

        income = companies.payout_company_income(
            user_id,
            today
        )

        if income is None:
            return 0, True

        return int(income), True

    except Exception as error:

        print(
            f"Company Income Error "
            f"for user {user_id}: {error}"
        )

        return 0, False


# ==============================
# پرداخت درآمد روزانه
# ==============================

def check_payout():

    mine_enabled = settings.is_enabled("mine_income_enabled")
    companies_enabled = settings.is_enabled("companies_enabled")

    if not mine_enabled and not companies_enabled:
        return

    now = get_iran_time()


    # ==============================
    # فقط ساعت مشخص
    # ==============================

    if (now.hour, now.minute) < (settings.get("mine_payout_hour"), settings.get("mine_payout_minute")):
        return


    today = now.strftime("%Y-%m-%d")


    # ==============================
    # جلوگیری از پرداخت دوباره
    # ==============================

    if database.get_last_mine_payout_date() == today:
        return


    # ==============================
    # دریافت رنکینگ
    # ==============================

    ranking_text = None

    try:

        import ranking

        ranking_text = ranking.get_ranking_text()

    except Exception as error:

        print(
            f"Ranking Error: {error}"
        )

        ranking_text = None


    # ==============================
    # دریافت کشورها
    # ==============================

    countries = database.get_selected_countries()
    all_payments_ok = True

    # جدول پرداخت شرکت‌ها ممکن است هنوز با ورود بازیکن به منوی شرکت‌ها ساخته نشده باشد.
    if companies_enabled:
        try:
            import companies
            companies.init_company_tables()
        except Exception as error:
            print(f"Company Tables Init Error: {error}")
            all_payments_ok = False


    # ==============================
    # پرداخت به کشورها
    # ==============================

    for country_data in countries:

        user_id = country_data["user_id"]
        country = country_data["country"]


        # ==============================
        # درآمد معدن
        # ==============================

        mine_income = 0
        mine_calculation_ok = True

        try:

            mine_income = calculate_income(
                user_id
            ) if mine_enabled else 0

            if mine_income < 0:
                mine_income = 0

        except Exception as error:

            print(
                f"Mine Income Error "
                f"for user {user_id}: {error}"
            )

            all_payments_ok = False
            mine_calculation_ok = False
            mine_income = 0


        # ==============================
        # واریز معدن
        # ==============================

        if mine_income > 0:

            try:
                paid_amount = database.pay_mine_income_once(
                    user_id,
                    today,
                    mine_income
                )

                if paid_amount is None:
                    all_payments_ok = False
                    mine_calculation_ok = False
                    mine_income = 0
                else:
                    mine_income = paid_amount

            except Exception as error:
                print(
                    f"Mine Payment Error "
                    f"for user {user_id}: {error}"
                )
                all_payments_ok = False
                mine_calculation_ok = False
                mine_income = 0


        # ==============================
        # درآمد شرکت
        # ==============================

        company_income, company_ok = get_company_income(
            user_id,
            today
        )
        if not company_ok:
            all_payments_ok = False


        # ==============================
        # مجموع درآمد
        # ==============================

        total_income = (
            mine_income +
            company_income
        )


        # ==============================
        # کاربر
        # ==============================

        user = database.get_user(user_id)

        if user is None:

            continue


        # ==============================
        # اگر هیچ درآمدی وجود ندارد
        # ==============================

        if total_income <= 0:
            # اگر محاسبه/پرداخت شرکت خطا داده، پیام «درآمد ندارید» اشتباه است.
            if not company_ok or not mine_calculation_ok:
                continue

            message = (
                "💰 گزارش درآمد روزانه کشور شما\n\n"
                f"🌍 {country}\n\n"
                "⛏️ درآمد معدن: ۰ دلار\n"
                "🏢 درآمد شرکت: ۰ دلار\n\n"
                "❌ هنوز هیچ معدن یا شرکت درآمدزایی ندارید؛ "
                "بنابراین امروز درآمدی برای واریز به شما وجود ندارد.\n\n"
                "با تهیه معدن یا فعالیت در شرکت‌ها می‌توانید درآمد روزانه داشته باشید."
            )

            if ranking_text:
                message += "\n\n━━━━━━━━━━━━━━━━━━\n\n" + ranking_text

            if _send_message is not None:
                try:
                    _send_message(user_id, message)
                except Exception as error:
                    print(f"Send Zero Income Message Error for user {user_id}: {error}")
                    all_payments_ok = False
            continue


        # ==============================
        # پیام درآمد
        # ==============================

        message = (
            "💰 درآمد روزانه کشور شما\n\n"

            f"🌍 {country}\n\n"

            "⛏️ درآمد معدن:\n"
            f"{mine_income:,} دلار\n\n"

            "🏢 درآمد شرکت:\n"
            f"{company_income:,} دلار\n\n"

            "💵 مجموع درآمد امروز:\n"
            f"{total_income:,} دلار\n\n"

            "💳 بودجه جدید کشور شما:\n"
            f"{user['budget']:,} دلار\n\n"

            f"⏰ زمان واریز: {settings.get('mine_payout_hour'):02d}:{settings.get('mine_payout_minute'):02d}\n\n"

            "⚔️ فرمانده، کشور شما هر روز بر اساس "
            "منابع، معادن و شرکت‌های خود درآمد کسب می‌کند."
        )


        # ==============================
        # رنکینگ
        # ==============================

        if ranking_text:

            message += (
                "\n\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                f"{ranking_text}"
            )


        # ==============================
        # ارسال پیام
        # ==============================

        if _send_message is not None:

            try:

                _send_message(
                    user_id,
                    message
                )

            except Exception as error:

                print(
                    f"Send Income Message Error "
                    f"for user {user_id}: {error}"
                )
                all_payments_ok = False


    # ==============================
    # ثبت پرداخت روزانه
    # ==============================

    # در صورت خطای واریز، اجرای بعدی دوباره تلاش می‌کند؛
    # واریزهای موفق قبلی به‌صورت اتمیک از تکرار محافظت شده‌اند.
    if all_payments_ok:
        database.set_last_mine_payout_date(today)


# ==============================
# Handle Update
# ==============================

def handle_update(update):

    # این Feature نیازی به پیام یا Callback ندارد.

    pass
