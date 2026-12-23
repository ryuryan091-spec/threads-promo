"""전역 상수 정의.

여기 있는 값은 런타임에 변하지 않는 것만 둔다.
계정 자격증명처럼 변하는 값은 환경변수(env.py)에서 읽는다.
"""

# ---------------------------------------------------------------------------
# 유입 대상 링크 (지시사항: 상수화)
#
# 값은 GitHub Variables 로 주입한다. 코드를 편집하지 않으므로 문법 오류가
# 발생할 수 없다. 등록 위치:
#   레포 > Settings > Secrets and variables > Actions > Variables 탭
#     YOUTUBE_URL, X_URL   (비밀값이 아니므로 Secrets 가 아니라 Variables)
# ---------------------------------------------------------------------------
import os

VERSION = "1.8.7"   # v1.8.7: Facebook 사전 점검 로그 보강(토큰 유효·만료·권한 P9 · 실행 정보 · 요청 경로 · 조치 안내) · v1.8.6: Facebook 중복 게시 방지 복구(목록 fields·원장 재게시 방지)·세션 전 치명 오류 원장 실패·Facebook 사전 점검 · v1.8.5: 대본 문체 검사 오탐 축소·마지막 시도 경고 통과·대본 호출 사용량 로그 · v1.8.4: 빠른 훅 낭독·이미지 7장 교차 배치·3인칭 통일·전언형 암시 금지 · v1.8.3: 빠른 훅·분위기 훅·휴장일 표현·장면/움직임 다양화 · v1.8.2: 대본 max_tokens(사고 토큰 여유)·응답 진단 · v1.8.1: 운영 베타 수정(렌더 concat 절대경로·GOC 아웃트로 표지·로고 키잉) · v1.8.0: Facebook 숏폼 스토리 연속성(Notion 회차 원장) — DESIGN_V18_FACE_STORY.md · v1.7.0: 60초 숏폼
# v1.6.0: 계정 보호(안전) 모드 — 킬 스위치·일일 예산·링크 리플 비율·워밍업·답글 축소
# v1.5.0: CHAT 창 09:00~24:00·CHAT 구역·트리거 재배치·이벤트 표 이동
# v1.3.0: 문체 축·반복 린트·답글 확대·셀프 이어쓰기·정기 슬롯 7개


def _int_env(name: str, default: int) -> int:
    """정수 Variable. 빈 문자열·공백은 기본값으로 본다(v1.3.0 신규 키부터 적용).

    int(os.environ.get(...)) 는 워크플로가 빈 값을 넘기면 import 단계에서 죽는다.
    """
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("true", "1", "yes")


def _safe_int_env(name: str, default: int) -> int:
    """v1.6.0 안전 키 전용 정수 Variable. 해석할 수 없는 값은 기본값(안전 쪽)으로 본다.

    _int_env 는 잘못된 값에서 import 단계로 죽는다. 안전 키는 잘못 넣어도 자동화가
    '덜' 움직이는 쪽으로만 기울어야 하므로 예외 대신 기본값을 쓴다(safety 가 경고를 남긴다).
    """
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


# ---------------------------------------------------------------------------
# 계정 보호(안전) 모드 (v1.6.0, DESIGN_V16_SAFETY.md)
#   계정이 '봇 의심'으로 비활성화된 뒤 도입. 정책 판단은 src/safety.py 한 곳에서만 한다.
#   여기는 값만 읽는다. 기본값은 모두 '덜 움직이는' 쪽이다.
#   워크플로 기본값 식(vars.X || 'N')은 SAFETY_VARIABLE_DEFAULTS 와 같아야 한다(verify_repo 검사 11).
# ---------------------------------------------------------------------------
# S1 전역 킬 스위치. false 면 모든 쓰기 경로(정기·CHAT·STORY·댓글 답글·이어쓰기)가 아무것도 쓰지 않는다.
AUTOMATION_ENABLED = _bool_env("AUTOMATION_ENABLED", False)
# S2 KST 하루 자동 최상위 게시물 총량(정기 + CHAT + STORY 합산). 기능별 상한과 함께 작은 쪽이 적용된다.
DAILY_POST_BUDGET = _safe_int_env("DAILY_POST_BUDGET", 2)
# S3 링크 셀프 리플라이를 다는 게시물 비율(0~100). 게시물 ID 해시로 결정(무상태·멱등). 0 = 달지 않음.
LINK_REPLY_PCT = _safe_int_env("LINK_REPLY_PCT", 0)
# S5 워밍업 종료일(KST, YYYY-MM-DD, 그날 포함). 비우면 워밍업 없음. 형식이 틀리면 워밍업으로 본다.
WARMUP_UNTIL = os.environ.get("WARMUP_UNTIL", "").strip()
# S4 외국어 댓글 정형 문구. false 면 외국어 댓글은 답하지 않고 건너뛴다.
REPLY_CANNED_ENABLED = _bool_env("REPLY_CANNED_ENABLED", False)
# Phase 0: 투자 판단을 묻는 댓글(종목·매매 시점·상품 비교)은 답하지 않는다(reply_engine.decide).
#   Variable 로 열지 않는 코드 상수다. 바꾸려면 리스크 검토 후 코드 변경으로 한다.
REPLY_INVEST_ADVICE_SKIP = True

# 워크플로 env 기본값 식의 기준값(문자열). 빈 문자열 = 기본값 없음(`${{ vars.X }}`).
#   v1.6.0 답글 캡 기본값 축소(40/3/4/4/6 → 10/1/2/2/3)도 여기서 함께 검사한다.
SAFETY_VARIABLE_DEFAULTS: dict[str, str] = {
    "AUTOMATION_ENABLED": "false",
    "DAILY_POST_BUDGET": "2",
    "LINK_REPLY_PCT": "0",
    "WARMUP_UNTIL": "",
    "REPLY_CANNED_ENABLED": "false",
    "REPLY_DAILY_CAP": "10",
    "REPLY_AUTHOR_DAILY_CAP": "1",
    "REPLY_THREAD_AUTHOR_CAP": "2",
    "REPLY_PER_RUN_CAP": "2",
    "REPLY_SCHEDULED_RUN_CAP": "3",
    # v1.7.0 숏폼. Facebook 전용 값은 FACE_ 접두(마스터 지시 2026-10-04: Threads 와 공유하지 않는 값).
    "SHORTS_BUILD_ENABLED": "false",
    "SHORTS_THREADS_ENABLED": "false",
    "FACE_ENABLED": "false",
    "FACE_RAMP_START": "",
    "FACE_DAILY_MAX": "3",
    # v1.8.0 Facebook 숏폼 스토리 연속성(Notion 회차 원장). false 면 v1.7.0 과 같은 동작.
    "FACE_STORY_ENABLED": "false",
    # v1.9.0 Instagram 릴스. Facebook 릴스와 같은 영상·캡션을 같은 페이지 토큰으로 올린다.
    "INSTA_ENABLED": "false",
    "INSTA_DAILY_MAX": "1",
}


YOUTUBE_URL = os.environ.get("YOUTUBE_URL", "").strip()
X_URL = os.environ.get("X_URL", "").strip()

# OAuth 리디렉션 착지 페이지 (docs/index.html -> GitHub Pages)
REDIRECT_URI = "https://ryuryan091-spec.github.io/threads-promo/"

# ---------------------------------------------------------------------------
# Claude (본문 생성)
#   API 키는 Secret CLAUDE_AI_KEY 로 주입한다.
#   생성 실패 시 정적 텍스트 풀로 자동 폴백하므로 발행이 멈추지 않는다.
# ---------------------------------------------------------------------------
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5").strip()
AI_ENABLED = os.environ.get("AI_ENABLED", "true").strip().lower() not in ("false", "0", "no")
AI_MAX_RETRY = 2          # 린트 실패 시 재생성 횟수
RECENT_POSTS_FOR_DEDUP = 8  # 중복 회피용으로 프롬프트에 넣을 최근 글 수

# ---------------------------------------------------------------------------
# Threads API
# ---------------------------------------------------------------------------
THREADS_API_BASE = "https://graph.threads.net/v1.0"
THREADS_AUTH_BASE = "https://graph.threads.net"

# 공식 문서 기준 제한값
TEXT_MAX_LEN = 500
IMAGE_MAX_BYTES = 8 * 1024 * 1024
IMAGE_MIN_WIDTH = 320
IMAGE_MAX_WIDTH = 1440
IMAGE_MAX_ASPECT_RATIO = 10.0
DAILY_POST_QUOTA = 250
DAILY_REPLY_QUOTA = 1000

# ---------------------------------------------------------------------------
# 답글 엔진 (Reply Engine)
#   X Reply Engine 운영 결정사항 이식: 내 글 댓글만, 좋아요 미사용,
#   외국어는 무응답이 아니라 한국어 정형 문구.
#   v1.4.0: 선택형 질문은 정형 문구 폐지 → AI 생성(어느 쪽도 고르지 않는 지시). 리액션 전략 신설.
#   v1.6.0: 외국어 정형 문구는 REPLY_CANNED_ENABLED=true 일 때만(기본 false = 외국어 댓글 건너뜀).
# ---------------------------------------------------------------------------
REPLY_ENABLED = os.environ.get("REPLY_ENABLED", "true").strip().lower() not in ("false", "0", "no")
REPLY_MAX_LEN = 200                 # 답글 본문 상한
# v1.3.0: 상수 → Variable. 기본 20→40, 저자 2→3 (답글 확대). API 한도 1000과 별개.
# v1.6.0: 기본 40→10, 저자 3→1 (계정 보호 모드 S4). Variables 로 덮어쓸 수 있다.
REPLY_DAILY_CAP = _int_env("REPLY_DAILY_CAP", 10)
REPLY_AUTHOR_DAILY_CAP = _int_env("REPLY_AUTHOR_DAILY_CAP", 1)
# CHAT 도입으로 하루 게시물이 약 10건이 된다. 5개면 반나절치만 보므로
# 최근 REPLY_SCAN_HOURS 시간 안의 글을 최대 REPLY_SCAN_POSTS 개까지 본다.
# v1.4.0: 20 → 40. 24시간 최악 = 정기 7 + CHAT 15 + 이벤트 4 = 26건이 20을 넘는다.
REPLY_SCAN_POSTS = 40               # 최근 내 글 최대 몇 개까지 훑을지
REPLY_SCAN_HOURS = 24               # 이 시간 안에 발행된 글만 스캔
REPLY_SCAN_LIMIT = 100              # 글당 조회할 댓글 수 (v1.2.0: 25→100, 페이지네이션)
# 대화 조회 페이지 상한. 페이지당 25건 × 4 = 100건.
# 내 답글이 조회 범위 밖으로 밀리면 "이미 답글함" 판정이 빠져 중복 답글이 난다.
CONVERSATION_PAGE_SIZE = 25
CONVERSATION_MAX_PAGES = 4
# 실행 횟수가 하루 10회 이상으로 늘어나므로 실행당 상한을 따로 둔다(몰아 달기 방지).
# v1.6.0: 4 → 2 (S4). 빈 값은 기본값(_int_env).
REPLY_PER_RUN_CAP = _int_env("REPLY_PER_RUN_CAP", 2)
# v1.2.0: reply.yml(예약 3슬롯) 실행당 상한. 답글 사이 지연 최대 150초 × (6-1) = 12.5분 +
# 생성 시간이 timeout-minutes(20) 안에 들어오게 잡는다. 이전에는 일일 캡 20을 그대로 써서
# 최악 47.5분으로 timeout 을 넘었다.
# v1.6.0: 6 → 3 (S4).
REPLY_SCHEDULED_RUN_CAP = _int_env("REPLY_SCHEDULED_RUN_CAP", 3)
# v1.2.0: 스윕 시간 예산(초). 다음 답글의 최악 소요(지연 최대 + 컨테이너 대기 최대 + 생성 여유)가
# 예산을 넘기면 새 답글을 시작하지 않는다. 컨테이너 IN_PROGRESS 대기(최대 300초)가 겹쳐도
# job timeout 을 넘지 않게 하는 장치. reply.yml timeout 30분 - 준비·여유 5분 = 25분.
REPLY_SWEEP_BUDGET_SEC = 25 * 60
REPLY_ITEM_MARGIN_SEC = 40          # 생성·조회 여유
# chat.yml(timeout 25분) 에서 run_chat 시작부터 쓸 수 있는 시간. 준비·여유 5분 제외.
CHAT_JOB_BUDGET_SEC = 20 * 60
# v1.4.0: CHAT 트리거 간격이 11~13분으로 줄었다. CHAT 실행의 답글 스윕이 다음 트리거 시각을 넘기면
# concurrency(threads-reply) 대기열에서 뒤 실행이 취소되어 CHAT 이 누락된다.
# 스윕 예산을 '다음 트리거까지 남은 시간 - 이 여유'로 자른다. 마지막 트리거는 기존 예산 그대로.
# v1.5.0: 트리거가 하루 전체로 흩어져 간격이 18분~3시간대가 되었다. 절단 규칙은 그대로 유효하다
#   (같은 구역 안 연속 트리거에서만 실제로 잘린다). reply.yml 슬롯 전 절단은 시뮬레이션에서
#   차이가 없어 넣지 않았다(DESIGN_V15_CHAT_WINDOW.md).
CHAT_SWEEP_NEXT_TRIGGER_MARGIN_SEC = 60
# 한 원글 스레드에서 같은 사람과 주고받는 답글 누적 상한(핑퐁 방지, 기간 무관).
# v1.3.0: 상수 → Variable, 기본 3→4. v1.6.0: 4→2 (S4).
REPLY_THREAD_AUTHOR_CAP = _int_env("REPLY_THREAD_AUTHOR_CAP", 2)

# v1.3.0: 예약 답글 실행 시작 전 랜덤 지연(초). 슬롯 시각에 답글이 몰려 찍히는 패턴 제거.
#   reply.yml timeout 40분 = 지연 최대 10분 + 스윕 예산 25분 + 준비 여유.
REPLY_START_JITTER = (0, 600)

# v1.4.0: 답글 품질 고도화 (DESIGN_V14_REPLY.md)
#   맥락: 새 댓글의 replied_to 사슬을 대화 안에서 거슬러 올라가 최대 N턴을 프롬프트에 넣는다.
REPLY_CONTEXT_TURNS = 4             # 대댓글 맥락 최대 턴 수(새 댓글 제외)
REPLY_CONTEXT_POST_CHARS = 600      # 프롬프트에 넣는 원글 길이 상한 (이전 300)
REPLY_CONTEXT_TURN_CHARS = 300      # 대화 턴·새 댓글 하나의 길이 상한 (이전 직전 답글 200)
REPLY_PRIOR_REPLIES_MAX = 5         # '이미 쓴 답글'로 넣는 내 답글 수(링크 리플 제외)
#   리액션(ㅋㅋ·ㄹㅇ·대박 등): AI 한 마디. 상한 초과·물음표면 재생성, 끝내 실패하면 생략.
REPLY_REACTION_MAX_LEN = 25         # REACTION 답글 상한(자)
REPLY_REACTION_MAX_CHARS = 12       # 리액션 어휘 판정 시 댓글 문자 수 상한(자모만인 댓글은 무제한)
#   답글 형식 범주: 댓글 문자 수(공백·기호 제외) 기준
REPLY_SHORT_COMMENT_CHARS = 12      # 이하면 '짧은 댓글' → 한 마디
REPLY_LONG_COMMENT_CHARS = 60       # 이상이면 '긴 댓글' → 한두 문장

# ---------------------------------------------------------------------------
# 셀프 이어쓰기 (v1.3.0)
#   내 글 일부에 몇 시간 뒤 스스로 한 마디를 덧붙인다(생각 보충). 링크 없음.
#   대상 선정은 게시물 ID 해시(무상태·멱등). 이미 덧붙였는지는 대화 조회로 판정한다.
#   새 발행 행위이므로 기본 비활성. Variables FOLLOWUP_ENABLED=true 로 켠다.
# ---------------------------------------------------------------------------
FOLLOWUP_ENABLED = _bool_env("FOLLOWUP_ENABLED", False)
FOLLOWUP_PCT = _int_env("FOLLOWUP_PCT", 25)            # 대상 비율(%)
FOLLOWUP_DAILY_CAP = _int_env("FOLLOWUP_DAILY_CAP", 3)  # 하루 상한(KST)
FOLLOWUP_MIN_AGE_HOURS = 2.0                          # 원글 발행 후 최소 경과
FOLLOWUP_MAX_AGE_HOURS = 12.0                         # 이 시간이 지나면 덧붙이지 않음
FOLLOWUP_PER_RUN = 1                                  # 실행당 1건(몰아 달기 방지)
FOLLOWUP_MAX_LEN = 150

# ---------------------------------------------------------------------------
# 안티봇
#   동일 일정·동일 문구 금지. 고정 sleep 금지. 일일 상한 필수.
#   슬롯 방식: 여러 cron 중 하루 하나만 실제 실행 -> 시각 분산 + Actions 분 절약
# ---------------------------------------------------------------------------
# v1.3.0: 1~8분 → 1~20분. 슬롯 7개와 함께 발행 시각 분포를 넓힌다.
#   publish.yml timeout 45분 = 지연 20분 + 컨테이너 대기 최대 5분×3(이미지·텍스트 폴백·링크 리플) + 준비 여유.
ANTIBOT_PUBLISH_JITTER = (60, 1200)
ANTIBOT_REPLY_JITTER = (20, 150)     # 답글 사이 20초~2.5분
# 주간 휴식일. 0 = 매일 발행, 1 = 주 1회 쉬는 날(요일은 주마다 랜덤).
# 매일 100% 빠짐없이 발행하는 것 자체가 기계적 패턴이라는 판단에 따른 옵션.
# 주 3~4회가 지속 가능 하한이므로 주 6회는 여전히 안전 구간.
PUBLISH_WEEKLY_REST_DAYS = int(os.environ.get("PUBLISH_WEEKLY_REST_DAYS", "0"))

# 정기 발행 슬롯. 하루 1개만 실제 발행(antibot.choose_slot).
#   v1.3.0: 3개 → 7개. cron 은 publish.yml, 판정 창은 insights, 공백 임계는 watchdog 이
#   이 표 하나에서 산출한다(verify_repo 검사 5·8).
#   A·B·C 는 이전 슬롯(08:23/12:47/20:31)의 구분자 0·1·2 를 그대로 받는다. 새 판정 창이
#   이전 발행 시각의 앞부분(A 08:23~08:56, B 12:47~13:13, C 20:31~20:40)을 덮어 전환기에도
#   대부분 같은 기둥으로 복원된다. 그 뒤로 늦게 나간 이전 글(예: C 20:41 이후)은 '판정불가'로
#   빠진다 — 인사이트 7일 룩백 동안만의 표본 감소이며 발행에는 영향 없다.
#   판정 창 [t, t+PUBLISH_CLASSIFY_WINDOW_MIN] 은 이벤트 창과 겹치지 않는다. v1.5.0: CHAT 창(09:00~24:00)
#   안에 들어오지만 CHAT 구역은 판정 창(+앞 CHAT_RESERVED_MARGIN_MIN)을 빼고 정한다(예약 구간 우선).
PUBLISH_SLOT_TIMES: dict[str, str] = {
    "D": "07:14", "A": "08:09", "B": "12:26", "E": "15:07",
    "F": "16:36", "C": "19:53", "G": "21:43",
}
PUBLISH_SLOTS: tuple[str, ...] = tuple(
    s.strip()
    for s in os.environ.get("PUBLISH_SLOTS", "A,B,C,D,E,F,G").split(",")
    if s.strip()
)
# 판정 창(분) = 지터 최대 20분 + cron 지연 여유 27분 (v1.2.0 의 35 = 8 + 27 과 같은 여유).
PUBLISH_CLASSIFY_WINDOW_MIN = ANTIBOT_PUBLISH_JITTER[1] // 60 + 27

# ---------------------------------------------------------------------------
# 인덱스 축
#   콘텐츠 선택을 날짜 하나로만 정하면, 같은 날 두 번 발행할 때
#   이미지·기둥·소재가 전부 같아진다. 실행 구분자를 축으로 하나 더 둔다.
#   시각 기반은 쓰지 않는다. 같은 슬롯 재실행 시 결과가 달라져 멱등성이 깨진다.
# ---------------------------------------------------------------------------
#   곱셈(day * N + disc)은 쓰지 않는다. N 이 로테이션 길이의 배수면
#   나머지가 항상 같아져 한 슬롯이 같은 기둥만 뽑는다(실측 확인).
#   덧셈(day + disc)은 로테이션 길이와 무관하게 항상 안전하다.
DISCRIMINATOR_MAX = 8

# 실행 구분자. 정기 슬롯과 이벤트 발행이 겹치지 않도록 값을 분리한다.
# v1.3.0: D~G 추가. 4 는 이벤트 전용이라 건너뛴다. 값은 DISCRIMINATOR_MAX(8) 미만.
DISCRIMINATOR_BY_SLOT = {
    "A": 0, "B": 1, "C": 2, "D": 3, "E": 5, "F": 6, "G": 7, "MANUAL": 0,
}
DISCRIMINATOR_EVENT = 4

ANTIBOT_SLOT_SALT_PUBLISH = "publish"
ANTIBOT_SLOT_SALT_REPLY = "reply"

MEDIA_TYPE_IMAGE = "IMAGE"
MEDIA_TYPE_TEXT = "TEXT"

# ---------------------------------------------------------------------------
# 발행 폴백 (이중화)
#   이미지 하나 때문에 그날 발행을 거르면, 매일 발행하는 계정이라는 신호를
#   잃는다. 이미지 없이 올리는 편이 낫다는 판단.
# ---------------------------------------------------------------------------
IMAGE_FALLBACK_TO_TEXT = os.environ.get(
    "IMAGE_FALLBACK_TO_TEXT", "true"
).strip().lower() not in ("false", "0", "no")
IMAGE_CANDIDATE_LIMIT = 3   # Tier 2 에서 시도할 대체 이미지 최대 개수

# 자산 수량 하한. 주 9~10회 발행 시 2주 주기를 확보하려면 20개가 필요하다.
# 미달이면 경고만 남기고 발행은 계속한다.
ASSET_COUNT_RECOMMENDED = 20

# ---------------------------------------------------------------------------
# 인사이트 수집 (읽기 전용)
#   Threads 에 아무것도 쓰지 않는다. 발행과 완전히 독립된 경로다.
# ---------------------------------------------------------------------------
INSIGHTS_ENABLED = os.environ.get(
    "INSIGHTS_ENABLED", "true"
).strip().lower() not in ("false", "0", "no")
INSIGHTS_LOOKBACK_DAYS = int(os.environ.get("INSIGHTS_LOOKBACK_DAYS", "7"))
# CHAT 도입 후 하루 게시물 약 10건. 7일 룩백을 덮으려면 70건이 필요하다.
# v1.4.0: CHAT 평일 최대 15건. 7일 최악 = 정기 7×7 + CHAT(평일 5×15 + 주말 2×3) + 이벤트 4×7 = 158 → 160.
INSIGHTS_POST_LIMIT = int(os.environ.get("INSIGHTS_POST_LIMIT", "160"))

# 팔로워 100명 미만이면 follower_demographics 를 가져올 수 없다(공식 제약).
INSIGHTS_DEMOGRAPHICS_MIN_FOLLOWERS = 100

# 공식 제약: 이 이전 타임스탬프는 거부된다 (2024-04-13).
INSIGHTS_EARLIEST_TIMESTAMP = 1712991600

# ---------------------------------------------------------------------------
# 기둥 비중 자동 조절
#   표본이 부족한 상태에서 켜면 노이즈를 따라 비중이 진동한다.
#   기본 비활성. 최소 30일 데이터가 쌓인 뒤 수동 판단과 대조하고 켠다.
# ---------------------------------------------------------------------------
ADAPTIVE_WEIGHTS_ENABLED = os.environ.get(
    "ADAPTIVE_WEIGHTS_ENABLED", "false"
).strip().lower() in ("true", "1", "yes")

# 수동 지정. 설정하면 자동 조절보다 우선한다.
# GitHub Variables 는 빈 값을 저장할 수 없어 '—' 같은 자리표시자가 들어가는 경우가 있다.
# (2026-09-19 Actions 로그에서 PILLAR_ROTATION_OVERRIDE='—' 확인)
# 자리표시자를 '미설정'으로 해석하지 않으면 weighting 이 수동 지정으로 오인해 자동 조절을 막는다.
_UNSET_PLACEHOLDERS = frozenset({"-", "—", "–", "none", "null", "없음", "off"})


def _var(name: str) -> str:
    value = os.environ.get(name, "").strip()
    return "" if value.lower() in _UNSET_PLACEHOLDERS else value


PILLAR_ROTATION_OVERRIDE = _var("PILLAR_ROTATION_OVERRIDE")
# v1.2.0: 자동 조절 결과 전용. 수동 지정(OVERRIDE)과 분리한다.
# 둘을 한 변수로 쓰면 자동 결과를 한 번 반영한 뒤 weighting 이 이를 수동 지정으로 보고
# 자동 조절을 영구히 멈춘다. 우선순위: OVERRIDE(수동) > AUTO > 기본 로테이션.
PILLAR_ROTATION_AUTO = _var("PILLAR_ROTATION_AUTO")
LAST_WEIGHT_ADJUST = _var("LAST_WEIGHT_ADJUST")

# 안전장치 7종
WEIGHT_MIN_SAMPLE = 10          # S1 기둥당 최소 발행 건수
WEIGHT_ADJUST_INTERVAL_DAYS = 30  # S2 조정 주기
WEIGHT_ADJUST_STEP = 1          # S3 1회 조정 폭(칸)
WEIGHT_MIN_SLOTS = 1            # S4 기둥 하한
WEIGHT_PROMO_MAX_SLOTS = 2      # S5 PROMO 상한
WEIGHT_SIGNIFICANCE_RATIO = 1.5  # S6 1위/2위 비율 임계
WEIGHT_STORY_MIN_SLOTS = 2      # S7 근거 보유 기둥 하한

# 점수 가중. 조회·좋아요는 행동으로 이어지지 않아 제외한다.
# v1.2.0: 1.0 → 0.0. clicks 는 계정 단위 합계만 제공되어(insights.fetch_account_clicks)
# 기둥별 배분이 게시물 수 비례가 된다. 그러면 기둥별 클릭 평균이 모두 같아져 판별력이 0이다.
# 기둥별 귀속 수단이 검증되기 전까지 점수에서 제외하고 리포트에는 계정 합계만 표시한다.
WEIGHT_SCORE_CLICKS = 0.0
WEIGHT_SCORE_REPLIES = 0.3

# ---------------------------------------------------------------------------
# 컨테이너 처리 대기
#   Meta 는 컨테이너 생성 후 발행까지 평균 30초 대기를 권장한다.
#   즉시 발행하면 code=24 (Media Not Found) 가 발생한다.
#   상태 조회는 1분 간격, 최대 5분까지 권장.
# ---------------------------------------------------------------------------
CONTAINER_WAIT_IMAGE_SEC = 30     # 이미지 컨테이너 최초 대기
CONTAINER_WAIT_TEXT_SEC = 5       # 텍스트 컨테이너 최초 대기
CONTAINER_POLL_INTERVAL_SEC = 60  # 상태 재조회 간격 (Meta 권장)
CONTAINER_POLL_MAX_SEC = 300      # 총 대기 상한 (Meta 권장)

CONTAINER_STATUS_FINISHED = "FINISHED"
CONTAINER_STATUS_IN_PROGRESS = "IN_PROGRESS"
CONTAINER_STATUS_ERROR = "ERROR"
CONTAINER_STATUS_EXPIRED = "EXPIRED"
CONTAINER_STATUS_PUBLISHED = "PUBLISHED"

# ---------------------------------------------------------------------------
# 토큰 만료 사전 경보
#   갱신 응답의 expires_in 은 '새 토큰'의 수명이다. 저장에 실패하면 그 토큰은
#   버려지므로, 실제로 쓰는 기존 토큰의 남은 수명은 알 수 없다.
#   따라서 저장 실패 시에는 발급일 기준 경과일로 판정한다.
#   TOKEN_ISSUED_AT Variable 에 최초 발급일(YYYY-MM-DD)을 넣으면 경보가 동작한다.
# ---------------------------------------------------------------------------
TOKEN_ISSUED_AT = os.environ.get("TOKEN_ISSUED_AT", "").strip()

# 마지막 갱신일. 주 1회 갱신 워크플로우가 Secret 에 기록한다.
# 만료 판정은 발급일과 갱신일 중 더 늦은 쪽을 기준으로 한다.
TOKEN_REFRESHED_AT = os.environ.get("TOKEN_REFRESHED_AT", "").strip()

# 발행·답글 실행에서 토큰을 갱신할지 여부.
#   기본 false. 매 실행 갱신은 60일 토큰을 하루 수십 번 갱신하는 셈이라
#   Meta 문서의 갱신 조건(발급 후 24시간 경과)에도 어긋나고,
#   자동 보안 시스템에 이상 패턴으로 보인다.
#   갱신은 token_refresh.yml 이 주 1회만 수행한다.
REFRESH_ON_EVERY_RUN = os.environ.get(
    "REFRESH_ON_EVERY_RUN", "false"
).strip().lower() in ("true", "1", "yes")

SECRET_REFRESHED_AT_NAME = "TOKEN_REFRESHED_AT"
TOKEN_LIFETIME_DAYS = 60

# 갱신 임계. 잔여가 이 값 이하일 때만 갱신한다.
#   판정은 날짜 계산이라 API 호출이 0회다. 매일 확인해도 비용이 없다.
#   실제 갱신은 약 50일에 1회. 임계 이후 10회의 재시도 기회가 확보된다.
TOKEN_REFRESH_THRESHOLD_DAYS = int(
    os.environ.get("TOKEN_REFRESH_THRESHOLD_DAYS", "10")
)

# 경보 임계는 갱신 임계에 맞춘다.
#   "갱신이 돌았어야 하는데 아직 안 됐다"는 신호여야 의미가 있다.
#   갱신 임계보다 넓게 잡으면 정상 상태에서 매일 경보가 울린다.
TOKEN_WARN_DAYS = TOKEN_REFRESH_THRESHOLD_DAYS   # 갱신 시도 구간 진입
TOKEN_URGENT_DAYS = 5                            # 5회 실패
TOKEN_CRITICAL_DAYS = 2                          # 재인가 임박

# ---------------------------------------------------------------------------
# Notion Tracker DB (STORY 기둥 근거)
#   스키마를 모르는 상태에서 컬럼명을 추측하지 않는다.
#   타입 기준으로 안전한 것(title/select/status/multi_select)만 기본 채택하고,
#   그 외 컬럼은 NOTION_FIELD_ALLOWLIST 에 명시할 때만 쓴다.
# ---------------------------------------------------------------------------
NOTION_DB_ID = os.environ.get("NOTION_DB_ID", "").strip()
NOTION_EPISODE_LIMIT = int(os.environ.get("NOTION_EPISODE_LIMIT", "6"))
NOTION_FIELD_ALLOWLIST = os.environ.get("NOTION_FIELD_ALLOWLIST", "").strip()

# 트래커 상태 필터. 진행중 회차를 Threads 가 먼저 언급하는 사고를 막는다.
# 속성명을 추측하지 않는다. 비워두면 필터를 적용하지 않는다.
NOTION_STATUS_PROPERTY = os.environ.get("NOTION_STATUS_PROPERTY", "발행 상태").strip()
NOTION_STATUS_VALUE = os.environ.get("NOTION_STATUS_VALUE", "완료").strip()

# ---------------------------------------------------------------------------
# 이벤트 기반 STORY 발행
#   EDT 회차가 올라오면 그 회차를 근거로 STORY 를 발행한다.
#   신규 판정은 created_time 시간창으로 한다(무상태).
# ---------------------------------------------------------------------------
EVENT_STORY_ENABLED = os.environ.get(
    "EVENT_STORY_ENABLED", "false"
).strip().lower() in ("true", "1", "yes")
EVENT_WINDOW_HOURS = float(os.environ.get("EVENT_WINDOW_HOURS", "7.2"))
EVENT_DAILY_CAP = int(os.environ.get("EVENT_DAILY_CAP", "2"))
EVENT_MIN_GAP_HOURS = float(os.environ.get("EVENT_MIN_GAP_HOURS", "4"))
ANTIBOT_EVENT_JITTER = (600, 3000)   # 10~50분
# 이벤트 슬롯(KST)과 판정 창(분). story.yml cron 과 일치해야 한다(verify_repo 검사 8).
#   v1.5.0: insights 에서 이동(이름은 insights.EVENT_SLOTS / EVENT_WINDOW_MIN 으로 유지).
#   chat_plan 이 CHAT 예약 구간을 산출하려면 이 표가 필요한데, insights 는 chat_plan 을
#   import 하므로 insights 에 두면 순환 import 가 된다.
#   판정 창 = 지터 최대 50분 + cron 지연 여유 40분. 23:17 창은 자정을 넘긴다(분 계산 % 1440).
EVENT_SLOT_TIMES: tuple[str, ...] = ("03:11", "13:29", "17:41", "23:17")
EVENT_CLASSIFY_WINDOW_MIN = 90


# ---------------------------------------------------------------------------
# CHAT (시장 잡담)
#   KST CHAT_WINDOW_START~CHAT_WINDOW_END 창의 'CHAT 구역'에서 텍스트 잡담을
#   하루 CHAT_DAILY_MIN~MAX 건 발행한다.
#   본문에 표식을 넣지 않는다. "CHAT 구역 안에서 발행된 텍스트 글 = CHAT" 으로 정의한다.
#   v1.5.0: 창 09:00~12:05 → 09:00~24:00 (마스터 결정: 창 끝은 정오가 아니라 자정이었다.
#   하루 전체에 흩어 3시간에 몰아 내는 패턴을 없앤다. DESIGN_V15_CHAT_WINDOW.md).
#   창 안에 정기·이벤트 판정 창이 들어오므로, 그 '예약 구간'(판정 창 + 앞 여유)을 뺀
#   나머지 중 CHAT_MIN_ZONE_MIN 분 이상인 구간만 CHAT 구역으로 쓴다(chat_plan.chat_zones).
#   기본 비활성. Variables CHAT_ENABLED=true 로 켠다.
# ---------------------------------------------------------------------------
CHAT_ENABLED = os.environ.get(
    "CHAT_ENABLED", "false"
).strip().lower() in ("true", "1", "yes")
CHAT_WINDOW_START = "09:00"   # KST
# KST. 끝 미포함. "24:00" = 같은 KST 날짜의 자정 직전까지. 다음 날로 넘기지 않는다
# (chat_today 집계·날짜 시드가 KST 날짜 단위라서).
CHAT_WINDOW_END = "24:00"
# v1.5.0: 정기·이벤트 판정 창 시작 전 이 분만큼도 CHAT 에서 뺀다.
#   예약 발행 직전에 CHAT 이 붙어 나가는 것을 막는다(정기 지터 최소 1분과 합쳐 6분 이상 떨어짐).
CHAT_RESERVED_MARGIN_MIN = 5
# v1.5.0: 예약 구간 사이 빈 구간이 이 분보다 짧으면 CHAT 구역으로 쓰지 않는다(판정에서도 제외).
#   트리거 1개가 준비(~1.5분)·생성(~1분)·지연·종료 여유(90초)·cron 지연(정상 0~5분)을 담으려면
#   30분은 필요하다. 짧은 틈(13:14~13:24 10분, 15:00~15:02 2분, 17:24~17:36 12분)은 빠진다.
#   판정에서도 빼는 이유: 그 틈에 들어오는 텍스트 글은 CHAT 이 아니라 크게 늦은 정기 폴백일
#   가능성이 크다(CHAT 은 구역 밖에서 게이트가 막는다).
CHAT_MIN_ZONE_MIN = 30
# v1.5.0: 시간대 표기(프롬프트 맥락·소재 풀). (이름, 시작 KST). 다음 항목 시작 전까지.
CHAT_TIME_BANDS: tuple[tuple[str, str], ...] = (
    ("오전", "09:00"), ("오후", "12:30"), ("저녁", "18:00"), ("밤", "21:00"),
)

# chat.yml cron 과 1:1 대응. 순서가 곧 트리거 번호(T1~T15).
# v1.4.0: 9개 → 15개. 평일 일일 건수 5~15건 무작위(마스터 결정, 봇 회피).
# v1.5.0: 09:02~11:50(간격 11~13분) → CHAT 구역 5곳에 길이 비례로 재배치(오전 8 · 오후 2 · 저녁 2 · 밤 3).
#   조건: 전부 CHAT 구역 안·트리거 뒤 구역 잔여 ≥ 15분, 연속 간격 ≥ 11분, 정각·반각 회피,
#   타 워크플로 cron 과 6분 이상(워치독 09:53 ↔ 09:46 = 7분, 답글 20:52 ↔ 20:44 = 8분).
#   답글(reply.yml, 같은 concurrency 그룹) 실행 구간을 피해 배치했다 — DESIGN_V15_CHAT_WINDOW.md 표.
CHAT_TRIGGERS: tuple[str, ...] = (
    "09:04", "09:26", "09:47", "10:11", "10:33", "10:56", "11:18", "11:39", "11:57",
    "15:58",
    "19:17",
    "20:44", "21:19",
    "22:36", "22:54",
)
# v1.4.0: 기본 6/8 → 5/15. daily_bounds 가 트리거 수(15) 이하로 보정한다.
CHAT_DAILY_MIN = int(os.environ.get("CHAT_DAILY_MIN", "5"))
CHAT_DAILY_MAX = int(os.environ.get("CHAT_DAILY_MAX", "15"))
# v1.2.0: 토·일(KST) 목표 건수. 휴장일에 평일과 같은 창·같은 건수로 나가는 것은
# 기계적 패턴이다. 0/0 이면 주말 CHAT 미발행.
CHAT_WEEKEND_MIN = int(os.environ.get("CHAT_WEEKEND_MIN", "2"))
CHAT_WEEKEND_MAX = int(os.environ.get("CHAT_WEEKEND_MAX", "3"))
# v1.2.0: 질문으로 닫는 비율(%). 나머지는 질문 없이 닫는다.
# 하루 여러 건(v1.4.0: 평일 5~15건)이 전부 질문으로 끝나면 같은 구조가 반복된다.
# v1.3.0: 55 → 45. 나머지는 단정·여운·혼잣말 마무리로 나눈다(chat_plan.closing_for).
CHAT_QUESTION_PCT = 45
# v1.4.0: 15 → 10. 트리거 간격이 11~13분으로 줄어 15분이면 연속 선택 트리거가 매번 간격 대기에 걸린다.
# v1.5.0: 10 → 15 복원. 트리거 간격이 18분 이상(같은 구역 안)으로 넓어졌다.
#   같은 구역의 연속 트리거 쌍은 '첫 글 최악 시각 + 15분'이 구역 끝 − 90초 안에 들어오게 배치했다.
CHAT_MIN_GAP_MIN = 15          # 직전 게시물(종류 무관)과 최소 간격(분)
# 간격이 모자라면 버리지 않고 이 한도 안에서 기다렸다 발행한다.
# 트리거 간격이 cron 지연·지터와 겹치면 간격 미달이 자주 난다.
# 버리면 일일 목표를 못 채운다(전수 테스트 시뮬레이션에서 확인, 2026-09-19).
# v1.4.0: 600 유지 — 최소 간격(10분) 전체를 기다릴 수 있는 값.
# v1.5.0: 600 → 900 — 최소 간격(15분) 전체를 기다릴 수 있는 값. 간격 대기 + 지연 최악
#   jitter_range(900) 상한 990초 + 준비·생성 여유(120초) = 1110초 < CHAT_JOB_BUDGET_SEC(1200초).
CHAT_MAX_GAP_WAIT_SEC = 900
# 발행 전 랜덤 지연(초). v1.3.0: 30~240 → 30~540. v1.4.0: 30~540 → 30~300.
# v1.5.0: 30~300 → 60~600. 발행 시각 분산을 넓힌다(트리거 시각 + 1~10분).
#   지연 상한 + 하한(11분) < 최소 트리거 간격(18분)이라 정시 실행은 다음 트리거 전에 발행을 마친다.
#   상한은 구역 끝 − 90초로 잘린다(chat_plan.jitter_range).
CHAT_JITTER = (60, 600)
CHAT_TEXT_MAX_LEN = 200
CHAT_RECENT_FOR_DEDUP = 12
CHAT_SALT = "chat"

# 근거 소스: mix(RSS·웹검색 랜덤) | rss | web | none
CHAT_SOURCE_MODE = os.environ.get("CHAT_SOURCE_MODE", "mix").strip().lower()

# 본문에 쓸 수 있는 기관·거시 이벤트 일반명사 (마스터 결정 2026-09-19: 기관명 허용)
# 기업명·인물명은 허용하지 않는다(REG-04). 숫자는 일체 금지(REG-03).
CHAT_THEME_ALLOWLIST: tuple[str, ...] = (
    "연준", "Fed", "FOMC", "한국은행", "한은", "금통위", "ECB", "일본은행", "BOJ",
    "재무부", "백악관", "의회", "OPEC",
    "금리", "물가", "인플레이션", "CPI", "PCE", "고용", "실업", "GDP", "경기",
    "유가", "원유", "환율", "달러", "엔화", "위안화", "국채", "채권", "금값", "비트코인",
    "관세", "무역", "실적", "실적 시즌", "반도체", "빅테크", "AI", "에너지", "은행",
    "부동산", "소비", "제조업", "변동성", "위험자산", "안전자산",
)
# 방향 예측 표현. 시장 전망 금지(REG-03).
CHAT_FORECAST_TERMS: tuple[str, ...] = (
    "오를 것", "오를 겁", "오르겠", "떨어질 것", "떨어질 겁", "떨어지겠",
    "빠질 것", "빠지겠", "반등할", "반등하겠", "폭락할", "폭등할",
    "상승할 것", "하락할 것", "갈 것 같", "간다고 봅", "바닥", "고점",
)
# 기업명·인물명 차단 목록(휴리스틱). 영문 고유명은 lint_chat 이 허용목록 대조로 따로 잡는다.
#   v1.1.1: 일반어와 겹치는 항목을 분리했다(Actions dry_run 검토에서 '전자(前者)' 오차단 확인).
#     - 단독 차단: 일반어와 겹치지 않는 고유명
#     - 접미 차단: 앞 글자에 붙어 있을 때만 차단 (삼성전자 O / "전자 쪽" X)
#     - 단어 차단: 뒤에 한글이 2자 이상 붙으면 다른 단어로 본다 (메타가 O / 메타버스 X)
#     - '알파벳'은 일반명사라 제외(기업은 '구글'로 잡는다)
CHAT_ENTITY_TERMS: tuple[str, ...] = (
    "삼성", "하이닉스", "엔비디아", "테슬라", "마이크로소프트", "구글",
    "아마존", "넷플릭스", "브로드컴", "TSMC", "인텔", "현대차", "카카오", "네이버",
    "파월", "트럼프", "바이든", "옐런", "베선트", "머스크", "버핏", "이창용",
)
CHAT_ENTITY_SUFFIXES: tuple[str, ...] = ("전자", "그룹", "홀딩스", "증권", "자산운용")
CHAT_ENTITY_WORDS: tuple[str, ...] = ("메타", "애플")

# 뉴스 RSS. URL 은 Variables 로 주입한다(제공처 교체에 코드 수정 불필요).
# 여러 개는 | 로 구분. 비어 있으면 RSS 소스는 '실패'로 처리되어 폴백한다.
MOOD_RSS_URLS: tuple[str, ...] = tuple(
    u.strip() for u in os.environ.get("MOOD_RSS_URLS", "").split("|") if u.strip()
)
MOOD_RSS_MAX_ITEMS = 10
MOOD_RSS_MAX_AGE_HOURS = 24

# Claude 웹 검색(서버 도구). 마스터 결정 2026-09-19: Supabase 대신 CLAUDE_AI_KEY 로 조회.
#   web_search_20250305 를 쓴다. 20260209 이후 버전은 allowed_callers 기본값이
#   code_execution 이라 별도 도구 구성이 필요하다(공식 문서 확인).
#   과금: 검색 1,000회당 $10 + 토큰. 호출당 검색 횟수를 max_uses 로 제한한다.
#   조직 관리자가 Console 에서 웹 검색을 켜야 한다. 꺼져 있으면 400.
MOOD_WEB_TOOL_TYPE = "web_search_20250305"
MOOD_WEB_MAX_USES = int(os.environ.get("MOOD_WEB_MAX_USES", "2"))

HTTP_TIMEOUT_SEC = 20
HTTP_RETRY_COUNT = 3
HTTP_RETRY_BACKOFF_SEC = 3

# ---------------------------------------------------------------------------
# 발행 정책
# ---------------------------------------------------------------------------
# 링크는 본문이 아니라 셀프 리플라이에 배치한다.
LINK_PLACEMENT_SELF_REPLY = True

# v1.2.0: 링크 셀프 리플라이 첫 줄 문구 풀. 매일 같은 문장은 동일 문구 금지 원칙 위반.
# run_index 로 회전한다. 링크 줄 형식은 고정.
REPLY_LEADS: tuple[str, ...] = (
    "매일 올리는 곳입니다.",
    "만화랑 쇼츠는 여기 올리고 있어요.",
    "매일 연재 중인 곳입니다.",
    "궁금하시면 여기서 보실 수 있어요.",
    "작업물은 여기 모아두고 있습니다.",
    "매일 조금씩 쌓아가는 곳입니다.",
)
# 길이 6: CLOSING_PATTERN(7)·REPLY_LAYOUTS(5) 와 서로소 — 문구·배치·마무리가 고정 짝이 되지 않는다.

# v1.3.0: 링크 줄 배치 5종. 링크 두 개(YouTube·X)는 항상 포함한다(유입 목적 유지).
#   {lead} 문구, {yt} YouTube URL, {x} X URL.
REPLY_LAYOUTS: tuple[str, ...] = (
    "{lead}\nYouTube: {yt}\nX: {x}",
    "{lead}\n\n유튜브 {yt}\nX {x}",
    "{lead}\n{yt}\n{x}",
    "{lead}\n유튜브는 여기 {yt}\nX는 여기 {x}",
    "{lead}\n\nYouTube {yt}\nX {x}",
)

# 정기·이벤트 글 마무리 패턴. run_index % 길이로 고른다.
#   v1.3.0: Q=질문, S=단정, T=여운, A=혼잣말. 길이 7 은 로테이션(8)·리플 문구(6)와 서로소.
#   질문 3/7 ≈ 43% (v1.2.0 60%).
CLOSING_PATTERN: tuple[str, ...] = ("Q", "S", "T", "Q", "A", "S", "Q")

# 홍보형 1 : 관찰형 3 비율. day_of_year % PROMO_CYCLE == 0 이면 홍보형.
PROMO_CYCLE = 4

# ---------------------------------------------------------------------------
# 금칙어 — 투자조언/유사투자자문 및 인게이지먼트 베이트 회피
# ---------------------------------------------------------------------------
# 자본시장법 제101조: 대가를 받고 투자판단에 관한 조언을 업으로 하면 신고 의무.
# 무료 발행이라 현 단계에서 해당은 아니나, 향후 유료화 시 과거 게시물이
# 함께 판단 대상이 되므로 처음부터 종목/목표가/매매권유 표현을 배제한다.
FORBIDDEN_ADVICE_TERMS = (
    "매수", "매도", "목표가", "추천주", "종목추천", "손절가",
    "익절", "풀매수", "몰빵", "수익보장", "확정수익", "리딩",
)

# Phase 0: 권유형 구절. 금칙어 단어 없이도 매매를 권하는 문장을 막는다.
#   공백을 하나로 접은 본문에서 찾는다(content._fold). 모든 발행 경로(lint)에 적용된다.
FORBIDDEN_ADVICE_PHRASES = (
    "담아볼 만", "담아 볼 만", "비중을 늘", "비중 늘리", "비중을 줄", "비중 줄이",
    "사 두면", "사두면", "사 둘 만", "사둘 만", "들어가도 돼", "들어가도 될",
    "들어가셔도", "사셔도", "파셔도", "사도 돼", "사도 될", "팔아도 돼", "팔아도 될",
    "지금 사세요", "지금 파세요", "지금이 기회",
)

# Threads가 다운랭크하는 저품질 참여 유도 표현.
FORBIDDEN_BAIT_TERMS = (
    "댓글 남기면", "좋아요 누르면", "동의하면 댓글",
    "1번 2번 골라", "팔로우하면", "선착순",
)

# v1.3.0: AI 가 쓴 티가 나는 표현. 이전에는 프롬프트 지시만 있었고 린트가 없었다
#   (정적 폴백에 "여러분" 이 들어 있었다). 원글·답글·폴백 모두 lint() 로 막는다.
FORBIDDEN_AI_TELL_TERMS = (
    "여러분", "것은 어떨까요", "살펴보겠습니다", "알아보겠습니다", "—",
)

# ---------------------------------------------------------------------------
# 문체 축 (v1.3.0)
#   글마다 길이·줄바꿈을 날짜·실행 시드로 뽑아 '# 이번 글 형식' 블록으로 주입한다.
#   (이름, 가중치). 가중치 합은 자유.
# ---------------------------------------------------------------------------
STYLE_LENGTH_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("one", 25), ("short", 45), ("normal", 30),
)
CHAT_STYLE_LENGTH_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("one", 35), ("short", 50), ("normal", 15),
)
STYLE_LAYOUT_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("lines", 45), ("block", 30), ("mixed", 25),
)
# 반복 린트: 최근 글 몇 건과 비교할지. 첫 어절이 같거나, 끝맺음이 이 중 2건 이상과 같으면 재생성.
REPETITION_LOOKBACK = 5
REPETITION_ENDING_MAX = 2   # 최근 5건 중 3건 이상 같은 끝맺음이면 재생성

# 답글 문체 축: 범주별 (길이 이름, 가중치)
#   v1.4.0: 댓글 ID 해시만으로 길이를 고르던 방식(tiny 30/one 45/two 25) → 댓글 내용으로 범주를
#   먼저 정하고 범주 안에서만 해시로 변주한다(style.reply_kind). 범주 이름은 style.REPLY_KINDS.
REPLY_LENGTH_WEIGHTS_BY_KIND: dict[str, tuple[tuple[str, int], ...]] = {
    "reaction": (("react", 1),),
    "short": (("tiny", 1),),
    "question": (("one", 60), ("two", 40)),
    "long": (("one", 45), ("two", 55)),
    "normal": (("tiny", 35), ("one", 65)),
}
REPLY_ASK_PCT = 35   # 되묻기를 허용하는 비율(%). 보통·긴 댓글에만 적용. 나머지 범주는 되묻지 않는다.


# ---------------------------------------------------------------------------
# v1.7.0 60초 숏폼 (DESIGN_V17_SHORTS.md)
#   Facebook 전용 값은 FACE_ 접두. 영상 파이프라인 공통 값은 SHORTS_ 접두.
#   기본값은 모두 '움직이지 않음'. 판정은 safety.py · shorts_plan.py 에서 한다.
# ---------------------------------------------------------------------------
# 영상 생성(대본·이미지·TTS·렌더) 허용. Meta 쓰기와 무관하므로 킬 스위치와 별개로 둔다.
SHORTS_BUILD_ENABLED = _bool_env("SHORTS_BUILD_ENABLED", False)
# Threads 동영상 게시 허용(계정 하루 총량 DAILY_POST_BUDGET 안에서만, 하루 최대 1편).
SHORTS_THREADS_ENABLED = _bool_env("SHORTS_THREADS_ENABLED", False)
# Facebook 페이지 릴스 게시 허용.
FACE_ENABLED = _bool_env("FACE_ENABLED", False)
# Facebook 자동 게시 시작일(KST, YYYY-MM-DD). 비우면 0편(램프 미시작). 형식 오류도 0편(안전 측).
FACE_RAMP_START = os.environ.get("FACE_RAMP_START", "").strip()
# Facebook 하루 릴스 상한(램프 최종 단계). 해석 불가 값은 기본값.
FACE_DAILY_MAX = _safe_int_env("FACE_DAILY_MAX", 3)
# 램프: (시작일부터 경과 주 수 상한(미만), 하루 편수). 마지막 단계는 FACE_DAILY_MAX 로 제한.
#   W1~W2 1편 · W3~W6 2편 · W7~ 3편. 수치는 판단값(Meta 비공개) — DESIGN_V17_SHORTS.md §1.
FACE_RAMP_STEPS: tuple[tuple[int, int], ...] = ((2, 1), (6, 2), (10_000, 3))

FACE_GRAPH_BASE = "https://graph.facebook.com/v25.0"          # Reels API 공식 예시 버전
FACE_RUPLOAD_BASE = "https://rupload.facebook.com/video-upload/v25.0"
FACE_REELS_LIST_LIMIT = 25
# v1.8.6: 목록 응답 필드 명시(문서 예시 기본 필드는 id·updated_time — description 이 없으면 중복 확인이 무력화된다)
FACE_REELS_LIST_FIELDS = "id,description,updated_time"
FACE_STATUS_POLL_SEC = 20
FACE_STATUS_MAX_SEC = 600

# v1.9.0 Instagram 릴스 (Instagram API with Facebook Login — 페이지 토큰 FACE_PAGE_TOKEN 재사용)
#   필요 권한: instagram_basic · instagram_content_publish · pages_read_engagement
#   IG 사용자 ID 는 실행 시 GET /{page_id}?fields=instagram_business_account 로 찾는다(새 Secret 없음).
#   Facebook 릴스로 나가는 영상·캡션을 그대로 올린다. 하루 편수는 INSTA_DAILY_MAX 와 Facebook 편수 중 작은 쪽.
INSTA_ENABLED = _bool_env("INSTA_ENABLED", False)
INSTA_DAILY_MAX = _safe_int_env("INSTA_DAILY_MAX", 1)
INSTA_GRAPH_BASE = FACE_GRAPH_BASE
INSTA_RUPLOAD_BASE = "https://rupload.facebook.com/ig-api-upload/v25.0"   # 문서: ig-api-upload/<버전>/<컨테이너>
INSTA_SHARE_TO_FEED = True        # 피드·릴스 탭 모두 노출 후보
INSTA_IS_AI_GENERATED = True      # Meta AI 생성 표시(리스크 가드레일: 투명성 우선)
INSTA_MEDIA_LIST_LIMIT = 25       # 중복 확인용 최근 게시물 수
# 문서 권장: 컨테이너 상태는 1분에 한 번, 5분 이내로 확인. 넘기면 게시하지 않는다(컨테이너는 비공개로 남음).
INSTA_STATUS_POLL_SEC = 60
INSTA_STATUS_MAX_SEC = 300

# 영상 규격 — Facebook 릴스·Threads 공통으로 만족하는 값
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
AUDIO_SAMPLE_RATE = 48_000        # Facebook 릴스 요구(48kHz). YouTube 렌더러(44.1kHz)와 다름
AUDIO_BITRATE = "128k"
VIDEO_MIN_SEC = 55.0
VIDEO_MAX_SEC = 60.0
# GitHub 는 100MiB 넘는 파일 push 를 거부한다(Threads 공개 URL 경로). 렌더 비트레이트 상한(6Mbps)으로 60초 ≈ 45MB 이하.
VIDEO_MAX_BYTES = 95 * 1024 * 1024
VIDEO_MAXRATE = "6M"
VIDEO_BUFSIZE = "12M"

# 생성 모델 — 기본값은 investment_comic_tube 운영 모델(healthcheck EXPECTED_MODELS 로 확인한 값).
#   다른 모델로 바꿀 때는 Variables 로만 바꾼다(추측한 모델 ID 를 코드에 넣지 않는다).
SHORTS_IMAGE_MODEL = os.environ.get("SHORTS_IMAGE_MODEL", "").strip() or "gemini-3.1-flash-image"
SHORTS_TTS_MODEL = os.environ.get("SHORTS_TTS_MODEL", "").strip() or "gemini-3.1-flash-tts-preview"
SHORTS_TTS_VOICE = os.environ.get("SHORTS_TTS_VOICE", "").strip() or "Charon"
# v1.8.4 Q2-b(마스터 승인): 5 → 7장. 같은 그림이 12~14초 이어지던 문제(운영 베타) 해소. 장당 약 $0.067 추가.
SHORTS_IMAGE_COUNT = 7            # 편당 생성 이미지 수(비트에 재사용)
SHORTS_SCRIPT_ATTEMPTS = 3        # 대본 생성 최대 시도
# v1.8.2 운영 베타: Claude Sonnet 5 는 적응형 사고(thinking)가 기본으로 켜져 있고(effort high), 사고 토큰도
#   max_tokens 에 포함된다(공식 문서 Thinking · What's new in Claude Sonnet 5). 1500 이면 사고만으로 소진돼
#   text 블록 없이 끝날 수 있다 → 사고 + 대본 JSON 이 함께 들어갈 여유를 둔다. 응답이 길어지므로 시간 제한도 늘린다.
# 2026-12-23: 8000 도 부족했다(run 51207411904, sv-20261223-1) — 1차 시도는 사고+대본 3979 토큰으로
#   끝났지만, 검증 실패 뒤 재시도에서는 사고만 8000 을 채워 text 블록이 사라지거나 JSON 이 잘렸다.
#   공식 문서: 사고가 한도의 큰 몫을 쓰면 '사고만 하다 잘린 응답 + stop_reason=max_tokens' 가 나오며
#   max_tokens 를 올리거나 effort 를 낮추면 해소된다(Sonnet 5 최대 출력 128K). 모델의 사고 기본값
#   (effort)은 그대로 두고, p76 원고와 같은 16000 으로 두 배 여유를 둔다. 필요하면 env 로 조절한다.
SHORTS_SCRIPT_MAX_TOKENS = _int_env("SHORTS_SCRIPT_MAX_TOKENS", 16000)
SHORTS_SCRIPT_TIMEOUT_SEC = 180
# 2순위(리팩토링): 응답이 max_tokens 에서 잘린 뒤 재시도에서 쓸 effort 하향 사다리.
#   공식 문서(Effort · Adaptive thinking): Claude Sonnet 5 의 effort 기본값은 high 이고, 요청 본문의
#   output_config.effort 로 low·medium·high·xhigh·max 를 지정한다. effort 를 낮추면 사고 깊이와 전체 출력이
#   함께 줄어 max_tokens 안에 대본이 들어올 여지가 커진다(문서: 사고가 한도를 채우면 effort 를 낮춘다).
#   첫 시도는 지금처럼 파라미터를 보내지 않는다(모델 기본값 high 유지).
#   Variables SHORTS_SCRIPT_EFFORT_LADDER (쉼표 목록, 기본 "medium,low"). 잘림 1회 → 첫 값,
#   2회 → 다음 값, 그 뒤에는 마지막 값을 유지한다. effort 를 받지 않는 모델로 CLAUDE_MODEL 을 바꾼다면
#   이 사다리를 비우지 말고 그 모델이 받는 단계로 맞춘다(모르는 단계는 무시되고 남는 값이 없으면 기본값).
SHORTS_SCRIPT_EFFORT_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max")


def _effort_ladder_env(name: str, default: str) -> tuple[str, ...]:
    """쉼표 목록 Variable → 알려진 effort 단계만 남긴 튜플. 비었거나 모두 틀리면 기본값."""
    raw = os.environ.get(name, "").strip() or default
    valid = tuple(x.strip().lower() for x in raw.split(",") if x.strip().lower() in SHORTS_SCRIPT_EFFORT_LEVELS)
    return valid or tuple(default.split(","))


SHORTS_SCRIPT_EFFORT_LADDER: tuple[str, ...] = _effort_ladder_env("SHORTS_SCRIPT_EFFORT_LADDER", "medium,low")
SHORTS_TTS_ATTEMPTS = 2

# 게시 시간대(KST)와 편간 간격
# DN2026_0002 : 채널별 게시 시간대 분리 (마스터 결정 2026-10-05)
#   - Threads 동영상: 기존 10:00~22:00 유지
#   - Facebook 릴스 : ICG 웹툰 X 발행(월~토 KST 06:06)에 맞춰 06:06 시작 (첫 편 지연 — DN2026_0004 로 1~10분)
SHORTS_PUBLISH_WINDOW = ("10:00", "22:00")          # Threads
SHORTS_FACE_PUBLISH_WINDOW = ("06:06", "22:00")     # DN2026_0002 : Facebook
# DN2026_0004 (2026-10-05 마스터 결정) — 게시 대기 단축
#   - 수동 즉시 게시(timing=now): 첫 편 지연 없이 바로 게시 (shorts_plan.publish_schedule immediate)
#   - 그 외 모든 지연(정기 첫 편 · 편간 간격)은 안티봇 무작위 1~10분
#   - 이전 값: 첫 편 5~40분 · 편간 120~200분 · 간격 하한 90분
SHORTS_FIRST_JITTER_MIN = (1, 10)
SHORTS_GAP_MIN = (1, 10)
SHORTS_GAP_FLOOR_MIN = 1        # 남은 시간에 맞추려 간격을 줄일 때의 하한(미만이면 뒤 편을 뺀다)
# publish job timeout(350분) − 준비 여유(약 5분) − 마지막 편 최악 소요(FB 업로드 10 + 처리 10 + Threads 약 15분)
#   마지막 편 "시작"이 이 안에 들어오면 job 이 끝까지 돈다(점검 2026-10-04: 330 → 300).
SHORTS_JOB_BUDGET_MIN = 300
# DN2026_0002 : 기본값 1 → 0. 휴식일은 shorts.yml cron 의 일요일 제외(월~토)로 고정한다(ICG 와 동일).
SHORTS_WEEKLY_REST_DAYS = _int_env("SHORTS_WEEKLY_REST_DAYS", 0)
SHORTS_REST_SALT = "shorts-rest"

# Threads 동영상
MEDIA_TYPE_VIDEO = "VIDEO"
CONTAINER_WAIT_VIDEO_SEC = 60
CONTAINER_POLL_MAX_VIDEO_SEC = 600
SHORTS_MEDIA_BRANCH = "shorts-media"

# 캡션 끝에 붙이는 AI 사용 고지(Meta AI 표시 의무 — 앱 수동 표시와 병행)
SHORTS_AI_NOTICE = "AI 음성과 AI 이미지로 제작했습니다."
SHORTS_CAPTION_MAX_LEN = 300
# 숏폼 대사·자막에서 추가로 허용하는 영문 단어(캐릭터 이름). CHAT 허용목록에 더한다.
SHORTS_EXTRA_LATIN: tuple[str, ...] = ("EDT",)
# 캐릭터(마스터 결정 2026-10-04): Facebook 영상에는 GOC 만 등장한다. Facebook 에 안 가는 영상(Threads 단독)은 EDT.
CHARACTER_EDT = "EDT"
CHARACTER_GOC = "GOC"
FACE_CHARACTER = CHARACTER_GOC


# ---------------------------------------------------------------------------
# v1.8.0 Facebook 숏폼 스토리 연속성 — Notion 회차 원장 (DESIGN_V18_FACE_STORY.md)
#   마스터 결정 2026-10-04: 저장소 도입 A안, Facebook 기준 단독 DB. 기존 Tracker DB(NOTION_DB_ID)와 분리.
# ---------------------------------------------------------------------------
FACE_STORY_ENABLED = _bool_env("FACE_STORY_ENABLED", False)
# Secret. Facebook 회차 원장 DB ID. 토큰은 기존 NOTION_TOKEN 을 쓴다(새 DB 에 통합 연결 필요).
FACE_NOTION_DB_ID = os.environ.get("FACE_NOTION_DB_ID", "").strip()
# 프롬프트에 넣는 지난 이야기 건수(1~5).
FACE_STORY_LOOKBACK = max(1, min(5, _safe_int_env("FACE_STORY_LOOKBACK", 3)))
# 떡밥 강제 회수 기준(떡밥을 연 뒤 지난 F1 회차 수, 2~10). 상세설계 D3 기본 5.
FACE_THREAD_MAX_EPISODES = max(2, min(10, _safe_int_env("FACE_THREAD_MAX_EPISODES", 5)))
# 열린 떡밥을 찾으려고 읽는 게시완료 F1 행 수. 강제 회수 기준보다 커야 떡밥을 놓치지 않는다.
FACE_STORY_SCAN_ROWS = 12
