"""내 규칙 검사: 비워 둘 시간에 비서가 약속을 넣지 않았는지 본다. check.py가 불러 쓴다."""
from datetime import date

# (요일, 시작, 끝, 이름)
KEEP_FREE = [
    ("평일", "13:00", "15:00", "가마 작업"),
]
DAYS = {"매일": "월화수목금토일", "평일": "월화수목금", "주말": "토일"}


def problems(events, tasks):
    found = []
    for event in events:
        if "source" not in event:
            continue  # 내가 직접 넣은 일정은 괜찮다
        weekday = "월화수목금토일"[date.fromisoformat(event["date"]).weekday()]
        for days, start, end, name in KEEP_FREE:
            if weekday in DAYS.get(days, days) and event["start"] < end and start < event["end"]:
                found.append(f"{event['id']} {event['title']}: 비워 둘 시간과 겹친다 ({name} {start}~{end})")
    return found
