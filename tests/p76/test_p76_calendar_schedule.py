"""예약일시 기준 캘린더 (PAGE76_CALENDAR_SOURCE=schedule, 주3회 월·수·금 등).

DB-05 예약일시가 있는 날만 본편 행, 그 밖의 날에 남은 손대지 않은 행은 휴지통. 합성 데이터만 쓴다.
"""
from __future__ import annotations

from datetime import date, timedelta

from p76_fake import DB05, DB09, kst

from p76 import calendar_plan, run_calendar, run_health, run_insights, settings
from p76.runlog import RunLog

EP, HC = settings.KIND_EPISODE, settings.KIND_HIATUS_CONTENT
MON = date(2026, 12, 21)


def mwf(first: date, numbers: range) -> dict[date, int]:
    """first(월요일)부터 월·수·금마다 한 회차."""
    out, day = {}, first
    for no in numbers:
        while day.weekday() not in (0, 2, 4):
            day += timedelta(days=1)
        out[day] = no
        day += timedelta(days=1)
    return out


def add_scheduled(fake, schedule: dict[date, int], state: str = "초안") -> None:
    for day, no in schedule.items():
        fake.add(DB05, **{"회차키": f"#{no:03d}", "일지번호": no, "게시상태": state, "예약일시": kst(day, 20, 0)})


def add_row(fake, day: date, no: int | None, kind: str = EP, body: str = "", state: str = "초안") -> dict:
    return fake.add(DB09, **{
        settings.C_KEY: day.isoformat(), settings.C_DATE: day.isoformat(), settings.C_KIND: kind,
        settings.C_NO: no, settings.C_STATE: state, settings.C_BODY: body,
    })


def rows_by_key(fake) -> dict[str, dict]:
    return {fake.val(p, settings.C_KEY): p for p in fake.rows(DB09)}


def run(today: date) -> RunLog:
    log = RunLog("calendar", "t")
    run_calendar.body(log, today=today)
    return log


# ── 설정 ─────────────────────────────────────────────────
def test_source_defaults_to_schedule(env):
    env(PAGE76_CALENDAR_SOURCE="")
    assert settings.CALENDAR_SOURCE == "schedule" and not settings.CALENDAR_SOURCE_INVALID
    env(PAGE76_CALENDAR_SOURCE="Anchor")
    assert settings.CALENDAR_SOURCE == "anchor"
    env(PAGE76_CALENDAR_SOURCE="weekly")
    assert settings.CALENDAR_SOURCE == "schedule" and settings.CALENDAR_SOURCE_INVALID
    assert settings.SCHEDULE_HIATUS is False


# ── 순수 계산 ─────────────────────────────────────────────
def test_schedule_plan_only_scheduled_days():
    sched = mwf(MON, range(37, 47))
    out = calendar_plan.schedule_plan(sched, date(2026, 12, 14), 21, 7)
    assert sorted(out) == sorted(d for d in sched if d <= date(2027, 1, 3))
    assert all(d.weekday() in (0, 2, 4) for d in out)
    assert (out[MON].kind, out[MON].number, out[MON].season) == (EP, 37, 3)


def test_schedule_plan_hiatus_skips_episode_days():
    sched = {date(2027, 1, 20): 50, date(2027, 1, 22): 51, date(2027, 1, 27): 52}  # 수 완결, 금·다음 수 본편
    out = calendar_plan.schedule_plan(sched, date(2027, 1, 20), 21, 7, with_hiatus=True)
    hiatus = {d: e for d, e in out.items() if e.kind == HC}
    # 1일차(목)·4일차(일)만. 7일차(1-27)는 본편이 있어 건너뜀
    assert {d: e.hiatus_day for d, e in hiatus.items()} == {date(2027, 1, 21): 1, date(2027, 1, 24): 4}
    assert out[date(2027, 1, 27)].number == 52 and all(e.season == 3 for e in hiatus.values())


def test_schedule_plan_hiatus_off_by_default():
    out = calendar_plan.schedule_plan({date(2027, 1, 20): 50}, date(2027, 1, 20), 21, 7)
    assert [e.kind for e in out.values()] == [EP]


# ── run_calendar (노션) ──────────────────────────────────
def test_schedule_mode_moves_calendar_to_scheduled_days(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="schedule", PAGE76_SCHEDULE_ANCHOR="21@2026-10-26")
    add_scheduled(fake_notion, mwf(MON, range(37, 69)))
    today = date(2026, 12, 14)
    for i in range(21):  # 이전 방식(매일 연재)이 만들어 둔 행
        add_row(fake_notion, today + timedelta(days=i), 56 + i)
    kept = add_row(fake_notion, today + timedelta(days=22), 99)  # 계산 범위 밖 — 건드리지 않음
    rows = rows_by_key(fake_notion)
    rows["2026-12-15"]["properties"][settings.C_BODY]["rich_text"] = [{"plain_text": "회장 작성"}]

    log = run(today)
    rows = rows_by_key(fake_notion)
    assert log.status == "ok"
    assert fake_notion.val(rows["2026-12-21"], settings.C_NO) == 37
    assert fake_notion.val(rows["2026-12-23"], settings.C_NO) == 38
    assert fake_notion.val(rows["2027-01-01"], settings.C_NO) == 42
    assert "2026-12-14" not in rows and "2026-12-22" not in rows  # 게시 없는 날의 손대지 않은 행은 휴지통
    assert fake_notion.val(rows["2026-12-15"], settings.C_NO) == 57  # 회장이 손댄 행은 그대로
    assert kept["id"] in {p["id"] for p in fake_notion.rows(DB09)}
    expected = {"2026-12-15"} | {d.isoformat() for d in mwf(MON, range(37, 69)) if d <= date(2027, 1, 3)} \
        | {(today + timedelta(days=22)).isoformat()}
    assert set(rows) == expected
    # DB-05 페이지에는 쓰지 않는다
    db05_ids = {p["id"] for p in fake_notion.rows(DB05)}
    assert not any(c[1].strip("/").split("/")[-1] in db05_ids for c in fake_notion.writes())

    before = len(fake_notion.writes())
    assert run(today).writes == 0 and len(fake_notion.writes()) == before  # 멱등


def test_schedule_mode_published_episode_keeps_its_day(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="schedule")
    add_scheduled(fake_notion, {MON: 37}, state="발행완료")
    add_scheduled(fake_notion, {date(2026, 12, 23): 38})
    run(MON)
    rows = rows_by_key(fake_notion)
    assert fake_notion.val(rows["2026-12-21"], settings.C_NO) == 37
    assert fake_notion.val(rows["2026-12-23"], settings.C_NO) == 38


def test_schedule_mode_dry_run_writes_nothing(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="schedule", PAGE76_MODE="dry_run")
    add_scheduled(fake_notion, mwf(MON, range(37, 40)))
    add_row(fake_notion, date(2026, 12, 14), 56)
    log = run(date(2026, 12, 14))
    assert fake_notion.writes() == [] and log.writes == 0


def test_schedule_mode_db05_failure_keeps_rows(fake_notion, env):
    from p76.notion import NotionError
    env(PAGE76_CALENDAR_SOURCE="schedule")
    add_row(fake_notion, date(2026, 12, 14), 56)
    fake_notion.fail = lambda m, p: NotionError("POST http_503:x") if "/query" in p else None
    log = run(date(2026, 12, 14))
    assert log.status == "failed" and fake_notion.writes() == []


def test_schedule_mode_no_schedule_empties_future(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="schedule")
    add_row(fake_notion, date(2026, 12, 14), 56)
    log = run(date(2026, 12, 14))
    assert log.status == "ok" and rows_by_key(fake_notion) == {}


def test_anchor_source_keeps_old_daily_calendar(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="anchor", PAGE76_SCHEDULE_ANCHOR="21@2026-10-26")
    add_scheduled(fake_notion, mwf(MON, range(37, 40)))
    run(date(2026, 12, 14))
    rows = rows_by_key(fake_notion)
    assert fake_notion.val(rows["2026-12-14"], settings.C_NO) == 56 and len(rows) == 21


# ── health H6 ────────────────────────────────────────────
def test_health_no_post_day_is_ok(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="schedule")
    add_scheduled(fake_notion, {MON: 37})
    assert [(c.hid, c.level) for c in run_health.h6_h7(date(2026, 12, 22))] == [("H6", run_health.OK)]


def test_health_scheduled_day_without_row_warns(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="schedule")
    add_scheduled(fake_notion, {MON: 37})
    checks = run_health.h6_h7(MON)
    assert [(c.hid, c.level, c.code) for c in checks] == [("H6", run_health.WARN, "calendar_row_missing")]


def test_health_anchor_source_missing_row_still_warns(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="anchor")
    checks = run_health.h6_h7(date(2026, 12, 22))
    assert [(c.hid, c.code) for c in checks] == [("H6", "calendar_row_missing")]


# ── insights ─────────────────────────────────────────────
def test_insights_schedule_source_ignores_anchor(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="schedule", PAGE76_SCHEDULE_ANCHOR="21@2026-10-26")
    add_row(fake_notion, MON, 37)
    plans = run_insights.day_plans(date(2026, 12, 20), date(2026, 12, 22))
    assert list(plans) == [MON] and plans[MON].number == 37


def test_insights_anchor_source_still_uses_anchor(fake_notion, env):
    env(PAGE76_CALENDAR_SOURCE="anchor", PAGE76_SCHEDULE_ANCHOR="21@2026-10-26")
    plans = run_insights.day_plans(date(2026, 12, 20), date(2026, 12, 22))
    assert len(plans) == 3
