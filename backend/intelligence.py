"""ChatGPT subscription only. No paid API fallback."""
import os, json, hashlib, asyncio, base64, uuid
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from fastapi import HTTPException


class Analysis(BaseModel):
 title:str
 summary:str
 subject:str
 tags:list[str]
 questions:list[str]

locks={}
async def structured(content, schema, db):
 from .subscription import generate,status
 if not status()['ai_enabled']:raise HTTPException(503,'ChatGPT 구독 로그인이 필요합니다.')
 digest=hashlib.sha256(json.dumps(['codex_subscription',os.getenv('CODEX_MODEL',''),schema.model_json_schema(),content],sort_keys=True).encode()).hexdigest()
 lock=locks.setdefault(digest,asyncio.Lock())
 if lock.locked():raise HTTPException(409,'동일한 AI 요청이 진행 중입니다.')
 async with lock:
  with db() as c:found=c.execute('SELECT body FROM ai_results WHERE id=?',(digest,)).fetchone()
  if found:return schema.model_validate_json(found['body']).model_dump()
  result=await generate(content,schema)
  with db() as c:c.execute('INSERT OR REPLACE INTO ai_results VALUES (?,?)',(digest,json.dumps(result)))
  return result

async def analyze_material(r,uploads,db):
 from .subscription import material_parts
 return await structured(material_parts(r,uploads,'제목, 요약, 과목, 키워드, 예상 시험 문제를 분석하세요. URL 본문은 제공되지 않았습니다.'),Analysis,db)
