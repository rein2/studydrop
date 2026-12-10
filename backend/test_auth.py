import unittest,os
from unittest.mock import patch
from backend.test_api import tmp
from backend.main import app
from backend.testing import TestClient
from fastapi.testclient import TestClient as RawClient
class Authentication(unittest.TestCase):
 def test_client_claims_do_not_authorize(self):
  import json
  c=RawClient(app,headers={'X-StudyDrop-Request':'1','X-Username':'admin','X-Role':'admin','Authorization':'Bearer admin'})
  c.cookies.set('studydrop_session',json.dumps({'authenticated':True,'username':'admin'}))
  for path in ['/api/auth/verify','/api/materials','/api/tasks','/api/backup']:
   self.assertEqual(c.get(path,params={'authenticated':'true','username':'admin'}).status_code,401,path)
  self.assertFalse(c.get('/api/auth/session').json()['authenticated'])
  authenticated=TestClient(app)
  self.assertEqual(authenticated.get('/api/auth/verify').status_code,204)
  self.assertEqual(authenticated.post('/api/auth/logout').status_code,200)
  self.assertEqual(authenticated.get('/api/auth/verify').status_code,401)
 def test_private_routes(self):
  c=RawClient(app)
  for p in ['/api/materials','/api/tasks','/api/events','/api/backup','/api/materials/sample/file','/api/notifications','/docs','/openapi.json']:
   self.assertEqual(c.get(p).status_code,401,p)
  self.assertEqual(c.get('/api/health').status_code,200)
 def test_login_logout_csrf(self):
  c=TestClient(app);self.assertTrue(c.get('/api/auth/session').json()['authenticated'])
  token=c.cookies.get('studydrop_session');self.assertTrue(token)
  self.assertEqual(c.post('/api/tasks',headers={'Origin':'https://evil.example'},json={}).status_code,403)
  c.headers.pop('X-StudyDrop-Request');self.assertEqual(c.post('/api/schedule/apply').status_code,403)
  c.headers['X-StudyDrop-Request']='1';self.assertEqual(c.post('/api/auth/logout').status_code,200)
  self.assertEqual(c.get('/api/tasks').status_code,401)
  c.cookies.set('studydrop_session',token);self.assertEqual(c.get('/api/tasks').status_code,401)
 def test_cookie_and_revocation(self):
  c=RawClient(app,headers={'X-StudyDrop-Request':'1'})
  with patch.dict(os.environ,{'COOKIE_SECURE':'true'}):
   r=c.post('/api/auth/login',json={'username':'test-owner','password':'test-only-password-123'})
   cookie=r.headers['set-cookie'];self.assertIn('HttpOnly',cookie);self.assertIn('Secure',cookie);self.assertIn('SameSite=strict',cookie)
  c=TestClient(app)
  with patch.dict(os.environ,{'ADMIN_PASSWORD_HASH':'changed'}):self.assertEqual(c.get('/api/tasks').status_code,401)
 def test_missing_config_and_throttle(self):
  c=RawClient(app,headers={'X-StudyDrop-Request':'1'})
  with patch.dict(os.environ,{'ADMIN_PASSWORD_HASH':''}):
   self.assertEqual(c.post('/api/auth/login',json={'username':'owner','password':'no'}).status_code,503)
  for i in range(5):self.assertEqual(c.post('/api/auth/login',json={'username':'bad','password':'bad'}).status_code,401)
  self.assertEqual(c.post('/api/auth/login',json={'username':'bad','password':'bad'}).status_code,429)
  from backend.main import db
  with db() as conn:conn.execute('DELETE FROM login_attempts')
