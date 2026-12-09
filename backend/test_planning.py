import unittest
from datetime import datetime,timedelta
from backend.planning import schedule,Preferences,KST,overlap
class Scheduler(unittest.TestCase):
 def setUp(self):
  self.now=datetime(2026,12,7,8,tzinfo=KST)
  self.p=Preferences(start_hour=9,end_hour=17,daily_minutes=240,buffer_hours=0)
 def task(self,id,minutes=60,due='2026-12-08',**kw):return {'id':id,'title':id,'due':due,'estimated_minutes':minutes,**kw}
 def test_multiple_and_long(self):
  result=schedule([self.task('short'),self.task('long',600,'2026-12-12')],[],self.p,self.now)
  self.assertEqual(result['risks'],[])
  events=result['events']
  for i,a in enumerate(events):
   for b in events[i+1:]:self.assertFalse(overlap(datetime.fromisoformat(a['start']),datetime.fromisoformat(a['end']),datetime.fromisoformat(b['start']),datetime.fromisoformat(b['end'])))
  self.assertEqual(sum((datetime.fromisoformat(e['end'])-datetime.fromisoformat(e['start'])).seconds//60 for e in events),660)
 def test_fixed_locked_and_insufficient(self):
  fixed={'id':'fixed','title':'수업','start':'2026-12-07T09:00:00+09:00','end':'2026-12-07T17:00:00+09:00','source':'manual','locked':True}
  result=schedule([self.task('urgent',300,'2026-12-07')],[fixed],self.p,self.now)
  self.assertEqual(result['events'],[fixed]);self.assertEqual(result['risks'][0]['missing_minutes'],300)
 def test_complete_and_dependency(self):
  result=schedule([self.task('done',status='완료'),self.task('a'),self.task('b',prerequisites=['a'])],[],self.p,self.now)
  self.assertFalse(any(e['task_id']=='done' for e in result['events']))
  a=max(e['end'] for e in result['events'] if e['task_id']=='a');b=min(e['start'] for e in result['events'] if e['task_id']=='b');self.assertLessEqual(a,b)
 def test_cycle(self):
  result=schedule([self.task('a',prerequisites=['b']),self.task('b',prerequisites=['a'])],[],self.p,self.now)
  self.assertEqual(len(result['risks']),2)
 def test_replan_keeps_past(self):
  old={'id':'old','title':'과거','start':'2026-12-06T09:00:00+09:00','end':'2026-12-06T10:00:00+09:00','source':'scheduler','task_id':'a'}
  result=schedule([self.task('a'),self.task('new')],[old],self.p,self.now)
  self.assertIn(old,result['events']);self.assertTrue(any(e.get('task_id')=='new' for e in result['events']))
