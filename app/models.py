from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import JSON
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


db = SQLAlchemy(model_class=Base)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(190), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=False, default='')
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), nullable=False, default='customer')
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    orders = db.relationship('Order', back_populates='user')


class Category(db.Model):
    __tablename__ = 'categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(100), nullable=False, unique=True)
    icon = db.Column(db.String(40), nullable=False, default='chip')
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    active = db.Column(db.Boolean, nullable=False, default=True)
    products = db.relationship('Product', back_populates='category')


class Product(db.Model):
    __tablename__ = 'products'
    __table_args__ = (db.Index('ix_product_active_category', 'active', 'category_id'),)
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(60), unique=True, nullable=False)
    name = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(190), unique=True, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False)
    price = db.Column(db.BigInteger, nullable=False)
    compare_at_price = db.Column(db.BigInteger, nullable=False, default=0)
    stock = db.Column(db.Integer, nullable=False, default=0)
    initial_stock = db.Column(db.Integer, nullable=False, default=100)
    image = db.Column(db.String(255), nullable=False, default='images/products/mouse.png')
    short_description = db.Column(db.String(350), nullable=False, default='')
    description = db.Column(db.Text, nullable=False, default='')
    specs = db.Column(db.Text, nullable=False, default='')
    featured = db.Column(db.Boolean, nullable=False, default=False)
    deal = db.Column(db.Boolean, nullable=False, default=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    category = db.relationship('Category', back_populates='products')

    @property
    def discount(self):
        if self.compare_at_price > self.price:
            return round((self.compare_at_price - self.price) * 100 / self.compare_at_price)
        return 0

    @property
    def stock_percent(self):
        return min(100, max(0, round((self.initial_stock-self.stock)*100/self.initial_stock))) if self.initial_stock else 0

    def to_dict(self):
        return dict(id=self.id, sku=self.sku, name=self.name, slug=self.slug,
                    price=self.price, compare_at_price=self.compare_at_price,
                    discount=self.discount, stock=self.stock, initial_stock=self.initial_stock,
                    image=self.image, category=self.category.slug, category_name=self.category.name,
                    short_description=self.short_description, description=self.description,
                    specs=[line.split(':', 1) for line in self.specs.splitlines() if ':' in line],
                    featured=self.featured, deal=self.deal)


class Banner(db.Model):
    __tablename__ = 'banners'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    subtitle = db.Column(db.String(250), nullable=False, default='')
    image = db.Column(db.String(255), nullable=False)
    url = db.Column(db.String(255), nullable=False, default='/shop')
    position = db.Column(db.String(32), nullable=False, default='promo')
    active = db.Column(db.Boolean, nullable=False, default=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)


class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(24), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    customer_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(190), nullable=False, default='')
    city = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(600), nullable=False)
    postal_code = db.Column(db.String(10), nullable=False)
    notes = db.Column(db.String(1000), nullable=False, default='')
    subtotal = db.Column(db.BigInteger, nullable=False)
    shipping = db.Column(db.BigInteger, nullable=False)
    discount = db.Column(db.BigInteger, nullable=False, default=0)
    total = db.Column(db.BigInteger, nullable=False)
    coupon_code = db.Column(db.String(40), nullable=False, default='')
    status = db.Column(db.String(20), nullable=False, default='pending', index=True)
    payment_method = db.Column(db.String(20), nullable=False, default='cod')
    payment_status = db.Column(db.String(20), nullable=False, default='unpaid')
    idempotency_key = db.Column(db.String(80), unique=True, nullable=False)
    stock_restored = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    user = db.relationship('User', back_populates='orders')
    items = db.relationship('OrderItem', back_populates='order', cascade='all, delete-orphan')
    events = db.relationship('OrderEvent', back_populates='order', cascade='all, delete-orphan')


class OrderItem(db.Model):
    __tablename__ = 'order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=True)
    name = db.Column(db.String(180), nullable=False)
    sku = db.Column(db.String(60), nullable=False)
    image = db.Column(db.String(255), nullable=False)
    unit_price = db.Column(db.BigInteger, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    order = db.relationship('Order', back_populates='items')


class OrderEvent(db.Model):
    __tablename__ = 'order_events'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    note = db.Column(db.String(500), nullable=False, default='')
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    order = db.relationship('Order', back_populates='events')


class Coupon(db.Model):
    __tablename__ = 'coupons'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    percent = db.Column(db.Integer, nullable=False)
    min_subtotal = db.Column(db.BigInteger, nullable=False, default=0)
    usage_limit = db.Column(db.Integer, nullable=False, default=100)
    used_count = db.Column(db.Integer, nullable=False, default=0)
    expires_at = db.Column(db.DateTime, nullable=True)
    active = db.Column(db.Boolean, nullable=False, default=True)


class ContactMessage(db.Model):
    __tablename__ = 'contact_messages'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(190), nullable=False)
    subject = db.Column(db.String(180), nullable=False)
    body = db.Column(db.Text, nullable=False)
    handled = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class Subscriber(db.Model):
    __tablename__ = 'subscribers'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(190), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class Post(db.Model):
    __tablename__ = 'posts'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(190), nullable=False, unique=True)
    excerpt = db.Column(db.String(350), nullable=False)
    body = db.Column(db.Text, nullable=False)
    cover = db.Column(db.String(255), nullable=False, default='images/banners/laptop-group.png')
    published = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class Setting(db.Model):
    __tablename__ = 'settings'
    key = db.Column(db.String(60), primary_key=True)
    value = db.Column(db.Text, nullable=False, default='')


class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.String(250), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
