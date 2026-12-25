# ==============================
# World War - Statement System
# ==============================

import config
import settings
import database
import keyboards


# ==============================
# اتصال به Bot
# ==============================

send_message = None
edit_message = None
send_photo = None
edit_message_caption = None


def setup(send_func, edit_func, photo_func=None, edit_caption_func=None):
    global send_message, edit_message, send_photo, edit_message_caption

    send_message = send_func
    edit_message = edit_func
    send_photo = photo_func
    edit_message_caption = edit_caption_func


# ==============================
# وضعیت بیانیه کاربران
# ==============================

statement_sessions = {}


# اطلاعات ثابت کشورها برای قالب بیانیه: رهبر و پایتخت
COUNTRY_LEADERS_CAPITALS = {
    "ایران": ("علی خامنه‌ای", "تهران"),
    "اسرائیل": ("بنیامین نتانیاهو", "اورشلیم"),
    "ژاپن": ("ناروهیتو", "توکیو"),
    "چین": ("شی جین‌پینگ", "پکن"),
    "ترکیه": ("رجب طیب اردوغان", "آنکارا"),
    "هند": ("دروپادی مورمو", "دهلی نو"),
    "کره جنوبی": ("لی جه‌میونگ", "سئول"),
    "کره شمالی": ("کیم جونگ اون", "پیونگ‌یانگ"),
    "عربستان": ("سلمان بن عبدالعزیز", "ریاض"),
    "امارات": ("محمد بن زاید", "ابوظبی"),
    "پاکستان": ("آصف علی زرداری", "اسلام‌آباد"),
    "اندونزی": ("پرابوو سوبیانتو", "جاکارتا"),
    "ویتنام": ("تو لام", "هانوی"),
    "عراق": ("عبداللطیف رشید", "بغداد"),
    "قطر": ("تمیم بن حمد آل ثانی", "دوحه"),
    "افغانستان": ("هبت‌الله آخندزاده", "کابل"),
    "بنگلادش": ("محمد یونس", "داکا"),
    "نپال": ("رام چاندرا پودل", "کاتماندو"),
    "سریلانکا": ("آنورا کومارا دیسانایاکه", "کلمبو"),
    "مالزی": ("سلطان ابراهیم", "کوالالامپور"),
    "سنگاپور": ("لارنس وونگ", "سنگاپور"),
    "تایلند": ("پائتونگتارن شیناواترا", "بانکوک"),
    "فیلیپین": ("فردیناند مارکوس جونیور", "مانیل"),
    "میانمار": ("مین آنگ هلاینگ", "نایپیداو"),
    "مغولستان": ("اوخناگین خورلسوخ", "اولان‌باتور"),
    "ازبکستان": ("شوکت میرضیایف", "تاشکند"),
    "قزاقستان": ("قاسم جومارت توقایف", "آستانه"),
    "ترکمنستان": ("قربانقلی بردی‌محمداف", "عشق‌آباد"),
    "تاجیکستان": ("امامعلی رحمان", "دوشنبه"),
    "ارمنستان": ("واهاگن خاچاطوریان", "ایروان"),
    "آذربایجان": ("الهام علی‌اف", "باکو"),
    "گرجستان": ("میخائیل کاولاشویلی", "تفلیس"),
    "اردن": ("عبدالله دوم", "امان"),
    "لبنان": ("جوزف عون", "بیروت"),
    "سوریه": ("احمد الشرع", "دمشق"),
    "عمان": ("هیثم بن طارق", "مسقط"),
    "کویت": ("مشعل الاحمد الجابر الصباح", "کویت"),
    "روسیه": ("ولادیمیر پوتین", "مسکو"),
    "انگلیس": ("چارلز سوم", "لندن"),
    "فرانسه": ("امانوئل مکرون", "پاریس"),
    "آلمان": ("فرانک-والتر اشتاین‌مایر", "برلین"),
    "اوکراین": ("ولودیمیر زلنسکی", "کی‌یف"),
    "ایتالیا": ("سرجو ماتارلا", "رم"),
    "اسپانیا": ("فلیپه ششم", "مادرید"),
    "لهستان": ("کارول ناوروتسکی", "ورشو"),
    "یونان": ("کنستانتینوس تاسولاس", "آتن"),
    "پرتغال": ("مارسلو ربلو د سوزا", "لیسبون"),
    "هلند": ("ویلم-الکساندر", "آمستردام"),
    "بلژیک": ("فیلیپ", "بروکسل"),
    "سوئیس": ("شورای فدرال", "برن"),
    "اتریش": ("الکساندر فان در بلن", "وین"),
    "سوئد": ("کارل گوستاف شانزدهم", "استکهلم"),
    "نروژ": ("هارالد پنجم", "اسلو"),
    "فنلاند": ("الکساندر استوب", "هلسینکی"),
    "دانمارک": ("فردریک دهم", "کپنهاگ"),
    "ایرلند": ("مایکل دی هیگینز", "دوبلین"),
    "بلاروس": ("الکساندر لوکاشنکو", "مینسک"),
    "رومانی": ("نیکوشور دان", "بخارست"),
    "بلغارستان": ("رومن رادف", "صوفیه"),
    "مجارستان": ("تاماش شویوک", "بوداپست"),
    "جمهوری چک": ("پتر پاول", "پراگ"),
    "مصر": ("عبدالفتاح السیسی", "قاهره"),
    "آفریقای جنوبی": ("سیریل رامافوسا", "پرتوریا"),
    "نیجریه": ("بولا تینوبو", "آبوجا"),
    "اتیوپی": ("تایه آتسکه‌سلاسی", "آدیس‌آبابا"),
    "کنیا": ("ویلیام روتو", "نایروبی"),
    "تانزانیا": ("سامیا سولوهو حسن", "دودوما"),
    "غنا": ("جان ماهاما", "آکرا"),
    "الجزایر": ("عبدالمجید تبون", "الجزیره"),
    "مراکش": ("محمد ششم", "رباط"),
    "تونس": ("قیس سعید", "تونس"),
    "لیبی": ("محمد المنفی", "طرابلس"),
    "سودان": ("عبدالفتاح البرهان", "خارطوم"),
    "سنگال": ("باسیرو دیومای فایه", "داکار"),
    "اوگاندا": ("یووری موسونی", "کامپالا"),
    "آمریکا": ("دونالد ترامپ", "واشینگتن دی‌سی"),
    "کانادا": ("چارلز سوم", "اتاوا"),
    "مکزیک": ("کلودیا شینباوم", "مکزیکوسیتی"),
    "برزیل": ("لوئیز ایناسیو لولا دا سیلوا", "برازیلیا"),
    "آرژانتین": ("خاویر میلی", "بوئنوس آیرس"),
    "شیلی": ("گابریل بوریک", "سانتیاگو"),
    "کلمبیا": ("گوستاوو پترو", "بوگوتا"),
    "پرو": ("دینا بولوارته", "لیما"),
    "استرالیا": ("چارلز سوم", "کانبرا"),
    "نیوزیلند": ("چارلز سوم", "ولینگتون"),
}


def country_statement_identity(country):
    country_flag = "🌍"
    for group in keyboards.COUNTRY_GROUPS:
        for flag, name, _ in group["countries"]:
            if name == country:
                country_flag = flag
                break

    leader, capital = COUNTRY_LEADERS_CAPITALS.get(
        country, ("رهبر کشور", "پایتخت کشور")
    )
    return country_flag, leader, capital


def format_statement(country, statement_text):
    if not country:
        country = "نامشخص"

    flag, leader, capital = country_statement_identity(country)

    return (
        f"{flag}| {country}/ {leader}:\n\n"
        "🌐 | درود و وقت‌بخیر.\n"
        f"📄 | {statement_text}\n\n"
        "🌹 | با تشکر\n"
        f"🏛️ | محل‌صدور‌بیانیه : {capital}\n"
        f"👑 | {leader}\n"
        "[World war🧨](ble.ir/join/CiCxh7McyA)"
    )


def edit_statement_message(chat_id, message_id, text, reply_markup=None, is_photo=False):
    if is_photo and edit_message_caption:
        return edit_message_caption(chat_id, message_id, text, reply_markup)

    return edit_message(chat_id, message_id, text, reply_markup)


def notify_publish_success(session):
    success_text = "🎉📢 بیانیه شما با موفقیت منتشر شد."

    if session.get("preview_is_photo"):
        # عکس پیش‌نمایش را به پیام موفقیت تبدیل نکن؛ فقط دکمه‌های آن را بردار.
        preview_text = session.get("preview_text")
        if preview_text and edit_message_caption:
            edit_message_caption(
                session["chat_id"],
                session["message_id"],
                preview_text,
                {"inline_keyboard": []}
            )

        # پیام موفقیت باید مستقل و کاملاً متنی باشد.
        return send_message(session["chat_id"], success_text)

    return edit_message(
        session["chat_id"],
        session["message_id"],
        success_text
    )


# ==============================
# کیبوردها
# ==============================

def cancel_keyboard():
    return {
        "inline_keyboard": [[{
            "text": "❌ لغو",
            "callback_data": "statement_cancel",
            "style": "danger"
        }]]
    }


def preview_keyboard():
    return {
        "inline_keyboard": [
            [
                {
                    "text": "✅ تأیید و ادامه",
                    "callback_data": "statement_preview_confirm",
                    "style": "success"
                },
                {
                    "text": "❌ لغو",
                    "callback_data": "statement_preview_cancel",
                    "style": "danger"
                }
            ],
            [{
                "text": "✏️ ویرایش متن",
                "callback_data": "statement_preview_edit",
                "style": "primary"
            }]
        ]
    }

def admin_statement_keyboard(user_id):
    return {
        "inline_keyboard": [[
            {
                "text": "✅ تایید",
                "callback_data": f"statement_approve_{user_id}"
            },
            {
                "text": "❌ رد",
                "callback_data": f"statement_reject_{user_id}"
            }
        ]]
    }


def is_admin(user_id):
    admins = getattr(config, "ADMINS", [])
    return user_id in admins


# ==============================
# شروع صدور بیانیه
# ==============================

def start_statement(chat_id, message_id, user_id):
    if not settings.is_enabled("statement_enabled"):
        send_message(chat_id, "⛔ صدور بیانیه در حال حاضر توسط مدیریت غیرفعال شده است.")
        return

    user_data = database.get_user(user_id)
    country = user_data.get("country") if user_data else None
    previous_photo = database.get_statement_photo(user_id, country)

    keyboard = cancel_keyboard()
    if previous_photo:
        keyboard["inline_keyboard"].insert(0, [{
            "text": "🖼 از عکس قبلی پرچمم استفاده می‌کنم",
            "callback_data": "statement_use_previous_photo"
        }])

    statement_sessions[user_id] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "waiting_text": True,
        "photo_file_id": None,
        "photo_country": None,
        "preview_is_photo": False
    }

    edit_message(
        chat_id,
        message_id,
        "📢 صدور بیانیه\n\n"
        "متن بیانیه یا عکس پرچم کشورت را بفرست.\n"
        "اگر ابتدا عکس بفرستی، بعد از آن متن بیانیه را می‌نویسی.\n"
        "ارسال عکس اختیاری است.",
        keyboard
    )


# ==============================
# ارسال برای ادمین‌ها
# ==============================

def send_statement_to_admin(user_id, statement_text):
    admins = getattr(config, "ADMINS", [])
    if not admins:
        print("Statement Error: ADMINS is not configured.")
        return False

    session = statement_sessions.get(user_id) or {}
    photo_file_id = session.get("photo_file_id")
    user_text = (
        "📢 بیانیه جدید\n\n"
        f"👤 کاربر: {user_id}\n\n"
        "📝 متن بیانیه:\n"
        f"{statement_text}"
    )

    success = False
    for admin_id in admins:
        if photo_file_id and send_photo:
            result = send_photo(
                admin_id,
                photo_file_id,
                user_text,
                admin_statement_keyboard(user_id)
            )
        else:
            result = send_message(
                admin_id,
                user_text,
                admin_statement_keyboard(user_id)
            )

        if result and result.get("ok") is not False:
            success = True

    return success


# ==============================
# انتشار بیانیه
# ==============================

def publish_statement(user_id, statement_text):
    channel_id = getattr(config, "STATEMENT_CHANNEL_ID", None)
    group_id = getattr(config, "STATEMENT_GROUP_ID", None)

    if channel_id is None:
        print("Statement Error: STATEMENT_CHANNEL_ID is not configured.")
        return False

    if group_id is None:
        print("Statement Error: STATEMENT_GROUP_ID is not configured.")
        return False

    user = database.get_user(user_id)
    if user is None:
        print("Statement Error: User not found.")
        return False

    country = user.get("country") or "نامشخص"
    final_text = format_statement(country, statement_text)
    session = statement_sessions.get(user_id) or {}
    photo_file_id = session.get("photo_file_id")
    photo_country = session.get("photo_country")

    # عکس فقط برای همان کشوری معتبر است که هنگام ذخیره/انتخاب به کاربر تعلق داشته.
    if photo_file_id and photo_country != country:
        photo_file_id = None
        session["photo_file_id"] = None
        session["photo_country"] = None

    if photo_file_id and send_photo:
        channel_result = send_photo(channel_id, photo_file_id, final_text)
    else:
        channel_result = send_message(channel_id, final_text)

    if not channel_result or channel_result.get("ok") is False:
        return False

    if photo_file_id and send_photo:
        group_result = send_photo(group_id, photo_file_id, final_text)
    else:
        group_result = send_message(group_id, final_text)

    if not group_result or group_result.get("ok") is False:
        return False

    return True


# ==============================
# دریافت آپدیت‌ها
# ==============================

def handle_update(update):
    if "message" in update:
        message = update["message"]
        user = message.get("from") or {}
        user_id = user.get("id")
        session = statement_sessions.get(user_id)

        if session and not settings.is_enabled("statement_enabled"):
            statement_sessions.pop(user_id, None)
            send_message(session["chat_id"], "⛔ صدور بیانیه در حال حاضر غیرفعال است.")
            return

        if session is None or not session.get("waiting_text"):
            return

        # دریافت عکس اختیاری قبل از متن
        photos = message.get("photo")
        if photos:
            if not send_photo:
                return

            photo_file_id = photos[-1].get("file_id")
            if not photo_file_id:
                return

            user_data = database.get_user(user_id)
            country = user_data.get("country") if user_data else None
            if not country or not database.save_statement_photo(
                user_id, country, photo_file_id
            ):
                send_message(
                    session["chat_id"],
                    "❌ ذخیره عکس ممکن نشد. مطمئن شو هنوز کشور داری و دوباره تلاش کن."
                )
                return

            session["photo_file_id"] = photo_file_id
            session["photo_country"] = country
            prompt_result = send_message(
                session["chat_id"],
                "📝 حالا متن بیانیه‌ات را بفرست.",
                cancel_keyboard(),
                reply_to_message_id=message.get("message_id")
            )
            if prompt_result and prompt_result.get("ok") is not False:
                prompt_message = prompt_result.get("result") or {}
                prompt_message_id = prompt_message.get("message_id")
                if prompt_message_id is not None:
                    session["message_id"] = prompt_message_id
            return

        text = (message.get("text") or "").strip()
        if not text:
            edit_message(
                session["chat_id"],
                session["message_id"],
                "❌ لطفاً متن بیانیه را بفرست.\n"
                "می‌توانی قبل از متن، عکس پرچم را هم ارسال کنی.",
                cancel_keyboard()
            )
            return

        session["waiting_text"] = False
        session["preview_pending"] = True
        session["statement_text"] = text

        user_data = database.get_user(user_id)
        country = user_data.get("country") if user_data else None
        preview_text = format_statement(country or "نامشخص", text)

        session["preview_text"] = preview_text
        photo_file_id = session.get("photo_file_id")
        if photo_file_id and send_photo:
            result = send_photo(
                session["chat_id"],
                photo_file_id,
                preview_text,
                preview_keyboard()
            )

            if not result or result.get("ok") is False:
                session["waiting_text"] = True
                session["preview_pending"] = False
                edit_message(
                    session["chat_id"],
                    session["message_id"],
                    "❌ نمایش پیش‌نمایش عکس ناموفق بود.\n"
                    "لطفاً دوباره متن را ارسال کن.",
                    cancel_keyboard()
                )
                return

            preview_message = result.get("result") or {}
            preview_message_id = preview_message.get("message_id")
            if preview_message_id is None:
                session["waiting_text"] = True
                session["preview_pending"] = False
                edit_message(
                    session["chat_id"],
                    session["message_id"],
                    "❌ شناسه پیش‌نمایش دریافت نشد. لطفاً دوباره تلاش کن.",
                    cancel_keyboard()
                )
                return

            # شناسه پیام درخواست را نگه می‌داریم و پیش‌نمایش را جداگانه مدیریت می‌کنیم.
            prompt_message_id = session["message_id"]
            session["message_id"] = preview_message_id
            session["preview_is_photo"] = True
            edit_message(
                session["chat_id"],
                prompt_message_id,
                "✅ متن دریافت شد؛ پیش‌نمایش بیانیه در پیام بعدی قرار دارد."
            )
        else:
            edit_message(
                session["chat_id"],
                session["message_id"],
                preview_text,
                preview_keyboard()
            )
        return

    if "callback_query" not in update:
        return

    callback = update["callback_query"]
    data = callback.get("data") or ""

    message = callback.get("message")
    if message is None:
        return

    chat_id = message["chat"]["id"]
    message_id = message["message_id"]
    user_id = callback["from"]["id"]
    is_photo_message = bool(message.get("photo"))

    if data == "statement" and not settings.is_enabled("statement_enabled"):
        send_message(chat_id, "⛔ صدور بیانیه در حال حاضر غیرفعال است.")
        return
    if data.startswith("statement_") and not data.startswith(("statement_approve_", "statement_reject_")) and not settings.is_enabled("statement_enabled"):
        statement_sessions.pop(user_id, None)
        send_message(chat_id, "⛔ صدور بیانیه در حال حاضر غیرفعال است.")
        return

    # تأیید پیش‌نمایش
    if data == "statement_preview_confirm":
        session = statement_sessions.get(user_id)
        if session is None or not session.get("preview_pending"):
            edit_statement_message(chat_id, message_id, "❌ این پیش‌نمایش دیگر معتبر نیست.", is_photo=is_photo_message)
            return

        statement_text = session.get("statement_text", "")
        if not statement_text:
            statement_sessions.pop(user_id, None)
            edit_statement_message(chat_id, message_id, "❌ متن بیانیه پیدا نشد.", is_photo=is_photo_message)
            return

        session["preview_pending"] = False
        auto_approve = settings.is_enabled("statement_auto_approve")

        if auto_approve:
            published = publish_statement(user_id, statement_text)
            if not published:
                statement_sessions.pop(user_id, None)
                edit_statement_message(
                    chat_id, message_id,
                    "❌ انتشار بیانیه با خطا مواجه شد.\n\nلطفاً دوباره تلاش کنید.",
                    is_photo=is_photo_message
                )
                return

            notify_publish_success(session)
            statement_sessions.pop(user_id, None)
            return

        success = send_statement_to_admin(user_id, statement_text)
        if not success:
            statement_sessions.pop(user_id, None)
            edit_statement_message(
                chat_id, message_id,
                "❌ ارسال بیانیه با خطا مواجه شد.\n\nلطفاً دوباره تلاش کنید.",
                is_photo=is_photo_message
            )
            return

        edit_statement_message(
            chat_id, message_id,
            "📢 بیانیه شما برای بررسی ارسال شد.\n\n⏳ لطفاً منتظر تایید ادمین باشید.",
            is_photo=is_photo_message
        )
        return

    # بازگشت از پیش‌نمایش به مرحله دریافت عکس/متن
    if data == "statement_preview_edit":
        session = statement_sessions.get(user_id)
        if session is None or not session.get("preview_pending"):
            edit_statement_message(
                chat_id, message_id,
                "❌ این پیش‌نمایش دیگر معتبر نیست.",
                is_photo=is_photo_message
            )
            return

        # شروع مجدد از ابتدا؛ عکس قبلی و متن قبلی دیگر استفاده نمی‌شوند.
        session["waiting_text"] = True
        session["preview_pending"] = False
        session["statement_text"] = None
        session["photo_file_id"] = None
        session["photo_country"] = None
        session["preview_text"] = None
        session["preview_is_photo"] = is_photo_message

        prompt_result = send_message(
            chat_id,
            "📢 صدور بیانیه\n\n"
            "متن بیانیه یا عکس پرچم کشورت را بفرست.\n"
            "اگر ابتدا عکس بفرستی، بعد از آن متن بیانیه را می‌نویسی.\n"
            "ارسال عکس اختیاری است.",
            cancel_keyboard(),
            reply_to_message_id=message_id
        )
        if prompt_result and prompt_result.get("ok") is not False:
            prompt_message = prompt_result.get("result") or {}
            prompt_message_id = prompt_message.get("message_id")
            if prompt_message_id is not None:
                session["message_id"] = prompt_message_id
        return

    # لغو پیش‌نمایش
    if data == "statement_preview_cancel":
        statement_sessions.pop(user_id, None)
        edit_statement_message(chat_id, message_id, "❌ صدور بیانیه لغو شد.", is_photo=is_photo_message)
        return

    # استفاده از آخرین عکس پرچم ذخیره‌شده برای همین کشور
    if data == "statement_use_previous_photo":
        session = statement_sessions.get(user_id)
        if session is None or not session.get("waiting_text"):
            return

        user_data = database.get_user(user_id)
        country = user_data.get("country") if user_data else None
        previous_photo = database.get_statement_photo(user_id, country)

        if not previous_photo:
            edit_message(
                chat_id,
                message_id,
                "❌ عکس قبلی برای کشور فعلی پیدا نشد. لطفاً عکس پرچمت را ارسال کن.",
                cancel_keyboard()
            )
            return

        session["photo_file_id"] = previous_photo
        session["photo_country"] = country
        edit_message(
            chat_id,
            message_id,
            "✅ عکس قبلی پرچمت انتخاب شد.\n\n📝 حالا متن بیانیه‌ات را بفرست.",
            cancel_keyboard()
        )
        return

    # شروع صدور بیانیه
    if data == "statement":
        statement_sessions.pop(user_id, None)
        start_statement(chat_id, message_id, user_id)
        return

    # لغو مرحله دریافت
    if data == "statement_cancel":
        statement_sessions.pop(user_id, None)
        edit_message(chat_id, message_id, "🏠 منوی اصلی")
        return

    # تأیید توسط ادمین
    if data.startswith("statement_approve_"):
        if not is_admin(user_id):
            return

        try:
            target_user_id = int(data.replace("statement_approve_", "", 1))
        except ValueError:
            return

        session = statement_sessions.get(target_user_id)
        if session is None:
            edit_statement_message(chat_id, message_id, "❌ این بیانیه دیگر در انتظار بررسی نیست.", is_photo=is_photo_message)
            return

        statement_text = session.get("statement_text")
        if not statement_text:
            edit_statement_message(chat_id, message_id, "❌ متن بیانیه پیدا نشد.", is_photo=is_photo_message)
            return

        if not publish_statement(target_user_id, statement_text):
            edit_statement_message(
                chat_id, message_id,
                "❌ انتشار بیانیه با خطا مواجه شد.\n\nبیانیه منتشر نشد.",
                is_photo=is_photo_message
            )
            return

        edit_statement_message(chat_id, message_id, "✅ بیانیه تایید و منتشر شد.", is_photo=is_photo_message)
        notify_publish_success(session)
        statement_sessions.pop(target_user_id, None)
        return

    # رد توسط ادمین
    if data.startswith("statement_reject_"):
        if not is_admin(user_id):
            return

        try:
            target_user_id = int(data.replace("statement_reject_", "", 1))
        except ValueError:
            return

        session = statement_sessions.get(target_user_id)
        if session is None:
            edit_statement_message(chat_id, message_id, "❌ این بیانیه دیگر در انتظار بررسی نیست.", is_photo=is_photo_message)
            return

        edit_statement_message(chat_id, message_id, "❌ بیانیه رد شد.", is_photo=is_photo_message)
        edit_statement_message(
            session["chat_id"],
            session["message_id"],
            "❌ بیانیه شما رد شد.\n\nاین بیانیه منتشر نخواهد شد.",
            is_photo=session.get("preview_is_photo", False)
        )
        statement_sessions.pop(target_user_id, None)
        return
