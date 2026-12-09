import json,uuid
from threading import RLock
from functools import wraps
state_lock=RLock()
def serialized(fn):
 @wraps(fn)
 def wrapped(*a,**kw):
  with state_lock:return fn(*a,**kw)
 return wrapped
from datetime import datetime,timedelta,time
from zoneinfo import ZoneInfo
from pydantic import BaseModel,Field,model_validator
from fastapi import HTTPException
KST=ZoneInfo('Asia/Seoul')
def now(): return datetime.now(KST)
class Window(BaseModel):
 weekday:int=Field(ge=0,le=6)
 start:str
 end:str
 @model_validator(mode='after')
 def valid(self):
  if time.fromisoformat(self.start)>=time.fromisoformat(self.end):raise ValueError('시간대 오류')
  return self
class Preferences(BaseModel):
 start_hour:int=Field(default=18,ge=0,le=23)
 end_hour:int=Field(default=22,ge=1,le=24)
 weekdays:list[int]=Field(default_factory=lambda:[0,1,2,3,4,5])
 daily_minutes:int=Field(default=180,ge=15,le=720)
 block_minutes:int=Field(default=30,ge=15,le=120)
 break_minutes:int=Field(default=10,ge=0,le=60)
 buffer_hours:int=Field(default=12,ge=0,le=168)
 auto:bool=False
 windows:list[Window]=[]
 @model_validator(mode='after')
 def valid(self):
  if self.end_hour<=self.start_hour or any(x<0 or x>6 for x in self.weekdays): raise ValueError('학습 시간대와 요일을 확인하세요.')
  return self
class Event(BaseModel):
 title:str=Field(min_length=1,max_length=200)
 start:datetime
 end:datetime
 locked:bool=False
 completed:bool=False
 task_id:str|None=None
 subtask_id:str|None=None
 repeat_weeks:int=Field(default=1,ge=1,le=52)
 @model_validator(mode='after')
 def valid(self):
  if self.start.tzinfo is None:self.start=self.start.replace(tzinfo=KST)
  if self.end.tzinfo is None:self.end=self.end.replace(tzinfo=KST)
  if self.end<=self.start:raise ValueError('종료는 시작 이후여야 합니다.')
  return self
def overlap(a,b,c,d): return a<d and c<b
def schedule(tasks,events,p,current=None):
 current=current or now(); kept=[e for e in events if e.get('locked') or e.get('completed') or e.get('source')=='manual' or datetime.fromisoformat(e['start'])<=current]
 result=list(kept); risks=[];done={t['id'] for t in tasks if t.get('status')=='완료' or t.get('progress',0)>=100}
 pending=[t for t in tasks if t['id'] not in done]
 def score(t):
  due=datetime.fromisoformat(t['due']).replace(tzinfo=KST)+timedelta(days=1)
  minutes=t.get('estimated_minutes',60)*(1-t.get('progress',0)/100)
  return (minutes+1000)/max((due-current).total_seconds()/3600,1)+t.get('importance',3)*3+t.get('difficulty',3)
 pending.sort(key=score,reverse=True)
 while pending:
  eligible=next((t for t in pending if all(x in done for x in t.get('prerequisites',[]))),None)
  if not eligible:
   risks.extend({'task_id':t['id'],'reason':'선행 과제 미완료 또는 순환 의존성','missing_minutes':t.get('estimated_minutes',60)} for t in pending);break
  t=eligible;pending.remove(t)
  deadline=datetime.fromisoformat(t['due']).replace(tzinfo=KST)+timedelta(days=1)-timedelta(hours=p.buffer_hours)
  remaining=max(0,round(t.get('estimated_minutes',60)*(1-t.get('progress',0)/100)))
  existing=[e for e in kept if (e.get('subtask_id') or e.get('task_id'))==t['id'] and not e.get('completed') and datetime.fromisoformat(e['end'])>current]
  remaining=max(0,remaining-sum(int((datetime.fromisoformat(e['end'])-max(current,datetime.fromisoformat(e['start']))).total_seconds()/60) for e in existing))
  ready=max([current]+[datetime.fromisoformat(e['end']) for e in result if (e.get('subtask_id') or e.get('task_id')) in t.get('prerequisites',[])])
  for offset in range(366):
   day=(current+timedelta(days=offset)).date()
   if day.weekday() not in p.weekdays:continue
   cursor=max(datetime.combine(day,time(p.start_hour),KST),ready)
   cursor=cursor.replace(second=0,microsecond=0)+timedelta(minutes=1)
   limit=datetime.combine(day,time(),KST)+timedelta(hours=p.end_hour)
   windows=[w for w in p.windows if w.weekday==day.weekday()]
   if p.windows:
    if not windows:continue
    cursor=max(cursor,min(datetime.combine(day,time.fromisoformat(w.start),KST) for w in windows))
    limit=max(datetime.combine(day,time.fromisoformat(w.end),KST) for w in windows)
   while remaining>0 and cursor<min(limit,deadline):
    length=min(p.block_minutes,remaining);end=cursor+timedelta(minutes=length)
    daily=sum((datetime.fromisoformat(e['end'])-datetime.fromisoformat(e['start'])).total_seconds()/60 for e in result if e.get('task_id') and datetime.fromisoformat(e['start']).date()==day)
    conflict=any(overlap(cursor,end,datetime.fromisoformat(e['start'])-timedelta(minutes=p.break_minutes),datetime.fromisoformat(e['end'])+timedelta(minutes=p.break_minutes)) for e in result)
    if end<=min(limit,deadline) and daily+length<=p.daily_minutes and not conflict and (not p.windows or any(datetime.combine(day,time.fromisoformat(w.start),KST)<=cursor and end<=datetime.combine(day,time.fromisoformat(w.end),KST) for w in windows)):
     result.append({'id':uuid.uuid4().hex,'title':t['title'],'task_id':t.get('parent_id',t['id']),'subtask_id':t['id'] if t.get('parent_id') else None,'start':cursor.isoformat(),'end':end.isoformat(),'locked':False,'completed':False,'source':'scheduler'})
     remaining-=length;cursor=end+timedelta(minutes=p.break_minutes)
    else:cursor+=timedelta(minutes=5)
   if remaining==0 or limit>deadline:break
  if remaining:risks.append({'task_id':t['id'],'reason':'학습 가능 시간 부족. 시간대 확대 또는 과제 범위 조정 필요','missing_minutes':remaining})
  else:done.add(t['id'])
 return {'events':result,'risks':risks}

def install(app,db,rows,save):
 with db() as c:
  for table in ['preferences','subjects','ai_results','subtasks','dependencies','availability','events','schedule_history','conversations','api_usage']:
   c.execute(f'CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
  c.execute("INSERT OR IGNORE INTO meta VALUES ('migration_v2')")
 @app.get('/api/preferences')
 def preferences():return next(iter(rows('preferences')),{'id':'default',**Preferences().model_dump()})
 @app.put('/api/preferences')
 def update_preferences(p:Preferences):
  save('preferences',{'id':'default',**p.model_dump()});auto_replan();return preferences()
 @app.get('/api/events')
 def events():
  if preferences().get('auto'):
   last=getattr(app.state,'last_replan',None)
   if last is None or (now()-last).total_seconds()>60:auto_replan()
  return rows('events')
 @app.post('/api/events')
 def create_event(e:Event):
  candidates=[e.model_copy(update={'start':e.start+timedelta(weeks=i),'end':e.end+timedelta(weeks=i),'repeat_weeks':1}) for i in range(e.repeat_weeks)]
  for candidate in candidates:validate_event(candidate,None)
  result=[]
  for candidate in candidates:
   r={'id':uuid.uuid4().hex,**candidate.model_dump(mode='json'),'source':'manual'};save('events',r);result.append(r)
  if e.task_id and hasattr(app.state,'aggregate'):app.state.aggregate(e.task_id)
  auto_replan();return result[0]
 def validate_event(e,id):
  if e.task_id:
   task=next((t for t in rows('tasks') if t['id']==e.task_id),None)
   if not task:raise HTTPException(400,'관련 과제를 찾을 수 없습니다.')
   if e.end>datetime.fromisoformat(task['due']).replace(tzinfo=KST)+timedelta(days=1):raise HTTPException(409,'과제 제출 기한 이후입니다.')
   p=Preferences.model_validate(preferences());start=e.start.astimezone(KST);end=e.end.astimezone(KST)
   windows=[w for w in p.windows if w.weekday==start.weekday()]
   allowed=any(time.fromisoformat(w.start)<=start.time() and end.time()<=time.fromisoformat(w.end) for w in windows) if p.windows else p.start_hour<=start.hour and (end.hour+end.minute/60)<=p.end_hour
   if start.date()!=end.date() or start.weekday() not in p.weekdays or not allowed:raise HTTPException(409,'학습 가능 시간 밖입니다.')
   total=(end-start).total_seconds()/60+sum((datetime.fromisoformat(x['end'])-datetime.fromisoformat(x['start'])).total_seconds()/60 for x in rows('events') if x['id']!=id and x.get('task_id') and datetime.fromisoformat(x['start']).astimezone(KST).date()==start.date())
   if total>p.daily_minutes:raise HTTPException(409,'하루 학습 한도를 초과합니다.')
   unit=next((x for x in rows('subtasks') if x['id']==e.subtask_id),task)
   for dep in unit.get('prerequisites',[]):
    related=[x for x in rows('events') if (x.get('subtask_id') or x.get('task_id'))==dep]
    if any(datetime.fromisoformat(x['end'])>start for x in related):raise HTTPException(409,'선행 작업보다 빠른 일정입니다.')
   for x in rows('events'):
    if x['id']!=id and x.get('task_id') and overlap(start,end,datetime.fromisoformat(x['start'])-timedelta(minutes=p.break_minutes),datetime.fromisoformat(x['end'])+timedelta(minutes=p.break_minutes)):raise HTTPException(409,'휴식 시간을 확보해야 합니다.')

  for other in rows('events'):
   if not e.task_id and preferences().get('auto') and other.get('source')=='scheduler' and not other.get('locked') and not other.get('completed') and datetime.fromisoformat(other['start'])>now():continue
   if other['id']!=id and overlap(e.start,e.end,datetime.fromisoformat(other['start']),datetime.fromisoformat(other['end'])):raise HTTPException(409,'기존 일정과 시간이 겹칩니다.')
 @app.put('/api/events/{id}')
 def put_event(id:str,e:Event):
  old=next((x for x in rows('events') if x['id']==id),None)
  if not old:raise HTTPException(404,'일정이 없습니다.')
  if old.get('locked') and (old['start']!=e.start.isoformat() or old['end']!=e.end.isoformat()):raise HTTPException(409,'잠금을 먼저 해제하세요.')
  moved=old['start']!=e.start.isoformat() or old['end']!=e.end.isoformat()
  if moved or old.get('task_id')!=e.task_id:validate_event(e,id)
  r={'id':id,**e.model_dump(mode='json'),'source':'manual' if moved else old.get('source','manual')};save('events',r)
  if e.task_id:
   target=e.subtask_id or e.task_id;table='subtasks' if e.subtask_id else 'tasks'
   obj=next((x for x in rows(table) if x['id']==target),None)
   if obj:
    completed=sum((datetime.fromisoformat(x['end'])-datetime.fromisoformat(x['start'])).total_seconds()/60 for x in rows('events') if (x.get('subtask_id') or x.get('task_id'))==target and x.get('completed'))
    obj['progress']=min(100,round(completed/max(obj.get('estimated_minutes',60),1)*100));obj['status']='완료' if obj['progress']==100 else '진행 중';save(table,obj)
  if e.task_id and hasattr(app.state,'aggregate'):app.state.aggregate(e.task_id)
  auto_replan();return r
 @app.delete('/api/events/{id}')
 def delete_event(id:str):
  with db() as c:c.execute('DELETE FROM events WHERE id=?',(id,))
  auto_replan();return {'ok':True}
 @app.post('/api/schedule/preview')
 def preview():
  units=[];subs=rows('subtasks');tasks=rows('tasks');mapping={t['id']:[s['id'] for s in subs if s['task_id']==t['id']] for t in tasks}
  for t in tasks:
   children=[s for s in subs if s['task_id']==t['id']]
   if children:
    for child in children:
     units.append({**t,**child,'parent_id':t['id'],'due':t['due'],'prerequisites':child.get('prerequisites',[])+[u for dep in t.get('prerequisites',[]) for u in (mapping.get(dep) or [dep])],'status':'완료' if t.get('status')=='완료' else child.get('status','예정')})
   else:units.append({**t,'prerequisites':[u for dep in t.get('prerequisites',[]) for u in (mapping.get(dep) or [dep])]})
  return schedule(units,rows('events'),Preferences.model_validate(preferences()))
 @app.post('/api/schedule/apply')
 @serialized
 def apply():
  result=preview()
  with db() as c:
   c.execute('INSERT INTO schedule_history VALUES (?,?)',(uuid.uuid4().hex,json.dumps({'created':now().isoformat(),'events':rows('events'),'replacement':result})))
   c.execute('DELETE FROM events')
   c.executemany('INSERT INTO events VALUES (?,?)',[(e['id'],json.dumps(e)) for e in result['events']])
  return result
 @app.get('/api/schedule/history')
 def history():
  with db() as c:return [{'id':r['id'],**json.loads(r['body'])} for r in c.execute('SELECT * FROM schedule_history ORDER BY rowid DESC')]
 @app.get('/api/ai/usage')
 def usage():return rows('api_usage')
 @app.post('/api/schedule/history/{id}/restore')
 def restore(id:str):
  version=next((x for x in history() if x['id']==id),None)
  if not version:raise HTTPException(404,'이력을 찾을 수 없습니다.')
  current=rows('events');protected=[e for e in current if e.get('locked') or e.get('completed') or datetime.fromisoformat(e['start'])<=now()]
  restored=protected+[e for e in version['events'] if e['id'] not in {x['id'] for x in protected} and datetime.fromisoformat(e['start'])>now()]
  for i,a in enumerate(restored):
   for b in restored[i+1:]:
    if overlap(datetime.fromisoformat(a['start']),datetime.fromisoformat(a['end']),datetime.fromisoformat(b['start']),datetime.fromisoformat(b['end'])):raise HTTPException(409,'현재 잠금 일정과 충돌하여 복구할 수 없습니다.')
  with db() as c:
   c.execute('DELETE FROM events');c.executemany('INSERT INTO events VALUES (?,?)',[(e['id'],json.dumps(e)) for e in restored])
  return {'events':restored}

 def auto_replan():
  if preferences().get('auto'):
   app.state.last_replan=now();return apply()
 app.state.replan=auto_replan
 app.state.schedule_preview=preview
 app.state.schedule_apply=apply
 app.state.create_event=create_event
 app.state.preferences=preferences
 app.state.update_preferences=update_preferences

 @app.on_event('startup')
 async def start_scheduler():
  import asyncio
  async def loop():
   while True:
    await asyncio.sleep(60)
    try:
     await asyncio.to_thread(auto_replan)
     if hasattr(app.state,'scan_notifications'):await asyncio.to_thread(app.state.scan_notifications)
    except Exception:
     import logging
     logging.getLogger(__name__).exception('자동 일정 재조정 실패')
  app.state.scheduler_loop=asyncio.create_task(loop())
 @app.on_event('shutdown')
 async def stop_scheduler():
  if hasattr(app.state,'scheduler_loop'):app.state.scheduler_loop.cancel()
