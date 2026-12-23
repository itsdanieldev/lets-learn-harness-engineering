"""알아서 일하는 비서: 메일을 하나씩 맡기고, 검사하고, 기록한다.

사용법: python3 harness/loop.py [--fake] [--only m001] [--attempts 3] [--budget 0.3]
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime

from common import ROOT, TEXT, AgentError, ask, obj, run
from check import check

QUEUE = ROOT / "queue.json"
JOURNAL = ROOT / "journal.md"
REPORT = obj(summary={**TEXT, "description": "사용자가 읽을 한 문장. 파일 이름과 검사 이야기는 쓰지 않는다"},
             question={**TEXT, "description": "사용자가 정해 줘야만 끝나는 일 하나. 그런 일이 없으면 빈 문자열"})


def fingerprint():
    """비서가 고치면 안 되는 파일의 지문. data/와 drafts/ 말고는 모두 해당한다."""
    names = run(["git", "ls-files", "-co", "--exclude-standard"]).stdout.splitlines()
    digest = hashlib.sha256()
    for name in sorted(names):
        if not name.startswith(("data/", "drafts/")) or name == "data/today.txt":
            path = ROOT / name
            digest.update(name.encode() + (path.read_bytes() if path.exists() else b"-"))
    return digest.hexdigest()


def fake(mail, failure):
    """비용 없이 루프를 시험하는 가짜 비서. 첫 시도는 일부러 근거를 지어낸다."""
    longest = max((ROOT / mail).read_text(encoding="utf-8").splitlines(), key=len)
    path = ROOT / "data/calendar.json"
    events = [e for e in json.loads(path.read_text(encoding="utf-8")) if e["id"] != "E999"]
    events.append({"id": "E999", "date": "2030-01-01", "start": "03:00", "end": "03:30", "title": "가짜 약속",
                   "source": mail, "quote": longest if failure else "지어낸 문장입니다."})
    path.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"summary": "가짜 약속을 넣었다.", "question": ""}, 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true", help="가짜 비서로 루프만 시험")
    parser.add_argument("--only", default="", help="이 번호의 메일만 처리 (예: m001)")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--budget", type=float, default=0.3, help="시도 한 번의 비용 한도(달러)")
    args = parser.parse_args()
    if run(["git", "status", "--porcelain"]).stdout.strip():
        sys.exit("커밋하지 않은 변경이 있습니다. 먼저 커밋하세요.")

    # 사람이 훑어보다가 지운 메일은 목록에서도 뺀다.
    queue = [job for job in json.loads(QUEUE.read_text(encoding="utf-8")) if job["done"] or (ROOT / job["mail"]).is_file()]
    spent = 0
    for job in queue:
        mail = job["mail"]
        if job["done"] or not mail.startswith(f"inbox/{args.only}"):
            continue
        failure = None
        for attempt in range(1, args.attempts + 1):
            prompt = f"/inbox {mail}"
            if failure:
                prompt += f"\n\n지난 시도는 검사에서 걸렸습니다. 지금 파일 상태에서 고치세요.\n{failure}"
            before = fingerprint()
            try:
                report, cost = fake(mail, failure) if args.fake else ask(prompt, REPORT, budget=args.budget, edit=True)
            except AgentError as error:
                sys.exit(f"비서가 답하지 못했습니다.\n{error}")
            spent += cost
            if fingerprint() != before:
                sys.exit("고치면 안 되는 파일이 바뀌었습니다. 멈춥니다. git status로 확인하세요.")
            failure = "\n".join(check(ROOT))
            if not failure:
                break
            print(f"[다시] {mail}: {failure}")
        else:
            sys.exit(f"{mail}: {args.attempts}번 안에 통과하지 못했습니다. 사람이 확인하세요.")

        job.update(done=True, question=report["question"])
        QUEUE.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        with JOURNAL.open("a", encoding="utf-8") as file:
            file.write(f"\n- {datetime.now():%Y-%m-%d %H:%M} {mail}: {report['summary']}")
        run(["git", "add", "-A"])
        commit = run(["git", "commit", "-m", f"chore: process {mail}"])
        if commit.returncode != 0:
            sys.exit(f"커밋에 실패했습니다.\n{commit.stderr}")
        print(f"[완료] {mail}: {report['summary']}")
        if report["question"]:
            print(f"       확인해 주세요: {report['question']}")
    print(f"\n남은 메일 {sum(not job['done'] for job in queue)}개, 비용 ${spent:.3f}")


if __name__ == "__main__":
    main()
