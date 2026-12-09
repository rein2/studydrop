import io, unittest
from unittest.mock import patch, AsyncMock
import fitz
from PIL import Image
from backend.test_api import API
from backend.testing import TestClient
from backend.main import app
class Extended(unittest.TestCase):
 def setUp(self): self.c=TestClient(app)
 def test_formats(self):
  doc=fitz.open();p=doc.new_page();p.insert_text((50,50),'PDF integration');pdf=doc.tobytes();doc.close()
  for name,raw in [('test.pdf',pdf),('test.txt',b'hello')]:
   r=self.c.post('/api/materials',files={'file':(name,raw)});self.assertEqual(r.status_code,200);self.assertEqual(self.c.get('/api/materials/'+r.json()['id']+'/file').content,raw)
  for ext,fmt in [('png','PNG'),('jpg','JPEG')]:
   b=io.BytesIO();Image.new('RGB',(10,10)).save(b,fmt)
   r=self.c.post('/api/materials',files={'file':('test.'+ext,b.getvalue())});self.assertEqual(r.status_code,200)
  self.assertEqual(self.c.post('/api/materials',files={'file':('fake.png',b.getvalue())}).status_code,400)
 def test_validation(self):
  for u in ['http://','javascript:alert(1)']:
   self.assertEqual(self.c.post('/api/materials',data={'url':u}).status_code,400)
  self.assertEqual(self.c.post('/api/materials',files={'file':('x.txt',b'')}).status_code,400)
  self.assertEqual(self.c.post('/api/materials',files={'file':('x.txt',b'x'*(20*1024*1024+1))}).status_code,413)
  self.assertEqual(self.c.post('/api/tasks',json={'title':'x','due':'2026-12-10','status':'invalid'}).status_code,422)
  self.assertEqual(self.c.post('/api/tasks',json={'title':'x','due':'2026-12-10','materials':['missing']}).status_code,400)
  self.assertEqual(self.c.post('/api/tasks',json={'title':'   ','due':'2026-12-10'}).status_code,422)
  self.assertEqual(self.c.delete('/api/tasks/missing').status_code,404)
 def test_ai_failure_preserves_material(self):
  m=self.c.post('/api/materials',data={'content':'persist me'}).json()
  from fastapi import HTTPException
  with patch('backend.subscription.status',return_value={'ai_enabled':True}),patch('backend.subscription.generate',new=AsyncMock(side_effect=HTTPException(502,'offline'))):
   self.assertEqual(self.c.post('/api/materials/'+m['id']+'/analyze').status_code,502)
  self.assertEqual(next(x for x in self.c.get('/api/materials').json() if x['id']==m['id']),m)
 def test_order_and_persistence(self):
  a=self.c.post('/api/materials',data={'content':'first'}).json();b=self.c.post('/api/materials',data={'content':'second'}).json()
  a['favorite']=True;self.c.put('/api/materials/'+a['id'],json=a)
  fresh=TestClient(app).get('/api/materials').json();self.assertEqual(fresh[0]['id'],b['id']);self.assertTrue(next(x for x in fresh if x['id']==a['id'])['favorite'])
if __name__=='__main__': unittest.main()
