"""하네스 프로그램들이 함께 쓰는 함수."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # check.py와 schedule.py를 불러오기 위해


class AgentError(Exception):
    """Claude가 정해진 모양의 답을 주지 못했다."""


def run(command, folder=ROOT):
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, stdin=subprocess.DEVNULL)


def ask(prompt, schema, *, folder=ROOT, model="haiku", budget=0.3, edit=False):
    """Claude에게 한 번 맡기고 (정해진 모양의 답, 비용)을 돌려준다."""
    tools = "Read,Grep,Glob,Edit,Write,Bash,Skill" if edit else ""
    result = run(["claude", "-p", prompt, "--model", model, "--setting-sources", "project",
                  "--tools", tools, "--strict-mcp-config",  # 메일 같은 외부 도구는 주지 않는다
                  "--permission-mode", "acceptEdits" if edit else "default",
                  "--allowedTools", "Bash(python3 check.py)", "Bash(python3 schedule.py *)",
                  "--max-budget-usd", str(budget),
                  "--output-format", "json", "--json-schema", json.dumps(schema)], folder)
    try:
        reply = json.loads(result.stdout)
        return reply["structured_output"], reply.get("total_cost_usd", 0)
    except (json.JSONDecodeError, KeyError, TypeError):
        raise AgentError(result.stderr or result.stdout[-1000:]) from None


def obj(**properties):
    return {"type": "object", "properties": properties, "required": list(properties)}


def listing(item, most):
    return {"type": "array", "items": item, "maxItems": most}


TEXT = {"type": "string"}
