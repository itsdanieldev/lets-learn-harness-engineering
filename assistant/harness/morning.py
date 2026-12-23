"""아침 브리핑: 사실은 코드가 모으고, 말은 Claude가 쓰고, 근거는 다시 코드가 확인한다.

사용법: python3 harness/morning.py [--budget 0.3]      결과: morning.html
"""
import argparse
import html
import json
import re
import sys
from datetime import timedelta

from common import ROOT, TEXT, AgentError, ask, listing, obj
from schedule import label, load, today

NOTE = obj(ref={**TEXT, "description": "자료의 번호. 예: E1"}, text={**TEXT, "description": "한 문장"})
SCHEMA = obj(greeting={**TEXT, "description": "오늘 하루를 한 문장으로"}, focus=listing(NOTE, 3), ahead=listing(NOTE, 3))
PROMPT = """아래 자료만으로 아침 브리핑을 쓰세요. 존댓말로 짧고 다정하게 씁니다.

- greeting: 오늘이 어떤 날인지 한 문장. 숫자는 쓰지 않습니다.
- focus: 오늘 신경 쓸 것. 자료의 번호를 ref에 적습니다.
- ahead: 며칠 안에 있어서 오늘 미리 준비하면 좋은 것과 까닭.
- 자료에 없는 사실, 날씨, 준비물을 지어내지 마세요.

{facts}{failure}"""


def collect():
    """오늘부터 사흘 뒤까지의 일정과 할 일, 답을 기다리는 질문을 모은다."""
    first, last = today().isoformat(), (today() + timedelta(days=3)).isoformat()
    events = sorted((e for e in load("calendar") if first <= e["date"] <= last), key=lambda e: (e["date"], e["start"]))
    tasks = sorted((t for t in load("tasks") if not t["done"] and t["due"] <= last), key=lambda t: t["due"])
    queue = json.loads((ROOT / "queue.json").read_text(encoding="utf-8"))
    return events, tasks, [job for job in queue if job.get("question")]


def problems(brief, facts, refs):
    """없는 번호를 가리키거나 자료에 없는 시각을 말하면 문제로 본다."""
    notes = brief["focus"] + brief["ahead"]
    found = [f"자료에 없는 번호: {n['ref']}" for n in notes if n["ref"] not in refs]
    words = " ".join([brief["greeting"]] + [n["text"] for n in notes])
    return found + [f"자료에 없는 시각: {t}" for t in re.findall(r"\d{1,2}:\d{2}", words) if t not in facts]


def render(brief, events, tasks, questions):
    esc = html.escape
    notes = lambda items: "".join(f"<li>{esc(n['text'])}</li>" for n in items) or "<li>없습니다.</li>"
    first = today().isoformat()
    schedule = "".join(f"<li><b>{e['start']}</b><span>{esc(e['title'])}</span></li>" for e in events if e["date"] == first)
    todo = "".join(f"<li>{esc(t['title'])} <small>{t['due'][5:].replace('-', '/')}까지</small></li>" for t in tasks)
    asks = "".join(f"<li>{esc(q['question'])}</li>" for q in questions)
    return f"""<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>아침 브리핑</title><style>
body{{margin:0;background:#1f3a3d;font:17px/1.75 system-ui,sans-serif;color:#26302f;word-break:keep-all;padding:48px 16px}}
main{{max-width:760px;margin:auto;background:#fffdf7;border-radius:6px;padding:48px clamp(20px,6vw,56px)}}
header p{{margin:0;color:#a3512b}}h1{{font-size:32px;line-height:1.4;margin:6px 0 36px}}h2{{font-size:18px;margin:0 0 10px}}
section{{border-top:1px solid #ddd5c3;padding:22px 0}}ul{{margin:0;padding-left:20px}}small{{color:#6f7673}}
.day{{list-style:none;padding:0}}.day li{{display:flex;gap:20px;font-size:20px}}.day b{{color:#a3512b;font-variant-numeric:tabular-nums}}
.ask{{background:#fbe9d9;border:0;border-radius:6px;padding:20px 24px}}</style><main>
<header><p>{label(today())}</p><h1>{esc(brief['greeting'])}</h1></header>
<section><h2>오늘 일정</h2><ul class="day">{schedule or '<li>비어 있습니다.</li>'}</ul></section>
<section><h2>오늘 신경 쓸 것</h2><ul>{notes(brief['focus'])}</ul></section>
<section><h2>미리 준비하면 좋은 것</h2><ul>{notes(brief['ahead'])}</ul></section>
<section><h2>가까운 할 일</h2><ul>{todo or '<li>없습니다.</li>'}</ul></section>
{f'<section class="ask"><h2>답을 기다립니다</h2><ul>{asks}</ul></section>' if asks else ''}</main></html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget", type=float, default=0.3)
    args = parser.parse_args()
    events, tasks, questions = collect()
    facts = f"오늘: {label(today())}\n" + "\n".join(json.dumps(item, ensure_ascii=False) for item in events + tasks)
    refs, failure, spent = {item["id"] for item in events + tasks}, "", 0
    for _ in range(2):
        try:
            brief, cost = ask(PROMPT.format(facts=facts, failure=failure), SCHEMA, budget=args.budget)
        except AgentError as error:
            sys.exit(f"브리핑을 받지 못했습니다.\n{error}")
        spent += cost
        found = problems(brief, facts, refs)
        if not found:
            break
        print("다시:", ", ".join(found))
        failure = "\n\n지난 답의 문제를 고치세요: " + ", ".join(found)
    else:  # 글을 믿을 수 없으면 사실만 보여 준다
        brief = {"greeting": "오늘 일정과 할 일입니다.", "focus": [], "ahead": []}
    (ROOT / "morning.html").write_text(render(brief, events, tasks, questions), encoding="utf-8")
    print(f"morning.html을 만들었습니다. 비용 ${spent:.3f}")


if __name__ == "__main__":
    main()
