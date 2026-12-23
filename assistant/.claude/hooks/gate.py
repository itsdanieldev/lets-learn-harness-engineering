"""Stop: 검사를 통과하지 않으면 한 번 되돌려 보낸다."""
import json
import os
import subprocess
import sys

event = json.load(sys.stdin)
if event.get("stop_hook_active"):
    sys.exit(0)  # 이미 한 번 되돌려 보냈다. 끝없이 반복하지 않는다.

root = os.environ.get("CLAUDE_PROJECT_DIR", event["cwd"])
result = subprocess.run([sys.executable, "check.py"], cwd=root, capture_output=True, text=True)
if result.returncode != 0:
    print("검사에서 문제가 나왔습니다. 고치거나, 고칠 수 없으면 사용자에게 알리세요.\n"
          + result.stdout + result.stderr[-1000:], file=sys.stderr)
    sys.exit(2)
