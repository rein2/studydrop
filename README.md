# StudyDrop — 웹 전용 서비스

사용자는 **HTTPS 웹사이트 접속 → 개인 계정 로그인**만으로 이용합니다. 사용자 기기에 Python·Node.js·Docker 또는 앱을 설치하지 않습니다.

실제 클라우드 운영 절차와 계정/도메인/환경변수 준비는 [DEPLOYMENT.md](DEPLOYMENT.md)를 확인하세요. `compose.cloud.yml`은 상시 실행 Linux 클라우드 서버용입니다. 아직 공용 도메인 배포를 수행한 것은 아닙니다.

> 아래 개발 명령은 개발자/서버 관리자용입니다. 로컬 구성도 인증을 요구하며 ADMIN_PASSWORD_HASH를 설정하지 않으면 로그인할 수 없습니다.

# StudyDrop

대학생을 위한 개인 학습자료·과제·일정 관리 서비스입니다. React/TypeScript 프론트엔드와 FastAPI 백엔드가 REST API로 연결되며, SQLite와 업로드 원본은 Docker 볼륨에 보관합니다.

## 개발자용 로컬 실행
Docker Desktop Linux 엔진을 실행하고 프로젝트 루트에서:
```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# 기존 로컬 서버가 8000을 사용 중인 경우
$env:BACKEND_PORT="8002"
docker compose up --build -d --wait
```
- 서비스: http://localhost:3000
- API 명세: http://localhost:8002/docs (기본 BACKEND_PORT는 8000)
- 상태: `docker compose ps`
- 로그: `docker compose logs --tail 100`
- 종료: `docker compose down`
- 코드 변경: `docker compose up --build -d --wait`

`study_data`, `study_uploads` named volume을 사용합니다. 실제 이름에는 Compose 프로젝트 접두사가 붙습니다. `down`은 데이터를 유지하지만 `down -v`는 볼륨까지 삭제합니다. 로컬 data/uploads 디렉터리와 Docker 저장소는 별도입니다.

## 주요 기능
- PDF·TXT·PNG·JPG 업로드(20MB), 텍스트·링크 저장, 원본 미리보기, 검색·즐겨찾기·편집·삭제
- 자료 및 과제의 테이블·리스트·갤러리·보드·캘린더 뷰, 인라인 제목 편집과 항목 메뉴
- Lucide 아이콘, 접이식 사이드바, 브레드크럼, 라이트/다크 모드, 반응형 화면
- 과제 설명·기한·유형·중요도·난이도·소요 시간·진행률·자료·첨부·선행 과제·팀 여부 입력
- AI 안내문 추출 → 불확실한 정보 확인 → 사용자가 저장
- AI 하위 작업 제안 → 사용자 승인 → 의존 관계와 예상 시간을 포함하여 저장
- 과제/하위 작업 진행률, 일정 블록 완료, 과제별 진행률 집계
- 일/주/월 캘린더, 시간 블록 이동·크기 조절, 잠금, 완료, 과제 기한 표시
- 요일별 학습 시간대, 일일 한도, 휴식, 마감 여유 시간, 반복 고정 일정
- 자동 재조정 선택, 미리보기/적용, 변경 전후 이력과 이전 일정 복구
- 전체 검색(자료·과제·일정), 오늘 일정·학습 시간·완료율·지연 작업 표시
- AI 어시스턴트: 실제 데이터 조회, 자료 기반 답변, 일정/과제 변경 제안과 확인
- API 연결 확인, 토큰 사용량, 선택적 비용 추정
- ZIP 백업 다운로드 및 기존 데이터를 보존하는 병합 복원

## OpenAI 설정
`.env`에 OPENAI_API_KEY를 설정하고 OPENAI_MODEL로 모델을 선택합니다(기본 gpt-4o-mini). Responses API 및 이미지/PDF 입력·Structured Outputs를 지원하는 모델을 지정하세요. 변경 후:
```powershell
docker compose up -d --force-recreate backend
```
키는 서버 환경변수에만 존재하며 프론트엔드/이미지에 포함하지 않습니다. 키가 없으면 AI 기능은 503으로 명확히 거절합니다. 자료·과제·일정 기능은 계속 동작합니다. 이전 샘플의 demo 표시는 유지하지만 새 데모 분석을 생성하지 않습니다.

공식 openai Python SDK의 Responses API를 사용합니다. Pydantic 구조화 응답 검증, 동일 요청 캐시, 진행 중 중복 분석 차단, 타임아웃, 제한된 재시도, 인증/Rate Limit 오류 처리를 적용합니다. 이미지와 PDF 원본이 API에 전송되므로 민감한 자료의 분석 여부를 사용자가 결정해야 합니다. 링크는 URL만 저장하고 웹 본문은 자동 수집하지 않습니다.

비용은 모델별 단가를 하드코딩하지 않습니다. OPENAI_INPUT_USD_PER_MILLION 및 OPENAI_OUTPUT_USD_PER_MILLION에 해당 모델 단가를 입력하면 구조화 분석의 추정 비용을 기록합니다. 미설정 또는 어시스턴트 도구 호출 비용은 미산정으로 표시하며 실제 청구 비용은 OpenAI 사용 내역에서 확인하세요.

## 어시스턴트 안전 흐름
Responses Function Calling으로 허용된 도구만 호출합니다. read_workspace/read_material은 읽기 전용입니다. 일정 재배치·개인 일정 추가·과제 초안·기한/중요도/작업량 변경·일일 한도 변경·자료 분석 저장은 proposals에 대기 상태로 저장합니다. 사용자가 확인하면 적용하고, 중복 승인이나 제안 이후 데이터가 바뀐 경우 거절합니다. 업로드 문서의 지시문은 데이터로 취급하도록 시스템 지침을 분리했습니다. 임의 코드/SQL 실행 도구는 없습니다.

## 일정 알고리즘
서울 시간(Asia/Seoul)을 기준으로 수행 가능한 시간 블록을 계산합니다. 우선순위는 `(남은 예상 작업 분 + 1000) / 마감까지 시간 + 중요도 가중치 + 난이도`로 계산하며, 선행 작업이 배치/완료되어야 후속 작업을 배치합니다. 과제에 하위 작업이 있으면 하위 작업을 배치 단위로 사용합니다.

수동·잠금·완료·과거 일정은 보존합니다. 미래 자동 일정만 다시 계산하며 충돌·휴식·학습 가능 시간·일일 한도·마감 여유를 검사합니다. 부족한 시간과 조정 안내를 반환합니다. 탐욕적 휴리스틱이므로 전역 최적해나 모든 가능한 배치의 발견을 보장하지는 않습니다. 탐색 범위는 최대 366일입니다.

자동 재조정을 켜면 과제/설정/일정/하위 작업 변경 후 재계산합니다. 서버가 실행 중일 때 60초 주기로 지연된 미완료 일정을 다시 검토합니다. 이미 지난 기록은 보존합니다. 캘린더에서 직접 이동한 블록은 수동 일정으로 전환하여 다음 재배치에서 보호합니다. 잠금된 시간은 먼저 잠금을 해제해야 수정할 수 있습니다. 복구가 현재 보호 일정과 충돌하면 저장하지 않습니다.

## 데이터 구조
기존 자료와 과제를 삭제하지 않는 테이블 추가 방식의 마이그레이션입니다. 기본 구조는 ID 기본키 + JSON 본문입니다.
- materials: 메타데이터·원본 파일명·AI 결과
- tasks: 과제·자료 ID·첨부 ID·선행 과제 ID
- preferences: 학습 시간대·요일·한도·자동 재조정
- events: 수동/자동 블록·잠금·완료·과제/하위 작업 연결
- subtasks: AI 분해 작업·시간·선행 작업·진행률
- ai_results: 모델/입력/스키마 해시별 분석 캐시
- schedule_history: 변경 전 일정과 변경 후 결과
- conversations: 대화 기록
- api_usage: 토큰 및 비용 추정 기록
- proposals: 실행 전 확인 요청과 적용 상태

subjects/dependencies/availability는 이전 마이그레이션의 확장용 테이블입니다. 현재 과목명과 의존 관계·시간대는 각 본문에 저장하며 별도 테이블을 진실의 원천으로 사용하지 않습니다. SQLite 외래키 대신 API에서 연결/순환 관계를 검증합니다.

## 백업과 복원
설정 → 백업 ZIP 다운로드에 메타데이터와 업로드 파일을 함께 담습니다. 키는 포함하지 않습니다. 복원은 100MB 이하 ZIP을 받으며 압축 해제 크기·형식·파일 경로를 검증합니다. 기존 동일 ID는 유지하고 없는 레코드/원본만 추가합니다. 복원된 AI 제안은 자동 실행되지 않습니다. 완전 덮어쓰기 복구가 아니라 비파괴 병합 방식입니다.

## 개발 및 테스트
```powershell
python -m venv .venv
./.venv/Scripts/python -m pip install -r backend/requirements.txt
./.venv/Scripts/python -m uvicorn backend.main:app --reload
```
별도 터미널:
```powershell
cd frontend
npm ci
npm run dev
```
Vite 기본 API 대상은 8000이며 BACKEND_URL 환경변수로 변경합니다.
```powershell
npm run build --prefix frontend
./.venv/Scripts/python -m unittest backend.test_extended backend.test_planning backend.test_workspace
# 컨테이너 내부
docker compose exec backend python -m unittest backend.test_extended backend.test_planning backend.test_workspace
```

## 검증 범위
2026-12-04 로컬 테스트 19개 통과 및 프론트엔드 빌드 성공. CRUD, 파일 검증, AI 키 부재/응답 실패, 장기·단기 배치, 부족 시간, 의존/순환 관계, 완료 제외, 잠금/과거 보존, 반복 일정 충돌, 자동 재조정, 백업 복원, 승인 전 무변경/중복 및 오래된 승인 거절, 이력 복구를 검증했습니다.
브라우저에서 캘린더 렌더링·일정 등록 및 상세 시간 수정·뷰 전환·키 없는 어시스턴트 오류를 확인했습니다. 실제 유료 OpenAI 호출은 하지 않았으며 Function Calling과 잘못된 응답 경로는 모의 응답으로 검증했습니다. 실제 모델의 추출 품질·시간 추정 정확도는 키를 설정하여 별도 검증해야 합니다.

## 참고
- [Responses Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [Function Calling](https://developers.openai.com/api/docs/guides/function-calling)
- [Notion 데이터베이스 뷰](https://www.notion.com/help/views-filters-and-sorts)
- [FullCalendar React](https://fullcalendar.io/docs/react)
