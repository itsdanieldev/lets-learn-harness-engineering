"""src/*.txt와 실습 파일로 index.html 하나를 만든다. 사용법: python3 src/build.py"""
import base64
import html
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
LANGS = {".py": "python", ".json": "json", ".md": "markdown"}
KEYWORDS = ("and as assert async await break class continue def del elif else except finally for from global if import "
            "in is lambda None not or pass raise return True False try while with yield true false null").split()
TOKEN = re.compile(
    r'(?P<c>#[^\n]*)|(?P<s>"""[\s\S]*?"""|[rfb]{0,2}"(?:\\.|[^"\\\n])*"|[rfb]{0,2}\'(?:\\.|[^\'\\\n])*\')'
    r'|(?P<k>\b(?:' + "|".join(KEYWORDS) + r')\b)|(?P<n>\b\d+(?:\.\d+)?\b)')
esc = html.escape


def highlight(code, lang):
    if lang not in ("python", "json"):
        return esc(code)
    out, last = [], 0
    for m in TOKEN.finditer(code):
        if lang == "json" and m.lastgroup == "c":
            continue
        out.append(esc(code[last:m.start()]) + f'<span class="t-{m.lastgroup}">{esc(m.group())}</span>')
        last = m.end()
    return "".join(out) + esc(code[last:])


def inline(text):
    codes = []

    def keep(m):
        codes.append(f"<code>{esc(m.group(1))}</code>")
        return f"\0{len(codes) - 1}\0"

    text = esc(re.sub(r"`([^`]+)`", keep, text), quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', text)
    text = re.sub(r"\[([^\]]+)\]\((#[^)]+)\)", r'<a href="\2">\1</a>', text)
    return re.sub(r"\0(\d+)\0", lambda m: codes[int(m.group(1))], text)


def codebox(code, label, lang="", note="", out=False):
    copy = "" if out else '<button class="copy" type="button">복사</button>'
    note = f'<span class="note-text">{inline(note)}</span>' if note else ""
    kind = "화면" if out else "입력"
    return (f'<div class="code{" out" if out else ""}"><div class="code-head"><span class="tag">{kind}</span>'
            f'<span class="where">{inline(label)}</span>{note}{copy}</div>'
            f'<pre tabindex="0"><code>{highlight(code, lang)}</code></pre></div>')


class Page:
    def __init__(self, head):
        self.id, self.part, self.num, self.title = head.split("|")
        self.toc, self.lab, self.out, self.lead = {"개념": [], "실습": []}, False, [], ""
        self.quiz_title = False

    def heading(self, text):
        group = self.toc["실습" if self.lab else "개념"]
        anchor = f"{self.id}-{len(self.toc['개념']) + len(self.toc['실습']) + 1}"
        group.append((anchor, text))
        check = ""
        if self.lab and re.match(r"실습 \d+\.", text):
            check = (f'<button class="check" type="button" data-lab="{anchor}" aria-pressed="false" '
                     f'aria-label="{esc(text)} 완료 표시"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></button>')
        shown = inline(text)
        return f'<h3 id="{anchor}">{check}<span>{shown}</span></h3>'

    def blocks(self, lines):
        out, i = [], 0
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
            elif line.startswith("```"):
                end = lines.index("```", i + 1)
                out.append(f'<div class="code"><pre tabindex="0"><code>{highlight(chr(10).join(lines[i + 1:end]), line[3:])}</code></pre></div>')
                i = end + 1
            elif line.startswith("### "):
                self.step = 0
                out.append(self.heading(line[4:]))
                i += 1
            elif line.startswith("> "):
                self.lead = line[2:]
                out.append(f'<p class="lead">{inline(self.lead)}</p>')
                i += 1
            elif line.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")] if lines[i].strip() != "" else [])
                    i += 1
                if lines[i - len(rows)].startswith("| |"):
                    rows[0] = [""] + [c for c in rows[0] if c]
                width = len(rows[0])
                assert all(len(r) == width for r in rows), (self.id, rows)
                head = "".join(f'<th scope="col">{inline(c)}</th>' for c in rows[0])
                body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[2:])
                out.append(f'<div class="table" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
            elif re.match(r"(- |\d+\. )", line):
                tag, pattern = ("ul", r"- ") if line.startswith("- ") else ("ol", r"\d+\. ")
                items = []
                while i < len(lines) and re.match(pattern, lines[i]):
                    items.append(f"<li>{inline(re.sub('^' + pattern, '', lines[i]))}</li>")
                    i += 1
                out.append(f"<{tag}>{''.join(items)}</{tag}>")
            elif line.startswith("@@"):
                i = self.directive(lines, i, out)
            else:
                para = []
                while i < len(lines) and lines[i].strip() and not re.match(r"(@@|### |\||- |\d+\. |```)", lines[i]):
                    para.append(lines[i])
                    i += 1
                out.append(f"<p>{inline(' '.join(para))}</p>")
        return out

    def step_blocks(self, lines):
        """단계 안에서 쓰는 짧은 표기: `$ ` 터미널 명령, `» ` Claude에게 할 말, ~~~ 화면에 나오는 글"""
        out, i = [], 0
        while i < len(lines):
            for mark, label in (("$ ", "터미널에 붙여 넣기"), ("» ", "Claude Code에 붙여 넣기")):
                if lines[i].startswith(mark):
                    end = i
                    while end < len(lines) and lines[end].startswith(mark):
                        end += 1
                    out.append(codebox("\n".join(line[2:] for line in lines[i:end]), label))
                    i = end
                    break
            else:
                if lines[i].startswith("~~~"):
                    end = lines.index("~~~", i + 1)
                    out.append(codebox("\n".join(lines[i + 1:end]), lines[i][3:].strip() or "이렇게 나옵니다",
                                       out=not lines[i].startswith("~~~ 붙여 넣을")))
                    i = end + 1
                else:
                    end = i + 1
                    if not re.match(r"@@(note|warn|in|quiz)", lines[i]):
                        while end < len(lines) and not re.match(r"(\$ |» |~~~|@@)", lines[end]):
                            end += 1
                    else:
                        end = lines.index("@@end", i) + 1
                    out += self.blocks(lines[i:end])
                    i = end
        return out

    def directive(self, lines, i, out):
        name, _, arg = lines[i][2:].partition(" ")
        if name == "lab":
            self.lab = True
            out.append(f'<div class="lab-head" id="{self.id}-lab"><h2>실습</h2><p>번호 순서대로 따라 하세요. 코드 상자의 복사 단추를 누르고 붙여 넣으면 됩니다.</p></div>')
            if self.num:
                out.append('<div class="ready"><strong>시작하기 전에</strong> 터미널을 열고 실습 폴더로 이동합니다. 두 번째 줄은 어디까지 했는지 보여 줍니다.'
                           + codebox("cd ~/my-assistant\npython3 lab.py", "터미널에 붙여 넣기") + "</div>")
            return i + 1
        if name == "flow":
            steps = "".join(f"<li>{inline(s)}</li>" for s in arg.split("|"))
            out.append(f'<ol class="flow">{steps}</ol>')
            return i + 1
        if name == "widget":
            if arg == "downloads":
                links = "".join(f'<button class="btn" type="button" data-zip="{k}">{label}</button>' for k, label in
                                (("start", "시작 폴더 받기"), ("done", "예시 비서 받기")))
                out.append(f'<div class="downloads">{links}</div>')
            else:
                out.append(f'<div class="widget" data-widget="{arg}"></div>')
            return i + 1
        if name == "img":
            image, caption = arg.split("|")
            data = base64.b64encode((SRC / "img" / f"{image}.jpg").read_bytes()).decode()
            out.append(f'<figure class="shot"><img src="data:image/jpeg;base64,{data}" alt="{esc(caption)}"><figcaption>{inline(caption)}</figcaption></figure>')
            return i + 1
        if name == "goal":
            out.append(f'<p class="goal">{inline(arg)}</p>')
            return i + 1
        if name == "ok":
            out.append(f'<p class="ok"><strong>성공 확인</strong>{inline(arg)}</p>')
            return i + 1
        if name == "code":
            path, _, folder = arg.partition(" | ")
            text = (ROOT / (folder or "assistant") / path).read_text(encoding="utf-8").rstrip()
            out.append(f'<details class="src"><summary>코드 보기: <code>{esc(path)}</code></summary>{codebox(text, f"`{path}`", LANGS.get(Path(path).suffix, ""))}</details>')
            return i + 1
        if name == "file":
            path, _, folder = arg.partition(" | ")
            base = ROOT / (folder or "assistant")
            out.append(codebox((base / path).read_text(encoding="utf-8").rstrip(), f"`{path}`", LANGS.get(Path(path).suffix, "")))
            return i + 1
        end = lines.index("@@/" if name == "step" else "@@end", i + 1)
        body = lines[i + 1:end]
        if name == "step":
            place, _, title = (x.strip() for x in arg.partition("|"))
            kind = {"터미널": "term", "Claude Code": "ai"}.get(place, "etc")
            self.step += 1
            out.append(f'<div class="step"><div class="step-head"><span class="num">{self.step}</span><strong>{inline(title)}</strong>'
                       f'<span class="place {kind}">{esc(place)}</span></div><div class="step-body">{"".join(self.step_blocks(body))}</div></div>')
            return end + 1
        if name == "why":
            out.append(f'<details class="fix"><summary>왜 그럴까요?</summary><div>{"".join(self.blocks(body))}</div></details>')
            return end + 1
        if name == "fix":
            rows = "".join(f"<dt>{inline(a.strip())}</dt><dd>{inline(b.strip())}</dd>" for a, b in (line.split("::") for line in body if line.strip()))
            out.append(f'<details class="fix"><summary>안 될 때 보세요</summary><dl>{rows}</dl></details>')
            return end + 1
        if name == "in":
            parts, current = [], []
            label, _, note = (s.strip() for s in arg.partition("|"))
            for line in body + ["@@out"]:
                if line.startswith("@@out"):
                    parts.append(current)
                    current = [line[5:].strip()]
                else:
                    current.append(line)
            lang = note if note in ("json", "python", "markdown") else ""
            boxes = [codebox("\n".join(parts[0]), label, lang, "" if lang else note)]
            boxes += [codebox("\n".join(p[1:]), "실행 결과", "", p[0], out=True) for p in parts[1:]]
            out.append(f'<div class="run">{"".join(boxes)}</div>')
        elif name == "sum":
            out.append(f'<section class="box sum" id="{self.id}-sum"><h3>핵심 정리</h3>{"".join(self.blocks(body))}</section>')
            self.toc["개념"].append((f"{self.id}-sum", "핵심 정리"))
        elif name in ("interp", "note", "warn"):
            title = "결과 해석" if name == "interp" else arg
            out.append(f'<div class="box {name}"><strong class="box-title">{inline(title)}</strong>{"".join(self.blocks(body))}</div>')
        elif name == "quiz":
            if arg not in ("정답 보기", "힌트 보기") and not self.quiz_title:
                self.quiz_title = True
                out.append(self.heading("연습 문제"))
            out.append(f'<details class="quiz"><summary><span>{inline(arg)}</span></summary><div>{"".join(self.blocks(body))}</div></details>')
        else:
            raise ValueError(f"{self.id}: 모르는 지시문 {name}")
        return end + 1

    def label(self):
        return f"{self.num}장. {self.title}" if self.num else self.title

    def render(self, before, after):
        content = "".join(self.body)
        columns = "".join(
            f'<div><strong>{name}</strong><ul>{"".join(f"<li><a href=#{self.id}/{a}>{inline(t)}</a></li>" for a, t in items)}</ul></div>'
            for name, items in self.toc.items() if items)
        toc = f'<details class="toc" open><summary>차례</summary><div class="toc-cols">{columns}</div></details>' if columns else ""
        nav = "".join(f'<a class="{cls}" href="#{p.id}"><small>{word}</small>{esc(p.label())}</a>' if p else "<span></span>"
                      for p, cls, word in ((before, "prev", "이전"), (after, "next", "다음")))
        return (f'<article class="page" id="page-{self.id}" data-page="{self.id}" hidden><p class="crumb">{esc(self.part)}</p>'
                f'<h1 tabindex="-1">{esc(self.label())}</h1>{toc}<section>{content}</section><nav class="pager" aria-label="이전 장과 다음 장">{nav}</nav></article>')


TOOLS = ("schedule.py", "mail.py", "ics.py", ".gitignore")
HARNESS = (".claude/hooks", ".claude/agents", ".claude/settings.json", "harness", "check.py", "daily.sh", "exams/grade.py")
# 압축 파일 안의 폴더: [(원본 폴더, 넣을 것)]. 뒤의 것이 앞의 것을 덮는다.
PACKS = {
    "my-assistant": {"my-assistant": [("assistant", TOOLS), ("starter", None)]},
    "example-assistants": {"example-assistants/example-1": [("assistant", None)],
                           "example-assistants/example-2-shop": [("assistant", TOOLS + HARNESS), ("example-shop", None)]},
}


def zipped(name):
    files = {}
    for folder, layers in PACKS[name].items():
        for base, only in layers:
            for path in sorted((ROOT / base).rglob("*")):
                relative = path.relative_to(ROOT / base)
                wanted = only is None or any(relative.is_relative_to(item) for item in only)
                skip = path.suffix == ".html" or {"__pycache__", "runs", ".git", ".DS_Store", ".seen"} & set(relative.parts)
                if path.is_file() and wanted and not skip:
                    files[f"{folder}/{relative.as_posix()}"] = path.read_bytes()
    if name == "my-assistant":
        files["my-assistant/parts.zip"] = packed(chapter_files())
    return {"name": f"{name}.zip", "data": base64.b64encode(packed(files)).decode()}


def packed(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for target, content in sorted(files.items()):
            info = zipfile.ZipInfo(target, (2026, 12, 23, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return buffer.getvalue()


# lab.py가 장마다 설치하는 파일
CHAPTER_FILES = {
    7: [".claude/hooks/guard.py"], 8: [".claude/hooks/json_ok.py"], 9: ["check.py", ".claude/hooks/gate.py"],
    10: [".claude/agents/checker.md"], 11: ["journal.md"], 13: ["harness/common.py", "harness/check_hooks.py"],
    14: ["harness/loop.py"], 15: ["exams/grade.py", "harness/evaluate.py"], 16: ["daily.sh"],
    17: ["harness/morning.py"], 18: ["harness/research.py"],
}


def chapter_files():
    files = {f"{n}/{path}": (ROOT / "assistant" / path).read_bytes() for n, paths in CHAPTER_FILES.items() for path in paths}
    settings = json.loads((ROOT / "assistant/.claude/settings.json").read_text(encoding="utf-8"))
    for n, hooks in ((7, ["PreToolUse"]), (8, ["PreToolUse", "PostToolUse"]), (9, list(settings["hooks"]))):
        stage = {**settings, "hooks": {h: settings["hooks"][h] for h in hooks}}
        files[f"{n}/.claude/settings.json"] = (json.dumps(stage, ensure_ascii=False, indent=2) + "\n").encode()
    return files


pages = []
for source in sorted(SRC.glob("0*.txt")):
    for chunk in re.split(r"^@@ch ", source.read_text(encoding="utf-8"), flags=re.M)[1:]:
        head, _, body = chunk.partition("\n")
        page = Page(head)
        page.body = page.blocks(body.split("\n"))
        pages.append(page)

parts = {}
for page in pages:
    parts.setdefault(page.part, []).append(page)
CHEVRON = '<svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>'
sidebar = "".join(
    f'<details class="part"><summary><span>{esc(part)}</span>{CHEVRON}</summary><ul>'
    + "".join(f'<li><a href="#{p.id}" data-link="{p.id}"><span class="n">{p.num}</span><span>{esc(p.title)}</span></a></li>' for p in group)
    + "</ul></details>" for part, group in parts.items())
contents = ""
for part, group in parts.items():
    number, _, name = part.rpartition(". ")
    contents += (f'<div class="cpart"><h3>{f"<em>{number}</em>" if number else ""}{esc(name)}</h3><ul>'
                 + "".join(f'<li><a href="#{p.id}"><span class="n">{p.num}</span>{esc(p.title)}</a></li>' for p in group) + "</ul></div>")
labs = sum(len([1 for _, t in p.toc["실습"] if t.startswith("실습 ")]) for p in pages)
rendered = "".join(p.render(pages[i - 1] if i else None, pages[i + 1] if i + 1 < len(pages) else None) for i, p in enumerate(pages))
zips = {"start": zipped("my-assistant"), "done": zipped("example-assistants")}
result = (SRC / "template.html").read_text(encoding="utf-8")
for key, value in {"SIDEBAR": sidebar, "CONTENTS": contents, "PAGES": rendered, "LABS": str(labs),
                   "CHAPTERS": str(sum(bool(p.num) for p in pages)), "ZIPS": json.dumps(zips)}.items():
    result = result.replace("{{" + key + "}}", value)
assert "{{" not in re.sub(r"<pre[\s\S]*?</pre>|<script[\s\S]*?</script>", "", result)
(ROOT / "index.html").write_text(result, encoding="utf-8")
print(f"index.html {len(result) // 1024}KB, {len(pages)}쪽, 실습 {labs}개")
