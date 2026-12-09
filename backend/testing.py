"""Authenticated test client only; never imported by application code."""
import os
from fastapi.testclient import TestClient as RawClient
from .auth import password_hash
os.environ['ADMIN_USERNAME']='test-owner'
os.environ['ADMIN_PASSWORD_HASH']=password_hash('test-only-password-123')
os.environ['COOKIE_SECURE']='false'
os.environ['PUBLIC_ORIGIN']='http://testserver'
def TestClient(app):
 c=RawClient(app,headers={'X-StudyDrop-Request':'1'})
 r=c.post('/api/auth/login',json={'username':'test-owner','password':'test-only-password-123'})
 assert r.status_code==200,r.text
 return c
