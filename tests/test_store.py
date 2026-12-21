import pytest
import io
import json
from pathlib import Path
from PIL import Image
from sqlalchemy import select
from app import create_app
from app.models import db, Product, Order, Coupon, User, ContactMessage, Subscriber, Banner


def post(client, csrf, url, payload):
    return client.post(url,json=payload,headers={'X-CSRF-Token':csrf})


def test_public_pages(client):
    urls=['/','/shop','/shop?category=gaming','/shop?q=ماوس','/shop?sort=price_asc',
          '/product/logitech-g502-x','/cart','/checkout','/wishlist','/login','/register',
          '/contact','/track','/about','/blog','/blog/gaming-pc-guide','/pages/faq',
          '/pages/privacy','/pages/shipping','/pages/returns','/pages/terms','/admin/login']
    for url in urls:
        assert client.get(url).status_code==200,url
    assert client.get('/product/not-real').status_code==404
    assert client.get('/pages/not-real').status_code==404


def test_catalog_filters_and_price_filter(client):
    data=client.get('/api/products?category=gaming').get_json()
    assert data['total']>=3
    assert all(p['category']=='gaming' for p in data['products'])
    data=client.get('/api/products?sort=price_asc&limit=48').get_json()
    prices=[p['price'] for p in data['products']]
    assert prices==sorted(prices)
    data=client.get('/api/products?min=10000000&max=20000000').get_json()
    assert all(10000000<=p['price']<=20000000 for p in data['products'])
    data=client.get('/api/products?ids=1,2').get_json()
    assert {p['id'] for p in data['products']}=={1,2}
    assert client.get('/api/products?limit=999').status_code==422


def test_csrf_required(client,checkout_payload):
    assert client.post('/api/checkout',json=checkout_payload).status_code==400
    assert client.post('/api/contact',json={},headers={'X-CSRF-Token':'wrong'}).status_code==400


def test_cross_origin_rejected(client,csrf,checkout_payload):
    response=client.post('/api/checkout',json=checkout_payload,headers={'X-CSRF-Token':csrf,'Origin':'https://other.example'})
    assert response.status_code==400


def test_server_prices_and_shipping(client,csrf):
    data=post(client,csrf,'/api/quote',{'items':[{'id':1,'quantity':2,'price':1}]}).get_json()
    assert data['subtotal']==24400000
    assert data['shipping']==0
    data=post(client,csrf,'/api/quote',{'items':[{'id':5,'quantity':1}]}).get_json()
    assert data['subtotal']==1450000
    assert data['shipping']==350000
    assert data['total']==1800000


def test_coupon_and_minimum(client,csrf):
    data=post(client,csrf,'/api/quote',{'items':[{'id':1,'quantity':1}],'coupon':'SARV10'}).get_json()
    assert data['discount']==1220000
    assert data['total']==11330000
    response=post(client,csrf,'/api/quote',{'items':[{'id':5,'quantity':1}],'coupon':'SARV10'})
    assert response.status_code==422
    assert post(client,csrf,'/api/quote',{'items':[{'id':1,'quantity':1}],'coupon':'INVALID'}).status_code==422


def test_checkout_reduces_stock_and_is_idempotent(app,client,csrf,checkout_payload):
    checkout_payload['coupon']='SARV10'
    first=post(client,csrf,'/api/checkout',checkout_payload)
    assert first.status_code==201,first.get_json()
    second=post(client,csrf,'/api/checkout',checkout_payload)
    assert second.status_code==200
    assert first.get_json()['order']['number']==second.get_json()['order']['number']
    with app.app_context():
        assert db.session.get(Product,1).stock==22
        assert db.session.scalar(select(db.func.count(Order.id)))==1
        assert db.session.get(Coupon,1).used_count==1
        order=db.session.get(Order,1)
        assert order.total==21960000
        assert order.items[0].unit_price==12200000
    assert client.get(first.get_json()['redirect']).status_code==200


def test_invalid_checkout_no_stock_change(app,client,csrf,checkout_payload):
    checkout_payload['items'][0]['quantity']=21
    assert post(client,csrf,'/api/checkout',checkout_payload).status_code==422
    checkout_payload['items'][0]['quantity']=2
    checkout_payload['postal_code']='123'
    assert post(client,csrf,'/api/checkout',checkout_payload).status_code==422
    checkout_payload['postal_code']='1234567890'
    checkout_payload['terms']=False
    assert post(client,csrf,'/api/checkout',checkout_payload).status_code==422
    with app.app_context():
        assert db.session.get(Product,1).stock==24
        assert Order.query.count()==0


def test_persian_digits_accepted(client,csrf,checkout_payload):
    checkout_payload['phone']='۰۹۱۲۰۰۰۰۰۰۰'
    checkout_payload['postal_code']='۱۲۳۴۵۶۷۸۹۰'
    assert post(client,csrf,'/api/checkout',checkout_payload).status_code==201


def test_track_requires_matching_phone(client,csrf,checkout_payload):
    order=post(client,csrf,'/api/checkout',checkout_payload).get_json()['order']
    payload={'number':order['number'],'phone':'09120000000'}
    assert post(client,csrf,'/api/track',payload).status_code==200
    fresh=client.__class__(client.application,client.application.response_class)
    fresh.get('/api/health')
    with fresh.session_transaction() as s:token=s['csrf']
    assert post(fresh,token,'/api/track',{**payload,'phone':'09121111111'}).status_code==404
    assert fresh.get('/order/'+order['number']).status_code==404


def test_admin_requires_admin_role(client,csrf):
    assert client.get('/admin/products').status_code==302
    response=client.post('/admin/login',data={'email':'customer@sarv.local','password':'Customer@1405!','csrf_token':csrf})
    assert response.status_code==200
    assert client.get('/admin/products').status_code==302


def test_admin_pages(client,admin_client):
    urls=['/admin','/admin/products','/admin/products/new','/admin/products/1/edit',
          '/admin/categories','/admin/orders','/admin/users','/admin/banners','/admin/coupons',
          '/admin/posts','/admin/messages','/admin/subscribers','/admin/settings','/admin/audit',
          '/admin/orders-export.csv']
    for url in urls:
        assert client.get(url).status_code==200,url


def test_admin_product_updates_storefront(client,admin_client):
    response=client.post('/admin/products/1/edit',data={
        'csrf_token':admin_client,'name':'ماوس ویرایش‌شده','sku':'SRV-1001','slug':'logitech-g502-x',
        'category_id':'2','price':'13000000','compare_at_price':'15000000','stock':'30',
        'image':'images/products/mouse.png','short_description':'توضیح آزمایشی',
        'description':'متن کامل محصول','specs':'رنگ:مشکی','active':'1','featured':'1','deal':'1'})
    assert response.status_code==302
    data=client.get('/api/products/logitech-g502-x').get_json()['product']
    assert data['price']==13000000 and data['stock']==30
    assert data['name']=='ماوس ویرایش‌شده'
    client.post('/admin/products/1/archive',data={'csrf_token':admin_client})
    assert client.get('/api/products/logitech-g502-x').status_code==404


def test_cancel_restocks_once_and_refunds_coupon(app,client,csrf,admin_client,checkout_payload):
    # Logging in as admin replaces customer session; retain order access via explicit tracking.
    checkout_payload['coupon']='SARV10'
    order=post(client,admin_client,'/api/checkout',checkout_payload).get_json()['order']
    response=client.post('/admin/orders/1/status',data={'csrf_token':admin_client,'status':'cancelled','note':'آزمایش لغو'})
    assert response.status_code==302
    with app.app_context():
        assert db.session.get(Product,1).stock==24
        assert db.session.get(Order,1).stock_restored
        assert db.session.get(Coupon,1).used_count==0
    response=client.post('/admin/orders/1/status',data={'csrf_token':admin_client,'status':'processing'})
    assert response.status_code==400


def test_payment_requires_delivery_for_cod(client,admin_client,checkout_payload):
    post(client,admin_client,'/api/checkout',checkout_payload)
    assert client.post('/admin/orders/1/payment',data={'csrf_token':admin_client}).status_code==400
    for status in ['processing','shipped','delivered']:
        assert client.post('/admin/orders/1/status',data={'csrf_token':admin_client,'status':status}).status_code==302
    assert client.post('/admin/orders/1/payment',data={'csrf_token':admin_client}).status_code==302


def test_contact_and_newsletter_persist(app,client,csrf):
    payload={'name':'کاربر تست','email':'test@example.com','subject':'سؤال درباره محصول','body':'این یک پیام آزمایشی برای بررسی فرم است.'}
    assert post(client,csrf,'/api/contact',payload).status_code==201
    assert post(client,csrf,'/api/newsletter',{'email':'test@example.com'}).status_code==200
    assert post(client,csrf,'/api/newsletter',{'email':'test@example.com'}).status_code==200
    with app.app_context():
        assert ContactMessage.query.count()==1
        assert Subscriber.query.count()==1


def test_registration_login_logout(client,csrf):
    payload={'name':'کاربر تازه','email':'new@example.com','phone':'09121234567','password':'TestPassword@123','confirm_password':'TestPassword@123','csrf_token':csrf}
    assert client.post('/register',data=payload).status_code==302
    assert client.get('/account').status_code==200
    with client.session_transaction() as s:token=s['csrf']
    assert client.post('/logout',data={'csrf_token':token}).status_code==302
    assert client.get('/account').status_code==302
    with client.session_transaction() as s:token=s['csrf']
    assert client.post('/login',data={'email':'new@example.com','password':'TestPassword@123','csrf_token':token}).status_code==302


def test_passwords_are_hashed(app):
    with app.app_context():
        for user in User.query.all():
            assert user.password_hash!='Sarv@1405!'
            assert user.password_hash.startswith(('scrypt:','pbkdf2:'))


def test_upload_rejects_html_and_accepts_image(client,admin_client):
    response=client.post('/admin/upload',data={'csrf_token':admin_client,'file':(io.BytesIO(b'<script>alert(1)</script>'),'fake.png')})
    assert response.status_code==422
    image=Image.new('RGB',(80,80),'green');data=io.BytesIO();image.save(data,format='PNG');data.seek(0)
    response=client.post('/admin/upload',data={'csrf_token':admin_client,'file':(data,'product.png')})
    assert response.status_code==201
    path=response.get_json()['path']
    assert path.startswith('uploads/') and path.endswith('.webp')
    assert client.get('/static/'+path).status_code==200


def test_settings_change_shipping(client,admin_client,csrf):
    response=client.post('/admin/settings',data={'csrf_token':admin_client,'shipping_cost':'250000','free_shipping_threshold':'20000000','email':'info@example.com'})
    assert response.status_code==302
    data=post(client,admin_client,'/api/quote',{'items':[{'id':5,'quantity':1}]}).get_json()
    assert data['shipping']==250000


def test_security_headers(client):
    response=client.get('/')
    assert response.headers['X-Content-Type-Options']=='nosniff'
    assert "script-src 'self'" in response.headers['Content-Security-Policy']
    assert 'X-Frame-Options' not in response.headers
    assert client.get('/api/health').get_json()['ok']


def test_all_assets_exist(client):
    data=client.get('/api/products?limit=48').get_json()
    for product in data['products']:
        assert client.get('/static/'+product['image']).status_code==200,product['image']

def test_admin_search_and_filters_actually_filter(client, admin_client, checkout_payload):
    post(client, admin_client, '/api/checkout', checkout_payload)
    response = client.get('/admin/products?q=SRV-1001')
    assert 'ماوس گیمینگ'.encode() in response.data
    assert 'کنسول بازی'.encode() not in response.data
    response = client.get('/admin/orders?q=09120000000&status=pending')
    assert checkout_payload['name'].encode() in response.data
    assert client.get('/admin/orders?q=NO-SUCH-ORDER').get_data(as_text=True).count('SV-') == 0


def test_idempotent_retry_restores_receipt_authorization(client, csrf, checkout_payload):
    first = post(client, csrf, '/api/checkout', checkout_payload)
    redirect = first.get_json()['redirect']
    # Simulate a lost response after the database commit: the receipt grant is absent.
    with client.session_transaction() as session:
        session.pop('authorized_orders', None)
    assert client.get(redirect).status_code == 404
    retry = post(client, csrf, '/api/checkout', checkout_payload)
    assert retry.status_code == 200
    assert retry.get_json()['redirect'] == redirect
    assert client.get(redirect).status_code == 200


def test_concurrent_checkout_cannot_oversell(app, client, checkout_payload):
    from concurrent.futures import ThreadPoolExecutor
    with app.app_context():
        db.session.get(Product, 1).stock = 1
        db.session.commit()
    def purchase(index):
        buyer = app.test_client()
        buyer.get('/api/health')
        with buyer.session_transaction() as session:
            token = session['csrf']
        payload = {**checkout_payload, 'items': [{'id': 1, 'quantity': 1}],
                   'idempotency_key': f'concurrent-checkout-{index}-123456'}
        return post(buyer, token, '/api/checkout', payload).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(purchase, [1, 2]))
    assert sorted(statuses) == [201, 422], statuses
    with app.app_context():
        assert db.session.get(Product, 1).stock == 0
        assert Order.query.count() == 1


def test_production_rejects_known_demo_password(tmp_path, monkeypatch):
    monkeypatch.setenv('ADMIN_EMAIL', 'admin@sarv.local')
    monkeypatch.setenv('ADMIN_PASSWORD', 'Sarv@1405!')
    monkeypatch.setenv('SECRET_KEY', 'production-test-secret-with-more-than-32-characters')
    with pytest.raises(RuntimeError, match='demo administrator password'):
        create_app({'TESTING': True, 'DEMO_MODE': False,
                    'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + str(tmp_path / 'production.db')})


def test_admin_login_rejects_external_next(client, csrf):
    response = client.post('/admin/login?next=//evil.example', data={
        'email': 'admin@sarv.local', 'password': 'Sarv@1405!', 'csrf_token': csrf})
    assert response.status_code == 302
    assert response.headers['Location'] == '/admin'
