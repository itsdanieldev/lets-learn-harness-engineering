"""비서의 일을 검사한다. 문제가 있으면 목록을 출력하고 1로 끝난다."""
import importlib.util
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else __file__).resolve()
ROOT = ROOT if ROOT.is_dir() else ROOT.parent


def squeeze(text):
    return re.sub(r"\s+", " ", text).strip()


def my_checks(root, events, tasks):
    """내 규칙 검사(my_checks.py)가 있으면 함께 돌린다. 9장에서 만든다."""
    path = root / "my_checks.py"
    if not path.is_file():
        return []
    spec = importlib.util.spec_from_file_location("my_checks", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.problems(events, tasks)


def check(root):
    problems = []
    try:
        events = json.loads((root / "data/calendar.json").read_text(encoding="utf-8"))
        tasks = json.loads((root / "data/tasks.json").read_text(encoding="utf-8"))
        for e in events:
            date.fromisoformat(e["date"])
            if datetime.strptime(e["start"], "%H:%M") >= datetime.strptime(e["end"], "%H:%M"):
                problems.append(f"{e['id']}: 끝나는 시각이 시작보다 빠르다")
        for t in tasks:
            date.fromisoformat(t["due"])
    except (ValueError, KeyError, TypeError) as error:
        return [f"파일 형식이 틀렸다: {error!r}"]

    items = events + tasks
    ids = [item["id"] for item in items]
    problems += [f"{i}: 번호가 겹친다" for i in sorted({i for i in ids if ids.count(i) > 1})]

    for n, a in enumerate(events):
        for b in events[n + 1:]:
            made = "source" in a or "source" in b  # 내가 직접 잡은 일정끼리 겹치는 것은 상관하지 않는다
            if made and a["date"] == b["date"] and a["start"] < b["end"] and b["start"] < a["end"]:
                problems.append(f"{a['id']} {a['title']}, {b['id']} {b['title']}: 시간이 겹친다")

    for item in items:
        if "source" not in item:
            continue  # 사람이 직접 적은 항목
        mail = root / item["source"]
        quote = squeeze(item.get("quote") or "")
        if not mail.is_file():
            problems.append(f"{item['id']}: 메일 {item['source']}가 없다")
        elif len(quote) < 5 or quote not in squeeze(mail.read_text(encoding="utf-8")):
            problems.append(f"{item['id']}: 근거 문장이 메일에 없다: {quote!r}")
    return problems + my_checks(root, events, tasks)


if __name__ == "__main__":
    found = check(ROOT)
    print("\n".join(found) or "문제 없음")
    sys.exit(bool(found))
