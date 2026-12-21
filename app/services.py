from functools import wraps
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import re
import time
from collections import defaultdict, deque

from flask import session, abort, current_app, request
from PIL import Image, ImageOps
from werkzeug.security import check_password_hash
from .models import db, Setting, User, AuditLog, utcnow

PERSIAN = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
DEFAULTS = {
    'store_name': 'سرو سیستم',
    'tagline': 'مرجع تخصصی خرید تجهیزات دیجیتال و کامپیوتر',
    'phone': '۰۲۱–۹۱۰۰۲۴۲۴',
    'support_phone': '۰۲۱–۹۱۰۰۲۴۲۵',
    'email': 'info@sarvsystem.com',
    'address': 'تهران، خیابان ولیعصر، مرکز کامپیوتر ایران',
    'business_hours': 'شنبه تا پنجشنبه، ۹ تا ۱۸',
    'about': 'سرو سیستم؛ همراه مطمئن شما در دنیای فناوری. از قطعات کامپیوتر و لوازم جانبی تا تجهیزات گیمینگ و شبکه، همه‌چیز را برای ساختن یک تجربهٔ بهتر کنار هم آورده‌ایم. انتخاب آگاهانه، مشاورهٔ صادقانه و پشتیبانی مسئولانه، پایهٔ کار ماست.',
    'footer_about': 'در سرو سیستم باور داریم تکنولوژی باید انتخابی آگاهانه و تجربه‌ای لذت‌بخش باشد. مجموعه‌ای از تجهیزات کامپیوتر، گیمینگ، صوتی و شبکه را گرد هم آورده‌ایم تا مسیر ساختن سیستم ایده‌آل شما ساده‌تر شود. اطلاعات دقیق محصول، قیمت روشن و همراهی در تمام مسیر خرید، تعهد ما به شماست.',
    'shipping_cost': '350000',
    'free_shipping_threshold': '15000000',
    'sale_ends_at': '',
    'announcement': 'ارسال رایگان خریدهای بالای ۱۵ میلیون تومان',
    'instagram': '',
    'telegram': '',
    'whatsapp': '',
    'hero_title': 'سرو سیستم؛',
    'hero_subtitle': 'مرجع تخصصی خرید تجهیزات دیجیتال و کامپیوتر',
    'trust_note': 'نمادهای اعتماد پس از دریافت مجوز واقعی فروشگاه در این بخش قرار می‌گیرند.',
}
STATUSES = {'pending': 'در انتظار تأیید', 'processing': 'در حال آماده‌سازی', 'shipped': 'ارسال شده',
            'delivered': 'تحویل شده', 'cancelled': 'لغو شده'}
ALLOWED_TRANSITIONS = {
    'pending': {'processing', 'cancelled'}, 'processing': {'shipped', 'cancelled'},
    'shipped': {'delivered'}, 'delivered': set(), 'cancelled': set(),
}


def normalize_digits(value):
    return str(value).translate(PERSIAN)


def fa_digits(value):
    return str(value).replace(',', '٬').translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))


def money(value):
    return fa_digits(f'{int(value):,}')


def csrf_token():
    if 'csrf' not in session:
        import secrets
        session['csrf'] = secrets.token_urlsafe(32)
    return session['csrf']


def current_user():
    # A cached request-local lookup avoids repeating the query in the layout.
    from flask import g
    if 'user' not in g:
        uid = session.get('user_id')
        g.user = db.session.get(User, uid) if uid else None
        if g.user and not g.user.active:
            session.clear()
            g.user = None
    return g.user


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            from flask import redirect, url_for
            return redirect(url_for('admin.login', next=request.path))
        if user.role != 'admin':
            abort(403)
        return fn(*args, **kwargs)
    return wrapper


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            from flask import redirect, url_for
            return redirect(url_for('public.login', next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def get_settings():
    return {**DEFAULTS, **{row.key: row.value for row in db.session.query(Setting).all()}}


def save_settings(values):
    for key, value in values.items():
        if key not in DEFAULTS:
            continue
        row = db.session.get(Setting, key)
        if row:
            row.value = str(value)
        else:
            db.session.add(Setting(key=key, value=str(value)))


def audit(action):
    user = current_user()
    db.session.add(AuditLog(user_id=user.id if user else None, action=action[:250]))


def as_int(value, name='عدد', minimum=0, maximum=1_000_000_000_000):
    try:
        number = int(normalize_digits(value).replace(',', '').replace('٬', '').strip())
    except (ValueError, TypeError, AttributeError):
        raise ValueError(f'{name} باید یک عدد معتبر باشد.')
    if not minimum <= number <= maximum:
        raise ValueError(f'{name} باید بین {minimum} و {maximum} باشد.')
    return number


def text(data, key, label, minimum=1, maximum=255, required=True):
    value = str(data.get(key, '')).strip()
    if required and len(value) < minimum:
        raise ValueError(f'{label} را کامل وارد کنید.')
    if len(value) > maximum:
        raise ValueError(f'{label} نباید بیش از {maximum} نویسه باشد.')
    return value


def email_valid(value):
    return len(value) <= 190 and bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value))


def phone_valid(value):
    return bool(re.fullmatch(r'09[0-9]{9}', normalize_digits(value)))


def safe_link(value, default='/shop'):
    value = str(value or default).strip()
    # Only same-origin absolute paths, never javascript:, data: or protocol-relative URLs.
    if not value.startswith('/') or value.startswith('//') or '\\' in value or '\n' in value:
        return default
    return value[:255]


def safe_image(value, default='images/products/mouse.png'):
    value = str(value or default)
    allowed = value.startswith(('images/', 'uploads/')) and '..' not in value and '\\' not in value
    if allowed and (Path(current_app.static_folder) / value).is_file():
        return value
    return default


def save_upload(file):
    if not file or not file.filename:
        raise ValueError('یک تصویر انتخاب کنید.')
    if Path(file.filename).suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp'}:
        raise ValueError('فقط تصویر PNG، JPG یا WebP پذیرفته می‌شود.')
    try:
        image = Image.open(file.stream)
        image.load()
        if image.width * image.height > 25_000_000:
            raise ValueError('ابعاد تصویر بیش از حد بزرگ است.')
        image = ImageOps.exif_transpose(image).convert('RGBA')
        image.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
        background = Image.new('RGBA', image.size, 'white')
        background.alpha_composite(image)
        name = uuid4().hex + '.webp'
        folder = Path(current_app.static_folder) / 'uploads'
        folder.mkdir(exist_ok=True)
        background.convert('RGB').save(folder / name, 'WEBP', quality=88)
        return 'uploads/' + name
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError('فایل تصویر معتبر نیست.') from exc


_buckets = defaultdict(deque)


def rate_limit(scope, maximum=10, window=300):
    # Single-process limiter; use a shared Redis/Proxy limiter when scaling horizontally.
    ip = request.remote_addr or 'unknown'
    key = (scope, ip)
    now = time.monotonic()
    bucket = _buckets[key]
    while bucket and bucket[0] < now - window:
        bucket.popleft()
    if len(bucket) >= maximum:
        abort(429, description='تلاش‌های بیش از حد. چند دقیقه بعد دوباره امتحان کنید.')
    bucket.append(now)
    if len(_buckets) > 10000:
        for k in list(_buckets):
            if not _buckets[k] or _buckets[k][-1] < now - window:
                del _buckets[k]


def signed_in(user, remember=False):
    session.clear()
    session['user_id'] = user.id
    session['csrf'] = __import__('secrets').token_urlsafe(32)
    session.permanent = True


def order_dict(order):
    return dict(id=order.id, number=order.number, status=order.status,
                status_label=STATUSES.get(order.status, order.status), total=order.total,
                subtotal=order.subtotal, shipping=order.shipping, discount=order.discount,
                payment_method=order.payment_method, payment_status=order.payment_status,
                customer_name=order.customer_name, city=order.city, address=order.address,
                postal_code=order.postal_code, phone=order.phone, notes=order.notes,
                created_at=order.created_at.isoformat() + 'Z',
                items=[dict(name=i.name, image=i.image, quantity=i.quantity,
                            unit_price=i.unit_price, sku=i.sku) for i in order.items],
                events=[dict(status=STATUSES.get(e.status, e.status), note=e.note,
                             created_at=e.created_at.isoformat() + 'Z') for e in order.events])


def page_url(current_page, new_page):
    from flask import request, url_for
    args = request.args.to_dict()
    args['page'] = new_page
    return url_for(request.endpoint, **args)
