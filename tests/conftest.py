from pathlib import Path
import os
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import create_app
from app.models import db, Product, User
from app.services import _buckets

@pytest.fixture
def app(tmp_path):
    _buckets.clear()
    url = os.getenv('SARV_TEST_DATABASE_URL', 'sqlite:///' + str(tmp_path / 'test.db'))
    application=create_app({'TESTING':True,'SQLALCHEMY_DATABASE_URI':url,
                            'SECRET_KEY':'test-secret-not-for-production','DEMO_MODE':True,
                            'SESSION_COOKIE_SECURE':False})
    if url.startswith('mysql'):
        from app.seed import seed_database
        with application.app_context():
            db.drop_all()
            db.create_all()
            seed_database(application)
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def csrf(client):
    client.get('/api/health')
    with client.session_transaction() as session:
        return session['csrf']

@pytest.fixture
def admin_client(client, csrf):
    response=client.post('/admin/login',data={'email':'admin@sarv.local','password':'Sarv@1405!','csrf_token':csrf})
    assert response.status_code==302
    with client.session_transaction() as session:
        return session['csrf']

@pytest.fixture
def checkout_payload():
    return {'name':'کاربر آزمایشی','phone':'09120000000','email':'test@example.com',
            'city':'تهران','address':'خیابان آزمایشی، کوچه اول، پلاک ۱۲','postal_code':'1234567890',
            'payment_method':'cod','terms':True,'items':[{'id':1,'quantity':2}],
            'idempotency_key':'test-checkout-key-123456'}
