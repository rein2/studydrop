import httpx,subprocess,os
os.environ.setdefault('BACKEND_PORT','8002')
c=httpx.Client(base_url='http://127.0.0.1:3000',timeout=30,headers={'X-StudyDrop-Request':'1'})
import getpass
r=c.post('/api/auth/login',json={'username':input('Owner username: '),'password':getpass.getpass('Owner password: ')})
r.raise_for_status()
assert c.get('/').status_code==200
assert c.get('/api/health').json()['status']=='ok'
r=c.post('/api/materials',files={'file':('docker-persistence.txt',b'Docker volume persistence check')});r.raise_for_status();m=r.json()
t=c.post('/api/tasks',json={'title':'Docker persistence test','due':'2026-12-10','materials':[m['id']]}).json()
subprocess.run(['docker','compose','up','-d','--force-recreate','--wait'],check=True)
assert any(x['id']==m['id'] for x in c.get('/api/materials').json())
assert c.get('/api/materials/'+m['id']+'/file').content==b'Docker volume persistence check'
assert any(x['id']==t['id'] for x in c.get('/api/tasks').json())
c.delete('/api/tasks/'+t['id']).raise_for_status();c.delete('/api/materials/'+m['id']).raise_for_status()
print('PASS: frontend, API proxy, database, file and task persistence across container recreation')
subprocess.run(['docker','compose','exec','-T','backend','python','-m','unittest','backend.test_extended'],check=True)
