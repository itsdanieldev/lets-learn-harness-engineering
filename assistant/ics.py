"""내 캘린더(.ics)를 가져오고, 비서가 정리한 일정을 캘린더 파일로 내보낸다. AI를 쓰지 않는다.

사용법: python3 ics.py import 파일.ics [--days 60]    내 일정을 data/calendar.json으로
        python3 ics.py export                         비서가 넣은 일정과 할 일을 assistant.ics로
"""
import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CALENDAR, TASKS = ROOT / "data/calendar.json", ROOT / "data/tasks.json"
MINE = "@my-assistant"  # 비서가 내보낸 일정의 표시. 다시 가져오지 않는다
WEEK = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def read_events(text):
    """VEVENT마다 {이름: [(속성, 값)]}을 만든다. 접힌 줄은 먼저 편다."""
    lines, found, now, depth = re.sub(r"\r?\n[ \t]", "", text).splitlines(), [], None, 0
    for line in lines:
        head, _, value = line.partition(":")
        name, _, options = head.partition(";")
        if line == "BEGIN:VEVENT":
            now, depth = {}, 0
        elif line == "END:VEVENT":
            found.append(now)
            now = None
        elif now is not None and name in ("BEGIN", "END"):  # 알림 같은 안쪽 내용은 건너뛴다
            depth += 1 if name == "BEGIN" else -1
        elif now is not None and depth == 0:
            now.setdefault(name, []).append((options, value))
    return found


def moment(options, value):
    """시각을 이 컴퓨터의 시간으로 바꾼다. 종일 일정이면 None이다."""
    if "VALUE=DATE" in options.split(";") or len(value) == 8:
        return None
    when = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return when.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    zone = re.search(r"TZID=\"?([^;\"]+)", options)
    if zone:
        try:
            from zoneinfo import ZoneInfo
            return when.replace(tzinfo=ZoneInfo(zone.group(1))).astimezone().replace(tzinfo=None)
        except (KeyError, ValueError, OSError):
            pass  # 모르는 시간대 이름이면 적힌 시각을 그대로 쓴다
    return when


def repeats(start, rule, last):
    """매일, 매주 반복을 펼친다. 다른 반복이면 None을 돌려준다."""
    r = dict(part.split("=", 1) for part in rule.split(";") if "=" in part)
    if r.get("FREQ") not in ("DAILY", "WEEKLY") or set(r) - {"FREQ", "INTERVAL", "COUNT", "UNTIL", "BYDAY", "WKST"}:
        return None
    step, count = int(r.get("INTERVAL", 1)), int(r.get("COUNT", 0))
    if "UNTIL" in r:
        until = moment("", r["UNTIL"]) or datetime.strptime(r["UNTIL"][:8], "%Y%m%d") + timedelta(days=1)
        last = min(last, until)
    days = r["BYDAY"].split(",") if "BYDAY" in r else None
    if days and not set(days) <= set(WEEK):
        return None
    monday, out, day = start.date() - timedelta(days=start.weekday()), [], start
    while day <= last and not (count and len(out) >= count):
        weekday = WEEK[day.weekday()]
        if r["FREQ"] == "DAILY":
            hit = (day - start).days % step == 0 and (not days or weekday in days)
        else:
            hit = (day.date() - monday).days // 7 % step == 0 and weekday in (days or [WEEK[start.weekday()]])
        if hit:
            out.append(day)
        day += timedelta(days=1)
    return out


def plain(text):
    return re.sub(r"\\([\\;,])", r"\1", text.replace("\\n", " ").replace("\\N", " ")).strip()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def bring(path, days):
    first = datetime.combine(date.today(), datetime.min.time())
    last, rows, skipped = first + timedelta(days=days + 1), [], {"종일 일정": 0, "복잡한 반복": 0, "밤을 넘기는 일정": 0}
    events = read_events(Path(path).read_text(encoding="utf-8-sig"))
    changed = {(e["UID"][0][1], moment(*e["RECURRENCE-ID"][0])) for e in events if "RECURRENCE-ID" in e and "UID" in e}
    for e in events:
        uid = e.get("UID", [("", "")])[0][1]
        if "DTSTART" not in e or MINE in uid or e.get("STATUS", [("", "")])[0][1] == "CANCELLED":
            continue
        start = moment(*e["DTSTART"][0])
        if start is None:
            skipped["종일 일정"] += 1
            continue
        end = (moment(*e["DTEND"][0]) if "DTEND" in e else None) or start + timedelta(hours=1)
        times = [start]
        if "RRULE" in e:
            times = repeats(start, e["RRULE"][0][1], last)
            if times is None:
                skipped["복잡한 반복"] += 1
                continue
            off = {moment(options, value) for options, values in e.get("EXDATE", []) for value in values.split(",")}
            times = [t for t in times if t not in off and (uid, t) not in changed]
        for time in times:
            finish = time + (end - start)
            if not first <= time < last:
                continue
            if finish.date() != time.date() or finish <= time:
                skipped["밤을 넘기는 일정"] += 1
                continue
            rows.append({"date": f"{time:%Y-%m-%d}", "start": f"{time:%H:%M}", "end": f"{finish:%H:%M}",
                         "title": plain(e.get("SUMMARY", [("", "제목 없음")])[0][1]),
                         "calendar": f"{uid}/{time:%Y%m%d}" if len(times) > 1 else uid})
    # 전에 가져온 일정은 새것으로 바꾸고, 내가 적은 일정과 비서가 고친 일정은 남긴다.
    kept = [e for e in load(CALENDAR) if "calendar" not in e or "source" in e]
    fixed = {e["calendar"] for e in kept if "calendar" in e}
    rows = sorted((r for r in rows if r["calendar"] not in fixed), key=lambda r: (r["date"], r["start"]))
    number = max((int(e["id"][1:]) for e in load(CALENDAR)), default=0)
    kept += [{"id": f"E{number + n}", **row} for n, row in enumerate(rows, 1)]
    CALENDAR.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    left = ", ".join(f"{name} {n}개" for name, n in skipped.items() if n)
    print(f"앞으로 {days}일의 일정 {len(rows)}개를 가져왔습니다." + (f" 건너뜀: {left}" if left else ""))


def send():
    def text(value):
        return re.sub(r"([\\;,])", r"\\\1", value)

    out, stamp = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//my-assistant//KO"], f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    events = [e for e in load(CALENDAR) if "source" in e and "calendar" not in e]
    tasks = [t for t in load(TASKS) if "source" in t and not t["done"]]
    for e in events:
        day = e["date"].replace("-", "")
        out += ["BEGIN:VEVENT", f"UID:{e['id']}{MINE}", f"DTSTAMP:{stamp}", f"DTSTART:{day}T{e['start'].replace(':', '')}00",
                f"DTEND:{day}T{e['end'].replace(':', '')}00", f"SUMMARY:{text(e['title'])}", "END:VEVENT"]
    for t in tasks:
        due = date.fromisoformat(t["due"])
        out += ["BEGIN:VEVENT", f"UID:{t['id']}{MINE}", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{due:%Y%m%d}",
                f"DTEND;VALUE=DATE:{due + timedelta(days=1):%Y%m%d}", f"SUMMARY:{text('[할 일] ' + t['title'])}", "END:VEVENT"]
    (ROOT / "assistant.ics").write_text("\r\n".join(out + ["END:VCALENDAR", ""]), encoding="utf-8", newline="")
    print(f"assistant.ics를 만들었습니다. 일정 {len(events)}개, 할 일 {len(tasks)}개")
    moved = [e for e in load(CALENDAR) if "source" in e and "calendar" in e]
    for e in moved:
        print(f"캘린더에서 직접 고치세요: {e['title']} → {e['date']} {e['start']}~{e['end']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("import", "export"))
    parser.add_argument("file", nargs="?")
    parser.add_argument("--days", type=int, default=60)
    args = parser.parse_args()
    if args.action == "export":
        send()
    elif args.file:
        bring(args.file, args.days)
    else:
        parser.error("가져올 .ics 파일을 적으세요")
