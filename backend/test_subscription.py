import asyncio,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,AsyncMock
from fastapi import HTTPException
from backend.subscription import status,generate,strict_schema
from backend.intelligence import Analysis

class Subscription(unittest.IsolatedAsyncioTestCase):
 def test_api_key_is_not_subscription(self):
  with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'STUDYDROP_CODEX_HOME':directory,'OPENAI_API_KEY':'test-paid-key'}),patch('shutil.which',return_value='/bin/codex'):
   self.assertFalse(status()['ai_enabled'])
   Path(directory,'auth.json').write_text(json.dumps({'OPENAI_API_KEY':'test-key'}))
   self.assertFalse(status()['ai_enabled'])
   Path(directory,'auth.json').write_text(json.dumps({'tokens':{'access_token':'test-subscription'}}))
   self.assertTrue(status()['ai_enabled'])
 def test_strict_schema(self):
  schema=strict_schema(Analysis.model_json_schema())
  self.assertFalse(schema['additionalProperties'])
  self.assertEqual(set(schema['required']),set(schema['properties']))
 async def test_cli_environment_and_result(self):
  sample={'title':'테스트','summary':'요약','subject':'과학','tags':['태그'],'questions':['문제']}
  async def launch(*args,**kwargs):
   self.assertNotIn('OPENAI_API_KEY',kwargs['env'])
   self.assertNotIn('CODEX_API_KEY',kwargs['env'])
   self.assertNotIn('ADMIN_PASSWORD_HASH',kwargs['env'])
   self.assertIn('forced_login_method="chatgpt"',args)
   self.assertIn('features.shell_tool=false',args)
   Path(args[args.index('--output-last-message')+1]).write_text(json.dumps(sample))
   process=AsyncMock();process.returncode=0;process.communicate.return_value=(b'',b'')
   return process
  with patch('backend.subscription.status',return_value={'ai_enabled':True}),patch('asyncio.create_subprocess_exec',side_effect=launch),patch.dict(os.environ,{'OPENAI_API_KEY':'never-forward','CODEX_API_KEY':'never-forward','ADMIN_PASSWORD_HASH':'never-forward'}):
   result=await generate([{'type':'input_text','text':'테스트'}],Analysis)
   self.assertEqual(result,sample)
 async def test_limit_has_no_fallback(self):
  process=AsyncMock();process.returncode=1;process.communicate.return_value=(b'',b'usage limit reached')
  with patch('backend.subscription.status',return_value={'ai_enabled':True}),patch('asyncio.create_subprocess_exec',return_value=process) as launch:
   with self.assertRaises(HTTPException) as error:await generate([{'type':'input_text','text':'test'}],Analysis)
   self.assertEqual(error.exception.status_code,429);self.assertEqual(launch.call_count,1)
 async def test_malformed_response_is_not_saved(self):
  process=AsyncMock();process.returncode=0;process.communicate.return_value=(b'not json',b'')
  with patch('backend.subscription.status',return_value={'ai_enabled':True}),patch('asyncio.create_subprocess_exec',return_value=process):
   with self.assertRaises(HTTPException) as error:await generate([{'type':'input_text','text':'test'}],Analysis)
   self.assertEqual(error.exception.status_code,502)
