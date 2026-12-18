"""사건파일76 릴스 브릿지(scripts/p76_reels_publish.py) 단위 테스트 — 설계 v1.0 §9.

네트워크·ffprobe 실행 없이 동작한다(가짜 Drive 응답 · 가짜 Facebook 요청 · 가짜 probe).

  A. meta 검증 — fail-closed
  B. 다운로드 · sha256 · ffprobe 규격
  C. dry_run · 중복(원장 · 페이지)
  D. live — is_ai_generated · code=100 재게시 금지 · 190/200 회로 차단
  E. reconcile_video_id — 읽기 전용 재확인
  F. 구성 — 워크플로 YAML · 원본 FaceClient 무수정 확인
"""

from __future__ import annotations

import hashlib
import importlib
import inspect
import json
import pathlib
import sys

import pytest
import yaml

from src import config, face_client, safety

ROOT = pathlib.Path(__file__).resolve().parent.parent
WF = ROOT / ".github" / "workflows"
sys.path.insert(0, str(ROOT / "scripts"))
bridge = importlib.import_module("p76_reels_publish")

CAPTION = (
    "밤 9시 50분, 지하철 승강장 끝자리 의자. 의뢰인은 열차 두 대를 그냥 보냈다.\n"
    "수첩에 한 칸이 더 생겼다. 받은 시각.\n\n"
    "※ 여러 사례를 재구성한 픽션입니다.\n#사건파일76 #수사일지"
)
CAPTION_SHA = hashlib.sha256(CAPTION.encode("utf-8")).hexdigest()
VIDEO_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"\x01" * 2048
VIDEO_SHA = hashlib.sha256(VIDEO_BYTES).hexdigest()
FILE_ID = "MP4-PILOT-ID"
META_ID = "META-JSON-ID"
PAGE_ID = "760000000000001"
TOKEN = "tok" * 10

GOOD_PROBE = {
    "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
    "duration_sec": 17.0,
    "width": 1080,
    "height": 1920,
    "fps": 30.0,
    "video_codec": "h264",
    "audio": True,
}


# ---------------------------------------------------------------------------
# 가짜 응답
# ---------------------------------------------------------------------------


class FakeDriveResp:
    """requests.get 응답 대역 — text · iter_content · headers · with 문."""

    def __init__(self, *, status_code=200, content=b"", text=None, headers=None):
        self.status_code = status_code
        self.content = content
        self.headers = headers or {}
        self.text = text if text is not None else content.decode("utf-8", errors="replace")

    def iter_content(self, chunk_size=1024 * 1024):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i:i + chunk_size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeJsonResp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload


def fb_resp(status=200, payload=None):
    return FakeJsonResp(status, payload)


def _published_status():
    return {
        "video_status": "ready",
        "uploading_phase": {"status": "complete"},
        "processing_phase": {"status": "complete"},
        "publishing_phase": {"status": "complete"},
    }


def _failed_status():
    return {
        "video_status": "error",
        "uploading_phase": {"status": "complete"},
        "processing_phase": {"status": "error", "error": {"message": "bad"}},
        "publishing_phase": {"status": "error"},
    }


def _in_progress_status():
    return {
        "video_status": "uploading",
        "uploading_phase": {"status": "in_progress"},
        "processing_phase": {"status": "not_started"},
        "publishing_phase": {"status": "not_started"},
    }


def make_meta(**overrides):
    meta = {
        "schema": "p76-reels-meta/v1",
        "round": 57,
        "title": "수사일지 #057 — 테스트",
        "video_file": "p76_057_pilot.mp4",
        "sha256": VIDEO_SHA,
        "size_bytes": len(VIDEO_BYTES),
        "duration_sec": 17.0,
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "ai_generated": True,
        "caption": CAPTION,
    }
    meta.update(overrides)
    return meta


def _set_env(monkeypatch, **kwargs):
    for key, value in kwargs.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, str(value))


def _live_env(monkeypatch, **extra):
    _set_env(monkeypatch, P76_REELS_DRY_RUN="false", P76_REELS_ENABLED="true", **extra)


def _write_ledger(path, entries):
    path.write_text(json.dumps({"version": 1, "entries": entries}, ensure_ascii=False),
                    encoding="utf-8")


def _entry(**overrides):
    entry = {
        "round": 57,
        "caption_sha256": CAPTION_SHA,
        "video_sha256": VIDEO_SHA,
        "state": "확인필요",
        "video_id": "777",
        "run_id": "",
        "attempt": 1,
        "at": "2026-12-19T00:00:00Z",
        "note": "status_read_code100",
    }
    entry.update(overrides)
    return entry


# ---------------------------------------------------------------------------
# 픽스처
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    for key in ("P76_REELS_ENABLED", "P76_REELS_DRY_RUN", "P76_REELS_FILE_ID", "P76_REELS_META_ID",
                "P76_REELS_RECONCILE_VIDEO_ID", "P76_REELS_LEDGER_PATH", "FACE_PAGE76_ID",
                "FACE_PAGE76_TOKEN", "FACE_PAGE_ID", "FACE_PAGE_TOKEN", "GITHUB_RUN_ID"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("P76_REELS_LEDGER_PATH", str(tmp_path / "ledger.json"))
    monkeypatch.setenv("P76_REELS_FILE_ID", FILE_ID)
    monkeypatch.setenv("P76_REELS_META_ID", META_ID)
    monkeypatch.setenv("FACE_PAGE76_ID", PAGE_ID)
    monkeypatch.setenv("FACE_PAGE76_TOKEN", TOKEN)
    monkeypatch.setattr(bridge, "probe_video", lambda path: dict(GOOD_PROBE))


@pytest.fixture
def drive(monkeypatch):
    state = {"meta": make_meta(), "video": VIDEO_BYTES, "meta_status": 200, "calls": []}

    def fake_get(url, **kwargs):
        state["calls"].append((url, kwargs))
        if f"id={META_ID}" in url:
            if state["meta_status"] != 200:
                return FakeDriveResp(status_code=state["meta_status"])
            meta = state["meta"]
            text = meta if isinstance(meta, str) else json.dumps(meta, ensure_ascii=False)
            return FakeDriveResp(text=text, headers={"Content-Type": "application/json"})
        if f"id={FILE_ID}" in url:
            return FakeDriveResp(content=state["video"], headers={"Content-Type": "video/mp4"})
        raise AssertionError(f"unexpected download url: {url}")

    monkeypatch.setattr(bridge.requests, "get", fake_get)
    return state


@pytest.fixture
def fb(monkeypatch):
    state = {
        "calls": [],
        "reels": [],
        "status": _published_status(),
        "status_error_code": None,
        "status_http": 400,
        "start_error_code": None,
        "start_http": 400,
        "list_error": None,
        "video_id": "777",
        "upload_success": True,
    }

    def fake_request(method, url, **kwargs):
        params = kwargs.get("params") or {}
        state["calls"].append({
            "method": method, "url": url, "params": params,
            "json": kwargs.get("json"), "headers": kwargs.get("headers") or {},
            "has_data": "data" in kwargs,
        })
        if "rupload" in url:
            return fb_resp(200, {"success": state["upload_success"]})
        if method == "POST" and url.endswith("/video_reels"):
            body = kwargs.get("json") or {}
            if body.get("upload_phase") == "start":
                if state["start_error_code"] is not None:
                    return fb_resp(state["start_http"],
                                   {"error": {"code": state["start_error_code"]}})
                return fb_resp(200, {"video_id": state["video_id"]})
            if params.get("upload_phase") == "finish":
                return fb_resp(200, {"success": True})
        if method == "GET" and url.endswith("/video_reels"):
            if state["list_error"] is not None:
                return fb_resp(400, {"error": {"code": state["list_error"]}})
            return fb_resp(200, {"data": [{"id": rid, "description": desc}
                                         for rid, desc in state["reels"]]})
        if method == "GET":
            if state["status_error_code"] is not None:
                return fb_resp(state["status_http"], {"error": {"code": state["status_error_code"]}})
            return fb_resp(200, {"status": state["status"]})
        raise AssertionError(f"unexpected FB request {method} {url}")

    monkeypatch.setattr(face_client.requests, "request", fake_request)
    return state


# ---------------------------------------------------------------------------
# A. meta 검증
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("override", [
    {"schema": "p76-reels-meta/v2"},
    {"round": 0},
    {"round": 1000},
    {"round": True},
    {"title": ""},
    {"title": "가" * 121},
    {"video_file": "p76_056.mp4"},            # 회차 불일치
    {"video_file": "other.mp4"},
    {"video_file": "p76_57.mp4"},
    {"sha256": "zz"},
    {"sha256": ""},
    {"sha256": None},
    {"size_bytes": 0},
    {"size_bytes": 121 * 1024 * 1024},
    {"duration_sec": 2.9},
    {"duration_sec": 90.1},
    {"width": 480, "height": 1920},           # 최소 540 미만
    {"width": 1080, "height": 1081},          # 9:16 비율 밖
    {"width": 1080, "height": 854},
    {"fps": 23.9},
    {"fps": 61},
    {"ai_generated": False},
    {"ai_generated": "true"},
    {"caption": ""},
    {"caption": "   "},
    {"caption": "가" * 2201},
    {"narration": "not-a-list"},
    {"source_doc": 123},
])
def test_validate_meta_rejects(override):
    with pytest.raises(bridge.BridgeError):
        bridge.validate_meta(make_meta(**override))


def test_validate_meta_accepts_pilot_and_final_names():
    meta = bridge.validate_meta(make_meta())
    assert meta["round"] == 57
    assert meta["caption_sha256"] == CAPTION_SHA
    assert meta["video_file"] == "p76_057_pilot.mp4"
    final = bridge.validate_meta(make_meta(video_file="p76_057.mp4"))
    assert final["video_file"] == "p76_057.mp4"


# ---------------------------------------------------------------------------
# B. 다운로드 · sha256 · ffprobe 규격
# ---------------------------------------------------------------------------


def test_sha256_mismatch_blocks_before_publish(drive, fb):
    drive["meta"] = make_meta(sha256="0" * 64)
    assert bridge.run() == bridge.EXIT_INVALID
    assert fb["calls"] == []


def test_size_mismatch_blocks(drive, fb):
    drive["meta"] = make_meta(size_bytes=len(VIDEO_BYTES) + 1)
    assert bridge.run() == bridge.EXIT_INVALID
    assert fb["calls"] == []


def test_download_limits_size(monkeypatch, tmp_path):
    class _Resp:
        status_code = 200
        headers = {"Content-Type": "video/mp4"}

        def iter_content(self, chunk_size=1024 * 1024):
            yield b"x" * 64

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(bridge.requests, "get", lambda url, **kw: _Resp())
    with pytest.raises(bridge.BridgeError):
        bridge.download_video("https://drive.example/uc?id=X", tmp_path / "v.mp4", max_bytes=16)


def test_invalid_meta_exits_2(drive, fb):
    drive["meta"] = make_meta(ai_generated=False)
    assert bridge.run() == bridge.EXIT_INVALID
    assert fb["calls"] == []


def test_missing_file_or_meta_id_exits_2(monkeypatch, drive, fb):
    _set_env(monkeypatch, P76_REELS_META_ID="")
    assert bridge.run() == bridge.EXIT_INVALID
    assert drive["calls"] == [] and fb["calls"] == []


def test_missing_page76_credentials_exits_2(monkeypatch, drive, fb):
    _set_env(monkeypatch, FACE_PAGE76_TOKEN="")
    assert bridge.run() == bridge.EXIT_INVALID
    assert not [c for c in fb["calls"] if c["method"] == "POST"]


def test_corrupt_ledger_blocks(drive, fb, tmp_path):
    (tmp_path / "ledger.json").write_text("{not json", encoding="utf-8")
    assert bridge.run() == bridge.EXIT_INVALID
    assert fb["calls"] == []


def test_check_probe_accepts_good():
    bridge.check_probe(dict(GOOD_PROBE))
    bridge.check_probe(dict(GOOD_PROBE, width=540, height=960))


@pytest.mark.parametrize(("key", "value"), [
    ("format_name", "matroska,webm"),
    ("format_name", ""),
    ("width", 480),
    ("height", 960 - 1),
    ("width", None),
    ("duration_sec", 2.0),
    ("duration_sec", 91.0),
    ("duration_sec", None),
    ("fps", 23.0),
    ("fps", 61.0),
    ("fps", None),
])
def test_check_probe_rejects(key, value):
    probe = dict(GOOD_PROBE)
    probe[key] = value
    with pytest.raises(bridge.BridgeError):
        bridge.check_probe(probe)


def test_check_probe_rejects_non_9_16():
    with pytest.raises(bridge.BridgeError):
        bridge.check_probe(dict(GOOD_PROBE, width=1080, height=1081))


def test_probe_rejection_stops_before_fb(monkeypatch, drive, fb):
    monkeypatch.setattr(bridge, "probe_video", lambda path: dict(GOOD_PROBE, fps=15.0))
    assert bridge.run() == bridge.EXIT_INVALID
    assert fb["calls"] == []


# ---------------------------------------------------------------------------
# C. dry_run · 중복
# ---------------------------------------------------------------------------


def test_dry_run_is_default_and_never_writes(drive, fb, tmp_path):
    assert bridge.run() == bridge.EXIT_OK
    assert fb["calls"] and all(c["method"] == "GET" for c in fb["calls"])
    assert bridge.load_ledger(tmp_path / "ledger.json")["entries"] == []


def test_live_requires_enabled_variable(monkeypatch, drive, fb):
    _set_env(monkeypatch, P76_REELS_DRY_RUN="false", P76_REELS_ENABLED="false")
    assert bridge.run() == bridge.EXIT_INVALID
    assert not [c for c in fb["calls"] if c["method"] == "POST"]


def test_ledger_duplicate_round_skips(monkeypatch, drive, fb, tmp_path):
    _write_ledger(tmp_path / "ledger.json", [_entry(state="published", video_id="9001")])
    assert bridge.run() == bridge.EXIT_OK
    assert fb["calls"] == []          # 원장 차단은 클라이언트 생성 전


@pytest.mark.parametrize("state", ["published", "확인필요", "publishing"])
def test_ledger_blocking_states_skip(state, monkeypatch, drive, fb, tmp_path):
    _write_ledger(tmp_path / "ledger.json", [_entry(state=state)])
    assert bridge.run() == bridge.EXIT_OK
    assert fb["calls"] == []


def test_ledger_failed_state_allows_retry(drive, fb, tmp_path):
    _write_ledger(tmp_path / "ledger.json", [_entry(state="failed", video_id="")])
    assert bridge.run() == bridge.EXIT_OK      # dry_run 통과 (차단되지 않음)
    assert fb["calls"]


def test_ledger_duplicate_caption_hash_skips(drive, fb, tmp_path):
    _write_ledger(tmp_path / "ledger.json", [_entry(round=58, state="published")])
    assert bridge.run() == bridge.EXIT_OK
    assert fb["calls"] == []


def test_page_duplicate_caption_records_published(drive, fb, tmp_path):
    fb["reels"] = [("9002", CAPTION)]
    assert bridge.run() == bridge.EXIT_OK
    assert not [c for c in fb["calls"] if c["method"] == "POST"]
    entries = bridge.load_ledger(tmp_path / "ledger.json")["entries"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["state"] == "published"
    assert entry["video_id"] == "9002"
    assert entry["note"] == "page_duplicate"
    assert entry["caption_sha256"] == CAPTION_SHA


# ---------------------------------------------------------------------------
# D. live — is_ai_generated · code=100 · 회로 차단
# ---------------------------------------------------------------------------


def test_live_publish_adds_is_ai_generated_and_records_ledger(monkeypatch, drive, fb, tmp_path):
    _live_env(monkeypatch)
    assert bridge.run() == bridge.EXIT_OK

    starts = [c for c in fb["calls"] if c["method"] == "POST" and (c["json"] or {}).get("upload_phase") == "start"]
    uploads = [c for c in fb["calls"] if "rupload" in c["url"]]
    finishes = [c for c in fb["calls"] if c["params"].get("upload_phase") == "finish"]
    assert len(starts) == 1 and len(uploads) == 1 and len(finishes) == 1

    params = finishes[0]["params"]
    assert params["is_ai_generated"] == "true"
    assert params["video_state"] == "PUBLISHED"
    assert params["description"] == CAPTION
    assert params["access_token"] == TOKEN
    assert uploads[0]["headers"]["Authorization"] == f"OAuth {TOKEN}"
    assert uploads[0]["headers"]["file_size"] == str(len(VIDEO_BYTES))

    entries = bridge.load_ledger(tmp_path / "ledger.json")["entries"]
    entry = entries[-1]
    assert entry["state"] == "published"
    assert entry["video_id"] == "777"
    assert entry["round"] == 57
    assert entry["attempt"] == 1
    assert entry["caption_sha256"] == CAPTION_SHA


def test_code100_marks_pending_and_blocks_republish(monkeypatch, drive, fb, tmp_path):
    _live_env(monkeypatch)
    fb["status_error_code"] = 100
    fb["status_http"] = 400

    assert bridge.run() == bridge.EXIT_FAILED
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][-1]
    assert entry["state"] == "확인필요"
    assert entry["video_id"] == "777"
    assert entry["note"] == "status_read_code100"

    finishes = [c for c in fb["calls"] if c["params"].get("upload_phase") == "finish"]
    assert len(finishes) == 1

    calls_before = len(fb["calls"])
    assert bridge.run() == bridge.EXIT_OK            # 같은 회차 — 재게시 금지(skip)
    assert len(fb["calls"]) == calls_before
    finishes = [c for c in fb["calls"] if c["params"].get("upload_phase") == "finish"]
    assert len(finishes) == 1                        # finish 다시 호출 없음


@pytest.mark.parametrize("code", [190, 200])
def test_account_fatal_trips_circuit_exit7(code, monkeypatch, drive, fb, tmp_path):
    _live_env(monkeypatch)
    fb["start_error_code"] = code

    assert bridge.run() == bridge.EXIT_TRIPPED
    assert safety.tripped() is not None
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][-1]
    assert entry["state"] == "failed"
    assert entry["note"] == "account_fatal"
    assert len([c for c in fb["calls"] if c["method"] == "POST"]) == 1   # 재시도 없음


def test_live_status_timeout_marks_pending(monkeypatch, drive, fb, tmp_path):
    _live_env(monkeypatch)
    fb["status"] = _in_progress_status()
    monkeypatch.setattr(config, "FACE_STATUS_MAX_SEC", 0)
    monkeypatch.setattr(face_client.time, "sleep", lambda s: None)

    assert bridge.run() == bridge.EXIT_FAILED
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][-1]
    assert entry["state"] == "확인필요"
    assert entry["note"] == "status_timeout"
    assert entry["video_id"] == "777"


def test_live_status_failed_marks_failed(monkeypatch, drive, fb, tmp_path):
    _live_env(monkeypatch)
    fb["status"] = _failed_status()

    assert bridge.run() == bridge.EXIT_FAILED
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][-1]
    assert entry["state"] == "failed"
    assert entry["note"] == "status_failed"
    assert entry["video_id"] == "777"


# ---------------------------------------------------------------------------
# E. reconcile_video_id
# ---------------------------------------------------------------------------


def test_reconcile_published_closes_ledger(monkeypatch, fb, tmp_path):
    _set_env(monkeypatch, P76_REELS_RECONCILE_VIDEO_ID="777")
    _write_ledger(tmp_path / "ledger.json", [_entry()])

    assert bridge.run() == bridge.EXIT_OK
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][0]
    assert entry["state"] == "published"
    assert entry["note"] == "reconciled"
    assert fb["calls"] and all(c["method"] == "GET" for c in fb["calls"])   # 쓰기 0


def test_reconcile_failed_closes_ledger(monkeypatch, fb, tmp_path):
    _set_env(monkeypatch, P76_REELS_RECONCILE_VIDEO_ID="777")
    fb["status"] = _failed_status()
    _write_ledger(tmp_path / "ledger.json", [_entry()])

    assert bridge.run() == bridge.EXIT_OK
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][0]
    assert entry["state"] == "failed"
    assert entry["note"] == "reconciled_failed"


def test_reconcile_code100_falls_back_to_recent_reels(monkeypatch, fb, tmp_path):
    _set_env(monkeypatch, P76_REELS_RECONCILE_VIDEO_ID="777")
    fb["status_error_code"] = 100
    fb["reels"] = [("8888", CAPTION)]
    _write_ledger(tmp_path / "ledger.json", [_entry()])

    assert bridge.run() == bridge.EXIT_OK
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][0]
    assert entry["state"] == "published"
    assert entry["note"] == "reconciled_by_caption"
    assert all(c["method"] == "GET" for c in fb["calls"])


def test_reconcile_unresolved_keeps_pending(monkeypatch, fb, tmp_path):
    _set_env(monkeypatch, P76_REELS_RECONCILE_VIDEO_ID="777")
    fb["status_error_code"] = 2
    fb["list_error"] = 2
    _write_ledger(tmp_path / "ledger.json", [_entry()])

    assert bridge.run() == bridge.EXIT_FAILED
    entry = bridge.load_ledger(tmp_path / "ledger.json")["entries"][0]
    assert entry["state"] == "확인필요"


def test_reconcile_auth_error_trips(monkeypatch, fb, tmp_path):
    _set_env(monkeypatch, P76_REELS_RECONCILE_VIDEO_ID="777")
    fb["status_error_code"] = 190
    _write_ledger(tmp_path / "ledger.json", [_entry()])

    assert bridge.run() == bridge.EXIT_TRIPPED
    assert safety.tripped() is not None


# ---------------------------------------------------------------------------
# F. 구성 — 워크플로 YAML · 원본 face_client 무수정
# ---------------------------------------------------------------------------


def _workflow_path():
    """정식 경로(.github/workflows) 우선, 아직 활성화 전이면 docs 검토용 사본(push 제약)."""
    for path in (WF / "p76_reels_publish.yml", ROOT / "docs" / "p76_reels_publish.yml"):
        if path.exists():
            return path
    raise AssertionError("p76_reels_publish.yml 워크플로 파일이 없습니다")


def test_workflow_is_dispatch_only_and_uses_page76_secrets():
    raw = _workflow_path().read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    on = data.get("on") or data.get(True)
    assert set(on) == {"workflow_dispatch"}
    inputs = on["workflow_dispatch"]["inputs"]
    assert set(inputs) == {"mode", "file_id", "meta_id", "reconcile_video_id"}
    assert inputs["mode"]["options"] == ["dry_run", "live"]
    assert inputs["mode"]["default"] == "dry_run"

    assert "secrets.FACE_PAGE76_ID" in raw
    assert "secrets.FACE_PAGE76_TOKEN" in raw
    assert "FACE_PAGE_ID" not in raw
    assert "FACE_PAGE_TOKEN" not in raw
    assert "vars.P76_REELS_ENABLED || 'false'" in raw
    assert "actions/cache/restore@v4" in raw and "actions/cache/save@v4" in raw
    assert "python scripts/p76_reels_publish.py" in raw
    assert "github.ref == 'refs/heads/main'" in raw


def test_script_reads_only_page76_credentials():
    source = (ROOT / "scripts" / "p76_reels_publish.py").read_text(encoding="utf-8")
    assert '"FACE_PAGE76_ID"' in source and '"FACE_PAGE76_TOKEN"' in source
    assert '"FACE_PAGE_ID"' not in source and '"FACE_PAGE_TOKEN"' not in source


def test_original_face_client_upload_signature_unchanged():
    sig = inspect.signature(face_client.FaceClient._upload_and_finish)
    assert list(sig.parameters) == ["self", "video", "description", "video_id"]
    # 원본에는 is_ai_generated 가 없다 — 서브클래스 재정의로만 더한다(0줄 수정 원칙)
    assert "is_ai_generated" not in inspect.getsource(face_client.FaceClient._upload_and_finish)


def test_subclass_finish_adds_is_ai_generated(monkeypatch, tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x" * 10)
    calls = []

    def fake_send(method, url, *, retry, **kwargs):
        calls.append((method, url, retry, kwargs))
        if "rupload" in url:
            return {"success": True}
        return {"success": True}

    monkeypatch.setattr(bridge, "_send", fake_send)
    monkeypatch.setattr(bridge.P76FaceClient, "wait_status",
                        lambda self, vid: face_client.ReelStatus(
                            "ready", "complete", "complete", "complete", ""))
    client = bridge.P76FaceClient(PAGE_ID, TOKEN)
    status = client._upload_and_finish(video, CAPTION, "555")

    assert status.published
    finishes = [c for c in calls if c[3].get("params", {}).get("upload_phase") == "finish"]
    assert len(finishes) == 1
    params = finishes[0][3]["params"]
    assert params["is_ai_generated"] == "true"
    assert params["video_state"] == "PUBLISHED"
    assert params["video_id"] == "555"
    assert params["access_token"] == TOKEN
    assert finishes[0][2] is False            # 쓰기 재시도 없음
