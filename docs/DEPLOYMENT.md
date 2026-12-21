# راهنمای استقرار سرو سیستم

این راهنما برای استقرار روی یک سرور Linux با Python 3.10+ و MySQL 8+ یا سازگار با پروتکل MySQL نوشته شده است. مسیر نمونه `/opt/sarv-system` و دامنه `shop.example.com` را با مقادیر واقعی جایگزین کنید.

## ۱. آماده‌سازی MySQL

با کاربر مدیر MySQL اجرا کنید و رمز نمونه را عوض کنید:

```bash
mysql -u root -p < scripts/mysql-init.sql
```

سپس اتصال را در `.env` تنظیم کنید:

```env
DATABASE_URL=mysql+pymysql://sarv:STRONG_PASSWORD@127.0.0.1:3306/sarv_system?charset=utf8mb4
```

اگر رمز شامل نویسه‌های رزرو شده URL است، آن را percent-encode کنید. برای ساخت جدول‌ها می‌توانید برنامه را یک‌بار اجرا کنید یا schema مرجع را وارد کنید:

```bash
mysql -u sarv -p sarv_system < docs/schema.mysql.sql
```

هر دو روش را هم‌زمان روی یک پایگاه داده پر اجرا نکنید. `schema.mysql.sql` خروجی schema اولیه است، نه ابزار migration افزایشی.

## ۲. تنظیمات تولید

فایل `.env` را از `.env.example` بسازید و مقادیر زیر را تنظیم کنید:

```env
DEMO_MODE=0
ALLOW_SQLITE_FALLBACK=0
COOKIE_SECURE=1
TRUST_PROXY=1
SECRET_KEY=یک_رشته_تصادفی_حداقل_۳۲_نویسه
ADMIN_EMAIL=admin@your-domain.example
ADMIN_PASSWORD=یک_رمز_یکتا_حداقل_۱۲_نویسه
HOST=127.0.0.1
PORT=5000
```

تولید کلید پیشنهادی:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

نکات مهم:

- `TRUST_PROXY=1` فقط وقتی تنظیم شود که برنامه پشت یک reverse proxy قابل اعتماد است و سرور مستقیم در دسترس عموم نیست.
- در حالت تولید، داده نمایشی ساخته نمی‌شود و رمز مدیر نمایشی رد می‌شود.
- اگر قبلاً با حالت نمایشی کار کرده‌اید، رمز مدیر را عوض کنید:

```bash
python scripts/change_admin.py --email admin@your-domain.example
```

- فایل‌های `.env`، `data/secret.key` و پایگاه داده را در مخزن عمومی قرار ندهید.
- اطلاعات تماس، متن‌های حقوقی، قیمت‌ها و مشخصات نمونه را از پنل مدیریت جایگزین کنید.

## ۳. اجرای برنامه با Waitress

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py --no-install --no-browser --host 127.0.0.1 --port 5000
```

برای اجرای دائمی، نمونه systemd:

```ini
[Unit]
Description=Sarv System Store
After=network.target mysql.service

[Service]
Type=simple
User=sarv
Group=sarv
WorkingDirectory=/opt/sarv-system
EnvironmentFile=/opt/sarv-system/.env
ExecStart=/opt/sarv-system/.venv/bin/python run.py --no-install --no-browser --host 127.0.0.1 --port 5000
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

فعال‌سازی:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sarv-system
sudo journalctl -u sarv-system -f
```

کاربر سرویس باید به پوشه پروژه خواندن و به `data/` و `static/uploads/` نوشتن داشته باشد.

## ۴. Nginx و HTTPS

نمونه server block:

```nginx
server {
    listen 80;
    server_name shop.example.com;
    client_max_body_size 6m;

    location /static/ {
        alias /opt/sarv-system/static/;
        expires 7d;
        add_header X-Content-Type-Options nosniff;
    }

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
    }
}
```

سپس با ابزار مورد اعتماد خود گواهی TLS بگیرید، برای مثال:

```bash
sudo certbot --nginx -d shop.example.com
```

در نسخه پیش‌نمایش، هدر `X-Frame-Options` عمداً حذف شده تا preview داخل iframe کار کند. در تولید، در لایه Nginx این هدر را اضافه کنید:

```nginx
add_header X-Frame-Options SAMEORIGIN always;
add_header Content-Security-Policy "frame-ancestors 'self'" always;
```

توجه: افزودن CSP جداگانه در Nginx ممکن است با CSP برنامه ترکیب شود؛ سیاست نهایی را در محیط staging بررسی کنید. سیاست ساده‌تر این است که `frame-ancestors 'self'` را به CSP خود برنامه در `app/__init__.py` اضافه کنید.

## ۵. پشتیبان‌گیری و نگهداری

- پشتیبان منطقی MySQL:

```bash
mysqldump --single-transaction --routines --triggers -u sarv -p sarv_system > sarv-backup.sql
```

- از `static/uploads/` نیز نسخه پشتیبان بگیرید.
- بازیابی را دوره‌ای روی محیط جداگانه آزمایش کنید.
- لاگ‌های برنامه، فضای دیسک، خطاهای ۵xx و وضعیت `/api/health` را پایش کنید.
- وابستگی‌ها را در staging به‌روزرسانی و سپس منتشر کنید.
- محدودیت نرخ فعلی در حافظه یک فرایند است. برای چند نمونه/چند سرور، limiter مشترک یا محدودیت در لبه اضافه کنید.
- برای تغییرات بعدی schema از migration کنترل‌شده مانند Alembic استفاده کنید؛ `create_all` جای migration را نمی‌گیرد.

## ۶. پرداخت و اطلاع‌رسانی واقعی

نسخه حاضر درگاه بانکی ندارد. برای اتصال واقعی:

1. قرارداد و مستندات درگاه را دریافت کنید.
2. رکورد تلاش پرداخت با شناسه یکتا، مبلغ، وضعیت و مرجع تراکنش اضافه کنید.
3. callback را با امضا/توکن درگاه و مبلغ سفارش تطبیق دهید.
4. پرداخت را فقط پس از تأیید سرور درگاه `paid` کنید.
5. پاسخ تکراری callback را به‌صورت idempotent کنید.
6. پیامک/ایمیل را از طریق سرویس واقعی و صف ارسال کنید.

تا آن زمان، روش‌های «پرداخت هنگام دریافت» و «کارت‌به‌کارت پس از هماهنگی» صرفاً ثبت درخواست هستند و پرداخت موفق جعلی نمایش داده نمی‌شود.

## ۷. چک‌لیست پیش از انتشار

- [ ] `DEMO_MODE=0`
- [ ] `ALLOW_SQLITE_FALLBACK=0`
- [ ] رمز مدیر یکتا و کلید نشست امن
- [ ] HTTPS و کوکی Secure
- [ ] اطلاعات تماس و متن‌های حقوقی واقعی
- [ ] قیمت، موجودی و مشخصات تأییدشده
- [ ] نماد اعتماد واقعی یا حذف جایگاه نگهدارنده
- [ ] پشتیبان‌گیری و آزمون بازیابی
- [ ] پرداخت و اطلاع‌رسانی واقعی در صورت نیاز
- [ ] آزمون خرید، لغو، پیگیری و پنل مدیریت روی staging
