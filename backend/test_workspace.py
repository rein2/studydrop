import unittest,json,io,zipfile
from unittest.mock import patch,AsyncMock
from datetime import timedelta
from backend.test_api import tmp
from backend.main import app,db,rows
from backend.planning import now
from backend.testing import TestClient

class Workspace(unittest.TestCase):
 def setUp(self):
  self.c=TestClient(app)
  with db() as conn:
   for table in ['events','tasks','subtasks','preferences','proposals','schedule_history']:conn.execute(f'DELETE FROM {table}')
 def task(self):return self.c.post('/api/tasks',json={'title':'새 과제','due':(now()+timedelta(days=10)).date().isoformat(),'estimated_minutes':90}).json()
 def test_backup_roundtrip(self):
  t=self.task();response=self.c.get('/api/backup');self.assertEqual(response.status_code,200)
  self.c.delete('/api/tasks/'+t['id'])
  r=self.c.post('/api/backup/restore',files={'file':('backup.zip',response.content)})
  self.assertEqual(r.status_code,200,r.text);self.assertTrue(any(x['id']==t['id'] for x in self.c.get('/api/tasks').json()))
  self.assertEqual(self.c.post('/api/backup/restore',files={'file':('bad.zip',b'bad')}).status_code,400)
 def test_auto_and_lock(self):
  self.c.put('/api/preferences',json={'auto':True,'start_hour':0,'end_hour':24,'weekdays':list(range(7))})
  t=self.task();events=self.c.get('/api/events').json();self.assertTrue(events)
  e=events[0];e['locked']=True
  self.assertEqual(self.c.put('/api/events/'+e['id'],json=e).status_code,200)
  self.c.post('/api/schedule/apply')
  self.assertEqual(next(x for x in self.c.get('/api/events').json() if x['id']==e['id'])['start'],e['start'])
  t['status']='완료';t['progress']=100;self.c.put('/api/tasks/'+t['id'],json=t)
  self.assertFalse(any(x['task_id']==t['id'] and not x['locked'] for x in self.c.get('/api/events').json()))
 def test_breakdown_approval(self):
  t=self.task();result={'steps':[{'key':'a','title':'설계','estimated_minutes':30,'prerequisites':[],'importance':3},{'key':'b','title':'구현','estimated_minutes':60,'prerequisites':['a'],'importance':4}],'explanation':'검증용 모의 응답'}
  with patch('backend.workspace.structured',new=AsyncMock(return_value=result)):
   r=self.c.post('/api/tasks/'+t['id']+'/breakdown');self.assertEqual(r.status_code,200);p=r.json()
  self.assertEqual(self.c.get('/api/subtasks').json(),[])
  self.assertEqual(self.c.post('/api/proposals/'+p['id']+'/confirm',json={'approved':True}).status_code,200)
  self.assertEqual(len(self.c.get('/api/subtasks').json()),2)
  self.assertEqual(self.c.post('/api/proposals/'+p['id']+'/confirm',json={'approved':True}).status_code,409)
  r=self.c.post('/api/schedule/preview').json();self.assertFalse(r['risks'])
 def test_missing_key(self):
  with patch.dict('os.environ',{'OPENAI_API_KEY':''}):
   self.assertEqual(self.c.post('/api/assistant',json={'message':'오늘 할 일'}).status_code,503)
   self.assertEqual(self.c.post('/api/ai/connection').status_code,503)
 def test_repeated_fixed_and_conflict(self):
  d=(now()+timedelta(days=2)).replace(hour=10,minute=0,second=0,microsecond=0)
  e={'title':'수업','start':d.isoformat(),'end':(d+timedelta(hours=1)).isoformat(),'repeat_weeks':3,'locked':True}
  self.assertEqual(self.c.post('/api/events',json=e).status_code,200)
  self.assertEqual(len(self.c.get('/api/events').json()),3)
  self.assertEqual(self.c.post('/api/events',json=e).status_code,409)
 def test_invalid_dependency(self):
  t=self.task();t['prerequisites']=[t['id']]
  self.assertEqual(self.c.put('/api/tasks/'+t['id'],json=t).status_code,400)
 def test_invalid_ai_and_function_approval(self):
  from types import SimpleNamespace as NS
  t=self.task()
  with patch.dict('os.environ',{'OPENAI_API_KEY':'test-only'}),patch('openai.resources.responses.AsyncResponses.parse',new=AsyncMock(return_value=NS(output_parsed=None))):
   self.assertEqual(self.c.post('/api/tasks/'+t['id']+'/breakdown').status_code,502)
  responses=[NS(output=[NS(type='function_call',name='propose_replan',arguments='{}',call_id='test')],usage=None),NS(output=[],output_text='일정 변경을 제안했습니다. 확인해 주세요.',usage=None)]
  with patch.dict('os.environ',{'OPENAI_API_KEY':'test-only'}),patch('openai.resources.responses.AsyncResponses.create',new=AsyncMock(side_effect=responses)):
   result=self.c.post('/api/assistant',json={'message':'일정을 재조정해 줘'})
   self.assertEqual(result.status_code,200,result.text)
  self.assertEqual(rows('events'),[])
  proposal=rows('proposals')[0]
  t['importance']=5;self.c.put('/api/tasks/'+t['id'],json=t)
  self.assertEqual(self.c.post('/api/proposals/'+proposal['id']+'/confirm',json={'approved':True}).status_code,409)
 def test_history_restore(self):
  self.task();self.c.post('/api/schedule/apply');first=rows('events')
  self.c.post('/api/schedule/apply');h=self.c.get('/api/schedule/history').json()[0]
  result=self.c.post('/api/schedule/history/'+h['id']+'/restore')
  self.assertEqual(result.status_code,200,result.text)
  self.assertEqual({x['id'] for x in result.json()['events']},{x['id'] for x in first})
