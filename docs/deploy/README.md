# Deployment Guide (운영 서버 단독)

Roombook은 운영 서버 한 대에서 `postgres + backend + frontend`를 docker compose로 함께 실행합니다.

```
사용자 브라우저 ──▶ 서버:9090 (frontend / nginx)
                        │  /api 프록시
                        ▼
                   backend:9191 ──▶ postgres:5432   (Docker 내부 네트워크, 외부 미공개)
                        │
                        ├─▶ api.hiworks.com   (비밀번호 분실 메일)
                        └─▶ hooks.slack.com   (팀별 예약 알림)
```

- 서버는 **빌드하지 않습니다.** GitHub Actions가 만든 이미지를 GHCR에서 받아 실행합니다.
  - `ghcr.io/yuunicode/roombook-backend:<버전>`
  - `ghcr.io/yuunicode/roombook-frontend:<버전>`
- 서버에 필요한 파일은 두 개뿐입니다: [`docker-compose.prod.yml`](../../docker-compose.prod.yml), `.env.prod`([`.env.prod.example`](../../.env.prod.example)을 복사해 작성, git에 올리지 않음)
- 서버는 `api.hiworks.com`, `hooks.slack.com`으로 HTTPS(443) 아웃바운드 연결이 가능해야 합니다.
- backend 컨테이너는 1개만 실행합니다(회의 30분 전 알림·오래된 예약 정리를 backend 안에서 돌리므로 여러 개면 알림이 중복됨).

## 0. 이미지 만들기 (릴리즈)

개발 PC에서 버전을 올리고 태그를 push하면 GitHub Actions([`.github/workflows/release-images.yml`](../../.github/workflows/release-images.yml))가 이미지를 빌드해 GHCR에 올립니다.

```bash
# 1) app-release.json의 currentVersion과 CHANGELOG.md를 새 버전으로 수정 후 커밋
# 2) 같은 버전으로 태그를 달아 push (태그와 currentVersion이 다르면 빌드가 실패함)
git tag v1.1.0
git push origin v1.1.0
```

- 진행 상황: GitHub 저장소 → **Actions → Release images**
- 결과: 저장소/프로필의 **Packages**에 `roombook-backend`, `roombook-frontend`가 생기고 `1.1.0`, `latest` 태그가 붙습니다.
- 공개 여부: 현재 두 패키지 모두 **로그인 없이 pull 가능**함을 확인했습니다(v1.1.0, 2026-12-01). 나중에 비공개로 바꾸면 서버에서 `read:packages` 권한 토큰으로 로그인해야 합니다.
  ```bash
  echo <토큰> | docker login ghcr.io -u yuunicode --password-stdin
  ```

## 1. 서버 준비 (공통)

```bash
mkdir -p ~/roombook && cd ~/roombook
# docker-compose.prod.yml 받기 (저장소를 clone하지 않아도 됨)
curl -fsSLO https://raw.githubusercontent.com/yuunicode/roombook/main/docker-compose.prod.yml
mkdir -p backups   # 먼저 만들어 둔다. 없으면 Docker가 root 소유로 만들어 백업 파일을 쓸 수 없다.
# .env.prod: 개발 PC에서 만든 파일을 복사(scp 등). ROOMBOOK_VERSION=배포할 버전
chmod 600 .env.prod
```

신규 설치(빈 DB)라면 바로 띄웁니다. backend가 시작될 때 `alembic upgrade head`(스키마 생성/갱신)와, `AUTO_SEED_USERS=true`면 사내 사용자 시드(이미 있는 계정은 건너뜀, 기본 비밀번호 `ecminer`)를 실행합니다.

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
```

## 2. 기존 운영 데이터 옮기기 (71번 PC → 새 서버)

71번 PC에서 app + frontend + DB를 모두 docker로 돌리고 있으므로, 71번 PC의 postgres 컨테이너에서 덤프를 떠서 새 서버의 postgres에 복원합니다.

**순서가 중요합니다.** 새 DB에 backend가 먼저 붙으면 마이그레이션/시드가 빈 스키마를 만들어 복원과 충돌합니다. 새 서버에서는 `postgres`만 먼저 띄우고 복원한 뒤 backend를 띄웁니다.

### 2-1. 71번 PC: DB 컨테이너와 접속 정보 확인

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'   # postgres 이미지를 쓰는 컨테이너 이름 확인
docker inspect <DB컨테이너> --format '{{range .Config.Env}}{{println .}}{{end}}' | grep POSTGRES_   # DB 이름/계정 확인
docker exec <DB컨테이너> psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "SELECT version_num FROM alembic_version;"
```

`version_num`이 **`20260426_03`** 인지 확인합니다. 다른 값이면(커밋되지 않은 코드로 마이그레이션이 더 진행된 경우) 복원 후 backend가 마이그레이션을 찾지 못하니, 진행하지 말고 그 값을 공유해 주세요.

### 2-2. 71번 PC: 앱 중지 후 덤프

예약 변경이 더 생기지 않게 frontend/backend를 먼저 멈추고(DB 컨테이너는 켜 둠) 덤프합니다.

```bash
docker stop <frontend컨테이너> <backend컨테이너>
docker exec <DB컨테이너> pg_dump -U <POSTGRES_USER> -d <POSTGRES_DB> -Fc > roombook-migrate.dump
ls -lh roombook-migrate.dump   # 0바이트가 아닌지 확인
```

덤프 파일을 새 서버의 `~/roombook/backups/`로 복사합니다(예: `scp roombook-migrate.dump <서버>:~/roombook/backups/`).

### 2-3. 새 서버: postgres만 기동

```bash
cd ~/roombook
docker compose --env-file .env.prod -f docker-compose.prod.yml pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d postgres
docker compose --env-file .env.prod -f docker-compose.prod.yml ps   # postgres가 healthy인지 확인
```

### 2-4. 새 서버: 덤프 복원

```bash
docker exec roombook-postgres pg_restore -U roombook -d roombook --no-owner --exit-on-error /backups/roombook-migrate.dump
docker exec roombook-postgres psql -U roombook -d roombook -c "SELECT count(*) FROM reservations;"
docker exec roombook-postgres psql -U roombook -d roombook -c "SELECT count(*) FROM users;"
```

- `-U`, `-d`는 **새 서버** `.env.prod`의 `POSTGRES_USER`/`POSTGRES_DB` 값입니다. 71번 PC의 DB 이름·계정·비밀번호가 달라도 상관없습니다(`--no-owner`로 소유자를 새 계정으로 맞춤).
- 71번 PC와 새 서버의 Postgres 메이저 버전이 다르면 새 서버 쪽(16)이 같거나 높아야 합니다.

### 2-5. 새 서버: backend / frontend 기동 (마이그레이션 자동 실행)

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
docker compose --env-file .env.prod -f docker-compose.prod.yml logs -f backend   # alembic upgrade 성공 확인
```

이번 버전의 마이그레이션은 아래를 **삭제**합니다. 덤프(2-2)가 백업 역할을 하므로 덤프 파일은 지우지 말고 보관하세요.

- `reservations` 컬럼: `label`, `meeting_content`, `meeting_result`, `other_notes`, `minutes_attachment`
- 테이블: `minutes_locks`, `minutes_live_states`, `reservation_labels`, `user_ai_quotas`, `global_ai_quotas`

그리고 `users`에 비밀번호 초기화용 컬럼, `reservations`에 `reminder_sent_at`, 안내 문구용 `app_notices` 테이블을 추가합니다.
backend가 뜨자마자, 회의 종료 후 365일이 지난 예약이 자동 삭제됩니다(`RESERVATION_RETENTION_DAYS`). 이후에는 1시간마다 확인합니다.

### 2-6. 확인 후 기존 환경 정리

- `http://<서버주소>:9090` 접속, 로그인, 기존 예약이 보이는지 확인
- 관리자 패널 → 사용자 목록·안내 문구 확인
- 문제없으면 71번 PC의 roombook 컨테이너를 정리(DB 볼륨은 며칠 보관 권장)

롤백이 필요하면 새 서버 compose를 `down` 하고 71번 PC에서 멈춘 컨테이너를 다시 `docker start` 하면 됩니다(71번 PC DB는 그대로 남아 있음).

## 3. 업데이트 배포

1. 개발 PC에서 새 버전 태그 push → Actions가 이미지 빌드 (0번 참고)
2. 서버에서:

```bash
cd ~/roombook
docker exec roombook-postgres pg_dump -U roombook -d roombook -Fc > backups/roombook-$(date +%Y%m%d-%H%M).dump
vi .env.prod   # ROOMBOOK_VERSION=새 버전
docker compose --env-file .env.prod -f docker-compose.prod.yml pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
```

`docker-compose.prod.yml`이 바뀐 릴리즈라면 `curl`로 다시 받아 둡니다. 이전 버전으로 되돌릴 때는 `ROOMBOOK_VERSION`만 이전 값으로 바꾸고 `up -d` 합니다(단, DB 마이그레이션이 있었던 버전이면 백업 복원이 필요할 수 있음).

## 4. 백업 / 복원

```bash
# 백업 (./backups 폴더에 저장)
docker exec roombook-postgres pg_dump -U roombook -d roombook -Fc > backups/roombook-$(date +%Y%m%d).dump

# 복원 (backend 중지 후)
docker compose --env-file .env.prod -f docker-compose.prod.yml stop backend
docker exec roombook-postgres pg_restore -U roombook -d roombook --clean --if-exists --no-owner /backups/<파일명>.dump
docker compose --env-file .env.prod -f docker-compose.prod.yml start backend
```

cron에 백업 명령을 등록해 두는 것을 권장합니다.

## 5. 준비물: Hiworks · Slack

배포 전에 아래 값을 준비해 `.env.prod`에 넣습니다. 둘 다 비워 두면 앱은 동작하지만 메일·슬랙 발송만 건너뜁니다.

### 5-1. Hiworks (비밀번호 분실 메일)

| 준비할 것 | `.env.prod` 키 | 설명 |
|---|---|---|
| 오피스 API 토큰 | `HIWORKS_OFFICE_TOKEN` | **이미 발급받은 토큰이 있음**(기존 `.env.app`의 `HIWORKS_API` 값). 새로 받을 때는 하이웍스 **오피스 관리 → 오피스 API**에서 발급(오피스 관리자 권한 필요). **메일 발송(webmail)** API 사용 권한을 켭니다. 허용 IP 설정이 있다면 새 서버의 공인 IP를 등록합니다. |
| 발신 계정 ID | `HIWORKS_SENDER_ID` | `info` (info@ecminer.com 계정). 아이디만 적고 `@ecminer.com`은 빼요. |
| 접속 주소 | `APP_PUBLIC_URL` | 메일·슬랙 메시지에 넣을 링크. 예: `http://192.168.0.50:9090` |

발송 확인(서버에서, 값은 실제 것으로 바꿔서):

```bash
curl -s -X POST https://api.hiworks.com/office/v2/webmail/sendMail \
  -H "Authorization: Bearer <HIWORKS_OFFICE_TOKEN>" \
  -F to=<내 메일 주소> -F user_id=<HIWORKS_SENDER_ID> \
  -F subject=roombook-test -F content=test -F save_sent_mail=N
# {"code":"SUC", ...} 가 오면 성공
```

동작 방식

1. 사용자가 로그인 화면의 **비밀번호를 잊으셨나요?** 에서 이메일 입력
2. 임시 비밀번호를 메일로 발송 → 임시 비밀번호로 로그인하면 비밀번호 변경 화면으로 강제 이동
3. 임시 비밀번호는 기본 24시간 유효, 같은 계정은 5분 안에 다시 요청해도 메일을 보내지 않음
4. 기존 비밀번호도 계속 유효하므로 다른 사람이 요청해도 계정이 잠기지 않음
5. 메일 발송에 실패하면 임시 비밀번호는 저장되지 않고 backend 로그에만 남습니다(사용자는 다시 요청). Hiworks 토큰·발신 계정을 먼저 확인하세요.

Hiworks 메일은 비밀번호 분실 외에 **관리자 패널에서 사용자를 등록할 때**도 쓰입니다. 등록하면 그 계정(`ID@ecminer.com`)으로 로그인 방법과 초기 비밀번호가 담긴 합류 안내 메일이 자동 발송됩니다(실패하면 관리자 화면에 알림).

### 5-2. Slack (팀별 예약 알림)

팀(부서)마다, 그 팀 슬랙 워크스페이스에서 한 번씩:

1. https://api.slack.com/apps → **Create New App** → **From scratch** → 앱 이름(예: `Roombook`), 해당 팀 워크스페이스 선택
2. 왼쪽 **Incoming Webhooks** → **Activate Incoming Webhooks** 켜기
3. **Add New Webhook to Workspace** → 알림 받을 채널 선택(예: `#회의실-알림`) → 허용
   - 워크스페이스 설정에 따라 슬랙 관리자 승인이 필요할 수 있습니다.
4. 생성된 `https://hooks.slack.com/services/...` URL 복사

`.env.prod`에 `부서명=URL`을 `;`로 이어서 넣습니다. **부서명은 관리자 패널의 부서 값과 정확히 같아야 합니다**(`R&D센터`, `컨설팅`, `사업본부`). 웹훅이 없는 부서는 건너뜁니다.

```bash
SLACK_TEAM_WEBHOOKS=R&D센터=https://hooks.slack.com/services/AAA/BBB/CCC;컨설팅=https://hooks.slack.com/services/DDD/EEE/FFF
```

발송 확인:

```bash
curl -s -X POST -H 'Content-Type: application/json' -d '{"text":"roombook 테스트"}' <웹훅 URL>
# ok 가 오면 성공
```

웹훅을 지우지 않고 알림만 끄려면 `SLACK_NOTIFICATIONS_ENABLED=false`로 두고, 켤 때 `true`로 바꾼 뒤 backend만 재시작합니다.

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d backend
```

동작 방식

- **팀 단위로 초대한 예약만** 알립니다. 어떤 부서의 활성 사용자 전원이 예약자 또는 내부 참석자에 들어 있으면(보통 `@연구소`, `@컨설팅` 태그로 추가한 경우) 그 팀 채널에 게시합니다. 팀원 일부만 개인으로 추가한 예약은 알리지 않습니다.
- 시점: 예약 생성·변경·취소, 회의 시작 `SLACK_REMINDER_MINUTES`(기본 30)분 전. 변경으로 팀이 빠진 경우 그 팀에도 변경 알림이 갑니다.
- 슬랙 계정 이메일이 사내 이메일과 다를 수 있어 개인 @멘션은 하지 않습니다. 참석자는 `연구소 전원`, `컨설팅팀 전원`처럼 팀 단위로 적고, 그 밖에 개인으로 추가된 사람만 이름을 적습니다. 주요 안건은 앞 5줄까지 함께 보냅니다.
- 발송 실패는 backend 로그에만 남고 예약 처리는 그대로 진행됩니다.

### 5-3. 서버 네트워크

- 서버에서 `api.hiworks.com`, `hooks.slack.com`으로 HTTPS(443) 아웃바운드가 열려 있어야 합니다.
- 사용자 PC에서 서버의 `FRONTEND_PORT`(기본 9090)로 접속할 수 있어야 합니다.

## 6. 자주 쓰는 명령

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml ps
docker compose --env-file .env.prod -f docker-compose.prod.yml logs -f backend
docker compose --env-file .env.prod -f docker-compose.prod.yml restart frontend
docker exec -it roombook-postgres psql -U roombook -d roombook
```
