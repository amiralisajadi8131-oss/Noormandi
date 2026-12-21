from datetime import timedelta
from pathlib import Path
import csv
import io
import json
import re
from flask import Blueprint, render_template, request, redirect, flash, abort, session, current_app, Response
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from .models import db, Product, Category, Order, OrderItem, OrderEvent, User, Banner, Coupon, Post, ContactMessage, Subscriber, AuditLog
from .services import (admin_required, current_user, signed_in, rate_limit, get_settings, save_settings,
                       as_int, text, safe_link, safe_image, save_upload, audit, utcnow, STATUSES,
                       ALLOWED_TRANSITIONS, DEFAULTS, normalize_digits, email_valid)

admin = Blueprint('admin', __name__)


@admin.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        rate_limit('admin-login', 8, 300)
        email = request.form.get('email', '').strip().lower()[:190]
        user = db.session.execute(select(User).where(User.email == email, User.role == 'admin')).scalar_one_or_none()
        if user and user.active and check_password_hash(user.password_hash, request.form.get('password', '')[:128]):
            signed_in(user)
            audit('ورود موفق به پنل مدیریت')
            db.session.commit()
            nxt = request.args.get('next', '/admin')
            from .views import safe_next
            nxt = safe_next(request.args.get('next'), '/admin')
            return redirect(nxt if nxt.startswith('/admin') else '/admin')
        error = 'اطلاعات ورود مدیر معتبر نیست.'
    return render_template('admin/login.html', error=error)


@admin.post('/logout')
@admin_required
def logout():
    session.clear()
    return redirect('/admin/login')


@admin.get('')
@admin.get('/')
@admin_required
def dashboard():
    total_products = db.session.scalar(select(func.count(Product.id)))
    total_orders = db.session.scalar(select(func.count(Order.id)))
    total_users = db.session.scalar(select(func.count(User.id)).where(User.role == 'customer'))
    revenue = db.session.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(Order.payment_status == 'paid')) or 0
    pending = Order.query.filter_by(status='pending').count()
    recent = Order.query.order_by(Order.created_at.desc()).limit(6).all()
    low_stock = Product.query.filter(Product.active, Product.stock <= 10).order_by(Product.stock).limit(6).all()
    messages = ContactMessage.query.filter_by(handled=False).order_by(ContactMessage.created_at.desc()).limit(4).all()
    days = []
    for offset in range(6, -1, -1):
        day = utcnow().date() - timedelta(days=offset)
        count = Order.query.filter(Order.created_at >= day, Order.created_at < day + timedelta(days=1)).count()
        days.append({'label': day.strftime('%m/%d'), 'count': count})
    max_count = max([d['count'] for d in days] + [1])
    for d in days:
        d['height'] = max(4, round(d['count'] / max_count * 100))
    return render_template('admin/dashboard.html', active='dashboard', total_products=total_products,
                           total_orders=total_orders, total_users=total_users, revenue=revenue,
                           pending=pending, recent=recent, low_stock=low_stock, messages=messages, days=days,
                           statuses=STATUSES)


def slugify(value):
    value = re.sub(r'[^\w\-]+', '-', value.strip().lower(), flags=re.UNICODE).strip('-')
    return value[:180] or 'item-' + utcnow().strftime('%H%M%S')


def form_bool(form, key):
    return form.get(key) in ('1', 'on', 'true', True)


def redirect_back(endpoint, **values):
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) and '/admin/' in request.referrer else '/admin/' + endpoint)


@admin.get('/products')
@admin_required
def products():
    query = Product.query
    q = request.args.get('q', '').strip()
    if q:
        query = query.filter(Product.name.contains(q) | Product.sku.contains(q))
    if request.args.get('stock') == 'low':
        query = query.filter(Product.stock <= 10)
    pagination = db.paginate(query.order_by(Product.id.desc()).statement, page=max(1, request.args.get('page', 1, type=int)), per_page=15, error_out=False)
    return render_template('admin/products.html', active='products', pagination=pagination,
                           products=pagination.items)


@admin.route('/products/new', methods=['GET', 'POST'])
@admin.route('/products/<int:item_id>/edit', methods=['GET', 'POST'])
@admin_required
def product_form(item_id=None):
    item = db.session.get(Product, item_id) if item_id else None
    if item_id and not item:
        abort(404)
    categories = Category.query.order_by(Category.sort_order).all()
    if request.method == 'POST':
        try:
            f = request.form
            name = text(f, 'name', 'نام محصول', 2, 180)
            price = as_int(f.get('price'), 'قیمت', 1)
            compare = as_int(f.get('compare_at_price', 0), 'قیمت پیش از تخفیف')
            if compare and compare < price:
                raise ValueError('قیمت پیش از تخفیف نباید از قیمت فروش کمتر باشد.')
            stock = as_int(f.get('stock'), 'موجودی', 0, 1_000_000)
            category_id = as_int(f.get('category_id'), 'دسته', 1)
            if not db.session.get(Category, category_id):
                raise ValueError('دستهٔ انتخاب‌شده وجود ندارد.')
            image = save_upload(request.files.get('image_file')) if (request.files.get('image_file') and request.files['image_file'].filename) else safe_image(f.get('image'))
            values = dict(name=name, slug=slugify(f.get('slug') or name), sku=text(f, 'sku', 'کد کالا', 1, 60),
                          category_id=category_id, price=price, compare_at_price=compare, stock=stock,
                          initial_stock=max(stock, item.initial_stock if item else stock, 1), image=image,
                          short_description=text(f, 'short_description', 'توضیح کوتاه', maximum=350, required=False),
                          description=text(f, 'description', 'توضیحات', maximum=20000, required=False),
                          specs=text(f, 'specs', 'مشخصات', maximum=6000, required=False),
                          featured=form_bool(f, 'featured'), deal=form_bool(f, 'deal'), active=form_bool(f, 'active'))
            if item:
                for k, v in values.items():
                    setattr(item, k, v)
            else:
                item = Product(**values)
                db.session.add(item)
            audit(('ویرایش' if item_id else 'ایجاد') + ' محصول: ' + name)
            db.session.commit()
            flash('محصول ذخیره شد.', 'success')
            return redirect('/admin/products')
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
        except IntegrityError:
            db.session.rollback()
            flash('کد کالا یا نامک تکراری است.', 'error')
    return render_template('admin/product_form.html', active='products', item=item, categories=categories)


@admin.post('/products/<int:item_id>/archive')
@admin_required
def product_archive(item_id):
    item = db.session.get(Product, item_id) or abort(404)
    item.active = not item.active
    audit(f'تغییر نمایش محصول {item.sku} به {item.active}')
    db.session.commit()
    flash('وضعیت نمایش محصول تغییر کرد؛ تاریخچهٔ سفارش‌ها حفظ شد.', 'success')
    return redirect('/admin/products')


@admin.route('/categories', methods=['GET', 'POST'])
@admin.route('/categories/<int:item_id>/edit', methods=['GET', 'POST'])
@admin_required
def categories(item_id=None):
    item = db.session.get(Category, item_id) if item_id else None
    if request.method == 'POST':
        try:
            name = text(request.form, 'name', 'نام دسته', 1, 100)
            slug = slugify(request.form.get('slug') or name)
            icon = request.form.get('icon', 'circuit-board')
            if icon not in ['speaker', 'gamepad-2', 'monitor', 'plug-zap', 'laptop', 'hard-drive',
                            'network', 'headphones', 'cpu', 'circuit-board', 'smartphone', 'cable', 'memory-stick']:
                raise ValueError('آیکون معتبر انتخاب کنید.')
            values = dict(name=name, slug=slug, icon=icon,
                          sort_order=as_int(request.form.get('sort_order', 0), 'ترتیب', 0, 10000),
                          active=form_bool(request.form, 'active'))
            if item:
                for k, v in values.items(): setattr(item, k, v)
            else:
                db.session.add(Category(**values))
            audit('ذخیره دسته: ' + name)
            db.session.commit()
            flash('دسته ذخیره شد.', 'success')
            return redirect('/admin/categories')
        except ValueError as exc:
            db.session.rollback(); flash(str(exc), 'error')
        except IntegrityError:
            db.session.rollback(); flash('نامک دسته تکراری است.', 'error')
    items = Category.query.order_by(Category.sort_order).all()
    return render_template('admin/categories.html', active='categories', items=items, item=item)


@admin.get('/orders')
@admin_required
def orders():
    query = Order.query
    q = request.args.get('q', '').strip()
    if q:
        query = query.filter(Order.number.contains(q) | Order.customer_name.contains(q) | Order.phone.contains(normalize_digits(q)))
    status = request.args.get('status')
    if status in STATUSES:
        query = query.filter_by(status=status)
    pagination = db.paginate(query.order_by(Order.created_at.desc()).statement, page=max(1, request.args.get('page', 1, type=int)), per_page=15, error_out=False)
    return render_template('admin/orders.html', active='orders', pagination=pagination, orders=pagination.items, statuses=STATUSES)


@admin.get('/orders/<int:item_id>')
@admin_required
def order_detail(item_id):
    item = db.session.get(Order, item_id) or abort(404)
    return render_template('admin/order_detail.html', active='orders', order=item, statuses=STATUSES,
                           transitions=ALLOWED_TRANSITIONS[item.status])


@admin.post('/orders/<int:item_id>/status')
@admin_required
def order_status(item_id):
    order = db.session.execute(select(Order).where(Order.id == item_id).with_for_update()).scalar_one_or_none() or abort(404)
    new = request.form.get('status')
    if new not in ALLOWED_TRANSITIONS[order.status]:
        abort(400, description='این تغییر وضعیت مجاز نیست.')
    if new == 'cancelled' and not order.stock_restored:
        for line in order.items:
            if line.product_id:
                product = db.session.get(Product, line.product_id)
                if product:
                    product.stock += line.quantity
        if order.coupon_code:
            coupon = db.session.execute(select(Coupon).where(Coupon.code == order.coupon_code).with_for_update()).scalar_one_or_none()
            if coupon:
                coupon.used_count = max(0, coupon.used_count - 1)
        order.stock_restored = True
        if order.payment_status == 'paid':
            order.payment_status = 'refund_required'
    order.status = new
    db.session.add(OrderEvent(order_id=order.id, status=new, note=request.form.get('note', '')[:500]))
    audit(f'وضعیت سفارش {order.number}: {new}')
    db.session.commit()
    flash('وضعیت سفارش به‌روزرسانی شد.', 'success')
    return redirect(f'/admin/orders/{item_id}')


@admin.post('/orders/<int:item_id>/payment')
@admin_required
def order_payment(item_id):
    order = db.session.execute(select(Order).where(Order.id == item_id).with_for_update()).scalar_one_or_none() or abort(404)
    if order.status == 'cancelled' or (order.payment_method == 'cod' and order.status != 'delivered'):
        abort(400, description='پرداخت سفارش لغوشده یا پرداخت در محلِ تحویل‌نشده قابل تأیید نیست.')
    order.payment_status = 'paid'
    audit(f'تأیید دستی دریافت وجه سفارش {order.number}')
    db.session.commit()
    flash('پرداخت پس از تأیید مدیر ثبت شد.', 'success')
    return redirect(f'/admin/orders/{item_id}')


@admin.get('/orders-export.csv')
@admin_required
def export_orders():
    out = io.StringIO('\ufeff')
    writer = csv.writer(out)
    writer.writerow(['شماره سفارش', 'نام مشتری', 'تلفن', 'شهر', 'مبلغ تومان', 'وضعیت', 'پرداخت', 'تاریخ UTC'])
    for order in Order.query.order_by(Order.created_at.desc()).all():
        def safe_cell(v):
            v = str(v)
            return "'" + v if v.startswith(('=', '+', '-', '@')) else v
        writer.writerow([safe_cell(v) for v in [order.number, order.customer_name, order.phone, order.city,
                        order.total, STATUSES[order.status], order.payment_status, order.created_at.isoformat()]])
    audit('خروجی CSV سفارش‌ها')
    db.session.commit()
    return Response(out.getvalue(), mimetype='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename=sarv-orders.csv'})


@admin.route('/banners', methods=['GET', 'POST'])
@admin.route('/banners/<int:item_id>/edit', methods=['GET', 'POST'])
@admin_required
def banners(item_id=None):
    item = db.session.get(Banner, item_id) if item_id else None
    if request.method == 'POST':
        try:
            f = request.form
            position = f.get('position', 'promo')
            if position not in ('hero', 'gaming', 'promo', 'audio', 'network'):
                raise ValueError('جایگاه بنر معتبر نیست.')
            image = save_upload(request.files['image_file']) if (request.files.get('image_file') and request.files['image_file'].filename) else safe_image(f.get('image'), 'images/banners/pc.png')
            values = dict(title=text(f, 'title', 'عنوان', 1, 180), subtitle=text(f, 'subtitle', 'زیرعنوان', maximum=250, required=False),
                          image=image, url=safe_link(f.get('url')), position=position,
                          sort_order=as_int(f.get('sort_order', 0), 'ترتیب', 0, 1000), active=form_bool(f, 'active'))
            if item:
                for k, v in values.items(): setattr(item, k, v)
            else:
                db.session.add(Banner(**values))
            audit('ذخیره بنر: ' + values['title'])
            db.session.commit()
            flash('بنر ذخیره شد.', 'success')
            return redirect('/admin/banners')
        except ValueError as exc:
            db.session.rollback(); flash(str(exc), 'error')
    return render_template('admin/banners.html', active='banners', items=Banner.query.order_by(Banner.position, Banner.sort_order).all(), item=item)


@admin.post('/banners/<int:item_id>/delete')
@admin_required
def banner_delete(item_id):
    item = db.session.get(Banner, item_id) or abort(404)
    audit('حذف بنر: ' + item.title)
    db.session.delete(item)
    db.session.commit()
    flash('بنر حذف شد.', 'success')
    return redirect('/admin/banners')


@admin.route('/coupons', methods=['GET', 'POST'])
@admin.route('/coupons/<int:item_id>/edit', methods=['GET', 'POST'])
@admin_required
def coupons(item_id=None):
    item = db.session.get(Coupon, item_id) if item_id else None
    if request.method == 'POST':
        try:
            f = request.form
            code = text(f, 'code', 'کد تخفیف', 2, 40).upper()
            if not re.fullmatch(r'[A-Z0-9_-]+', code):
                raise ValueError('کد تخفیف را با حروف انگلیسی، عدد یا خط تیره وارد کنید.')
            expires = f.get('expires_at')
            values = dict(code=code, percent=as_int(f.get('percent'), 'درصد', 1, 90),
                          min_subtotal=as_int(f.get('min_subtotal', 0), 'حداقل خرید'),
                          usage_limit=as_int(f.get('usage_limit', 100), 'ظرفیت', 1, 1_000_000),
                          expires_at=utcnow().replace(hour=23, minute=59, second=59) if expires else None,
                          active=form_bool(f, 'active'))
            if expires:
                from datetime import datetime
                values['expires_at'] = datetime.fromisoformat(expires).replace(hour=23, minute=59, second=59)
            if item:
                if item.used_count > values['usage_limit']:
                    raise ValueError('ظرفیت نمی‌تواند کمتر از تعداد دفعات استفاده‌شده باشد.')
                for k, v in values.items(): setattr(item, k, v)
            else:
                db.session.add(Coupon(**values))
            audit('ذخیره کد تخفیف: ' + code)
            db.session.commit()
            flash('کد تخفیف ذخیره شد.', 'success')
            return redirect('/admin/coupons')
        except ValueError as exc:
            db.session.rollback(); flash(str(exc), 'error')
        except IntegrityError:
            db.session.rollback(); flash('این کد تخفیف قبلاً ثبت شده است.', 'error')
    return render_template('admin/coupons.html', active='coupons', items=Coupon.query.order_by(Coupon.id.desc()).all(), item=item)


@admin.route('/posts', methods=['GET', 'POST'])
@admin.route('/posts/<int:item_id>/edit', methods=['GET', 'POST'])
@admin_required
def posts(item_id=None):
    item = db.session.get(Post, item_id) if item_id else None
    if request.method == 'POST':
        try:
            f = request.form
            title = text(f, 'title', 'عنوان', 2, 180)
            image = save_upload(request.files['image_file']) if (request.files.get('image_file') and request.files['image_file'].filename) else safe_image(f.get('cover'), 'images/banners/laptop-group.png')
            values = dict(title=title, slug=slugify(f.get('slug') or title), excerpt=text(f, 'excerpt', 'چکیده', 2, 350),
                          body=text(f, 'body', 'متن مقاله', 10, 50000), cover=image, published=form_bool(f, 'published'))
            if item:
                for k, v in values.items(): setattr(item, k, v)
            else:
                db.session.add(Post(**values))
            audit('ذخیره مقاله: ' + title)
            db.session.commit()
            flash('مقاله ذخیره شد.', 'success')
            return redirect('/admin/posts')
        except ValueError as exc:
            db.session.rollback(); flash(str(exc), 'error')
        except IntegrityError:
            db.session.rollback(); flash('نامک مقاله تکراری است.', 'error')
    return render_template('admin/posts.html', active='posts', items=Post.query.order_by(Post.created_at.desc()).all(), item=item)


@admin.get('/messages')
@admin_required
def messages():
    items = ContactMessage.query.order_by(ContactMessage.handled, ContactMessage.created_at.desc()).all()
    return render_template('admin/messages.html', active='messages', items=items)


@admin.post('/messages/<int:item_id>/handled')
@admin_required
def message_handled(item_id):
    item = db.session.get(ContactMessage, item_id) or abort(404)
    item.handled = not item.handled
    audit(f'تغییر وضعیت پیام {item_id}')
    db.session.commit()
    return redirect('/admin/messages')


@admin.get('/users')
@admin_required
def users():
    items = User.query.order_by(User.created_at.desc()).all()
    return render_template('admin/users.html', active='users', items=items)


@admin.post('/users/<int:item_id>/toggle')
@admin_required
def user_toggle(item_id):
    user = db.session.get(User, item_id) or abort(404)
    if user.id == current_user().id:
        abort(400, description='حساب خودتان را نمی‌توانید غیرفعال کنید.')
    user.active = not user.active
    audit(f'تغییر فعالیت حساب {user.email}')
    db.session.commit()
    flash('وضعیت حساب تغییر کرد.', 'success')
    return redirect('/admin/users')


@admin.get('/subscribers')
@admin_required
def subscribers():
    return render_template('admin/subscribers.html', active='subscribers', items=Subscriber.query.order_by(Subscriber.created_at.desc()).all())


@admin.get('/subscribers/export')
@admin_required
def subscribers_export():
    out = io.StringIO('\ufeff')
    writer = csv.writer(out)
    writer.writerow(['email', 'subscribed_at'])
    for item in Subscriber.query.all():
        email = item.email
        writer.writerow(["'" + email if email.startswith(('=', '+', '-', '@')) else email, item.created_at.isoformat()])
    return Response(out.getvalue(), mimetype='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename=sarv-subscribers.csv'})


@admin.route('/settings', methods=['GET', 'POST'])
@admin_required
def settings():
    if request.method == 'POST':
        try:
            values = {key: request.form.get(key, '').strip()[:6000] for key in DEFAULTS if key in request.form}
            for key in ('shipping_cost', 'free_shipping_threshold'):
                if key in values: values[key] = str(as_int(values[key], key))
            if 'email' in values and not email_valid(values['email']):
                raise ValueError('ایمیل فروشگاه معتبر نیست.')
            for key in ('instagram', 'telegram', 'whatsapp'):
                if values.get(key):
                    from urllib.parse import urlsplit
                    parsed = urlsplit(values[key])
                    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password:
                        raise ValueError('لینک شبکهٔ اجتماعی باید یک نشانی کامل HTTPS باشد.')
            if values.get('sale_ends_at'):
                from datetime import datetime
                values['sale_ends_at'] = datetime.fromisoformat(values['sale_ends_at']).isoformat()
            save_settings(values)
            audit('به‌روزرسانی تنظیمات فروشگاه')
            db.session.commit()
            flash('تنظیمات ذخیره شد و در سایت قابل مشاهده است.', 'success')
            return redirect('/admin/settings')
        except ValueError as exc:
            db.session.rollback(); flash(str(exc), 'error')
    return render_template('admin/settings.html', active='settings', values=get_settings())


@admin.get('/audit')
@admin_required
def audit_log():
    pagination = db.paginate(select(AuditLog).order_by(AuditLog.created_at.desc()), page=max(1, request.args.get('page', 1, type=int)), per_page=30, error_out=False)
    return render_template('admin/audit.html', active='audit', pagination=pagination, items=pagination.items)


@admin.post('/upload')
@admin_required
def upload():
    try:
        path = save_upload(request.files.get('file'))
        return {'ok': True, 'path': path, 'url': '/static/' + path}, 201
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 422
