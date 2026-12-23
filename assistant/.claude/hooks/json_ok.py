"""PostToolUse: 방금 고친 JSON 파일이 깨지지 않았는지 바로 확인한다."""
import json
import sys
from pathlib import Path

path = Path(json.load(sys.stdin)["tool_input"]["file_path"])
if path.suffix == ".json" and path.exists():
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        print(f"JSON 오류: {path.name} {error.lineno}행: {error.msg}", file=sys.stderr)
        sys.exit(2)
