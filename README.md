# 📊 LifeLoger (라이프로거) V3
> **데이터 저장과 피드백 루프를 완전히 분리한 텔레그램 기반 비동기 건강 기록 시스템**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![aiogram 3.x](https://img.shields.io/badge/telegram-aiogram%203.x-lightgrey.svg)](https://docs.aiogram.dev/)
[![Gemini 2.5](https://img.shields.io/badge/AI-Gemini%202.5%20Flash-orange.svg)](https://deepmind.google/technologies/gemini/)
[![SQLite](https://img.shields.io/badge/database-SQLite-blueviolet.svg)](https://sqlite.org/)

웹 챗봇의 고질적인 컨텍스트 누적 및 세션 단절 문제를 극복하기 위해, **대화 컨텍스트 컨테이너와 피드백 루프를 완벽히 분리**하여 개발된 고성능 건강 트래커 텔레그램 봇입니다. 

불필요하고 추상적인 응원을 배제하고, 오직 사용자의 정량화된 수치 분석에 근거하여 **'수치적 변화 추이'**와 **'명확한 행동 지침'**만을 제공하는 **건강 데이터 전략 분석가** 페르소나를 탑재하고 있습니다.

---

## 💡 핵심 아키텍처 원칙

```mermaid
sequenceDiagram
    actor User as 텔레그램 사용자
    participant Bot as aiogram 봇 (상태 없음)
    participant AI as Gemini 2.5 Flash
    participant DB as SQLite 데이터베이스

    User->>Bot: 자연어 기록 ("어제 2시 취침 9시 인남. 체중 75kg")
    Note over Bot: Whitelist 보안 필터링
    Bot->>AI: 구조화 파싱 요청 (Structured JSON)
    AI-->>Bot: {sleep_bedtime: "02:00", sleep_waketime: "09:00", sleep_hours: 7.0, weight: 75.0}
    Bot->>User: Inline Keyboard 전송 [✅ 저장] [❌ 취소]
    
    rect rgb(240, 248, 255)
        Note over User, DB: [✅ 저장] 클릭 시 비동기 저장 트랜잭션 구동
        User->>Bot: ✅ 저장 클릭
        Bot->>DB: 기존 오늘 데이터 병합 (Merge) & UPSERT
        Bot->>DB: 최근 7일간의 건강 데이터 SELECT
        DB-->>Bot: 7일간의 기록 배열 (Context)
        Bot->>AI: 7일 기록 주입 피드백 생성 요청 (Context Injection)
        AI-->>Bot: 정량적 추이 보고서 및 내일 행동지침 3줄
        Bot->>User: 결과 보고서 전송 (오늘 기록 + 코칭 피드백)
    end
```

### 1. 제로-컨텍스트 기록 (Zero-Context Logging)
- 대화 기록(Chat History)을 AI 세션의 컨텍스트 버퍼에 누적시키지 않습니다.
- 메시지가 들어오면 즉시 Gemini 2.5 Flash를 사용하여 구조화된 정형 데이터(JSON)로 변환한 뒤 SQLite에 UPSERT하고, 해당 AI 세션은 즉시 파괴(Stateless)됩니다.

### 2. 컨텍스트 주입형 피드백 (Context Injection Feedback)
- 매 피드백 요청 시점에만 로컬 SQLite 데이터베이스로부터 **최근 7일간의 정량 데이터**를 SELECT하여 분석 프롬프트의 `'Context'` 섹션에 동적으로 주입(Injection)합니다.
- 데이터의 유실이 없고 불필요한 토큰 낭비 및 장기 세션에서의 파서 왜곡 현상을 완벽히 방지합니다.

---

## ✨ 핵심 기능

1. **상세 자연어 데이터 파싱**:
   - 수면 취침/기상 시간 감지 및 총 수면 시간 자동 계산.
   - 첫 식사/마지막 식사 시간 추출 및 16:8 간헐적 단식 준수 여부(식사창 8시간 이내) 감지.
   - 웨이트 트레이닝 세부 기록 및 러닝 페이스(`X.Xkm (페이스 X분 X초)`) 필수 추출.
2. **지능적인 병합 저장 (Merge-Upsert)**:
   - 하루에 여러 번 기록을 보내도 기존 기록을 덮어쓰지 않고, 비어있는 필드만 스마트하게 채워주며 텍스트 형태의 메모(식단, 운동, 비고)는 줄바꿈 기호로 이쁘게 병합 누적됩니다.
3. **더블 체크 파싱 단계 (Inline Keyboard)**:
   - 자연어를 입력하면 AI가 파싱한 결과를 먼저 카드 형태로 보여주고 **`[✅ 저장]`** / **`[❌ 취소]`** 버튼을 선택하게 하여 데이터 오류를 방지합니다.
4. **시각화 트렌드 꺾은선 그래프 (`/graph`)**:
   - `matplotlib` 라이브러리를 활용해 최근 N일간의 체중, 체지방률, 수면시간 변화 그래프를 생성하여 이미지 파일로 전송합니다. (한글 폰트 '맑은 고딕' 적용)
5. **매일 밤 10시 기록 유도 알림 (KST)**:
   - 매일 밤 10시에 오늘 기록이 없는 사용자에게만 🔔 **기록 유도 리마인더** 알림 메시지를 조용히 전송합니다.

---

## 📂 파일 구조

```
lifeloger/
├── .env                  # Telegram Token, Gemini API Key, allowed_user_id 등 민감 정보
├── config.py             # 환경 변수 로딩, 예외 검증 및 Whitelist 보안 정책
├── db_manager.py         # aiosqlite 기반 비동기 데이터베이스 Upsert/Select/Delete 컨트롤러
├── ai_parser.py          # Gemini 2.5 Flash 구조화 파서 및 Context Injection 피드백 코칭 엔진
├── main.py               # aiogram v3 기반 텔레그램 핸들러 라우터 및 상시 리마인더 백그라운드 태스크
└── import_excel.py       # Excel 파일(대시보드) 백업 데이터 일괄 마이그레이션용 1회성 스크립트
```

---

## 🚀 시작 가이드

### 1. 필수 라이브러리 설치
```bash
pip install aiogram aiosqlite google-generativeai python-dotenv openpyxl matplotlib
```

### 2. 환경 설정 (`.env`)
프로젝트 폴더 내에 `.env` 파일을 생성하고 본인의 키값을 채워 넣습니다:
```ini
TELEGRAM_TOKEN=your_telegram_bot_token
GEMINI_API_KEY=your_gemini_api_key
ALLOWED_USER_ID=your_telegram_user_id
REMINDER_HOUR=22
```
*(`ALLOWED_USER_ID` 보안 화이트리스트가 적용되어 있어, 등록되지 않은 다른 제3자의 접근은 원천 차단됩니다. 본인 ID를 모르실 경우 아무 숫자나 적고 봇에 채팅을 치면 본인의 실제 ID를 안내해 줍니다.)*

### 3. 데이터베이스 초기화 및 실행
기존 Excel 백업 데이터가 있다면 마이그레이션을 우선 실행합니다:
```bash
python import_excel.py
```

그 후 아래 명령어로 봇을 실행합니다:
```bash
python main.py
```

#### 💡 터미널 창 없이 백그라운드 무인 가동 (Windows 전용)
```powershell
# 백그라운드 숨김 실행
Start-Process python -ArgumentList "main.py" -WindowStyle Hidden

# 상시 실행 중인 봇 프로세스 종료
Stop-Process -Name python -Force
```

---

## 📊 명령어 목록

| 명령어 | 기능 설명 |
| :--- | :--- |
| **`/start`** | LifeLoger 봇 기능 안내 및 명령어 가이드 호출 |
| **`/today`** | 오늘 날짜의 기록을 DB에서 즉시 쿼리하여 조회 (Gemini 무호출, 0.01초 속도) |
| **`/summary`** | 최근 7일 건강 점검 통계(평균 체중, 수면, 체지방률) 및 **전략적 AI 분석 보고서** 추출 |
| **`/edit [내용]`** | 자연어로 과거 특정 날짜의 데이터를 똑똑하게 부분 수정 (예: `/edit 어제 몸무게 74.5kg`) |
| **`/delete [날짜]`** | 특정 날짜의 건강 기록을 DB에서 영구 삭제 (예: `/delete 2026-05-20`) |
| **`/graph [지표] [일수]`** | 체중, 체지방, 수면 트렌드 변화를 시각화 그래프 이미지로 즉시 전송 (예: `/graph weight 30`) |

---

## 🗄️ 데이터베이스 스키마 (`health_logs`)

| 열 이름 (Column) | 데이터 타입 | 설명 |
| :--- | :--- | :--- |
| `date` | `TEXT PRIMARY KEY` | 날짜 (포맷: `YYYY-MM-DD`, KST 정렬) |
| `weight` | `REAL` | 몸무게 (kg) |
| `body_fat` | `REAL` | 체지방률 (%) |
| `sleep_bedtime` | `TEXT` | 취침 시각 (포맷: `HH:MM`, 24시간제) |
| `sleep_waketime` | `TEXT` | 기상 시각 (포맷: `HH:MM`, 24시간제) |
| `sleep_hours` | `REAL` | 총 수면 시간 (기상-취침 시각 기반 실시간 자동 연산) |
| `first_meal_time` | `TEXT` | 첫 식사 시각 (포맷: `HH:MM`) |
| `last_meal_time` | `TEXT` | 마지막 식사 시각 (포맷: `HH:MM`, 단식창 준수 판단 기준) |
| `diet_memo` | `TEXT` | 식사 상세 내역 메뉴 및 간식 기록 |
| `exercise_start_time`| `TEXT` | 운동 시작 시각 (포맷: `HH:MM`) |
| `exercise_item` | `TEXT` | 운동 대분류 종목명 (예: `웨이트(하체)`) |
| `exercise_memo` | `TEXT` | 세트당 중량/횟수(웨이트) 혹은 러닝 페이스 기록 상세 |
| `remarks` | `TEXT` | 비고 (낮잠 여부, 피로 특이사항 기록 등) |
