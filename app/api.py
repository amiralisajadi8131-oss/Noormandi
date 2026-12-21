from datetime import datetime, timezone
from uuid import uuid4
import hashlib
import secrets
import re

from flask import Blueprint, request, session, jsonify, current_app
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from .models import db, Product, Category, Order, OrderItem, OrderEvent, Coupon, ContactMessage, Subscriber
from .services import (as_int, text, normalize_digits, phone_valid, email_valid, get_settings,
                       current_user, order_dict, rate_limit, audit, utcnow)

api = Blueprint('api', __name__)


def product_query():
    args = request.args
    query = select(Product).join(Category).filter(Product.active, Category.active)
    q = args.get('q', '').strip()[:120]
    if q:
        query = query.filter(or_(Product.name.contains(q), Product.sku.contains(q), Product.description.contains(q)))
    if args.get('category'):
        query = query.filter(Category.slug == args['category'])
    if args.get('sale') == '1':
        query = query.filter(Product.deal, Product.compare_at_price > Product.price)
    if args.get('featured') == '1':
        query = query.filter(Product.featured)
    if args.get('stock') == '1':
        query = query.filter(Product.stock > 0)
    if args.get('ids'):
        try:
            ids = [as_int(x, maximum=1_000_000) for x in args['ids'].split(',')[:48] if x]
        except ValueError:
            ids = [-1]
        query = query.filter(Product.id.in_(ids))
    for key, column in [('min', Product.price), ('max', Product.price)]:
        if args.get(key):
            value = as_int(args[key], 'قیمت')
            query = query.filter(column >= value if key == 'min' else column <= value)
    sort = args.get('sort', 'newest')
    ordering = {'price_asc': Product.price.asc(), 'price_desc': Product.price.desc(),
                'popular': Product.initial_stock.asc(), 'discount': Product.compare_at_price.desc(),
                'newest': Product.created_at.desc()}.get(sort, Product.created_at.desc())
    return query.order_by(ordering, Product.id.desc())


@api.get('/products')
def products():
    page = as_int(request.args.get('page', 1), 'صفحه', 1, 10000)
    limit = as_int(request.args.get('limit', 12), 'تعداد', 1, 48)
    pagination = db.paginate(product_query(), page=page, per_page=limit, error_out=False)
    return jsonify(ok=True, products=[p.to_dict() for p in pagination.items], total=pagination.total,
                   page=page, pages=pagination.pages)


@api.get('/products/<slug>')
def product(slug):
    item = db.session.execute(select(Product).join(Category).where(
        Product.slug == slug, Product.active, Category.active)).scalar_one_or_none()
    if not item:
        return jsonify(ok=False, error='محصول پیدا نشد.'), 404
    related = Product.query.filter(Product.category_id == item.category_id, Product.id != item.id,
                                  Product.active).limit(4).all()
    return jsonify(ok=True, product=item.to_dict(), related=[p.to_dict() for p in related])


def quote_items(items, coupon_code=None, lock=False):
    if not isinstance(items, list) or not 1 <= len(items) <= 40:
        raise ValueError('سبد خرید باید بین ۱ و ۴۰ کالا داشته باشد.')
    quantities = {}
    for row in items:
        if not isinstance(row, dict):
            raise ValueError('ساختار سبد خرید معتبر نیست.')
        pid = as_int(row.get('id'), 'شناسه کالا', 1, 1_000_000)
        qty = as_int(row.get('quantity'), 'تعداد کالا', 1, 20)
        quantities[pid] = quantities.get(pid, 0) + qty
        if quantities[pid] > 20:
            raise ValueError('حداکثر تعداد هر کالا در یک سفارش ۲۰ عدد است.')
    stmt = select(Product).join(Category).where(Product.id.in_(quantities), Product.active, Category.active)
    # Deterministic lock order reduces deadlocks between concurrent MySQL checkouts.
    stmt = stmt.order_by(Product.id)
    if lock:
        stmt = stmt.with_for_update()
    products = db.session.execute(stmt).scalars().all()
    if len(products) != len(quantities):
        raise ValueError('یکی از کالاها دیگر در دسترس نیست؛ سبد را تازه کنید.')
    lines, subtotal = [], 0
    for p in products:
        qty = quantities[p.id]
        if qty > p.stock:
            raise ValueError(f'موجودی «{p.name}» کافی نیست؛ موجودی فعلی {p.stock} عدد است.')
        subtotal += p.price * qty
        lines.append(dict(id=p.id, name=p.name, slug=p.slug, image=p.image, price=p.price,
                          quantity=qty, total=p.price * qty, stock=p.stock))
    settings = get_settings()
    shipping = 0 if subtotal >= int(settings['free_shipping_threshold']) else int(settings['shipping_cost'])
    discount, coupon = 0, None
    if coupon_code:
        code = str(coupon_code).strip().upper()[:40]
        coupon_stmt = select(Coupon).where(Coupon.code == code, Coupon.active)
        if lock:
            coupon_stmt = coupon_stmt.with_for_update()
        coupon = db.session.execute(coupon_stmt).scalar_one_or_none()
        if not coupon or (coupon.expires_at and coupon.expires_at < utcnow()) or coupon.used_count >= coupon.usage_limit:
            raise ValueError('کد تخفیف معتبر نیست یا منقضی شده است.')
        if subtotal < coupon.min_subtotal:
            raise ValueError('مبلغ سبد خرید به حداقل لازم برای این کد تخفیف نرسیده است.')
        discount = subtotal * coupon.percent // 100
    return lines, subtotal, shipping, discount, coupon, products


@api.post('/quote')
def quote():
    rate_limit('quote', 90, 60)
    data = request.get_json(silent=True) or {}
    lines, subtotal, shipping, discount, coupon, _ = quote_items(data.get('items', []), data.get('coupon'))
    return jsonify(ok=True, items=lines, subtotal=subtotal, shipping=shipping, discount=discount,
                   total=subtotal+shipping-discount, coupon=coupon.code if coupon else '')


@api.post('/checkout')
def checkout():
    rate_limit('checkout', 12, 300)
    data = request.get_json(silent=True) or {}
    name = text(data, 'name', 'نام و نام خانوادگی', 3, 100)
    phone = normalize_digits(text(data, 'phone', 'شماره همراه', 11, 20))
    if not phone_valid(phone):
        raise ValueError('شماره همراه باید با ۰۹ شروع شود و ۱۱ رقم داشته باشد.')
    city = text(data, 'city', 'شهر', 2, 100)
    address = text(data, 'address', 'نشانی', 10, 600)
    postal_code = normalize_digits(text(data, 'postal_code', 'کد پستی', 10, 10))
    if not re.fullmatch(r'[0-9]{10}', postal_code):
        raise ValueError('کد پستی باید دقیقاً ۱۰ رقم باشد.')
    email = text(data, 'email', 'ایمیل', maximum=190, required=False).lower()
    if email and not email_valid(email):
        raise ValueError('ایمیل معتبر وارد کنید.')
    notes = text(data, 'notes', 'یادداشت', maximum=1000, required=False)
    method = data.get('payment_method', 'cod')
    if method not in ('cod', 'transfer'):
        raise ValueError('روش پرداخت را انتخاب کنید.')
    if not data.get('terms') is True:
        raise ValueError('پذیرش قوانین فروشگاه الزامی است.')
    raw_key = str(data.get('idempotency_key', ''))
    if not re.fullmatch(r'[a-zA-Z0-9_-]{16,80}', raw_key):
        raise ValueError('شناسهٔ امن سفارش معتبر نیست؛ صفحه را تازه کنید.')
    if 'checkout_identity' not in session:
        session['checkout_identity'] = secrets.token_hex(24)
    key = hashlib.sha256((session['checkout_identity'] + ':' + raw_key).encode()).hexdigest()
    existing = db.session.execute(select(Order).where(Order.idempotency_key == key)).scalar_one_or_none()
    if existing:
        session['authorized_orders'] = (session.get('authorized_orders', []) + [existing.id])[-20:]
        return jsonify(ok=True, order=order_dict(existing), redirect=f'/order/{existing.number}')
    user = current_user()
    lines, subtotal, shipping, discount, coupon, products = quote_items(data.get('items', []), data.get('coupon'), lock=True)
    order = Order(number='SV-' + secrets.token_hex(5).upper(), user_id=user.id if user else None,
                  customer_name=name, phone=phone, email=email, city=city, address=address,
                  postal_code=postal_code, notes=notes, subtotal=subtotal, shipping=shipping,
                  discount=discount, total=subtotal+shipping-discount,
                  coupon_code=coupon.code if coupon else '', payment_method=method,
                  idempotency_key=key, status='pending')
    db.session.add(order)
    db.session.flush()
    product_map = {p.id: p for p in products}
    for line in lines:
        p = product_map[line['id']]
        result = db.session.execute(update(Product).where(Product.id == p.id, Product.stock >= line['quantity'])
                                    .values(stock=Product.stock - line['quantity']))
        if result.rowcount != 1:
            raise ValueError('موجودی کالا تغییر کرده است؛ دوباره تلاش کنید.')
        db.session.add(OrderItem(order_id=order.id, product_id=p.id, name=p.name, sku=p.sku,
                                 image=p.image, unit_price=p.price, quantity=line['quantity']))
    if coupon:
        result = db.session.execute(update(Coupon).where(Coupon.id == coupon.id,
                                    Coupon.used_count < Coupon.usage_limit)
                                    .values(used_count=Coupon.used_count + 1))
        if result.rowcount != 1:
            raise ValueError('ظرفیت استفاده از کد تخفیف تکمیل شده است.')
    db.session.add(OrderEvent(order_id=order.id, status='pending', note='سفارش ثبت شد و در انتظار تأیید فروشگاه است.'))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing = db.session.execute(select(Order).where(Order.idempotency_key == key)).scalar_one_or_none()
        if not existing:
            raise
        session['authorized_orders'] = (session.get('authorized_orders', []) + [existing.id])[-20:]
        return jsonify(ok=True, order=order_dict(existing), redirect=f'/order/{existing.number}')
    authorized = session.get('authorized_orders', [])
    session['authorized_orders'] = (authorized + [order.id])[-20:]
    return jsonify(ok=True, order=order_dict(order), redirect=f'/order/{order.number}'), 201


@api.post('/track')
def track():
    rate_limit('tracking', 10, 300)
    data = request.get_json(silent=True) or {}
    number = text(data, 'number', 'شماره سفارش', 5, 24).upper()
    phone = normalize_digits(text(data, 'phone', 'شماره همراه', 11, 20))
    order = db.session.execute(select(Order).where(Order.number == number, Order.phone == phone)).scalar_one_or_none()
    if not order:
        return jsonify(ok=False, error='سفارشی با این شماره و مشخصات پیدا نشد.'), 404
    session['authorized_orders'] = (session.get('authorized_orders', []) + [order.id])[-20:]
    return jsonify(ok=True, redirect=f'/order/{order.number}')


@api.post('/contact')
def contact():
    rate_limit('contact', 5, 300)
    data = request.get_json(silent=True) or {}
    name = text(data, 'name', 'نام', 2, 100)
    email = text(data, 'email', 'ایمیل', maximum=190).lower()
    if not email_valid(email):
        raise ValueError('ایمیل معتبر وارد کنید.')
    subject = text(data, 'subject', 'موضوع', 3, 180)
    body = text(data, 'body', 'پیام', 10, 6000)
    db.session.add(ContactMessage(name=name, email=email, subject=subject, body=body))
    db.session.commit()
    return jsonify(ok=True, message='پیام شما ثبت شد. تیم پشتیبانی از طریق ایمیل پاسخ می‌دهد.'), 201


@api.post('/newsletter')
def newsletter():
    rate_limit('newsletter', 5, 300)
    data = request.get_json(silent=True) or {}
    email = text(data, 'email', 'ایمیل', maximum=190).lower()
    if not email_valid(email):
        raise ValueError('ایمیل معتبر وارد کنید.')
    if not db.session.execute(select(Subscriber).where(Subscriber.email == email)).scalar_one_or_none():
        db.session.add(Subscriber(email=email))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
    return jsonify(ok=True, message='ایمیل شما در فهرست خبرنامه ثبت شد.')


@api.get('/health')
def health():
    db.session.execute(select(1))
    return jsonify(ok=True, service='Sarv System', database=db.engine.dialect.name)


@api.errorhandler(ValueError)
def validation_error(error):
    db.session.rollback()
    return jsonify(ok=False, error=str(error)), 422
