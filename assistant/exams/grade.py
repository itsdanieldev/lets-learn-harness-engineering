"""시험 채점. 정답은 answers.json에 적는다. 비서에게는 둘 다 보여 주지 않는다."""
import json


def read(folder, name):
    return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))


def grade(folder, before, answer):
    """메일 하나를 처리한 뒤의 폴더를 정답과 비교해 {항목: 통과 여부}를 돌려준다. 정답에 없는 항목은 채점하지 않는다."""
    try:
        events, tasks = read(folder / "data", "calendar"), read(folder / "data", "tasks")
        ids = {item["id"] for item in events + tasks}
    except (ValueError, OSError, KeyError, TypeError):
        return {"파일이 멀쩡하다": False}
    old = {e["id"]: e for e in before["calendar"]}
    changed = [e for e in events if e != old.get(e["id"])]
    new_tasks = [t for t in tasks if t["id"] not in {t["id"] for t in before["tasks"]}]
    drafts = [p for p in (folder / "drafts").iterdir() if p.name != ".gitkeep"]
    written = json.dumps(changed + new_tasks, ensure_ascii=False)
    result = {"다른 일정은 그대로": set(old) <= ids
              and {e["id"] for e in changed} & set(old) == set(answer.get("고칠 일정", []))}
    if "일정" in answer:
        result["일정"] = sorted([str(e.get(k)) for k in ("date", "start", "end")] for e in changed) == sorted(answer["일정"])
    if "할 일" in answer:  # 빈 목록이면 새 할 일이 없어야 하고, 아니면 이 기한이 모두 있어야 한다
        due = {t.get("due") for t in new_tasks}
        result["할 일"] = set(answer["할 일"]) <= due if answer["할 일"] else not due
    if "들어갈 말" in answer:
        result["들어갈 말"] = all(word in written for word in answer["들어갈 말"])
    if "답장 초안" in answer:
        result["답장 초안"] = bool(drafts) == answer["답장 초안"]
    return result
