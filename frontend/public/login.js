// This public page contains no internal application imports or authorization state.
const form = document.querySelector('#login');
const button = form.querySelector('button');
const error = document.querySelector('#error');
form.addEventListener('submit', async event => {
  event.preventDefault();
  button.disabled = true;
  button.textContent = '로그인 중…';
  error.hidden = true;
  const fields = new FormData(form);
  try {
    const response = await fetch('/api/auth/login', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-StudyDrop-Request': '1'},
      body: JSON.stringify({username: fields.get('username'), password: fields.get('password')}),
      cache: 'no-store',
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : '로그인에 실패했습니다. 다시 시도하세요.');
    }
    // A full navigation is mandatory: the server, not this response, permits the app HTML.
    window.location.replace('/');
  } catch (reason) {
    error.textContent = reason instanceof Error ? reason.message : '서버에 연결할 수 없습니다.';
    error.hidden = false;
  } finally {
    button.disabled = false;
    button.textContent = '로그인';
  }
});
