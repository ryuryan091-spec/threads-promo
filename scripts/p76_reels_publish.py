"""사건파일76 릴스 — Drive 사건파일76-Reels_Inbox → Facebook 사건파일76 페이지 게시 브릿지 (v0.1.0).

설계: work/p76-reels/design-v1.0.md §3 · §4 (threads-promo 신규 1파일. 기존 src/·p76/ 0줄 수정)

역할
    피클이 Drive `사건파일76-Reels_Inbox` 에 올린 완성 mp4(file_id) 와 meta.json(meta_id) 을 내려받아
    sha256·크기·ffprobe 규격을 검증한 뒤, 기존 `src.face_client.FaceClient` 를 **무수정 import** 하고
    `FACE_PAGE76_ID`/`FACE_PAGE76_TOKEN` 을 주입한 서브클래스 `P76FaceClient` 로 Facebook 릴스
    (video_reels) 를 게시한다. finish 요청에만 `is_ai_generated=true` 를 더한다(서브클래스 재정의).

안전장치 (설계 v1.0 §1)
    1. fail-closed — meta 스키마·sha256·크기·ffprobe 규격(9:16 · ≥540×960 · 3~90초 · 24~60fps) 중
       하나라도 어긋나면 게시 시도 전 중단(exit 2).
    2. 중복 이중 방어 — 원장(round · caption_sha256) + FaceClient.recent_reels() 설명 해시 대조.
    3. 승인 게이트 — P76_REELS_DRY_RUN 기본 true. live 는 (DRY_RUN=false) AND (P76_REELS_ENABLED=true).
    4. 쓰기 재시도 없음 — FaceClient._send(retry=False) 경로 그대로. 결과 미확정은 원장 '확인필요'
       (재게시 금지) 로 남기고 reconcile_video_id 로만 닫는다. code=100 도 같은 처리.
    5. 공개 로그 최소화 — 토큰·캡션·제목·메타 원문은 로그에 남기지 않는다(회차·상태·코드만).

입력(환경변수)
    P76_REELS_ENABLED          기본 false — 마스터 킬 스위치(live 는 true 여야)
    P76_REELS_DRY_RUN          기본 true  — true 면 ①~④ 검증만(쓰기 0)
    P76_REELS_FILE_ID          Drive mp4 파일 ID
    P76_REELS_META_ID          Drive meta.json 파일 ID
    P76_REELS_RECONCILE_VIDEO_ID  이전 '확인필요' 건 재확인(읽기 전용, 선택)
    P76_REELS_LEDGER_PATH      기본 artifacts/p76reels/ledger.json (Actions cache 로 보존)
    FACE_PAGE76_ID / FACE_PAGE76_TOKEN  — FACE_PAGE_ID / FACE_PAGE_TOKEN(Tiger18272) 은 쓰지 않는다.

원장
    {"version": 1, "entries": [{"round", "caption_sha256", "video_sha256", "state", "video_id",
                                "run_id", "attempt", "at", "note"}]}
    state: publishing | published | 확인필요 | failed

종료 코드
    0  게시 성공 · skip(이미 게시) · dry_run 통과 · reconcile 로 닫음
    2  입력·검증 실패 (게시 시도 없음)
    4  게시 실패 확정 또는 결과 미확인(확인필요 — 재게시 금지) · reconcile 미확정
    7  회로 차단 — 토큰 무효(code 190/HTTP 401)·차단(code 200), 이번 실행의 쓰기 전면 중단
    1  그 밖의 예기치 못한 오류
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src import config, safety  # noqa: E402
from src.face_client import FaceApiError, FaceClient, _send  # noqa: E402

VERSION = "0.1.0"

log = logging.getLogger("p76_reels_publish")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INVALID = 2
EXIT_FAILED = 4
EXIT_TRIPPED = 7

DRIVE_DOWNLOAD_URL = "https://drive.google.com/uc?export=download&confirm=t&id={file_id}"
MAX_VIDEO_BYTES = 120 * 1024 * 1024
MAX_META_BYTES = 1024 * 1024
DEFAULT_LEDGER_PATH = "artifacts/p76reels/ledger.json"

META_SCHEMA = "p76-reels-meta/v1"

STATE_PUBLISHING = "publishing"
STATE_PUBLISHED = "published"
STATE_PENDING = "확인필요"
STATE_FAILED = "failed"
BLOCKING_STATES = frozenset({STATE_PUBLISHED, STATE_PENDING, STATE_PUBLISHING})

_FILE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
# 설계 §2-2: p76_<NNN>.mp4 — 파일럿은 p76_057_pilot.mp4 처럼 _pilot 접미를 허용한다.
_VIDEO_FILE_RE = re.compile(r"^p76_(\d{3})(?:_pilot)?\.mp4$")

_MIN_WIDTH = 540
_MIN_HEIGHT = 960
_RATIO = 9 / 16
_RATIO_TOL = 0.01
_MIN_DURATION = 3.0
_MAX_DURATION = 90.0
_MIN_FPS = 24.0
_MAX_FPS = 60.0


class BridgeError(RuntimeError):
    """게시 전 단계에서 확인된 차단 사유 (사람이 읽을 수 있는 메시지. 캡션·토큰은 담지 않는다)."""


# ---------------------------------------------------------------------------
# meta 검증 (§2-2)
# ---------------------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_meta(meta: dict) -> dict[str, Any]:
    """meta.json 을 검증하고 정규화된 값으로 돌려준다 (fail-closed)."""
    if not isinstance(meta, dict):
        raise BridgeError("meta JSON 최상위는 객체여야 합니다")
    if meta.get("schema") != META_SCHEMA:
        raise BridgeError("meta.schema 는 'p76-reels-meta/v1' 이어야 합니다")

    round_ = meta.get("round")
    if not _is_int(round_) or not 1 <= round_ <= 999:
        raise BridgeError("meta.round 는 1~999 정수여야 합니다")

    title = meta.get("title")
    if not isinstance(title, str) or not 1 <= len(title) <= 120:
        raise BridgeError("meta.title 은 1~120자 문자열이어야 합니다")

    video_file = meta.get("video_file")
    if not isinstance(video_file, str):
        raise BridgeError("meta.video_file 누락")
    match = _VIDEO_FILE_RE.fullmatch(video_file)
    if not match:
        raise BridgeError("meta.video_file 형식 오류(p76_<NNN>.mp4)")
    if int(match.group(1)) != round_:
        raise BridgeError("meta.video_file 의 회차가 meta.round 와 다릅니다")

    sha256 = meta.get("sha256")
    if not isinstance(sha256, str) or not _SHA256_RE.fullmatch(sha256.lower()):
        raise BridgeError("meta.sha256 누락 또는 형식 오류")
    sha256 = sha256.lower()

    size_bytes = meta.get("size_bytes")
    if not _is_int(size_bytes) or not 0 < size_bytes <= MAX_VIDEO_BYTES:
        raise BridgeError("meta.size_bytes 는 120MB 이하 양의 정수여야 합니다")

    duration_sec = meta.get("duration_sec")
    if not _is_number(duration_sec) or not _MIN_DURATION <= float(duration_sec) <= _MAX_DURATION:
        raise BridgeError("meta.duration_sec 는 3~90 범위여야 합니다")

    width = meta.get("width")
    height = meta.get("height")
    if not _is_int(width) or not _is_int(height) or width <= 0 or height <= 0:
        raise BridgeError("meta.width/height 형식 오류")
    if width < _MIN_WIDTH or height < _MIN_HEIGHT:
        raise BridgeError("meta.width/height 가 최소 540×960 미만입니다")
    if abs((width / height) - _RATIO) > _RATIO * _RATIO_TOL:
        raise BridgeError("meta.width/height 가 9:16 비율 ±1% 를 벗어났습니다")

    fps = meta.get("fps")
    if not _is_number(fps) or not _MIN_FPS <= float(fps) <= _MAX_FPS:
        raise BridgeError("meta.fps 는 24~60 범위여야 합니다")

    if meta.get("ai_generated") is not True:
        raise BridgeError("meta.ai_generated 가 true 가 아닙니다 — AI 고지 필수")

    caption = meta.get("caption")
    if not isinstance(caption, str) or not caption.strip():
        raise BridgeError("meta.caption 누락")
    if len(caption) > 2200:
        raise BridgeError("meta.caption 이 2200자를 넘습니다")

    narration = meta.get("narration")
    if narration is not None and (
        not isinstance(narration, list) or not all(isinstance(n, str) for n in narration)
    ):
        raise BridgeError("meta.narration 은 문자열 배열이어야 합니다")

    for key in ("source_doc", "notion_row"):
        value = meta.get(key)
        if value is not None and not isinstance(value, str):
            raise BridgeError(f"meta.{key} 는 문자열이어야 합니다")

    return {
        "round": round_,
        "title": title,
        "video_file": video_file,
        "sha256": sha256,
        "size_bytes": size_bytes,
        "duration_sec": float(duration_sec),
        "width": width,
        "height": height,
        "fps": float(fps),
        "caption": caption,
        "caption_sha256": hashlib.sha256(caption.strip().encode("utf-8")).hexdigest(),
        "ai_generated": True,
    }


# ---------------------------------------------------------------------------
# Drive 다운로드 (§2-3)
# ---------------------------------------------------------------------------


def drive_download_url(file_id: str) -> str:
    file_id = (file_id or "").strip()
    if not _FILE_ID_RE.fullmatch(file_id):
        raise BridgeError("file_id 형식이 올바르지 않습니다")
    return DRIVE_DOWNLOAD_URL.format(file_id=quote(file_id))


def fetch_meta(meta_id: str, *, session=None) -> dict:
    """Drive meta.json 수신 — 1MB 상한 → JSON 파싱."""
    url = drive_download_url(meta_id)
    getter = session.get if session is not None else requests.get
    try:
        resp = getter(url, timeout=60, allow_redirects=True)
    except Exception as exc:  # noqa: BLE001
        raise BridgeError(f"meta 다운로드 실패: {type(exc).__name__}") from exc
    status = getattr(resp, "status_code", 200)
    if status != 200:
        raise BridgeError(f"meta 다운로드 실패 HTTP {status}")
    headers = getattr(resp, "headers", {}) or {}
    ctype = str(headers.get("Content-Type") or "").lower()
    if "text/html" in ctype:
        raise BridgeError("meta 다운로드 응답이 HTML 문서입니다 — Drive 공유 설정 확인 필요")
    declared = headers.get("Content-Length")
    if declared is not None:
        try:
            if int(declared) > MAX_META_BYTES:
                raise BridgeError("meta.json 이 1MB 를 넘습니다")
        except ValueError:
            pass
    text = getattr(resp, "text", "") or ""
    if len(text.encode("utf-8")) > MAX_META_BYTES:
        raise BridgeError("meta.json 이 1MB 를 넘습니다")
    try:
        meta = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise BridgeError("meta JSON 파싱 실패") from exc
    if not isinstance(meta, dict):
        raise BridgeError("meta JSON 최상위는 객체여야 합니다")
    return meta


def download_video(url: str, dest: Path | str, *, max_bytes: int = MAX_VIDEO_BYTES,
                   session=None, timeout: int = 180) -> dict:
    """mp4 스트리밍 다운로드(120MB 상한 초과 즉시 중단). 반환: {"size", "sha256"}."""
    get = session.get if session is not None else requests.get
    try:
        resp = get(url, stream=True, timeout=timeout, allow_redirects=True)
    except Exception as exc:  # noqa: BLE001
        raise BridgeError(f"영상 다운로드 실패: {type(exc).__name__}") from exc
    with resp:
        status = getattr(resp, "status_code", 200)
        if status != 200:
            raise BridgeError(f"영상 다운로드 실패 HTTP {status}")
        headers = getattr(resp, "headers", {}) or {}
        ctype = str(headers.get("Content-Type") or "").lower()
        if "text/html" in ctype:
            raise BridgeError("다운로드 응답이 HTML 문서입니다 — Drive 공유 설정 확인 필요")
        declared = headers.get("Content-Length")
        if declared is not None:
            try:
                if int(declared) > max_bytes:
                    raise BridgeError("영상이 120MB 상한을 넘습니다")
            except ValueError:
                pass
        digest = hashlib.sha256()
        size = 0
        with open(dest, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if not chunk:
                    continue
                size += len(chunk)
                if size > max_bytes:
                    raise BridgeError("영상이 120MB 상한을 넘습니다")
                digest.update(chunk)
                fh.write(chunk)
    if size == 0:
        raise BridgeError("내려받은 영상이 0바이트입니다")
    return {"size": size, "sha256": digest.hexdigest()}


# ---------------------------------------------------------------------------
# ffprobe 규격 검사 (§3-2 3)
# ---------------------------------------------------------------------------


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_rate(value: Any) -> float | None:
    """ffprobe 프레임 레이트('30/1', '30000/1001') → float. 0/0 등은 None."""
    if not isinstance(value, str) or not value.strip():
        return None
    num, _, den = value.partition("/")
    try:
        n = float(num)
        d = float(den) if den else 1.0
    except ValueError:
        return None
    if d == 0:
        return None
    return n / d


def probe_video(path: Path) -> dict[str, Any]:
    """ffprobe 로 컨테이너·스트림 정보를 읽는다. ffprobe 미설치·해석 불가는 BridgeError."""
    exe = shutil.which("ffprobe")
    if not exe:
        raise BridgeError("ffprobe 미설치 — 규격 검사 불가로 중단")
    try:
        proc = subprocess.run(
            [exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BridgeError(f"ffprobe 실행 실패: {type(exc).__name__}") from exc
    if proc.returncode != 0:
        raise BridgeError(f"ffprobe 실패(rc={proc.returncode}) — mp4 해석 불가")
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        raise BridgeError("ffprobe 출력 파싱 실패") from exc
    streams = data.get("streams") or []
    video = next(
        (s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), None
    )
    if video is None:
        raise BridgeError("비디오 스트림이 없습니다")
    fmt = data.get("format") or {}
    fps = None
    for key in ("avg_frame_rate", "r_frame_rate"):
        rate = _parse_rate(video.get(key))
        if rate is not None and rate > 0:
            fps = rate
            break
    return {
        "format_name": str(fmt.get("format_name") or ""),
        "duration_sec": _to_float(fmt.get("duration") or video.get("duration")),
        "width": _to_int(video.get("width")),
        "height": _to_int(video.get("height")),
        "fps": fps,
        "video_codec": str(video.get("codec_name") or ""),
        "audio": any(isinstance(s, dict) and s.get("codec_type") == "audio" for s in streams),
    }


def check_probe(probe: dict[str, Any]) -> None:
    """ffprobe 결과가 릴스 규격인지 검사한다 (fail → BridgeError)."""
    names = [p.strip() for p in str(probe.get("format_name") or "").split(",") if p.strip()]
    if "mp4" not in names:
        raise BridgeError(f"컨테이너가 mp4 가 아닙니다({probe.get('format_name') or '-'})")
    width = probe.get("width")
    height = probe.get("height")
    if not _is_int(width) or not _is_int(height) or width < _MIN_WIDTH or height < _MIN_HEIGHT:
        raise BridgeError(f"해상도가 최소 540×960 미만입니다({width}×{height})")
    if abs((width / height) - _RATIO) > _RATIO * _RATIO_TOL:
        raise BridgeError(f"9:16 비율 ±1% 를 벗어났습니다({width}×{height})")
    duration = probe.get("duration_sec")
    if not _is_number(duration) or not _MIN_DURATION <= float(duration) <= _MAX_DURATION:
        raise BridgeError(f"길이가 3~90초 범위를 벗어났습니다({duration})")
    fps = probe.get("fps")
    if not _is_number(fps) or not _MIN_FPS <= float(fps) <= _MAX_FPS:
        raise BridgeError(f"fps 가 24~60 범위를 벗어났습니다({fps})")


# ---------------------------------------------------------------------------
# 원장 (§3-3)
# ---------------------------------------------------------------------------


def load_ledger(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        return {"version": 1, "entries": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BridgeError("브릿지 원장 파일을 읽을 수 없습니다 — 중복 확인 불가로 중단") from exc
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise BridgeError("브릿지 원장 형식 오류 — 중복 확인 불가로 중단")
    return data


def save_ledger(path: str | Path, ledger: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_attempt(ledger: dict, round_: int) -> int:
    attempts = [
        int(e.get("attempt"))
        for e in ledger.get("entries", [])
        if isinstance(e, dict) and e.get("round") == round_ and _is_int(e.get("attempt"))
    ]
    return (max(attempts) if attempts else 0) + 1


def _blocking_entry(ledger: dict, round_: int, caption_sha256: str) -> dict | None:
    """같은 round 또는 caption_sha256 이 published·확인필요·publishing 이면 그 항목."""
    for entry in reversed(ledger.get("entries", [])):
        if not isinstance(entry, dict) or entry.get("state") not in BLOCKING_STATES:
            continue
        if entry.get("round") == round_ or entry.get("caption_sha256") == caption_sha256:
            return entry
    return None


def _record_page_duplicate(ledger: dict, meta: dict, video_id: str, run_id: str) -> None:
    ledger["entries"].append({
        "round": meta["round"],
        "caption_sha256": meta["caption_sha256"],
        "video_sha256": meta["sha256"],
        "state": STATE_PUBLISHED,
        "video_id": video_id,
        "run_id": run_id,
        "attempt": _next_attempt(ledger, meta["round"]),
        "at": _now_iso(),
        "note": "page_duplicate",
    })


# ---------------------------------------------------------------------------
# P76FaceClient — 기존 FaceClient 무수정 서브클래스 (§4-2)
# ---------------------------------------------------------------------------


class P76FaceClient(FaceClient):
    """FaceClient 를 고치지 않고 finish 에만 is_ai_generated=true 를 더한다."""

    def _upload_and_finish(self, video: Path, description: str, video_id: str):
        safety.guard_write()
        size = video.stat().st_size
        with video.open("rb") as fh:
            up = _send("POST", f"{config.FACE_RUPLOAD_BASE}/{video_id}", retry=False,
                       headers={"Authorization": f"OAuth {self._token}", "offset": "0",
                                "file_size": str(size)}, data=fh, timeout=600)
        if not up.get("success"):
            raise FaceApiError(200, f"업로드 응답 success 아님: {up}")
        log.info("[p76-reels] 릴스 파일 전송 완료 %s바이트", f"{size:,}")

        safety.guard_write()
        _send("POST", f"{config.FACE_GRAPH_BASE}/{self._page_id}/video_reels", retry=False,
              params={"access_token": self._token, "video_id": video_id,
                      "upload_phase": "finish", "video_state": "PUBLISHED",
                      "description": description, "is_ai_generated": "true"})
        log.info("[p76-reels] 릴스 게시 요청 완료 video_id=%s — 처리 상태 확인", video_id)
        return self.wait_status(video_id)


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------


def _env(env, key: str, default: str = "") -> str:
    value = env.get(key)
    if value is None:
        return default
    return str(value).strip()


def _flag(value: Any) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "y", "on")


def _make_client(env) -> P76FaceClient:
    """FACE_PAGE76_ID / FACE_PAGE76_TOKEN 만 읽는다(FACE_PAGE_* 미사용)."""
    page_id = _env(env, "FACE_PAGE76_ID")
    token = _env(env, "FACE_PAGE76_TOKEN")
    if not page_id or not token:
        raise BridgeError("FACE_PAGE76_ID / FACE_PAGE76_TOKEN 미설정")
    try:
        return P76FaceClient(page_id, token)
    except ValueError as exc:
        raise BridgeError("FACE_PAGE76_ID / FACE_PAGE76_TOKEN 미설정") from exc


def _log_api_error(prefix: str, exc: FaceApiError, video_id: str = "") -> None:
    """상태·코드만 남긴다(응답 본문·요청 값은 로그 금지 — P6)."""
    log.error("[p76-reels] %s status=%s code=%s video_id=%s",
              prefix, exc.status, exc.code, video_id or "-")


def _publish(env, ledger: dict, ledger_path: Path, file_id: str, meta_id: str,
             dry_run: bool, enabled: bool, run_id: str, *, session=None) -> int:
    # 1. meta 수신·검증
    meta = validate_meta(fetch_meta(meta_id, session=session))
    caption_sha = meta["caption_sha256"]

    with tempfile.TemporaryDirectory(prefix="p76_reels_") as tmp:
        # 2. mp4 수신·sha256
        video_path = Path(tmp) / meta["video_file"]
        info = download_video(drive_download_url(file_id), video_path, session=session)
        if info["sha256"] != meta["sha256"]:
            raise BridgeError("영상 SHA-256 이 meta.sha256 과 다릅니다 — 다른 파일이거나 전송 오류")
        if info["size"] != meta["size_bytes"]:
            raise BridgeError("영상 크기가 meta.size_bytes 와 다릅니다")

        # 3. ffprobe 규격 검사
        probe = probe_video(video_path)
        check_probe(probe)

        # 4a. 원장 중복
        blocked = _blocking_entry(ledger, meta["round"], caption_sha)
        if blocked is not None:
            log.info("[p76-reels] 원장 중복 — round=%03d state=%s → 게시하지 않음(exit 0)",
                     meta["round"], blocked.get("state"))
            return EXIT_OK

        # 4b. 페이지 최근 릴스 설명 해시 대조 (읽기)
        client = _make_client(env)
        log.info("[p76-reels] 대상 페이지 id 끝4=%s", _env(env, "FACE_PAGE76_ID")[-4:])
        try:
            reels = client.recent_reels()
        except FaceApiError as exc:
            if safety.is_account_fatal(exc):
                safety.trip(exc)
                _log_api_error("회로 차단(중복 확인)", exc)
                return EXIT_TRIPPED
            _log_api_error("중복 확인 조회 실패 — 게시하지 않음", exc)
            return EXIT_INVALID

        hit = next(
            (rid for rid, description in reels
             if hashlib.sha256(str(description).strip().encode("utf-8")).hexdigest() == caption_sha),
            None,
        )
        if hit is not None:
            _record_page_duplicate(ledger, meta, str(hit), run_id)
            log.info("[p76-reels] 페이지에 같은 캡션의 릴스가 이미 있음 video_id=%s → published 기록",
                     hit or "-")
            return EXIT_OK

        # 5. dry_run — 쓰기 호출 0
        if dry_run:
            log.info("[p76-reels] DRY_RUN 통과 round=%03d sha256=OK size=%d duration=%.3fs "
                     "spec=%sx%s@%.2ffps 중복=0 — 쓰기 없음",
                     meta["round"], info["size"], probe["duration_sec"], probe["width"],
                     probe["height"], probe["fps"])
            return EXIT_OK

        # 6. live 게이트
        if not enabled:
            log.error("[p76-reels] live 거부 — Variable P76_REELS_ENABLED=true 가 아닙니다")
            return EXIT_INVALID

        return _publish_live(client, meta, video_path, ledger, ledger_path, run_id)


def _publish_live(client: P76FaceClient, meta: dict, video_path: Path, ledger: dict,
                  ledger_path: Path, run_id: str) -> int:
    round_ = meta["round"]
    entry: dict[str, Any] = {
        "round": round_,
        "caption_sha256": meta["caption_sha256"],
        "video_sha256": meta["sha256"],
        "state": STATE_PUBLISHING,
        "video_id": "",
        "run_id": run_id,
        "attempt": _next_attempt(ledger, round_),
        "at": _now_iso(),
        "note": "",
    }
    ledger["entries"].append(entry)
    save_ledger(ledger_path, ledger)
    log.info("[p76-reels] LIVE 게시 시작 round=%03d attempt=%d", round_, entry["attempt"])

    def on_session(video_id: str) -> None:
        entry["video_id"] = video_id
        log.info("[p76-reels] 업로드 세션 video_id=%s", video_id)
        try:
            save_ledger(ledger_path, ledger)
        except OSError as exc:
            log.warning("[p76-reels] 원장 세션 기록 실패: %s", type(exc).__name__)

    try:
        video_id, status = client.publish_reel(video_path, meta["caption"], on_session=on_session)
    except FaceApiError as exc:
        vid = str(exc.video_id or entry.get("video_id") or "")
        if vid:
            entry["video_id"] = vid
        if safety.is_account_fatal(exc):
            safety.trip(exc)
            entry["state"] = STATE_FAILED if (exc.before_session or not vid) else STATE_PENDING
            entry["note"] = "account_fatal"
            _log_api_error("회로 차단 — 이번 실행 쓰기 중단", exc, vid)
            return EXIT_TRIPPED
        if exc.code == 100 and vid:
            # upload·finish 뒤 GET status 만 code=100 (12-11 · 12-18 선례) — 재게시 금지
            entry["state"] = STATE_PENDING
            entry["note"] = "status_read_code100"
            _log_api_error("code=100 상태 읽기 실패 — 확인필요(재게시 금지)", exc, vid)
            return EXIT_FAILED
        if exc.before_session:
            entry["state"] = STATE_FAILED
            entry["note"] = "before_session"
            _log_api_error("게시 실패(세션 전 — 게시물 없음 확정)", exc, vid)
            return EXIT_FAILED
        if vid:
            entry["state"] = STATE_PENDING
            entry["note"] = "error_after_session"
            _log_api_error("업로드 뒤 오류 — 확인필요(재게시 금지)", exc, vid)
            return EXIT_FAILED
        entry["state"] = STATE_FAILED
        entry["note"] = "error"
        _log_api_error("게시 실패", exc, vid)
        return EXIT_FAILED
    except Exception as exc:  # noqa: BLE001 — 예기치 못한 오류도 결과 미확인으로 닫는다
        vid = str(entry.get("video_id") or "")
        entry["state"] = STATE_PENDING if vid else STATE_FAILED
        entry["note"] = f"unexpected:{type(exc).__name__}"
        log.error("[p76-reels] 예기치 못한 오류 %s — state=%s", type(exc).__name__, entry["state"])
        return EXIT_FAILED

    entry["video_id"] = video_id
    if status is None:
        entry["state"] = STATE_PENDING
        entry["note"] = "status_timeout"
        log.warning("[p76-reels] 상태 확인 시간 초과 — 확인필요(video_id=%s), 재게시 금지", video_id)
        return EXIT_FAILED
    if status.published:
        entry["state"] = STATE_PUBLISHED
        entry["note"] = ""
        log.info("[p76-reels] 게시 완료 round=%03d video_id=%s", round_, video_id)
        return EXIT_OK
    entry["state"] = STATE_FAILED
    entry["note"] = "status_failed"
    log.error("[p76-reels] 처리 실패 확정 video_id=%s", video_id)
    return EXIT_FAILED


def _reconcile(env, ledger: dict, video_id: str) -> int:
    """이전 '확인필요' 건을 상태 조회(쓰기 없음)로 published 또는 failed 로 닫는다 (§3-3 · §4-3)."""
    client = _make_client(env)
    entry = next(
        (e for e in reversed(ledger.get("entries", []))
         if isinstance(e, dict) and str(e.get("video_id") or "") == video_id),
        None,
    )
    state = ""
    note = ""

    try:
        status = client.status(video_id)
        if status.published:
            state, note = STATE_PUBLISHED, "reconciled"
        elif status.failed:
            state, note = STATE_FAILED, "reconciled_failed"
        else:
            later = client.wait_status(video_id)
            if later is not None and later.published:
                state, note = STATE_PUBLISHED, "reconciled"
            elif later is not None and later.failed:
                state, note = STATE_FAILED, "reconciled_failed"
    except FaceApiError as exc:
        if safety.is_account_fatal(exc):
            safety.trip(exc)
            _log_api_error("reconcile 회로 차단", exc, video_id)
            return EXIT_TRIPPED
        _log_api_error("reconcile 상태 조회 실패 — 최근 릴스로 대조", exc, video_id)

    if not state:
        caption_sha = str(entry.get("caption_sha256") or "") if entry else ""
        reels: list[tuple[str, str]] = []
        try:
            reels = client.recent_reels()
        except FaceApiError as exc:
            if safety.is_account_fatal(exc):
                safety.trip(exc)
                _log_api_error("reconcile 회로 차단", exc, video_id)
                return EXIT_TRIPPED
            _log_api_error("reconcile 최근 릴스 조회 실패", exc, video_id)
        if caption_sha:
            match = next(
                (rid for rid, description in reels
                 if hashlib.sha256(str(description).strip().encode("utf-8")).hexdigest()
                 == caption_sha),
                None,
            )
            if match is not None:
                state, note = STATE_PUBLISHED, "reconciled_by_caption"

    if not state:
        log.warning("[p76-reels] reconcile 미확정 video_id=%s — 확인필요 유지(재게시 금지)", video_id)
        return EXIT_FAILED

    if entry is not None:
        entry["state"] = state
        entry["note"] = note
    log.info("[p76-reels] reconcile video_id=%s → %s", video_id, state)
    return EXIT_OK


def run(env=None, *, session=None) -> int:
    env = os.environ if env is None else env
    ledger_path = Path(_env(env, "P76_REELS_LEDGER_PATH") or DEFAULT_LEDGER_PATH)
    reconcile_id = _env(env, "P76_REELS_RECONCILE_VIDEO_ID")
    run_id = _env(env, "GITHUB_RUN_ID")

    if reconcile_id:
        try:
            ledger = load_ledger(ledger_path)
        except BridgeError as exc:
            log.error("[p76-reels] %s", exc)
            return EXIT_INVALID
        try:
            return _reconcile(env, ledger, reconcile_id)
        except BridgeError as exc:
            log.error("[p76-reels] %s", exc)
            return EXIT_INVALID
        finally:
            try:
                save_ledger(ledger_path, ledger)
            except OSError as exc:
                log.error("[p76-reels] 원장 저장 실패: %s", type(exc).__name__)

    file_id = _env(env, "P76_REELS_FILE_ID")
    meta_id = _env(env, "P76_REELS_META_ID")
    if not file_id or not meta_id:
        log.error("[p76-reels] P76_REELS_FILE_ID / P76_REELS_META_ID 가 필요합니다")
        return EXIT_INVALID

    dry_run = _flag(env.get("P76_REELS_DRY_RUN", "true"))
    enabled = _flag(env.get("P76_REELS_ENABLED", "false"))

    try:
        ledger = load_ledger(ledger_path)
    except BridgeError as exc:
        log.error("[p76-reels] %s", exc)
        return EXIT_INVALID

    try:
        return _publish(env, ledger, ledger_path, file_id, meta_id, dry_run, enabled,
                        run_id, session=session)
    except BridgeError as exc:
        log.error("[p76-reels] 검증 실패 — 게시 시도 없음: %s", exc)
        return EXIT_INVALID
    finally:
        try:
            save_ledger(ledger_path, ledger)
        except OSError as exc:
            log.error("[p76-reels] 원장 저장 실패: %s", type(exc).__name__)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        return run()
    except Exception as exc:  # noqa: BLE001 — 최상위 방어
        log.error("[p76-reels] 예기치 못한 오류: %s", type(exc).__name__)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
