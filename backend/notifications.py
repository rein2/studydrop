import json,hashlib
from datetime import datetime,timedelta
from fastapi import HTTPException
from .planning import now,KST

def install_notifications(app,db,rows,save):
 with db() as c:c.execute('CREATE TABLE IF NOT EXISTS notifications (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
 def emit(key,title,body):
  id=hashlib.sha256(key.encode()).hexdigest()
  with db() as c:c.execute('INSERT OR IGNORE INTO notifications VALUES (?,?)',(id,json.dumps({'id':id,'title':title,'body':body,'created':now().isoformat(),'read':False})))
 def scan():
  for t in rows('tasks'):
   due=datetime.fromisoformat(t['due']).replace(tzinfo=KST)+timedelta(days=1)
   if t.get('status')!='완료' and (due-now()).total_seconds()<2*86400:
    emit('due:'+t['id']+':'+t['due'],'과제 제출 기한 확인',t['title']+' · '+t['due'])
  for e in rows('events'):
   if e.get('task_id') and not e.get('completed') and datetime.fromisoformat(e['end'])<now():emit('missed:'+e['id'],'미완료 작업 확인',e['title'])
 @app.get('/api/notifications')
 def list_notifications():scan();return rows('notifications')[:200]
 @app.post('/api/notifications/{id}/read')
 def read(id:str):
  n=next((x for x in rows('notifications') if x['id']==id),None)
  if not n:raise HTTPException(404,'알림이 없습니다.')
  n['read']=True;save('notifications',n);return n
 app.state.scan_notifications=scan
 app.state.notify=emit
