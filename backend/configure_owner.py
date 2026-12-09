"""Server administrator CLI. Run in backend container; no client installation."""
import getpass
from .auth import password_hash
if __name__=='__main__':
 password=getpass.getpass('New owner password (12+ characters): ')
 if len(password)<12:raise SystemExit('Use at least 12 characters.')
 if password!=getpass.getpass('Repeat password: '):raise SystemExit('Passwords differ.')
 print('ADMIN_PASSWORD_HASH='+password_hash(password))
