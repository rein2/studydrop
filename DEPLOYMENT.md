# 운영 방식 변경: ChatGPT 구독 전용

현재 AI 실행 방식은 API 키가 아닌 서버 Codex의 ChatGPT 로그인입니다. API 키 설정 및 API 크레딧 안내는 이전 운영 기록입니다. 현재 설정·로그인·제약은 [SUBSCRIPTION.md](SUBSCRIPTION.md)를 따르세요.

# StudyDrop 웹 전용 클라우드 운영

## 최종 사용자
사용자는 PC·모바일 브라우저에서 `https://설정한도메인`을 열고 개인 계정으로 로그인합니다. Python, Node.js, Docker, 별도 앱 설치는 필요하지 않습니다. 서비스 운영 컴퓨터는 개인 PC가 아니라 상시 실행되는 클라우드 Linux 서버입니다.

## 실제 배포 전에 준비할 항목
1. 클라우드 계정 및 상시 실행 Linux VM: AWS Lightsail/EC2, GCP, Azure 또는 일반 VPS 등 Docker Compose를 실행할 수 있는 서버.
2. 서버 접속용 SSH 키 및 서버 공인 IP. 서버의 80/TCP, 443/TCP를 인터넷에 공개하고 관리용 SSH는 관리자 IP로 제한합니다. 8000/3000은 외부 공개하지 않습니다.
3. 도메인과 DNS 관리 권한. 예: `study.example.com`의 A 레코드를 서버 IPv4로 지정합니다. IPv6를 운영하지 않으면 잘못된 AAAA 레코드는 두지 않습니다.
4. 인증서 운영 이메일 `ACME_EMAIL`.
5. 개인 로그인 아이디와 비밀번호(서버에서 해시 생성).
6. Codex 사용이 가능한 본인 ChatGPT 구독 계정. 서버에서 기기 코드 로그인으로 연결합니다. API 키는 필요하지 않습니다.

현재 개인 서버는 studydrop-jaewon.duckdns.org로 운영 중입니다. 아래 절차는 새 서버 배포 시 참고합니다. API 결제는 사용하지 않습니다.

## 서버 배포 순서
이 절의 모든 명령은 **클라우드 서버의 SSH 터미널**에서 실행합니다. 사용자 기기에 개발 도구를 설치하는 절차가 아닙니다.

### 1. 서버 준비 및 소스 업로드
- 서버에 Docker Engine과 Compose 플러그인을 설치합니다([공식 설치 문서](https://docs.docker.com/engine/install/)).
- Docker 서비스가 서버 부팅 시 자동 시작하도록 설정합니다.
- 프로젝트를 `/opt/studydrop` 등에 업로드합니다. `.env`, `.venv`, `node_modules`, 로컬 data/uploads를 무심코 업로드하지 마세요. 기존 데이터는 웹 백업 ZIP으로 이전합니다.

```sh
cd /opt/studydrop
cp deploy/cloud.env.example .env
chmod 600 .env
docker build -f backend/Dockerfile -t studydrop-admin .
docker run --rm -it studydrop-admin python -m backend.configure_owner
```

마지막 명령은 비밀번호를 숨겨 입력받고 `ADMIN_PASSWORD_HASH=pbkdf2:...` 한 줄을 출력합니다. 평문 비밀번호 대신 그 해시를 `.env`에 넣으세요. 회원가입이나 기본 비밀번호는 없습니다. 아이디/비밀번호 해시가 미설정이면 자료 API는 공개되지 않고 로그인도 차단됩니다.

### 2. 환경변수 작성
서버의 `.env`를 편집합니다. 키·비밀번호는 채팅이나 Git에 넣지 않습니다.

```dotenv
DOMAIN=study.your-domain.com
ACME_EMAIL=your-email@example.com
ADMIN_USERNAME=owner
ADMIN_PASSWORD_HASH=서버에서_생성한_해시
CODEX_MODEL=

```

DOMAIN에는 `https://`나 경로를 넣지 않습니다. Cloud Compose가 PUBLIC_ORIGIN을 `https://${DOMAIN}`으로 설정합니다. 구독 로그인은 실행 후 SUBSCRIPTION.md 절차를 따릅니다. CODEX_MODEL은 선택 사항입니다.

### 3. 실행
```sh
docker compose --env-file .env -f compose.cloud.yml config --quiet
docker compose --env-file .env -f compose.cloud.yml up --build -d --wait
docker compose -f compose.cloud.yml ps
docker compose -f compose.cloud.yml logs --tail 100 gateway backend
```

DNS가 올바르고 80/443이 연결되어 있으면 Caddy가 인증서를 발급·갱신하고 HTTP를 HTTPS로 리디렉션합니다. `https://설정한도메인`에 접속해 로그인하세요. Compose의 healthy는 내부 API 동작을 뜻하며 공용 DNS·인증서·외부 방화벽까지 보장하지는 않습니다.

### 4. 배포 후 확인
- 다른 네트워크의 PC와 휴대폰에서 HTTPS 접속 및 로그인.
- 로그인 전 자료/과제/원본/백업 URL 접근이 401인지 확인.
- PC에서 자료 등록 후 휴대폰에서 같은 데이터 확인(자료·과제는 최대 30초, 일정은 최대 60초 주기 갱신).
- 로그인 후 파일 업로드, 구독 연결 확인, 실제 분석 실행.
- 일정 설정에서 자동 재조정 활성화 → 브라우저를 닫고 과제 기한/미완료 일정 처리 확인.
- 서버 재부팅 후 컨테이너와 자료가 복구되는지 확인.
- 설정에서 백업 다운로드 및 별도 테스트 저장소에서 복원 확인.

## 구조
```text
PC/모바일 브라우저 (설치 없음)
    └─ HTTPS :443 → Caddy (인증서 자동 갱신)
                       └─ Nginx + React
                             └─ /api → FastAPI (개인 세션 인증)
                                         ├─ SQLite 영구 볼륨
                                         ├─ 업로드 영구 볼륨
                                         ├─ 60초 서버 일정/알림 작업
                                         └─ ChatGPT 인증 Codex CLI
```

클라우드 Compose는 백엔드·프론트엔드 포트를 호스트에 바인딩하지 않습니다. 게이트웨이만 80/443을 공개합니다. SQLite를 사용하는 개인 서비스이므로 백엔드는 **단일 인스턴스/단일 worker**로 운영합니다. 무료 슬립형 호스팅, scale-to-zero, 서버리스 함수 배포는 상시 스케줄러에 적합하지 않습니다.

## 인증과 세션
- 단일 계정, 회원가입 없음. PBKDF2-SHA256 600,000회 + 무작위 salt.
- 7일 만료의 서버 저장 세션. 쿠키는 HttpOnly·Secure·SameSite=Strict.
- 로그인 실패 5회 후 10분 제한. 로그인/변경 요청에 동일 출처 및 전용 헤더 검사.
- 로그아웃하면 해당 세션이 폐기됩니다. 비밀번호 해시를 변경하고 컨테이너를 재생성하면 기존 세션도 무효화됩니다.
- `/api/health`는 비밀 정보 없는 정상 여부만 공개. 자료·파일·백업·문서 API는 인증 필요.
- 세션과 비밀번호는 백업 ZIP에 포함하지 않습니다.

## 기기 간 동기화와 알림
모든 실제 데이터는 서버에 저장하며 어느 기기에서든 같은 개인 계정으로 접근합니다. 브라우저는 주기적으로 서버 데이터를 갱신합니다. 입력 중인 편집 폼은 자동 덮어쓰지 않습니다. 동시 편집 시 나중에 저장한 내용이 반영되는 개인용 방식이며 공동 편집 CRDT는 아닙니다.
알림은 사이트 상단 벨 아이콘의 알림 센터에서 확인합니다. 기한 임박·지연 작업은 서버가 60초 주기로 생성하고 읽음 상태도 서버에 저장합니다. 브라우저 권한 요청, Web Push, OS 알림, 오프라인 모드는 사용하지 않습니다.

## 서버 유지보수와 데이터 보존
```sh
# 업데이트: 먼저 웹 설정에서 백업 다운로드
docker compose -f compose.cloud.yml up --build -d --wait
# 컨테이너만 중지 (볼륨 유지)
docker compose -f compose.cloud.yml down
# 회귀 테스트 (임시 DB 사용)
docker compose -f compose.cloud.yml exec backend python -m unittest backend.test_extended backend.test_planning backend.test_workspace backend.test_auth
```
`down -v`는 영구 데이터를 삭제하므로 사용하지 않습니다. VM 디스크 스냅샷 및 정기 백업을 클라우드에서 별도로 설정하세요. Caddy의 인증서 볼륨도 유지합니다. 기존 로컬 Compose와 클라우드 Compose는 이름과 볼륨이 다르며 자동 데이터 이전은 없습니다. 백업 ZIP을 다운로드해 새 사이트 로그인 후 병합 복원하세요.

## 금지된 설치형 기능 점검
PWA, Web App Manifest, Service Worker, 홈 화면 설치 유도, 네이티브/데스크톱 앱, 오프라인 캐시, Web Push를 사용하지 않습니다. 백업 ZIP 안의 `manifest.json`은 백업 데이터 목록이며 Web App Manifest가 아닙니다. Dockerfile과 서버 관리 CLI는 서버 운영 도구입니다.

## 현재 검증 한계
로컬 컨테이너 빌드·인증·기본 기능과 설정 파일 검증은 수행합니다. 실제 클라우드 계정·공인 도메인 연결과 인증서 발급은 운영자 환경변수가 준비된 후 서버에서 실행해야 합니다. 로컬 `localhost` 주소는 개인 PC가 꺼지면 접속할 수 없으며 최종 외부 서비스 주소가 아닙니다.
