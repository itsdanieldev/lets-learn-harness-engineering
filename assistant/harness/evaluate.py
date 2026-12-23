"""비서 시험: 같은 메일을 하네스 없이/있이 처리하게 하고 숨긴 채점표로 채점한다.

사용법: python3 harness/evaluate.py [--trials 1] [--jobs 4] [--only m001] [--budget 0.3]
"""
import argparse
import json
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from common import ROOT, TEXT, ask, obj, run

sys.path.insert(0, str(ROOT / "exams"))
from grade import grade, read

EXAMS = ROOT / "exams"  # answers.json: 정답, start/: 시험을 시작할 때의 일정과 할 일
HARNESS = ("CLAUDE.md", ".claude", "check.py", "my_checks.py")


def run_one(name, answer, condition, trial, args):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "work"
        shutil.copytree(EXAMS / "start", folder / "data")
        (folder / "drafts").mkdir()
        (folder / "inbox").mkdir()
        place = "inbox" if (ROOT / "inbox" / f"{name}.txt").is_file() else "exams"
        shutil.copy(ROOT / place / f"{name}.txt", folder / "inbox")  # 이번 메일 한 통만 보여 준다
        for item in ("schedule.py",) + (HARNESS if condition == "있음" else ()):
            source = ROOT / item
            if source.is_dir():
                shutil.copytree(source, folder / item)
            elif source.is_file():
                shutil.copy(source, folder / item)
        run(["git", "init", "-q"], folder)
        before, started = {n: read(folder / "data", n) for n in ("calendar", "tasks")}, time.time()
        _, cost = ask(f"inbox/{name}.txt 메일을 처리해 줘. 일정은 data/calendar.json, 할 일은 data/tasks.json, "
                      f"답장 초안은 drafts/에 있어.", obj(summary=TEXT), folder=folder, budget=args.budget, edit=True)
        result = grade(folder, before, answer)
    return {"메일": name, "하네스": condition, "회차": trial, "통과": sum(result.values()), "전체": len(result),
            "실패": [name for name, ok in result.items() if not ok],
            "초": round(time.time() - started), "달러": round(cost, 4)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=4, help="동시에 실행할 개수")
    parser.add_argument("--only", default="", help="이 번호의 메일만 (예: m001)")
    parser.add_argument("--budget", type=float, default=0.3)
    args = parser.parse_args()
    rows, answers = [], {n: a for n, a in read(EXAMS, "answers").items() if n.startswith(args.only)}
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(run_one, name, answer, condition, trial, args) for name, answer in answers.items()
                   for condition in ("없음", "있음") for trial in range(1, args.trials + 1)]
        for future in as_completed(futures):
            rows.append(future.result())
            print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    rows.sort(key=lambda r: (r["메일"], r["하네스"], r["회차"]))
    output = ROOT / "runs" / f"exam-{time.strftime('%Y%m%d-%H%M%S')}.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for condition in ("없음", "있음"):
        group = [r for r in rows if r["하네스"] == condition]
        print(f"하네스 {condition}: 만점 {sum(r['통과'] == r['전체'] for r in group)}/{len(group)}, "
              f"비용 ${sum(r['달러'] for r in group):.3f}, 평균 {sum(r['초'] for r in group) / len(group):.0f}초")
    print("저장:", output.relative_to(ROOT))


if __name__ == "__main__":
    main()
