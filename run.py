#!/usr/bin/env python3
"""One-file launcher for Windows, macOS and Linux. No Node.js required."""
import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
PACKAGES = [('flask','Flask'), ('flask_sqlalchemy','Flask-SQLAlchemy'), ('sqlalchemy','SQLAlchemy'),
            ('pymysql','PyMySQL'), ('dotenv','python-dotenv'), ('PIL','Pillow'), ('waitress','waitress')]


def ensure_environment(allow_install=True):
    missing = [name for module,name in PACKAGES if importlib.util.find_spec(module) is None]
    if not missing:
        return
    if not allow_install:
        raise SystemExit('Missing packages: '+', '.join(missing)+'\nRun: python run.py')
    venv = ROOT / '.venv'
    python = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        print('Creating an isolated Python environment…', flush=True)
        subprocess.check_call([sys.executable, '-m', 'venv', str(venv)])
    print('Installing Python dependencies (first launch needs Internet)…', flush=True)
    subprocess.check_call([str(python), '-m', 'pip', 'install', '-r', str(ROOT / 'requirements.txt')])
    os.execv(str(python), [str(python), str(ROOT / 'run.py'), '--no-install', *sys.argv[1:]])


def main():
    parser = argparse.ArgumentParser(description='Run Sarv System / اجرای سرو سیستم')
    parser.add_argument('--host', default=None)
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--no-install', action='store_true')
    args = parser.parse_args()
    if sys.version_info < (3,10):
        raise SystemExit('Python 3.10 or newer is required. Python 3.12+ is recommended.')
    ensure_environment(not args.no_install)
    from dotenv import load_dotenv
    if not (ROOT / '.env').exists() and (ROOT / '.env.example').exists():
        shutil.copyfile(ROOT / '.env.example', ROOT / '.env')
    load_dotenv(ROOT / '.env')
    host = args.host or os.getenv('HOST','127.0.0.1')
    port = args.port or int(os.getenv('PORT','5000'))
    os.chdir(ROOT)
    from app import create_app
    app = create_app()
    dialect = app.config['SQLALCHEMY_DATABASE_URI'].split(':',1)[0]
    local_url = f'http://127.0.0.1:{port}'
    print('\n  SARV SYSTEM | سرو سیستم', flush=True)
    print(f'  Store: {local_url}', flush=True)
    print(f'  Admin: {local_url}/admin', flush=True)
    print(f'  Database: {dialect}', flush=True)
    if app.config['DEMO_MODE']:
        print('  DEMO mode — no real payments. Admin: admin@sarv.local / Sarv@1405!', flush=True)
    print('  Keep this window open. Press Ctrl+C to stop.\n', flush=True)
    if not args.no_browser and host in ('127.0.0.1','localhost'):
        threading.Timer(1.2, lambda: webbrowser.open(local_url)).start()
    from waitress import serve
    serve(app, host=host, port=port, threads=8, max_request_body_size=6*1024*1024,
          ident='SarvSystem', clear_untrusted_proxy_headers=True)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nServer stopped. / سرور متوقف شد.')
    except OSError as exc:
        print(f'\nStartup failed: {exc}\nChoose another port: python run.py --port 5001', file=sys.stderr)
        raise SystemExit(1)
