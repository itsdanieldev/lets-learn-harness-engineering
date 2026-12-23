"""PreToolUse: 되돌리기 어려운 명령, 밖으로 보내는 명령, 보호 파일 수정을 막는다."""
import json
import os
import re
import sys
from pathlib import Path

PROTECTED = ("inbox/", ".claude/", "harness/", "exams/", "originals/", "CLAUDE.md", "design.md",
             "check.py", "my_checks.py", "mail.py", "ics.py", "schedule.py", "daily.sh", "queue.json",
             "lab.py", "parts.zip", ".design.json", ".backup/")
DANGEROUS = [
    (r"\brm\s+-\w*r", "폴더를 통째로 지우는 명령"),
    (r"\bgit\s+(push|reset\s+--hard)\b", "되돌리기 어려운 Git 명령"),
    (r"\b(curl|wget|sendmail|osascript)\b|\bmailx?\s+-", "밖으로 보낼 수 있는 명령"),
    (r"\bmail\.py\s+(add|fetch)\b", "메일을 가져오는 명령"),
    (r"\bics\.py\b", "캘린더를 가져오거나 내보내는 명령"),
]


def block(reason):
    print(f"차단: {reason}", file=sys.stderr)
    sys.exit(2)


event = json.load(sys.stdin)
tool_input = event["tool_input"]

if event["tool_name"] == "Bash":
    for pattern, name in DANGEROUS:
        if re.search(pattern, tool_input["command"]):
            block(f"{name}입니다. 필요하면 사용자에게 부탁하세요.")
else:
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR", event["cwd"])).resolve()
    target = Path(event["cwd"], tool_input["file_path"]).resolve()
    if target.is_relative_to(root):
        name = target.relative_to(root).as_posix()
        if name.startswith(PROTECTED):
            block(f"보호된 파일입니다: {name}. 비서는 data/와 drafts/만 고칩니다.")
