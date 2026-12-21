"""Sarv System storefront and administration application."""
from pathlib import Path
import os
import secrets
import logging
from datetime import timedelta
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import Flask, session, request, abort, render_template
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException

from .models import db

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env')


def create_app(test_config=None):
    app = Flask(__name__, template_folder=str(ROOT / 'templates'),
                static_folder=str(ROOT / 'static'), instance_path=str(ROOT / 'data'))
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    (ROOT / 'static/uploads').mkdir(parents=True, exist_ok=True)
    database_url = os.getenv('DATABASE_URL', 'sqlite:///sarv.db')
    if database_url.startswith('sqlite:///') and not database_url.startswith('sqlite:////'):
        database_url = 'sqlite:///' + str(Path(app.instance_path) / database_url.removeprefix('sqlite:///'))
    if not database_url.startswith(('sqlite:', 'mysql+pymysql:')):
        raise RuntimeError('Only SQLite and MySQL (mysql+pymysql) URLs are supported.')
    app.config.update(
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={'pool_pre_ping': True},
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE', '0') == '1',
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        DEMO_MODE=os.getenv('DEMO_MODE', '1') == '1',
        ALLOW_SQLITE_FALLBACK=os.getenv('ALLOW_SQLITE_FALLBACK', '1') == '1',
        TRUST_PROXY=os.getenv('TRUST_PROXY', '0') == '1',
    )
    if test_config:
        app.config.update(test_config)
    if app.config['TRUST_PROXY']:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    secret = os.getenv('SECRET_KEY', '')
    if not secret:
        secret_file = Path(app.instance_path) / 'secret.key'
        if not secret_file.exists():
            secret_file.write_text(secrets.token_hex(32), encoding='utf-8')
            secret_file.chmod(0o600)
        secret = secret_file.read_text(encoding='utf-8').strip()
    if not app.config['TESTING'] and not app.config['DEMO_MODE'] and len(secret) < 32:
        raise RuntimeError('Production requires a SECRET_KEY of at least 32 characters.')
    app.config['SECRET_KEY'] = secret
    # Probe MySQL before registering the extension so fallback changes the real engine,
    # not just a configuration value that Flask-SQLAlchemy has already consumed.
    if database_url.startswith('mysql') and app.config['ALLOW_SQLITE_FALLBACK'] and not app.config['TESTING']:
        import sqlalchemy as sa
        probe = sa.create_engine(database_url, connect_args={'connect_timeout': 3})
        try:
            with probe.connect():
                pass
        except sa.exc.SQLAlchemyError:
            database_url = 'sqlite:///' + str(Path(app.instance_path) / 'sarv.db')
            app.config['SQLALCHEMY_DATABASE_URI'] = database_url
            app.logger.warning('MySQL unavailable: explicitly enabled SQLite preview fallback is active.')
        finally:
            probe.dispose()
    db.init_app(app)
    from .seed import seed_database
    from .views import public
    from .api import api
    from .admin import admin
    app.register_blueprint(public)
    app.register_blueprint(api, url_prefix='/api')
    app.register_blueprint(admin, url_prefix='/admin')

    @app.before_request
    def request_security():
        session.permanent = True
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        if 'checkout_identity' not in session:
            # Establish the identity before checkout so a lost checkout response cannot create a second order.
            session['checkout_identity'] = secrets.token_hex(24)
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            # Reject cross-origin writes even before checking the session token.
            origin = request.headers.get('Origin')
            if origin:
                parsed = urlsplit(origin)
                if parsed.scheme not in ('http', 'https') or parsed.netloc != request.host:
                    abort(400, description='درخواست از مبدأ دیگری مجاز نیست.')
            token = request.headers.get('X-CSRF-Token') or request.form.get('csrf_token', '')
            if not secrets.compare_digest(token, session['csrf']):
                abort(400, description='نشست امن منقضی شده است؛ صفحه را تازه کنید.')

    @app.after_request
    def security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        # The preview platform embeds this app. Do not add frame-denying headers.
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
            "object-src 'none'; base-uri 'self'; form-action 'self'"
        )
        if request.path.startswith('/api/') or request.path.startswith('/admin') or request.path in ('/login', '/register', '/checkout', '/account'):
            response.headers['Cache-Control'] = 'no-store'
        if request.headers.get('X-Forwarded-Proto') == 'https' or request.is_secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        return response

    @app.context_processor
    def shared_context():
        from .services import get_settings, csrf_token, current_user, fa_digits, money, page_url
        from .models import Category
        return dict(settings=get_settings(), csrf_token=csrf_token, current_user=current_user,
                    fa=fa_digits, money=money, demo=app.config['DEMO_MODE'], page_url=page_url,
                    nav_categories=Category.query.filter_by(active=True).order_by(Category.sort_order).all())

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith('/api/'):
            return {'ok': False, 'error': error.description}, error.code
        return render_template('error.html', code=error.code, message=error.description), error.code

    @app.errorhandler(Exception)
    def unexpected_error(error):
        db.session.rollback()
        app.logger.exception('Unhandled application error')
        if request.path.startswith('/api/'):
            return {'ok': False, 'error': 'خطایی رخ داد. دوباره تلاش کنید.'}, 500
        return render_template('error.html', code=500, message='خطایی رخ داد. لطفاً دوباره تلاش کنید.'), 500

    with app.app_context():
        db.create_all()
        seed_database(app)
        if not app.config['DEMO_MODE'] and not app.config.get('ALLOW_DEMO_PASSWORD_ROTATION'):
            from .models import User
            from werkzeug.security import check_password_hash
            for manager in User.query.filter_by(role='admin').all():
                if check_password_hash(manager.password_hash, 'Sarv@1405!'):
                    raise RuntimeError('Rotate the demo administrator password before disabling DEMO_MODE.')
    return app


@event.listens_for(Engine, 'connect')
def sqlite_settings(connection, record):
    if connection.__class__.__module__.startswith('sqlite3'):
        cursor = connection.cursor()
        cursor.execute('PRAGMA foreign_keys=ON')
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA busy_timeout=5000')
        cursor.close()