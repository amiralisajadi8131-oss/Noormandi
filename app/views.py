from urllib.parse import urlsplit
import re
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort
from sqlalchemy import select, or_
from werkzeug.security import generate_password_hash, check_password_hash
from .models import db, Product, Category, Banner, Order, Post, User
from .services import (current_user, login_required, get_settings, normalize_digits, text,
                       phone_valid, email_valid, signed_in, rate_limit, order_dict, STATUSES)
from .api import product_query

public = Blueprint('public', __name__)
DUMMY_HASH = generate_password_hash('not-a-real-account-password')


def safe_next(value, default='/account'):
    if value and value.startswith('/') and not value.startswith('//') and '\\' not in value:
        return value
    return default


@public.get('/')
def home():
    categories = Category.query.filter_by(active=True).order_by(Category.sort_order).all()
    deals = Product.query.filter_by(active=True, deal=True).order_by(Product.id).limit(6).all()
    deals.sort(key=lambda p: {'SRV-1001':0,'SRV-1006':1,'SRV-1005':2}.get(p.sku,3))
    latest = Product.query.filter_by(active=True).order_by(Product.created_at.desc()).limit(4).all()
    network = Product.query.join(Category).filter(Product.active, Category.slug == 'network').limit(1).all()
    network += Product.query.join(Category).filter(Product.active, Category.slug == 'storage').limit(1).all()
    network += Product.query.join(Category).filter(Product.active, Category.slug == 'hardware').limit(1).all()
    network += Product.query.join(Category).filter(Product.active, Category.slug == 'hardware').limit(1).all()
    network = list({p.id: p for p in network}.values())[:3]
    hardware = Product.query.join(Category).filter(Product.active, Category.slug.in_(['hardware', 'case', 'accessories'])).order_by(Product.id).limit(4).all()
    banners = Banner.query.filter_by(active=True).order_by(Banner.sort_order).all()
    groups = {position: [b for b in banners if b.position == position] for position in ['hero', 'gaming', 'promo', 'audio', 'network']}
    posts = Post.query.filter_by(published=True).order_by(Post.created_at.desc()).limit(3).all()
    return render_template('home.html', categories=categories, deals=deals, latest=latest,
                           network=network, hardware=hardware, banners=groups, posts=posts)


@public.get('/shop')
def shop():
    page = request.args.get('page', 1, type=int)
    pagination = db.paginate(product_query(), page=max(1, page), per_page=12, error_out=False)
    categories = Category.query.filter_by(active=True).order_by(Category.sort_order).all()
    return render_template('shop.html', pagination=pagination, products=pagination.items, categories=categories)


@public.get('/product/<slug>')
def product(slug):
    item = Product.query.filter_by(slug=slug, active=True).first_or_404()
    if not item.category.active:
        abort(404)
    related = Product.query.filter(Product.category_id == item.category_id, Product.id != item.id,
                                  Product.active).limit(4).all()
    return render_template('product.html', product=item, related=related)


@public.get('/cart')
def cart():
    return render_template('cart.html')


@public.get('/wishlist')
def wishlist():
    return render_template('wishlist.html')


@public.get('/checkout')
def checkout():
    return render_template('checkout.html')


@public.route('/login', methods=['GET', 'POST'])
def login():
    if current_user():
        return redirect(url_for('public.account'))
    error = None
    if request.method == 'POST':
        rate_limit('login', 10, 300)
        email = request.form.get('email', '').strip().lower()[:190]
        password = request.form.get('password', '')[:128]
        user = db.session.execute(select(User).where(User.email == email)).scalar_one_or_none()
        valid = check_password_hash(user.password_hash if user else DUMMY_HASH, password)
        if user and valid and user.active:
            signed_in(user)
            target = safe_next(request.args.get('next'))
            return redirect(target if not target.startswith('/admin') or user.role == 'admin' else '/account')
        error = 'ایمیل یا رمز عبور درست نیست، یا حساب غیرفعال است.'
    return render_template('auth.html', mode='login', error=error)


@public.route('/register', methods=['GET', 'POST'])
def register():
    if current_user():
        return redirect(url_for('public.account'))
    error = None
    if request.method == 'POST':
        rate_limit('register', 5, 300)
        try:
            name = text(request.form, 'name', 'نام', 2, 100)
            email = text(request.form, 'email', 'ایمیل', maximum=190).lower()
            phone = normalize_digits(text(request.form, 'phone', 'شماره همراه'))
            password = request.form.get('password', '')
            if not email_valid(email) or not phone_valid(phone):
                raise ValueError('ایمیل یا شماره همراه معتبر نیست.')
            if not 10 <= len(password) <= 128:
                raise ValueError('رمز عبور باید حداقل ۱۰ نویسه داشته باشد.')
            if password != request.form.get('confirm_password'):
                raise ValueError('تکرار رمز عبور مطابقت ندارد.')
            if db.session.execute(select(User).where(User.email == email)).scalar_one_or_none():
                raise ValueError('این ایمیل قبلاً ثبت شده است. وارد حساب خود شوید.')
            user = User(name=name, email=email, phone=phone, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            signed_in(user)
            return redirect(safe_next(request.args.get('next')))
        except ValueError as exc:
            db.session.rollback()
            error = str(exc)
        except Exception:
            db.session.rollback()
            error = 'ثبت‌نام انجام نشد. اطلاعات یا ایمیل واردشده را بررسی کنید.'
    return render_template('auth.html', mode='register', error=error)


@public.post('/logout')
def logout():
    session.clear()
    return redirect('/')


@public.route('/account', methods=['GET', 'POST'])
@login_required
def account():
    user = current_user()
    if request.method == 'POST':
        try:
            user.name = text(request.form, 'name', 'نام', 2, 100)
            phone = normalize_digits(text(request.form, 'phone', 'شماره همراه'))
            if not phone_valid(phone):
                raise ValueError('شماره همراه معتبر وارد کنید.')
            user.phone = phone
            db.session.commit()
            flash('اطلاعات حساب ذخیره شد.', 'success')
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
        return redirect('/account')
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc()).all()
    return render_template('account.html', orders=orders, statuses=STATUSES)


def can_view(order):
    user = current_user()
    return bool((user and (order.user_id == user.id or user.role == 'admin')) or order.id in session.get('authorized_orders', []))


@public.get('/order/<number>')
def order(number):
    item = db.session.execute(select(Order).where(Order.number == number)).scalar_one_or_none()
    if not item or not can_view(item):
        abort(404)
    return render_template('order.html', order=item, statuses=STATUSES)


@public.route('/track', methods=['GET', 'POST'])
def track():
    return render_template('track.html')


@public.get('/blog')
def blog():
    posts = Post.query.filter_by(published=True).order_by(Post.created_at.desc()).all()
    return render_template('blog.html', posts=posts)


@public.get('/blog/<slug>')
def article(slug):
    post = Post.query.filter_by(slug=slug, published=True).first_or_404()
    return render_template('article.html', post=post)


@public.get('/about')
def about():
    return render_template('info.html', title='دربارهٔ سرو سیستم', subtitle='ریشه در اعتماد، نگاه به آینده', content=get_settings()['about'].split('\n'))


@public.route('/contact', methods=['GET', 'POST'])
def contact():
    return render_template('contact.html')


PAGES = {
    'faq': ('پرسش‌های متداول', 'پاسخ روشن، خرید مطمئن', [
        ('چطور سفارش ثبت کنم؟', 'محصول را به سبد اضافه کنید، نشانی و روش پرداخت را وارد کنید و سفارش را ثبت کنید. شمارهٔ پیگیری بلافاصله نمایش داده می‌شود.'),
        ('هزینهٔ ارسال چقدر است؟', 'هزینه و سقف ارسال رایگان در صفحهٔ تسویه‌حساب و بر اساس تنظیمات جاری فروشگاه محاسبه می‌شود.'),
        ('آیا پرداخت اینترنتی فعال است؟', 'در این نسخه پرداخت در محل و کارت‌به‌کارت پس از هماهنگی پشتیبانی در دسترس است. هیچ مبلغی آنلاین دریافت نمی‌شود. برای پرداخت کارت‌به‌کارت تنها به اطلاعات اعلام‌شده توسط پشتیبانی رسمی اتکا کنید.'),
        ('چطور سفارش را پیگیری کنم؟', 'در صفحهٔ پیگیری سفارش، شمارهٔ سفارش و شمارهٔ همراه ثبت‌شده را وارد کنید. کاربران واردشده نیز سفارش‌ها را در حساب خود می‌بینند.'),
        ('آیا مشخصات نسخهٔ نمایشی واقعی است؟', 'خیر. قیمت، موجودی و مشخصات اولیه برای نمایش عملکرد سایت هستند. مدیر باید پیش از فروش واقعی آن‌ها را تأیید یا جایگزین کند.'),
    ]),
    'shipping': ('روش‌های ارسال و پرداخت', 'از ثبت سفارش تا رسیدن به دست شما', [
        ('پردازش سفارش', 'پس از تأیید موجودی و اطلاعات، سفارش آماده‌سازی می‌شود. زمان دقیق ارسال توسط پشتیبانی اطلاع داده می‌شود.'),
        ('ارسال به سراسر کشور', 'هزینهٔ ارسال در مرحلهٔ تسویه‌حساب نمایش داده می‌شود. خریدهای بالاتر از سقف تعیین‌شده شامل ارسال رایگان هستند.'),
        ('پرداخت در محل', 'در صورت پوشش سرویس در شهر شما، مبلغ سفارش هنگام تحویل دریافت می‌شود. فعال بودن این روش برای هر سفارش با پشتیبانی تأیید خواهد شد.'),
        ('کارت‌به‌کارت', 'این گزینه یک درخواست هماهنگی است، نه پرداخت آنلاین. شمارهٔ کارت یا شبا فقط توسط پشتیبانی رسمی اعلام می‌شود. سفارش تا تأیید پرداخت، پرداخت‌نشده باقی می‌ماند.'),
    ]),
    'returns': ('شرایط بازگشت کالا', 'خرید شما با پشتیبانی ادامه دارد', [
        ('بررسی هنگام تحویل', 'سلامت فیزیکی، کامل بودن متعلقات و تطابق کالا با سفارش را هنگام دریافت بررسی کنید.'),
        ('درخواست بازگشت', 'برای درخواست بررسی، شمارهٔ سفارش و تصاویر کالا را از صفحهٔ تماس ارسال کنید. شرایط نهایی مهلت و نوع مرجوعی باید پیش از شروع فروش واقعی توسط فروشگاه تدوین و اعلام شود.'),
        ('کالاهای باز شده', 'بازگشت کالای استفاده‌شده یا فاقد بسته‌بندی، منوط به بررسی کارشناس و قوانین اعلام‌شدهٔ فروشگاه است.'),
    ]),
    'terms': ('قوانین و مقررات', 'چارچوب استفاده از خدمات سرو سیستم', [
        ('ثبت اطلاعات صحیح', 'مسئولیت صحت نام، شمارهٔ همراه، نشانی و کد پستی واردشده بر عهدهٔ خریدار است.'),
        ('قیمت و موجودی', 'قیمت و موجودی هنگام ثبت سفارش توسط سرور بررسی می‌شوند. ثبت در سبد به معنای رزرو کالا نیست.'),
        ('نسخهٔ نمایشی', 'در حالت نمایشی هیچ پرداخت واقعی انجام نمی‌شود. تصاویر و اطلاعات اولیه برای راه‌اندازی و آزمایش هستند.'),
        ('استفادهٔ مسئولانه', 'تلاش برای دسترسی به حساب دیگران، اختلال در سرویس یا سوءاستفاده از کدهای تخفیف مجاز نیست.'),
    ]),
    'privacy': ('حریم خصوصی', 'اطلاعات شما، نزد ما امانت است', [
        ('اطلاعات ضروری', 'برای پردازش سفارش، نام، شمارهٔ تماس، نشانی و در صورت تمایل ایمیل دریافت می‌شود.'),
        ('نگهداری امن', 'رمزهای عبور به‌صورت هش ذخیره می‌شوند. اطلاعات پرداخت کارت بانکی در این سایت دریافت یا ذخیره نمی‌شود.'),
        ('کوکی‌ها', 'کوکی نشست برای ورود امن و حفاظت در برابر درخواست‌های جعلی استفاده می‌شود. سبد خرید و علاقه‌مندی‌ها در حافظهٔ مرورگر شما ذخیره می‌شوند.'),
        ('حذف اطلاعات', 'برای درخواست بررسی یا حذف اطلاعات شخصی، از صفحهٔ تماس با فروشگاه ارتباط بگیرید.'),
    ]),
}


@public.get('/pages/<slug>')
def info(slug):
    if slug not in PAGES:
        abort(404)
    title, subtitle, sections = PAGES[slug]
    return render_template('info.html', title=title, subtitle=subtitle, sections=sections)


@public.get('/faq')
def faq():
    return redirect('/pages/faq')


@public.get('/robots.txt')
def robots():
    return current_app_response('User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /account\nDisallow: /checkout\n')


def current_app_response(body):
    from flask import Response
    return Response(body, mimetype='text/plain')
