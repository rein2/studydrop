# StudyDrop

대학생의 학습자료·과제·일정을 한곳에서 관리하는 개인용 웹 서비스입니다. 브라우저에서 로그인해 사용하며 PC·모바일에 별도 프로그램을 설치하지 않습니다.

현재 서비스 주소: https://studydrop-jaewon.duckdns.org

## 주요 기능
- PDF·TXT·PNG·JPG 업로드, 텍스트·URL 저장, 검색·분류·즐겨찾기·원본 미리보기
- AI 제목·요약·태그·예상 문제, 과제 요구사항 추출 및 하위 작업 제안
- 학습 가능 시간·기한·선행 작업을 반영한 일정 생성과 서버 자동 재조정
- 캘린더, 일정 잠금·완료 처리, 변경 이력 복원
- AI 어시스턴트의 변경 제안 확인 후 적용
- 단일 사용자 로그인, 웹 알림 센터, 데이터 백업·병합 복원
- 반응형 한국어 UI, 테이블·리스트·갤러리·보드·캘린더 보기

## AI: ChatGPT 구독 전용
유료 OpenAI API 호출과 Python SDK를 제거했습니다. 서버의 공식 Codex CLI가 본인 ChatGPT 계정으로 로그인해 실행됩니다. 해당 계정의 Codex 이용 권한과 사용 한도가 적용되며 API로 자동 전환하지 않습니다. 로그인하지 않았거나 구독 한도를 소진해도 자료·과제·일정 기본 기능은 유지됩니다.

설치·로그인·지원 범위: [SUBSCRIPTION.md](SUBSCRIPTION.md).

## 시스템 구조와 기술
브라우저 → HTTPS Caddy → Nginx/React → FastAPI → SQLite·업로드 볼륨

AI 요청: FastAPI → Codex CLI → ChatGPT 인증 → JSON 스키마 검증 → 저장 또는 확인 제안

- React, TypeScript, Vite, Tailwind CSS, FullCalendar
- Python, FastAPI, SQLite, PyMuPDF, Pillow
- Codex CLI 0.175.0, Docker Compose, Nginx, Caddy
- 서버 작업은 60초 주기로 실행되며 브라우저 접속 여부와 독립적입니다.

## 클라우드 운영
실제 사용자는 웹 주소만 열면 됩니다. 아래 명령은 관리자용 서버 SSH 터미널에서만 실행합니다.

```sh
cd ~/studydrop
sudo docker compose --env-file .env -f compose.cloud.yml up --build -d --wait
sudo docker compose -f compose.cloud.yml exec backend codex login --device-auth
```

서버·DNS·HTTPS·백업: [DEPLOYMENT.md](DEPLOYMENT.md).

`.env`에는 DOMAIN, ACME_EMAIL, ADMIN_USERNAME, ADMIN_PASSWORD_HASH를 설정합니다. 선택적으로 CODEX_MODEL을 지정할 수 있으며 API 키는 설정하지 않습니다. 비밀번호 해시는 관리자 CLI로 생성하거나 `python3 deploy/setup_server.py`를 사용합니다.

인증 정보는 별도 `codex_auth` 볼륨에 유지합니다. 데이터와 업로드는 각각 별도 영구 볼륨에 보관합니다. `docker compose down -v`는 볼륨을 삭제하므로 사용하지 마세요.

## 개발용 로컬 실행
개발자만 Python/Node.js 또는 Docker가 필요합니다. 실제 사용자는 필요하지 않습니다.

```sh
cp .env.example .env
# ADMIN_PASSWORD_HASH 설정 후
 docker compose up --build -d
```

로컬 주소는 http://localhost:3000 입니다. 로컬 개발용 로그인은 다음과 같습니다.

```sh
docker compose exec backend codex login --device-auth
```

## 검증
```sh
python -m unittest backend.test_api backend.test_extended backend.test_workspace backend.test_auth backend.test_planning backend.test_subscription
cd frontend
npm ci
npm run build
```

30개 테스트에는 인증, CRUD·백업, 스케줄링, AI 실패 시 보존, API 키를 무시하는 구독 실행기, 구독 한도 오류가 포함됩니다. 실제 구독 응답은 서버에서 본인 로그인을 완료한 뒤 설정의 구독 연결 확인으로 검증해야 합니다.

## 제한 및 데이터 관리
- 개인용 단일 백엔드 인스턴스이며 다중 사용자 서비스가 아닙니다.
- 자료·과제는 주기적으로 새로 조회합니다. 공동 편집 충돌 병합은 지원하지 않습니다.
- PWA, Service Worker, 오프라인 모드, 앱 설치 유도, Web Push를 사용하지 않습니다.
- 긴 문서와 이미지 분석 범위, 어시스턴트 문맥 제한은 SUBSCRIPTION.md를 확인하세요.
- `.env`, 실제 업로드, 데이터베이스, SSH 키, Codex 인증 파일은 Git과 배포 이미지에 포함하지 않습니다.

## 내부 화면 접근 보호
프로덕션 Nginx는 로그인 페이지(`/login.html`, `/login.js`, `/login.css`)만 공개합니다. 내부 HTML과 `/assets/`의 JS·CSS는 `auth_request`로 서버 세션을 검증한 뒤 전달합니다. 비로그인 페이지 요청은 로그인 페이지로 이동하고 앱 파일 요청은 401로 거절합니다. `/api/auth/session`의 브라우저 응답을 변조해도 Nginx의 서버 간 검증에는 영향을 주지 않습니다. HTML과 자산은 `Cache-Control: no-store, private`로 응답합니다.

Vite 개발 서버는 개발용입니다. 외부 운영에는 반드시 Nginx가 포함된 Docker Compose 구성을 사용하세요.

빌드 후 실제 Nginx 인증 통합 테스트(별도 임시 컨테이너, 운영 볼륨 미사용):
```sh
sudo python3 deploy/test_web_auth.py
```
