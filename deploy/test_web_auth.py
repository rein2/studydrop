"""Isolated real-Nginx test. Run on Docker host after building cloud images.
Creates disposable containers without production volumes or credentials.
"""
import hashlib, http.cookiejar, json, re, secrets, subprocess, time
import urllib.request, urllib.error

name = 'studydrop-auth-test-' + secrets.token_hex(4)
network, backend, frontend = name, name + '-backend', name + '-frontend'
def docker(*args):
    return subprocess.check_output(['docker', *args], text=True).strip()
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPCookieProcessor(jar))
base = ''
def request(path, payload=None, headers=None):
    req = urllib.request.Request(base + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Content-Type': 'application/json', 'X-StudyDrop-Request': '1', **(headers or {})})
    try: response = client.open(req, timeout=5)
    except urllib.error.HTTPError as error: response = error
    return response.status, response.headers, response.read().decode()
try:
    docker('network', 'create', network)
    salt = secrets.token_hex(16)
    password = 'test-only-' + secrets.token_hex(16)
    hashed = 'pbkdf2:600000:' + salt + ':' + hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 600000).hex()
    docker('run', '-d', '--name', backend, '--network', network, '--network-alias', 'backend',
           '-e', 'ADMIN_USERNAME=test-owner', '-e', 'ADMIN_PASSWORD_HASH=' + hashed,
           '-e', 'COOKIE_SECURE=false', 'studydrop-cloud-backend')
    docker('run', '-d', '--name', frontend, '--network', network, '-p', '127.0.0.1::80', 'studydrop-cloud-frontend')
    port = json.loads(docker('inspect', frontend))[0]['NetworkSettings']['Ports']['80/tcp'][0]['HostPort']
    base = 'http://127.0.0.1:' + port
    for _ in range(30):
        try:
            if request('/api/health')[0] == 200: break
        except OSError: pass
        time.sleep(1)
    else: raise AssertionError('Test backend did not start')
    for path in ['/', '/index.html', '/calendar', '/?authenticated=true&username=admin']:
        code, headers, body = request(path)
        assert code == 302 and headers['Location'].endswith('/login.html'), (path, code)
        assert '/assets/' not in body
    assert request('/login.html')[0] == 200
    assert '/assets/' not in request('/login.html')[2]
    assert request('/login.js')[0] == 200
    assert request('/_session_check')[0] == 404
    assert request('/assets/guessed.js')[0] == 401
    # Public session-description changes cannot influence the server-side auth subrequest.
    fake = {'Cookie': 'studydrop_session=admin; authenticated=true; username=admin', 'X-Username': 'admin'}
    assert request('/', headers=fake)[0] == 302
    assert request('/assets/guessed.js', headers=fake)[0] == 401
    assert request('/api/materials', headers=fake)[0] == 401
    assert request('/api/auth/login', {'username': 'test-owner', 'password': password})[0] == 200
    code, headers, body = request('/')
    assert code == 200 and 'no-store' in headers['Cache-Control']
    assets = re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', body)
    assert assets
    for asset in assets:
        code, headers, _ = request(asset)
        assert code == 200 and 'no-store' in headers['Cache-Control'], asset
    assert request('/api/materials')[0] == 200
    assert request('/api/auth/logout', {})[0] == 200
    assert request('/')[0] == 302
    for asset in assets: assert request(asset)[0] == 401, asset
    assert request('/api/materials')[0] == 401
    print('PASS: anonymous/forged claims blocked; valid login grants HTML/assets; logout revokes both.')
finally:
    for container in (frontend, backend):
        subprocess.run(['docker', 'rm', '-f', container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(['docker', 'network', 'rm', network], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
