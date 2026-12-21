import os
from datetime import timedelta
from werkzeug.security import generate_password_hash
from .models import db, User, Category, Product, Banner, Setting, Post, Coupon
from .services import utcnow, save_settings


def seed_database(app):
    if not app.config['DEMO_MODE']:
        email = os.getenv('ADMIN_EMAIL', '').strip().lower()
        password = os.getenv('ADMIN_PASSWORD', '')
        if email and password and not db.session.query(User).filter_by(role='admin').first():
            if password == 'Sarv@1405!':
                raise RuntimeError('The known demo administrator password is not allowed in production.')
            if len(password) < 12:
                raise RuntimeError('Production ADMIN_PASSWORD must contain at least 12 characters.')
            db.session.add(User(name='مدیر فروشگاه', email=email, password_hash=generate_password_hash(password), role='admin'))
            db.session.commit()
        return
    if db.session.query(Category).first():
        return
    categories = [
        ('اسپیکر', 'speaker', 'speaker', 1), ('لوازم گیمینگ', 'gaming', 'gamepad-2', 2),
        ('کیس', 'case', 'monitor', 3), ('شارژر موبایل', 'charger', 'plug-zap', 4),
        ('نمایشگر', 'monitor', 'monitor', 5), ('لوازم جانبی', 'accessories', 'cable', 6),
        ('حافظه و ذخیره‌سازی', 'storage', 'hard-drive', 7), ('شبکه و تجهیزات شبکه', 'network', 'network', 8),
        ('هدفون و هندزفری', 'audio', 'headphones', 9), ('کامپیوتر و سخت‌افزار', 'hardware', 'circuit-board', 10),
    ]
    for name, slug, icon, order in categories:
        db.session.add(Category(name=name, slug=slug, icon=icon, sort_order=order))
    db.session.flush()
    cats = {c.slug: c.id for c in db.session.query(Category).all()}
    products = [
        ('ماوس گیمینگ لاجیتک G502 X Plus', 'logitech-g502-x', 'gaming', 12200000, 14300000, 'mouse', 24),
        ('کنسول بازی PlayStation 5', 'playstation-5', 'gaming', 42500000, 46000000, 'ps5', 16),
        ('کارت گرافیک سه‌فن سفید', 'white-triple-fan-gpu', 'hardware', 68500000, 74000000, 'gpu', 12),
        ('هارد اکسترنال ADATA HD710 Pro', 'adata-hd710-pro', 'storage', 5800000, 6700000, 'drive', 74),
        ('هاب USB چندپورت آلومینیومی', 'aluminum-usb-hub', 'accessories', 1450000, 1900000, 'hub', 46),
        ('دستهٔ بازی بی‌سیم سازگار با PC', 'wireless-pc-controller', 'gaming', 3200000, 3900000, 'controller', 32),
        ('کیبورد مکانیکی گیمینگ', 'mechanical-gaming-keyboard', 'gaming', 4600000, 5500000, 'keyboard', 38),
        ('لپ‌تاپ باریک مخصوص کار و یادگیری', 'slim-productivity-laptop', 'monitor', 56500000, 62000000, 'laptop', 22),
        ('کیس گیمینگ اسمبل‌شده سرو', 'sarv-gaming-pc', 'case', 98500000, 108000000, 'pc', 8),
        ('مجموعه حافظه SSD و فلش', 'storage-bundle', 'storage', 8900000, 10500000, 'storage-group', 28),
        ('لپ‌تاپ حرفه‌ای سری X', 'professional-x-laptop', 'monitor', 78500000, 85000000, 'laptop-group', 14),
        ('پکیج کیبورد، ماوس و هدست', 'desktop-peripherals-kit', 'accessories', 7200000, 8600000, 'peripherals', 34),
        ('پکیج تجهیزات شبکه و روتر', 'network-essentials', 'network', 12800000, 14900000, 'network', 19),
        ('اسپیکر بلوتوثی قابل حمل', 'portable-bluetooth-speaker', 'speaker', 3900000, 4700000, 'speaker', 42),
        ('هدفون بی‌سیم با طراحی کلاسیک', 'wireless-classic-headphones', 'audio', 6500000, 7800000, 'headphones', 26),
        ('شارژر دیواری USB-C توان بالا', 'usb-c-wall-charger', 'charger', 1250000, 1600000, 'hub', 58),
        ('حافظه RAM دسکتاپ', 'desktop-ram', 'hardware', 4800000, 5700000, 'ram-left', 36),
        ('مبدل و هاب پرسرعت', 'high-speed-adapter', 'accessories', 980000, 1280000, 'hub', 64),
    ]
    for i, (name, slug, category, price, compare, image, stock) in enumerate(products):
        banner_image = image in {'pc', 'storage-group', 'laptop-group', 'peripherals', 'network', 'speaker', 'headphones', 'ram-left'}
        db.session.add(Product(
            sku=f'SRV-{1001+i}', name=name, slug=slug, category_id=cats[category],
            price=price, compare_at_price=compare, stock=stock, initial_stock=100,
            image=f'images/{"banners" if banner_image else "products"}/{image}.png',
            short_description='انتخابی مطمئن برای تجهیزات دیجیتال شما؛ کیفیت، کارایی و طراحی در کنار هم.',
            description=f'{name} برای استفادهٔ روزمره و ارتقای تجربهٔ دیجیتال شما انتخاب شده است. پیش از ثبت سفارش، مشخصات و سازگاری محصول را با نیاز خود بررسی کنید. برای مشاورهٔ تخصصی با تیم سرو سیستم در ارتباط باشید.\nاین کالا در نسخهٔ نمایشی برای آزمایش فرایند فروشگاه ثبت شده است؛ قیمت، موجودی و مشخصات پیش از فروش واقعی باید توسط مدیر تأیید شوند.',
            specs='وضعیت کالا:نو\nگارانتی:ضمانت اصالت و سلامت فیزیکی\nارسال:از انبار سرو سیستم\nنسخهٔ محصول:نمایشی؛ مشخصات نهایی را درج کنید',
            featured=i < 8, deal=i in {0, 4, 5, 2, 6, 7},
            created_at=utcnow() - timedelta(hours=i*3)))
    # Correct the descriptive text without changing the product data.
    for product in db.session.query(Product).all():
        product.short_description = 'انتخابی مطمئن برای تجهیزات دیجیتال شما؛ کیفیت، کارایی و طراحی در کنار هم.'
    banners = [
        ('سرو سیستم؛', 'مرجع تخصصی خرید تجهیزات دیجیتال و کامپیوتر', 'pc', '/shop?category=case', 'hero', 0),
        ('دنیای گیمینگ', 'از سرو سیستم', 'ps5', '/shop?category=gaming', 'gaming', 0),
        ('تجهیزات جانبی', 'موس، کیبورد، هدست و…', 'peripherals', '/shop?category=accessories', 'promo', 1),
        ('نسل جدید لپ‌تاپ‌ها', 'لپ‌تاپ موردنظرت را از اینجا پیدا کن', 'laptop-group', '/shop?category=monitor', 'promo', 2),
        ('حافظه‌های پرسرعت', 'هارد و کیت حافظه با پشتیبانی سرو', 'storage-group', '/shop?category=storage', 'promo', 3),
        ('هدفون و هندزفری', 'جدیدترین لوازم جانبی با بهترین قیمت', 'headphones', '/shop?category=audio', 'audio', 1),
        ('صدایی فراتر از انتظار', 'اسپیکر و تجهیزات صوتی را کشف کنید', 'speaker', '/shop?category=speaker', 'audio', 2),
        ('شبکه و تجهیزات شبکه', 'برای یک اتصال پایدار', 'network', '/shop?category=network', 'network', 0),
    ]
    for title, subtitle, image, url, position, order in banners:
        folder = 'products' if image == 'ps5' else 'banners'
        db.session.add(Banner(title=title, subtitle=subtitle, image=f'images/{folder}/{image}.png',
                              url=url, position=position, sort_order=order))
    db.session.add(Coupon(code='SARV10', percent=10, min_subtotal=2000000, usage_limit=1000,
                          expires_at=utcnow()+timedelta(days=90)))
    posts = [
        ('راهنمای انتخاب سیستم گیمینگ', 'gaming-pc-guide', 'از انتخاب پردازنده تا کارت گرافیک؛ پیش از خرید سیستم گیمینگ این نکات را بدانید.',
         'یک سیستم متعادل، فقط از قطعهٔ گران‌قیمت ساخته نمی‌شود.\nابتدا بازی‌ها، وضوح تصویر و نرخ فریم موردنظر را مشخص کنید. بودجه را میان پردازنده، کارت گرافیک، حافظه و منبع تغذیه تقسیم کنید.\nسازگاری سوکت پردازنده و مادربرد، توان منبع تغذیه، فضای کیس و نوع حافظه را بررسی کنید. برای انتخاب نهایی می‌توانید از تیم سرو سیستم مشاوره بگیرید.'),
        ('چطور از اطلاعات خود محافظت کنیم؟', 'backup-guide', 'یک برنامهٔ سادهٔ پشتیبان‌گیری، خیال شما را در برابر خرابی حافظه آسوده می‌کند.',
         'از اطلاعات مهم دست‌کم دو نسخهٔ پشتیبان داشته باشید.\nیک نسخه را روی حافظهٔ جداشدنی و نسخهٔ دیگر را در فضای امن دیگری نگهداری کنید. سلامت حافظه را دوره‌ای بررسی کنید و پیش از جدا کردن دستگاه، انتقال فایل را کامل کنید.\nرمزگذاری حافظهٔ قابل حمل از اطلاعات شخصی شما محافظت می‌کند. رمز را در محلی امن و جدا از حافظه نگه دارید.'),
        ('پیش از خرید هدفون به چه نکاتی توجه کنیم؟', 'headphones-guide', 'راحتی، کیفیت صدا و نوع اتصال؛ سه معیار مهم برای انتخاب هدفون مناسب.',
         'هدفون مناسب، به سبک استفادهٔ شما بستگی دارد.\nبرای جلسه‌های طولانی، وزن کم و پدهای راحت اهمیت بیشتری دارند. برای بازی، تأخیر صدا و کیفیت میکروفن را بررسی کنید. برای رفت‌وآمد، اتصال بی‌سیم و عمر باتری را در نظر بگیرید.\nپیش از خرید، سازگاری اتصال هدفون با دستگاه خود و شرایط گارانتی را بررسی کنید.'),
    ]
    for i, (title, slug, excerpt, body) in enumerate(posts):
        db.session.add(Post(title=title, slug=slug, excerpt=excerpt, body=body,
                            cover=['images/banners/pc.png','images/banners/storage-group.png','images/banners/headphones.png'][i],
                            created_at=utcnow()-timedelta(days=i+1)))
    db.session.add(User(name='مدیر نمایشی', email=os.getenv('ADMIN_EMAIL', 'admin@sarv.local'),
                        password_hash=generate_password_hash(os.getenv('ADMIN_PASSWORD', 'Sarv@1405!')), role='admin'))
    db.session.add(User(name='کاربر آزمایشی', email='customer@sarv.local',
                        password_hash=generate_password_hash('Customer@1405!'), role='customer', phone='09120000000'))
    save_settings({'sale_ends_at': (utcnow()+timedelta(hours=74, minutes=34, seconds=46)).isoformat()})
    db.session.commit()
