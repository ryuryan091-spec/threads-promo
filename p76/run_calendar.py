"""
p76/run_calendar.py
===================
DB-09 운영 캘린더 갱신 (매일 21:28 KST, 21:45 예약 작업 전). FR-01~03.

  0. 기준(Variable PAGE76_CALENDAR_SOURCE, 기본 schedule)
     schedule: DB-05 예약일시가 있는 날만 본편 행. 그 밖의 날에 남은 손대지 않은 행은 휴지통으로 보낸다
               (주3회 등 실제 게시일에 맞춤. 휴재 콘텐츠 행은 PAGE76_SCHEDULE_HIATUS=true 일 때만)
     anchor  : 아래 1번(매일 연재 가정, 이전 방식)
  1. 기준점: DB-05 에서 실제 발행된 마지막 회차·발행일과 Variable PAGE76_SCHEDULE_ANCHOR(운영 계획) 중
     회차가 더 앞선 쪽. DB-05 기준이면 지연을 반영하고, 계획 기준이면 계획대로 매일 발행된다고 본다.
     (DB-05 조회 실패 → 갱신 생략 + 알림, 기존 행 유지)
  2. 오늘부터 21일치를 계산해 캘린더키(날짜)로 upsert
     ('오늘' = 예약 실행이면 예정 시각의 KST 날짜 — 지연 시작이 자정을 넘겨도 하루가 밀리지 않게, STD-SCHED-03)
  3. 회장이 손댄 행(게시상태가 초안이 아님 · 본문 있음 · 검수완료)은 덮어쓰지 않는다
  4. 지난 날 행은 조회 대상에서 빼므로 수정하지 않는다
  5. 계산 결과와 같은 행은 쓰지 않는다 → 두 번 실행해도 쓰기 0 (멱등)
  6. 휴지통으로 보낸 행은 노션에서 30일 안에 복원할 수 있다

사용: python -m p76.run_calendar
"""
from __future__ import annotations

import logging
import sys
from datetime import date, datetime, timedelta

from p76 import calendar_plan, cli, ledger, notion, safety, sched, settings
from p76.calendar_plan import Entry
from p76.notify import send
from p76.runlog import RunLog

VERSION = "1.1.0"  # 1.1.0: 예약일시 기준(schedule) 캘린더 + 남는 행 정리

logger = logging.getLogger(__name__)


def today_kst(now: datetime | None = None) -> date:
    """예약 실행 = 예정 시각(sched.effective_now)의 KST 날짜 · 수동 실행 = 실행 시각의 KST 날짜."""
    return sched.effective_now(now).astimezone(notion.KST).date()


def desired_props(entry: Entry) -> dict:
    return {
        settings.C_DATE: notion.v_date(entry.day),
        settings.C_KIND: notion.v_select(entry.kind),
        settings.C_SEASON: notion.v_number(entry.season),
        settings.C_NO: notion.v_number(entry.number),
        settings.C_HIATUS_DAY: notion.v_number(entry.hiatus_day),
        settings.C_CONTENT: notion.v_select(entry.content),
    }


def is_protected(page: dict) -> bool:
    state = notion.select(page, settings.C_STATE)
    return (state not in ("", settings.S_DRAFT)) or bool(notion.plain(page, settings.C_BODY)) \
        or notion.checkbox(page, settings.C_REVIEWED)


def matches(page: dict, entry: Entry) -> bool:
    day = notion.kst_date(page, settings.C_DATE)
    return (
        day == entry.day
        and notion.select(page, settings.C_KIND) == entry.kind
        and notion.number(page, settings.C_SEASON) == entry.season
        and notion.number(page, settings.C_NO) == entry.number
        and notion.number(page, settings.C_HIATUS_DAY) == entry.hiatus_day
        and (notion.select(page, settings.C_CONTENT) or None) == entry.content
    )


def sync(entries: dict[date, Entry], existing: dict[str, dict], run: RunLog,
         prune: bool = False) -> dict[str, int]:
    """prune 이면 계산 결과에 없는 날의 행 중 손대지 않은 행을 휴지통으로 보낸다(existing 범위 안에서만)."""
    counts = {"create": 0, "update": 0, "same": 0, "protected": 0}
    if prune:
        counts["archive"] = 0
        wanted = {d.isoformat() for d in entries}
        for key, page in sorted(existing.items()):
            if key in wanted:
                continue
            if is_protected(page):
                counts["protected"] += 1
                continue
            counts["archive"] += 1
            if safety.notion_write_allowed():
                notion.archive_page(page["id"])
                run.writes += 1
    for day in sorted(entries):
        entry, key = entries[day], day.isoformat()
        page = existing.get(key)
        if page is not None and is_protected(page):
            counts["protected"] += 1
            continue
        if page is not None and matches(page, entry):
            counts["same"] += 1
            continue
        action = "create" if page is None else "update"
        counts[action] += 1
        if not safety.notion_write_allowed():
            continue
        if page is None:
            props = desired_props(entry)
            props[settings.C_KEY] = notion.v_title(key)
            props[settings.C_STATE] = notion.v_select(settings.S_DRAFT)
            notion.create_page(settings.DB09_ID, props)
        else:
            notion.update_page(page["id"], desired_props(entry))
        run.writes += 1
    return counts


def body_schedule(log: RunLog, day0: date) -> None:
    """DB-05 예약일시 기준. 예약일시가 있는 날만 본편, 그 밖의 손대지 않은 행은 휴지통."""
    if settings.CALENDAR_SOURCE_INVALID:
        log.degrade("calendar_source_invalid")
        send("캘린더: PAGE76_CALENDAR_SOURCE 값 오류(schedule|anchor) — 예약일시 기준으로 계산")
    horizon, hiatus = settings.CALENDAR_HORIZON_DAYS, settings.HIATUS_DAYS
    end = day0 + timedelta(days=horizon - 1)
    try:
        scheduled = ledger.scheduled_episodes(day0 - timedelta(days=hiatus), end)
    except notion.NotionError as e:
        log.fail(f"db05_read:{e}")
        send(f"캘린더 갱신 생략 — DB-05 조회 실패({e}). 기존 캘린더 유지")
        return
    entries = calendar_plan.schedule_plan(scheduled, day0, horizon, hiatus, with_hiatus=settings.SCHEDULE_HIATUS)
    try:
        counts = sync(entries, ledger.calendar_rows(day0, end), log, prune=True)
    except notion.NotionError as e:
        log.fail(f"db09:{e}")
        send(f"캘린더 갱신 실패 — DB-09 오류({e})")
        return
    episodes = sorted(d for d, e in entries.items() if e.kind == settings.KIND_EPISODE)
    head = f"#{entries[episodes[0]].number:03d}({episodes[0].isoformat()})" if episodes else "없음"
    logger.info(
        f"[Calendar] 기준 예약일시 · {day0.isoformat()}~{end.isoformat()} 본편 {len(episodes)}일 · 다음 {head} · "
        + " ".join(f"{k}={v}" for k, v in counts.items()) + f" · mode={settings.MODE}"
    )


def body(log: RunLog, today: date | None = None) -> None:
    day0 = today or today_kst()
    if settings.CALENDAR_SOURCE == "schedule":
        body_schedule(log, day0)
        return
    try:
        anchor = ledger.last_published()
    except notion.NotionError as e:
        log.fail(f"db05_read:{e}")
        send(f"캘린더 갱신 생략 — DB-05 조회 실패({e}). 기존 캘린더 유지")
        return
    if settings.SCHEDULE_ANCHOR_INVALID:
        log.degrade("schedule_anchor_invalid")
        send("캘린더: PAGE76_SCHEDULE_ANCHOR 형식 오류(예: 21@2026-10-26) — DB-05 기준으로만 계산")
    planned = settings.SCHEDULE_ANCHOR
    if planned is not None and (anchor is None or planned[0] > anchor.number):
        number, day, clamp, source = planned[0], planned[1], False, "계획"
    elif anchor is not None:
        number, day, clamp, source = anchor.number, anchor.day, True, "DB-05"
    else:
        log.fail("db05_no_published")
        send("캘린더 갱신 생략 — DB-05 발행 기록도, PAGE76_SCHEDULE_ANCHOR 도 없음")
        return

    entries = calendar_plan.plan(number, day, day0, settings.CALENDAR_HORIZON_DAYS, settings.HIATUS_DAYS, clamp=clamp)
    try:
        counts = sync(entries, ledger.calendar_rows(day0), log)
    except notion.NotionError as e:
        log.fail(f"db09:{e}")
        send(f"캘린더 갱신 실패 — DB-09 오류({e})")
        return

    hiatus = sorted(d for d, e in entries.items() if e.kind != settings.KIND_EPISODE)
    tail = f" · 다음 휴재 {hiatus[0].isoformat()}~{hiatus[-1].isoformat()}" if hiatus else ""
    logger.info(
        f"[Calendar] 기준 {source} #{number:03d}({day.isoformat()}) · {len(entries)}일 · "
        + " ".join(f"{k}={v}" for k, v in counts.items()) + f" · mode={settings.MODE}{tail}"
    )


def main() -> int:
    cli.setup_logging()
    return cli.execute("calendar", VERSION, body)


if __name__ == "__main__":
    sys.exit(main())
