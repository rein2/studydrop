"""Run on the cloud server: python3 deploy/setup_server.py"""
import getpass
import hashlib
import os
from pathlib import Path
import re
import secrets
import tempfile

root = Path(__file__).resolve().parents[1]
target = root / '.env'
lines = target.read_text().splitlines() if target.exists() else []
values = dict(line.split('=', 1) for line in lines if '=' in line and not line.startswith('#'))
domain = input('Domain (example: studydrop-jaewon.duckdns.org): ').strip()
if not re.fullmatch(r'[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', domain):
    raise SystemExit('Enter the domain only, without https:// or a path.')
email = input('Certificate contact email: ').strip()
if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
    raise SystemExit('Enter a valid email address.')
password = getpass.getpass('StudyDrop password (12+ characters): ')
if len(password) < 12:
    raise SystemExit('Use at least 12 characters.')
if password != getpass.getpass('Repeat password: '):
    raise SystemExit('Passwords differ; nothing was saved.')
salt = secrets.token_hex(16)
digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 600000).hex()
values.update(DOMAIN=domain, ACME_EMAIL=email, ADMIN_USERNAME='owner',
              ADMIN_PASSWORD_HASH=f'pbkdf2:600000:{salt}:{digest}')
values.pop('OPENAI_API_KEY', None)
values.pop('OPENAI_MODEL', None)
values.setdefault('CODEX_MODEL', '')
fd, temporary = tempfile.mkstemp(dir=root, prefix='.env-')
try:
    with os.fdopen(fd, 'w') as output:
        output.write('\n'.join(f'{key}={value}' for key, value in values.items()) + '\n')
    os.chmod(temporary, 0o600)
    os.replace(temporary, target)
finally:
    if os.path.exists(temporary):
        os.unlink(temporary)
print('Saved server settings. Login username: owner. Password was not printed.')
