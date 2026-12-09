import os, sqlite3, json, uuid, base64
from contextlib import contextmanager
from typing import Literal
from urllib.parse import urlsplit
from pathlib import Path
from datetime import date, timedelta, datetime
from zoneinfo import ZoneInfo
import fitz, httpx
from PIL import Image
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from .planning import state_lock

ROOT=Path(__file__).resolve().parent.parent
DATA=Path(os.getenv('DATA_DIR',str(ROOT/'data'))); DATA.mkdir(exist_ok=True)
UPLOAD=Path(os.getenv('UPLOAD_DIR',str(ROOT/'uploads'))); UPLOAD.mkdir(exist_ok=True)
app=FastAPI(title='StudyDrop')
@app.get('/api/health')
def health():
 with db() as c: c.execute('SELECT 1').fetchone()
 return {'status':'ok'}
@contextmanager
def db():
 state_lock.acquire()
 c=sqlite3.connect(DATA/'studydrop.db'); c.row_factory=sqlite3.Row
 try:
  yield c
  c.commit()
 except Exception:
  c.rollback(); raise
 finally:
  c.close();state_lock.release()
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS materials (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY)')
 if not c.execute("SELECT 1 FROM meta WHERE key='seed'").fetchone():
  sample={'id':'sample','title':'경영학 · 마케팅의 기본 개념','content':'마케팅 믹스 4P는 제품, 가격, 유통, 촉진으로 구성됩니다. 시장 세분화와 타기팅, 포지셔닝을 통해 고객에게 가치를 제공합니다.','subject':'경영학','kind':'텍스트','tags':['마케팅','4P','STP'],'summary':'마케팅 전략의 핵심 개념을 정리한 샘플 자료입니다.','questions':['4P의 구성 요소와 각각의 역할을 설명하세요.'],'mode':'demo','favorite':False,'created':datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat(),'file':None,'url':''}
  c.execute('INSERT INTO materials VALUES (?,?)',('sample',json.dumps(sample)))
  task={'id':'sample-task','title':'마케팅 사례 분석','subject':'경영학','due':(datetime.now(ZoneInfo("Asia/Seoul")).date()+timedelta(days=3)).isoformat(),'status':'진행 중','materials':['sample']}
  c.execute('INSERT INTO tasks VALUES (?,?)',(task['id'],json.dumps(task))); c.execute("INSERT INTO meta VALUES ('seed')")
def rows(table):
 with db() as c: return [{**json.loads(r['body']),'id':r['id']} for r in c.execute(f'SELECT id,body FROM {table} ORDER BY rowid DESC')]
def get(id):
 return next((r for r in rows('materials') if r['id']==id),None) or fail()
def fail(): raise HTTPException(404,'자료를 찾을 수 없습니다.')
def save(table,r):
 with db() as c: c.execute(f'INSERT INTO {table} VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(r['id'],json.dumps(r,ensure_ascii=False)))
@app.get('/api/materials')
def materials(): return rows('materials')
@app.get('/api/settings')
def settings(): return {'ai_enabled':bool(os.getenv('OPENAI_API_KEY')),'model':os.getenv('OPENAI_MODEL','gpt-4o-mini'),'max_mb':20}
@app.post('/api/materials')
async def create(content:str=Form(''),url:str=Form(''),file:UploadFile|None=File(None)):
 content=content.strip(); url=url.strip()
 if url and (urlsplit(url).scheme not in ('http','https') or not urlsplit(url).hostname): raise HTTPException(400,'올바른 HTTP 또는 HTTPS URL을 입력하세요.')
 r={'id':uuid.uuid4().hex,'title':(content[:50] or url or (file.filename if file else '새 자료')),'content':content,'url':url,'subject':'미분류','kind':'링크' if url else '텍스트','tags':[],'summary':'분석 버튼을 눌러 요약을 생성하세요.','questions':[],'mode':'pending','favorite':False,'created':datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat(),'file':None}
 if file:
  ext=Path(file.filename or '').suffix.lower()
  if ext not in ['.pdf','.txt','.png','.jpg','.jpeg']: raise HTTPException(400,'PDF, TXT, PNG, JPG만 지원합니다.')
  raw=await file.read(20*1024*1024+1)
  if not raw: raise HTTPException(400,'빈 파일은 업로드할 수 없습니다.')
  if len(raw)>20*1024*1024: raise HTTPException(413,'파일은 20MB 이하여야 합니다.')
  try:
   if ext=='.pdf':
    with fitz.open(stream=raw,filetype='pdf') as doc: r['content']='\n'.join(p.get_text() for p in doc)
   elif ext=='.txt': r['content']=raw.decode('utf-8-sig')
   else:
    import io
    with Image.open(io.BytesIO(raw)) as im:
     if im.format != ('PNG' if ext=='.png' else 'JPEG'): raise ValueError('파일 확장자와 실제 형식이 다릅니다.')
     im.verify()
  except Exception: raise HTTPException(400,'파일이 손상되었거나 형식이 올바르지 않습니다. TXT는 UTF-8로 저장하세요.')
  r['file']=r['id']+ext; (UPLOAD/r['file']).write_bytes(raw); r['kind']='PDF' if ext=='.pdf' else ('텍스트' if ext=='.txt' else '이미지')
 if not file and not content.strip() and not url: raise HTTPException(400,'파일, 텍스트 또는 URL을 입력하세요.')
 save('materials',r); return r
class Edit(BaseModel):
 model_config=ConfigDict(str_strip_whitespace=True)
 title:str=Field(min_length=1,max_length=200)
 content:str=''
 subject:str='미분류'
 tags:list[str]=[]
 favorite:bool=False
 summary:str=''
 questions:list[str]=[]
@app.put('/api/materials/{id}')
def edit(id:str,e:Edit):
 r=get(id); r.update(e.model_dump()); save('materials',r); return r
@app.delete('/api/materials/{id}')
def delete(id:str):
 r=get(id)
 with db() as c: c.execute('DELETE FROM materials WHERE id=?',(id,))
 if r['file']: (UPLOAD/r['file']).unlink(missing_ok=True)
 for t in rows('tasks'):
  t['materials']=[x for x in t['materials'] if x!=id];t['attachments']=[x for x in t.get('attachments',[]) if x!=id];save('tasks',t)
 return {'ok':True}
@app.get('/api/materials/{id}/file')
def original(id:str):
 r=get(id)
 if not r['file'] or not (UPLOAD/r['file']).is_file(): fail()
 return FileResponse(UPLOAD/r['file'])
@app.post('/api/materials/{id}/analyze')
async def analyze(id:str):
 from .intelligence import analyze_material
 r=get(id)
 result=await analyze_material(r,UPLOAD,db)
 r.update(result);r['mode']='ai';save('materials',r);return r
class Task(BaseModel):
 model_config=ConfigDict(str_strip_whitespace=True)
 title:str=Field(min_length=1,max_length=200)
 subject:str='미분류'
 due:date
 description:str=''
 task_type:str='일반'
 importance:int=Field(default=3,ge=1,le=5)
 difficulty:int=Field(default=3,ge=1,le=5)
 estimated_minutes:int=Field(default=60,ge=15,le=60000)
 progress:int=Field(default=0,ge=0,le=100)
 prerequisites:list[str]=[]
 team:bool=False
 status:Literal['예정','진행 중','완료']='예정' 
 materials:list[str]=[]
 attachments:list[str]=[]
 source:str='manual'
@app.get('/api/tasks')
def tasks(): return rows('tasks')
@app.post('/api/tasks')
def task(t:Task):
 validate_dependencies(None,t.prerequisites)
 validate_links(t.materials)
 validate_links(t.attachments)
 r=t.model_dump(mode='json'); r['id']=uuid.uuid4().hex; save('tasks',r); app.state.replan(); return r
@app.put('/api/tasks/{id}')
def taskedit(id:str,t:Task):
 validate_dependencies(id,t.prerequisites)
 validate_links(t.materials)
 if not any(x['id']==id for x in rows('tasks')): fail()
 validate_links(t.attachments)
 r=t.model_dump(mode='json'); r['id']=id; save('tasks',r); app.state.replan(); return r
@app.delete('/api/tasks/{id}')
def taskdelete(id:str):
 if not any(x['id']==id for x in rows('tasks')): fail()
 with db() as c:
  c.execute('DELETE FROM tasks WHERE id=?',(id,))
  for table in ['events','subtasks']:
   for x in rows(table):
    if x.get('task_id')==id:c.execute(f'DELETE FROM {table} WHERE id=?',(x['id'],))
 app.state.replan()
 return {'ok':True}

def validate_links(ids):
 existing={x['id'] for x in rows('materials')}
 if any(id not in existing for id in ids): raise HTTPException(400,'연결할 학습자료를 찾을 수 없습니다.')

from .planning import install
install(app,db,rows,save)

from .workspace import install_workspace
install_workspace(app,db,rows,save,UPLOAD,Task)

def validate_dependencies(id,dependencies):
 graph={x['id']:x.get('prerequisites',[]) for x in rows('tasks')}
 if id:graph[id]=dependencies
 for dep in dependencies:
  if dep not in graph:raise HTTPException(400,'선행 과제가 없습니다.')
 def visit(n,path):
  if n in path:raise HTTPException(400,'순환 선행 관계입니다.')
  for d in graph.get(n,[]):visit(d,path|{n})
 if id:visit(id,set())

from .auth import install_auth
install_auth(app,db)
from .notifications import install_notifications
install_notifications(app,db,rows,save)
