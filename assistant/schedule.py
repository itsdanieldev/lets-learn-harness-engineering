"""일정과 할 일을 보여 준다.

사용법: python3 schedule.py show    글로 보기
        python3 schedule.py page    week.html로 보기
"""
import html
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DAYS = "월화수목금토일"


def load(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def today():
    """연습할 때는 today.txt의 날짜를 쓴다. 이 파일이 없으면 진짜 오늘이다."""
    path = ROOT / "data" / "today.txt"
    return date.fromisoformat(path.read_text().strip()) if path.exists() else date.today()


def label(day):
    return f"{day.month}월 {day.day}일({DAYS[day.weekday()]})"


def show():
    print("오늘", label(today()))
    print("\n일정")
    for e in sorted(load("calendar"), key=lambda e: (e["date"], e["start"])):
        print(f"  {label(date.fromisoformat(e['date']))} {e['start']}~{e['end']} {e['title']}")
    print("\n할 일")
    for t in sorted(load("tasks"), key=lambda t: t["due"]):
        if not t["done"]:
            print(f"  {label(date.fromisoformat(t['due']))}까지 {t['title']}")


def page():
    monday = today() - timedelta(days=today().weekday())
    columns = ""
    for offset in range(14):
        day = monday + timedelta(days=offset)
        events = sorted((e for e in load("calendar") if e["date"] == day.isoformat()), key=lambda e: e["start"])
        tasks = [t for t in load("tasks") if t["due"] == day.isoformat() and not t["done"]]
        cards = "".join(f"<p class=e><b>{e['start']}</b> {html.escape(e['title'])}</p>" for e in events)
        cards += "".join(f"<p class=t>{html.escape(t['title'])}</p>" for t in tasks)
        columns += f"<section{' class=now' if day == today() else ''}><h2>{label(day)}</h2>{cards}</section>"
    (ROOT / "week.html").write_text(f"""<!DOCTYPE html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>내 일정</title><style>
body{{font:16px/1.6 system-ui,sans-serif;margin:0;padding:40px;background:#faf7f1;color:#2a2621}}
h1{{font-size:28px;margin:0 0 24px}}main{{display:grid;grid-template-columns:repeat(7,minmax(120px,1fr));gap:10px;overflow-x:auto}}
section{{background:#fff;border:1px solid #e5ddd0;border-radius:8px;padding:12px;min-height:170px}}.now{{border:2px solid #b4532a}}
h2{{font-size:14px;margin:0 0 10px;color:#6d655b}}p{{margin:0 0 8px;padding:8px 10px;border-radius:6px;font-size:14px;line-height:1.45}}
.e{{background:#f6e3d8}}.t{{background:#e6ede2}}.t::before{{content:"☐ "}}</style><h1>앞으로 2주</h1><main>{columns}</main></html>""",
                                    encoding="utf-8")
    print("week.html을 만들었습니다. 브라우저로 여세요.")


if __name__ == "__main__":
    {"show": show, "page": page}.get(sys.argv[1] if len(sys.argv) > 1 else "show", show)()
