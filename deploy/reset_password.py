"""Run on the server; change only the owner password, without printing it."""
import getpass
import hashlib
import os
from pathlib import Path
import secrets
import tempfile

def main():
    target = Path(__file__).resolve().parents[1] / '.env'
    lines = target.read_text().splitlines()
    password = getpass.getpass('New StudyDrop password (12+ characters): ')
    if len(password) < 12:
        raise SystemExit('Use at least 12 characters. Nothing changed.')
    if password != getpass.getpass('Repeat password: '):
        raise SystemExit('Passwords differ. Nothing changed.')
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 600000).hex()
    replacement = f'ADMIN_PASSWORD_HASH=pbkdf2:600000:{salt}:{digest}'
    updated = [line for line in lines if not line.startswith('ADMIN_PASSWORD_HASH=')]
    updated.append(replacement)
    fd, temporary = tempfile.mkstemp(dir=target.parent, prefix='.env-reset-')
    try:
        with os.fdopen(fd, 'w') as output:
            output.write('\n'.join(updated) + '\n')
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print('Password saved. Restart the backend to apply it.')

if __name__ == '__main__':
    main()
