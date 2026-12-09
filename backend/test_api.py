import os,tempfile,unittest
tmp=tempfile.TemporaryDirectory()
os.environ['DATA_DIR']=tmp.name
os.environ['UPLOAD_DIR']=tmp.name
os.environ['STUDYDROP_CODEX_HOME']=tmp.name+'/no-auth'
from backend.testing import TestClient
from backend.main import app
class API(unittest.TestCase):
 def test_workflow(self):
  c=TestClient(app)
  r=c.post('/api/materials',files={'file':('test.txt','학습 내용'.encode(),'text/plain')}); self.assertEqual(r.status_code,200)
  m=r.json(); id=m['id']
  self.assertEqual(c.get(f'/api/materials/{id}/file').content,'학습 내용'.encode())
  m.update(title='수정 제목',favorite=True)
  self.assertEqual(c.put(f'/api/materials/{id}',json=m).status_code,200)
  self.assertEqual(c.post(f'/api/materials/{id}/analyze').status_code,503)
  t=c.post('/api/tasks',json={'title':'과제','due':'2026-12-20','materials':[id]}).json()
  t['status']='완료'; self.assertEqual(c.put('/api/tasks/'+t['id'],json=t).status_code,200)
  self.assertEqual(c.delete('/api/materials/'+id).status_code,200)
  self.assertEqual(c.get('/api/materials/'+id+'/file').status_code,404)
  self.assertEqual(next(x for x in c.get('/api/tasks').json() if x['id']==t['id'])['materials'],[])
  self.assertEqual(c.delete('/api/tasks/'+t['id']).status_code,200)
 def test_invalid(self):
  c=TestClient(app)
  self.assertEqual(c.post('/api/materials',files={'file':('a.exe',b'bad')}).status_code,400)
  self.assertEqual(c.post('/api/materials',files={'file':('a.pdf',b'bad')}).status_code,400)
  self.assertEqual(c.post('/api/materials',data={'url':'javascript:alert(1)'}).status_code,400)
  self.assertEqual(c.post('/api/materials').status_code,400)
