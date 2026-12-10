"""Single-owner authentication. No signup, default password, or public data routes."""
import hashlib,hmac,os,secrets,time
from fastapi import HTTPException,Request,Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field
from starlette.concurrency import run_in_threadpool

def password_hash(password,salt=None):
 salt=salt or secrets.token_hex(16)
 return 'pbkdf2:600000:'+salt+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),salt.encode(),600000).hex()
def verify(password,encoded):
 try:
  scheme,rounds,salt,expected=encoded.split(':')
  if scheme!='pbkdf2' or not 100000<=int(rounds)<=2000000:return False
  return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',password.encode(),salt.encode(),int(rounds)).hex(),expected)
 except (ValueError,TypeError):return False
class Login(BaseModel):
 username:str=Field(min_length=1,max_length=100)
 password:str=Field(min_length=1,max_length=1024)

def install_auth(app,db):
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, expires REAL, credential TEXT)')
  c.execute('CREATE TABLE IF NOT EXISTS login_attempts (id TEXT PRIMARY KEY, count INTEGER, until REAL)')
 def credential():return os.getenv('ADMIN_PASSWORD_HASH','')
 def session(request):
  token=request.cookies.get('studydrop_session','');hashed=hashlib.sha256(token.encode()).hexdigest()
  with db() as c:r=c.execute('SELECT * FROM sessions WHERE id=?',(hashed,)).fetchone()
  return bool(r and r['expires']>time.time() and credential() and hmac.compare_digest(r['credential'],hashlib.sha256(credential().encode()).hexdigest()))
 @app.middleware('http')
 async def guard(request,call_next):
  path=request.url.path
  if path!='/api/health':
   if request.method not in ('GET','HEAD','OPTIONS'):
    origin=request.headers.get('origin')
    expected=os.getenv('PUBLIC_ORIGIN','').rstrip('/') or str(request.base_url).rstrip('/')
    if request.headers.get('x-studydrop-request')!='1' or (origin and origin!=expected):return JSONResponse({'detail':'요청 출처를 확인할 수 없습니다.'},status_code=403)
   if path not in ('/api/auth/login','/api/auth/session') and not await run_in_threadpool(session,request):return JSONResponse({'detail':'로그인이 필요합니다.'},status_code=401)
  response=await call_next(request)
  response.headers['Cache-Control']='no-store'
  response.headers['X-Content-Type-Options']='nosniff'
  return response
 @app.get('/api/auth/session')
 def current(request:Request):return {'authenticated':session(request),'configured':bool(credential()),'username':os.getenv('ADMIN_USERNAME','owner') if session(request) else None}
 @app.get('/api/auth/verify',status_code=204)
 def verify_session():
  # Protected by guard, independent of the client-visible session description.
  return Response(status_code=204)
 @app.post('/api/auth/login')
 def login(body:Login,request:Request,response:Response):
  if not credential():raise HTTPException(503,'서버 관리자가 개인 계정을 설정해야 합니다.')
  identity=request.client.host if request.client else 'unknown'
  with db() as c:
   r=c.execute('SELECT * FROM login_attempts WHERE id=?',(identity,)).fetchone()
   if r and r['until']>time.time() and r['count']>=5:raise HTTPException(429,'로그인 시도가 많습니다. 10분 후 다시 시도하세요.')
   count=r['count'] if r and r['until']>time.time() else 0
   c.execute('INSERT OR REPLACE INTO login_attempts VALUES (?,?,?)',(identity,count+1,time.time()+600))
  valid=verify(body.password,credential())
  if not valid or not hmac.compare_digest(body.username,os.getenv('ADMIN_USERNAME','owner')):raise HTTPException(401,'아이디 또는 비밀번호가 올바르지 않습니다.')
  token=secrets.token_urlsafe(48);duration=7*86400
  with db() as c:
   c.execute('DELETE FROM login_attempts WHERE id=?',(identity,));c.execute('DELETE FROM sessions WHERE expires<?',(time.time(),))
   c.execute('INSERT INTO sessions VALUES (?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),time.time()+duration,hashlib.sha256(credential().encode()).hexdigest()))
  response.set_cookie('studydrop_session',token,max_age=duration,httponly=True,secure=os.getenv('COOKIE_SECURE','true').lower()=='true',samesite='strict',path='/')
  return {'authenticated':True}
 @app.post('/api/auth/logout')
 def logout(request:Request,response:Response):
  with db() as c:c.execute('DELETE FROM sessions WHERE id=?',(hashlib.sha256(request.cookies.get('studydrop_session','').encode()).hexdigest(),))
  response.delete_cookie('studydrop_session',path='/');return {'ok':True}
 @app.post('/api/auth/logout-all')
 def logout_all(response:Response):
  with db() as c:c.execute('DELETE FROM sessions')
  response.delete_cookie('studydrop_session',path='/');return {'ok':True}
