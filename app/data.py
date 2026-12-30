"""Synthetic seed data (seed 42). No real people, phones, prices or clinics."""
import random
from datetime import datetime, timedelta

SERVICES = [
    ("مشاوره عمومی", 30, 450_000, "کارت شناسایی همراه داشته باشید."),
    ("چکاپ سالانه", 45, 1_200_000, "۱۲ ساعت ناشتا باشید."),
    ("ویزیت پوست", 30, 800_000, "از کرم آرایشی استفاده نکنید."),
    ("فیزیوتراپی", 60, 650_000, "لباس راحت بپوشید."),
    ("تست بینایی", 20, 350_000, "عینک فعلی خود را بیاورید."),
    ("مشاوره تغذیه", 40, 550_000, "سوابق غذایی سه روز اخیر را یادداشت کنید."),
    ("واکسیناسیون", 15, 250_000, "کارت واکسن همراه باشد."),
    ("آزمایش خون", 15, 900_000, "۸ ساعت ناشتا باشید."),
]
PROVIDERS = [("دکتر نمونه الف", "عمومی"), ("دکتر نمونه ب", "پوست"),
             ("دکتر نمونه ج", "فیزیوتراپی"), ("دکتر نمونه د", "چشم"),
             ("دکتر نمونه ه", "تغذیه")]

_CLINIC_TOPICS = [
    ("ساعت کاری", "ساعت کاری کلینیک نمونه شنبه تا پنجشنبه ۸ تا ۲۰ است."),
    ("آدرس", "آدرس ساختگی کلینیک نمونه: خیابان نمونه، پلاک ۱۲."),
    ("لغو نوبت", "لغو یا جابه‌جایی نوبت تا ۴ ساعت قبل بدون هزینه انجام می‌شود."),
    ("پارکینگ", "پارکینگ عمومی در نزدیکی کلینیک نمونه وجود دارد."),
    ("بیمه", "در این دموی مصنوعی، اطلاعات بیمه فقط برای نمونه است و پذیرش واقعی انجام نمی‌شود."),
    ("پرداخت", "پرداخت در محل و پس از ارائه خدمت نمونه انجام می‌شود."),
    ("همراه", "همراه بیمار می‌تواند در سالن انتظار بماند."),
    ("نتیجه آزمایش", "نتیجه آزمایش نمونه معمولاً ظرف ۲۴ ساعت آماده می‌شود."),
]
_DEALER_TOPICS = [
    ("ساعت نمایشگاه", "ساعت کاری نمایشگاه نمونه هر روز ۹ تا ۲۱ است."),
    ("تست رانندگی", "برای تست رانندگی نمونه، گواهینامه همراه داشته باشید."),
    ("اقساط", "شرایط اقساط نمونه پس از بررسی توسط فروشنده اعلام می‌شود."),
    ("معاوضه", "معاوضه خودرو در نمایشگاه نمونه پس از کارشناسی ممکن است."),
    ("گارانتی", "گارانتی نمونه طبق برگه مشخصات هر خودرو است."),
    ("تحویل", "تحویل خودروی نمونه پس از تکمیل مدارک انجام می‌شود."),
]
MAKES = [("سدان نمونه", "A"), ("شاسی‌بلند نمونه", "B"), ("هاچ‌بک نمونه", "C"),
         ("کوپه نمونه", "D"), ("وانت نمونه", "E"), ("کراس‌اوور نمونه", "F")]


def clinic_knowledge():
    items = [{"topic": t, "question": f"{t} چیست؟", "answer": a} for t, a in _CLINIC_TOPICS]
    for name, dur, price, prep in SERVICES:
        items.append({"topic": name, "question": f"هزینه {name} چقدر است؟",
                      "answer": f"هزینه نمونه {name} {price:,} تومان و مدت آن {dur} دقیقه است. (قیمت مصنوعی دمو)"})
        items.append({"topic": name, "question": f"آمادگی قبل از {name} چیست؟",
                      "answer": f"برای {name}: {prep}"})
        items.append({"topic": name, "question": f"{name} چقدر طول می‌کشد؟",
                      "answer": f"{name} حدود {dur} دقیقه طول می‌کشد."})
    extra = ["رزرو تلفنی", "نوبت اورژانسی", "مدارک لازم", "تأخیر مراجعه", "کودکان",
             "سالمندان", "دسترسی ویلچر", "اینترنت سالن", "کافه", "داروخانه",
             "پذیرش آنلاین", "یادآوری پیامکی", "تغییر پزشک", "مشاوره دوم",
             "پرونده نمونه", "نسخه نمونه", "ارجاع", "تعطیلات", "شیفت عصر",
             "پاسخ‌گویی", "شکایت", "حریم خصوصی", "رضایت", "ترجمه", "مترجم",
             "پارک دوچرخه", "حمل‌ونقل", "آسانسور"]
    for t in extra:
        items.append({"topic": t, "question": f"درباره {t} چه باید بدانم؟",
                      "answer": f"اطلاعات نمونه درباره {t} در پذیرش کلینیک نمونه ارائه می‌شود."})
    return items[:60]


def dealership_knowledge():
    items = [{"topic": t, "question": f"{t} چیست؟", "answer": a} for t, a in _DEALER_TOPICS]
    rng = random.Random(42)
    for i in range(34):
        make, model = MAKES[i % len(MAKES)]
        items.append({"topic": f"{make} {model}", "question": f"مشخصات {make} {model} چیست؟",
                      "answer": f"{make} مدل {model} نمونه‌ای مصنوعی با مصرف سوخت نمونه است."})
    return items[:40]


def vehicles():
    rng = random.Random(42)
    out = []
    for i in range(24):
        make, model = MAKES[i % len(MAKES)]
        out.append({"make": make, "model": f"{model}{i // len(MAKES) + 1}",
                    "year": 2020 + i % 5, "trim": "نمونه",
                    "price_toman": rng.randrange(700, 2600) * 1_000_000,
                    "stock_qty": rng.randrange(0, 6)})
    return out


def slots(base=None):
    base = base or (datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
                    + timedelta(days=1))
    out = []
    for day in range(14):
        for provider_id in range(1, 6):
            for h in range(6):
                start = base + timedelta(days=day, hours=h * 2)
                out.append({"provider_id": provider_id, "starts_at": start.isoformat(),
                            "ends_at": (start + timedelta(minutes=30)).isoformat(),
                            "capacity": 2})
    return out
