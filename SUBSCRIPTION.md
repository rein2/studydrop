# ChatGPT 구독 연동

StudyDrop은 유료 OpenAI API 키 대신 서버의 공식 Codex CLI 0.175.0을 실행합니다. ChatGPT 계정 인증을 사용하며 해당 계정의 Codex 사용 가능 여부와 한도가 적용됩니다. 무제한 사용을 뜻하지 않습니다. API 키 대체 경로는 없습니다.

## 서버에서 한 번 로그인

AWS Lightsail 브라우저 SSH 터미널에서 실행합니다.

```sh
cd ~/studydrop
sudo docker compose -f compose.cloud.yml exec backend codex login --device-auth
```

표시되는 공식 로그인 주소를 브라우저에서 열고 일회용 코드를 입력해 본인 구독 계정으로 승인합니다. 기기 코드 로그인이 비활성화된 계정은 ChatGPT 보안 설정에서 활성화해야 합니다. 계정·조직 정책에 따라 이 방식이 제한될 수 있습니다. 로그인 자체는 사용자가 직접 완료해야 하며 비밀번호나 토큰을 StudyDrop 입력창이나 채팅에 넣지 않습니다.

```sh
sudo docker compose -f compose.cloud.yml exec backend codex login status
```

로그인 후 StudyDrop 설정의 **구독 연결 확인**을 눌러 실제 요청이 성공하는지 확인합니다. 로그인 상태만으로 실제 모델 사용 가능 여부까지 보장하지 않습니다. 이 확인 요청도 구독 사용량에 포함될 수 있습니다.

## 구성

- 서버 FastAPI → `codex exec` → ChatGPT 인증 → JSON 결과 검증 → SQLite 저장
- 분석, 과제 요구사항 추출, 하위 작업 생성, 어시스턴트가 같은 실행기를 사용합니다.
- AI의 변경 제안은 기존 확인 절차를 거쳐 적용합니다. 일정 스케줄러는 AI 없이도 서버에서 계속 작동합니다.
- 인증은 `codex_auth` Docker 볼륨에 저장됩니다. 일반 데이터 백업 ZIP과 Git에는 포함하지 않습니다. 컨테이너를 다시 만들어도 로그인은 유지되지만 만료·철회되면 재로그인이 필요합니다.
- 각 요청은 임시 작업 디렉터리, 읽기 전용 샌드박스, 명령 실행·패치·웹검색 비활성화, 애플리케이션 비밀 환경변수 제외로 실행합니다.
- 한 번에 하나의 AI 요청을 처리합니다. 요청별 180초 제한이 있고 실패·한도 초과 시 유료 API로 전환하지 않습니다.
- PDF 본문은 최대 60,000자, 이미지 미리보기는 앞 6쪽까지 전달합니다. 긴 문서는 나누어 업로드하세요. URL 주소만 등록한 자료의 외부 본문은 수집하지 않습니다.
- 어시스턴트는 최근 자료 최대 30개(자료당 본문 12,000자), 최근 대화 10개를 참조합니다. 한 응답에서 한 변경 제안을 만듭니다.
- 구독의 정확한 잔여 한도와 금액은 StudyDrop에서 추정하지 않습니다. 기존 API 사용 기록만 과거 기록으로 보존합니다.

## 로그아웃

```sh
sudo docker compose -f compose.cloud.yml exec backend codex logout
```

API 키 환경변수와 OpenAI Python SDK는 실행 구성에서 제거했습니다. 과거 발급한 키의 제공업체 측 폐기는 별도이며 이번 변경은 해당 키를 서비스에서 사용하지 않도록 하는 것입니다.

## 공식 근거와 검증 범위

- [Codex ChatGPT 인증 및 서버 기기 코드 로그인](https://learn.chatgpt.com/docs/auth)
- [비대화형 실행과 JSON Schema 결과](https://learn.chatgpt.com/docs/non-interactive-mode)
- [설정 및 도구 비활성화](https://learn.chatgpt.com/docs/config-file/config-reference)

공식 문서는 ChatGPT 인증과 비대화형 실행을 제공합니다. 이를 StudyDrop에 연결하는 어댑터는 이 프로젝트의 구현이며 OpenAI가 제공하는 StudyDrop 전용 통합 제품은 아닙니다. 실제 구독 호출 검증은 서버에서 계정 로그인을 완료한 후 수행해야 합니다.
