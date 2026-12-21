"""Change an administrator password without storing plaintext."""
from pathlib import Path
import sys
import argparse
import getpass
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from werkzeug.security import generate_password_hash
from app import create_app
from app.models import db, User
from app.services import audit

parser=argparse.ArgumentParser()
parser.add_argument('--email',required=True)
args=parser.parse_args()
password=getpass.getpass('New password (12+ characters): ')
confirm=getpass.getpass('Repeat password: ')
if len(password)<12 or password!=confirm:
    raise SystemExit('Password too short or confirmation does not match.')
app=create_app({'ALLOW_DEMO_PASSWORD_ROTATION': True})
with app.app_context():
    user=db.session.query(User).filter_by(email=args.email.lower(),role='admin').first()
    if not user:raise SystemExit('Administrator not found.')
    user.password_hash=generate_password_hash(password)
    # Avoid writing the password or its hash to the audit trail.
    db.session.add(__import__('app.models',fromlist=['AuditLog']).AuditLog(user_id=user.id,action='تغییر رمز مدیر از ابزار خط فرمان'))
    db.session.commit()
    print('Administrator password changed. Existing sessions should be invalidated by rotating SECRET_KEY if compromise is suspected.')
