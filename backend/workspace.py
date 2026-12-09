"""Workspace tools: validated AI proposals, explicit approval and portable backups."""
import os,json,uuid,io,zipfile,base64,hashlib
from datetime import date
from typing import Literal
from fastapi import HTTPException,UploadFile,File
from fastapi.responses import Response
from pydantic import BaseModel,Field,model_validator
from .subscription import generate, status, material_parts
from .intelligence import structured
from .planning import Event,Preferences,now,serialized

class Step(BaseModel):
 key:str
 title:str
 estimated_minutes:int=Field(ge=15,le=60000)
 prerequisites:list[str]
 importance:int=Field(ge=1,le=5)
class Breakdown(BaseModel):
 steps:list[Step]
 explanation:str
 @model_validator(mode='after')
 def graph(self):
  seen=set()
  if not self.steps or len(self.steps)>100:raise ValueError('작업 수 오류')
  for s in self.steps:
   if s.key in seen or any(d not in seen for d in s.prerequisites):raise ValueError('선행 작업은 앞에 정의되어야 합니다.')
   seen.add(s.key)
  return self
class Extracted(BaseModel):
 title:str
 subject:str
 description:str
 due:str|None
 task_type:str
 difficulty:int=Field(ge=1,le=5)
 estimated_minutes:int=Field(ge=15,le=60000)
 submission_format:str|None
 uncertainties:list[str]
class Chat(BaseModel):
 message:str=Field(min_length=1,max_length=12000)
class AssistantResult(BaseModel):
 answer:str
 action:Literal['none','replan','event','task_update','preferences','material_analysis','extract_assignment']
 payload_json:str
class Approval(BaseModel):
 approved:bool
class SubEdit(BaseModel):
 title:str=Field(min_length=1)
 estimated_minutes:int=Field(ge=15,le=60000)
 progress:int=Field(ge=0,le=100)
 prerequisites:list[str]=[]

def install_workspace(app,db,rows,save,uploads,Task):
 tables=['materials','tasks','preferences','subjects','ai_results','subtasks','dependencies','availability','events','schedule_history','conversations','api_usage','proposals']
 with db() as c:c.execute('CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
 def fingerprint():return hashlib.sha256(json.dumps([rows(t) for t in ['materials','tasks','events','preferences','subtasks']],sort_keys=True).encode()).hexdigest()
 def propose(action,payload):
  r={'id':uuid.uuid4().hex,'action':action,'payload':payload,'status':'pending','created':now().isoformat(),'version':fingerprint()};save('proposals',r);return r
 def material(id):
  r=next((x for x in rows('materials') if x['id']==id),None)
  if not r:raise HTTPException(404,'학습자료가 없습니다.')
  return r
 def parts(r,instruction):return material_parts(r,uploads,instruction)
 @app.post('/api/materials/{id}/extract-task')
 async def extract(id:str):
  return await structured(parts(material(id),'과제 안내문을 추출하세요. 모르는 마감일은 null, 불확실한 정보는 uncertainties에 기록하세요. 날짜는 YYYY-MM-DD입니다.'),Extracted,db)
 @app.post('/api/tasks/{id}/breakdown')
 async def breakdown(id:str):
  t=next((x for x in rows('tasks') if x['id']==id),None)
  if not t:raise HTTPException(404,'과제가 없습니다.')
  result=await structured([{'type':'input_text','text':'과제를 구체적인 작업으로 분해하세요. key는 고유 문자열, 선행 작업은 배열에서 먼저 정의하세요.\n'+json.dumps(t,ensure_ascii=False)}],Breakdown,db)
  return propose('breakdown',{'task_id':id,**result})
 @app.get('/api/subtasks')
 def subtasks():return rows('subtasks')
 @app.put('/api/subtasks/{id}')
 def update_sub(id:str,e:SubEdit):
  all=rows('subtasks');r=next((x for x in all if x['id']==id),None)
  if not r:raise HTTPException(404,'작업이 없습니다.')
  graph={x['id']:x.get('prerequisites',[]) for x in all};graph[id]=e.prerequisites
  def walk(n,path):
   if n in path:raise HTTPException(400,'순환 의존성입니다.')
   if n not in graph:raise HTTPException(400,'선행 작업이 없습니다.')
   for d in graph[n]:walk(d,path|{n})
  walk(id,set());r.update(e.model_dump());r['status']='완료' if e.progress==100 else '진행 중';save('subtasks',r)
  aggregate(r['task_id']);app.state.replan();return r
 def aggregate(task_id):
  subs=[x for x in rows('subtasks') if x['task_id']==task_id];t=next((x for x in rows('tasks') if x['id']==task_id),None)
  if subs and t:
   t['estimated_minutes']=sum(x['estimated_minutes'] for x in subs);t['progress']=round(sum(x['estimated_minutes']*x.get('progress',0) for x in subs)/t['estimated_minutes']);t['status']='완료' if t['progress']==100 else '진행 중';save('tasks',t)
 app.state.aggregate=aggregate
 @app.get('/api/proposals')
 def proposals():return rows('proposals')
 @app.post('/api/proposals/{id}/confirm')
 @serialized
 def confirm(id:str,a:Approval):
  r=next((x for x in rows('proposals') if x['id']==id),None)
  if not r or r['status']!='pending':raise HTTPException(409,'이미 처리되었거나 없는 제안입니다.')
  if not a.approved:r['status']='rejected';save('proposals',r);return r
  if r['version']!=fingerprint():raise HTTPException(409,'데이터가 변경되었습니다. 새 제안을 요청하세요.')
  payload=r['payload'];action=r['action']
  if action=='replan':app.state.schedule_apply()
  elif action=='event':app.state.create_event(Event.model_validate(payload))
  elif action=='task':
   t=Task.model_validate(payload).model_dump(mode='json');t.update(id=uuid.uuid4().hex,source='ai');save('tasks',t);app.state.replan()
  elif action=='task_update':
   id=payload['id'];t=Task.model_validate(payload).model_dump(mode='json');t['id']=id
   if not any(x['id']==id for x in rows('tasks')):raise HTTPException(404,'과제가 없습니다.')
   save('tasks',t);app.state.replan()
  elif action=='preferences':app.state.update_preferences(Preferences.model_validate(payload))
  elif action=='material_analysis':
   r0=material(payload['id']);r0.update(payload);r0['mode']='ai';save('materials',r0)
  elif action=='breakdown':
   parsed=Breakdown.model_validate(payload);mapping={s.key:uuid.uuid4().hex for s in parsed.steps}
   if any(x['task_id']==payload['task_id'] for x in rows('subtasks')):raise HTTPException(409,'기존 하위 작업이 있어 덮어쓰지 않습니다.')
   for s in parsed.steps:save('subtasks',{'id':mapping[s.key],'task_id':payload['task_id'],'title':s.title,'estimated_minutes':s.estimated_minutes,'importance':s.importance,'prerequisites':[mapping[d] for d in s.prerequisites],'progress':0,'status':'예정','source':'ai'})
   aggregate(payload['task_id']);app.state.replan()
  else:raise HTTPException(400,'지원하지 않는 변경입니다.')
  r['status']='applied';save('proposals',r);return r
 @app.get('/api/assistant/history')
 def history():return list(reversed(rows('conversations')))[-100:]
 @app.post('/api/assistant')
 async def assistant(q:Chat):
  if not status()['ai_enabled']:raise HTTPException(503,'ChatGPT 구독 로그인이 필요합니다.')
  context={'time':now().isoformat(),'tasks':rows('tasks'),'events':rows('events'),'preferences':app.state.preferences(),'materials':[{k:v[:12000] if isinstance(v,str) else v for k,v in m.items() if k in ['id','title','subject','content','tags']} for m in rows('materials')][:30],'history':history()[-10:]}
  instruction='한국어 학습 도우미. 질문에 답하고 필요하면 변경을 하나만 제안하세요. 변경은 확인 전 적용되지 않습니다. action은 none/replan/event/task_update/preferences/material_analysis/extract_assignment 중 하나. payload_json은 JSON 문자열: event는 title/start/end(+09:00), task_update는 id와 수정할 필드, preferences는 daily_minutes, material_analysis/extract_assignment는 id, 나머지는 {}. 아직 적용했다고 말하지 마세요. 알 수 없는 정보는 질문하세요.'
  result=await generate([{'type':'input_text','text':instruction+'\n현재 데이터: '+json.dumps(context,ensure_ascii=False)+'\n사용자 요청: '+q.message}],AssistantResult)
  action=result['action'];proposal=None
  try:
   payload=json.loads(result['payload_json'])
   if not isinstance(payload,dict):raise ValueError()
   if action=='replan':proposal=propose('replan',app.state.schedule_preview())
   elif action=='event':proposal=propose('event',Event.model_validate({**payload,'locked':True}).model_dump(mode='json'))
   elif action=='task_update':
    t=next((x for x in rows('tasks') if x['id']==payload.get('id')),None)
    if t is None:raise ValueError()
    patch={k:v for k,v in payload.items() if k in ['title','due','estimated_minutes','progress','importance','difficulty','description','status']}
    proposal=propose('task_update',{'id':t['id'],**Task.model_validate({**t,**patch}).model_dump(mode='json')})
   elif action=='preferences':proposal=propose('preferences',Preferences.model_validate({**app.state.preferences(),'daily_minutes':payload['daily_minutes']}).model_dump())
   elif action=='material_analysis':
    from .intelligence import analyze_material
    proposal=propose('material_analysis',{'id':payload['id'],**await analyze_material(material(payload['id']),uploads,db)})
   elif action=='extract_assignment':
    draft=await extract(payload['id'])
    if draft['uncertainties'] or not draft['due']:result['answer']+='\n확인이 필요한 과제 초안: '+json.dumps(draft,ensure_ascii=False)
    else:proposal=propose('task',Task.model_validate({**draft,'materials':[payload['id']]}).model_dump(mode='json'))
  except HTTPException:raise
  except (ValueError,KeyError,TypeError):raise HTTPException(502,'AI 변경 제안 검증에 실패했습니다. 기존 데이터는 유지됩니다.')
  answer=result['answer']+('\n변경 제안을 확인하고 적용해 주세요.' if proposal else '')
  save('conversations',{'id':uuid.uuid4().hex,'role':'user','content':q.message,'created':now().isoformat()})
  save('conversations',{'id':uuid.uuid4().hex,'role':'assistant','content':answer,'created':now().isoformat()})
  return {'answer':answer}
 @app.post('/api/ai/connection')
 async def connection():
  await generate([{'type':'input_text','text':'연결 확인입니다. answer에 연결 성공을 쓰고 action=none, payload_json={}로 응답하세요.'}],AssistantResult)
  return {'status':'ChatGPT 구독 연결 및 실제 응답 확인됨','provider':'codex_subscription'}
 @app.get('/api/backup')
 @serialized
 def backup():
  buffer=io.BytesIO()
  with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
   z.writestr('manifest.json',json.dumps({'version':1,'tables':{t:rows(t) for t in tables}},ensure_ascii=False))
   for m in rows('materials'):
    if m.get('file') and (uploads/m['file']).is_file():z.write(uploads/m['file'],'uploads/'+m['file'])
  return Response(buffer.getvalue(),media_type='application/zip',headers={'Content-Disposition':'attachment; filename=studydrop-backup.zip'})
 @app.post('/api/backup/restore')
 async def restore(file:UploadFile=File(...)):
  raw=await file.read(100*1024*1024+1)
  if len(raw)>100*1024*1024:raise HTTPException(413,'백업은 100MB 이하여야 합니다.')
  try:
   z=zipfile.ZipFile(io.BytesIO(raw))
   if sum(x.file_size for x in z.infolist())>200*1024*1024:raise ValueError('압축 해제 크기 초과')
   data=json.loads(z.read('manifest.json'))
   if data['version']!=1 or set(data['tables'])!=set(tables):raise ValueError('버전/테이블 오류')
   from .main import Edit
   validators={'tasks':Task,'preferences':Preferences,'events':Event,'materials':Edit}
   for table,records in data['tables'].items():
    if not isinstance(records,list):raise ValueError('행 오류')
    ids=set()
    for r in records:
     if not isinstance(r,dict) or not isinstance(r.get('id'),str) or r['id'] in ids:raise ValueError('ID 오류')
     ids.add(r['id'])
     if table in validators:validators[table].model_validate(r)
   files={}
   for m in data['tables']['materials']:
    name=m.get('file')
    if name:
     if '/' in name or '\\' in name or '..' in name:raise ValueError('잘못된 파일명')
     files[name]=z.read('uploads/'+name)
   # Imported proposals must never retain an unreviewed executable state.
   for p in data['tables']['proposals']:p['status']='rejected'
  except Exception:raise HTTPException(400,'유효한 StudyDrop 백업 파일이 아닙니다.')
  # Merge restores preserve existing records; file IDs are not overwritten.
  with db() as c:
   for table,records in data['tables'].items():
    for r in records:c.execute(f'INSERT OR IGNORE INTO {table} VALUES (?,?)',(r['id'],json.dumps(r)))
   for name,content in files.items():
    if not (uploads/name).exists():(uploads/name).write_bytes(content)
  return {'status':'복원 완료. 기존 동일 ID는 보존하고 없는 데이터만 복원했습니다.'}
