"""내 메일을 비서가 읽을 수 있는 글로 바꾼다. AI를 쓰지 않고 이 컴퓨터 안에서만 처리한다.

사용법: python3 mail.py add 파일이나_폴더 [--dry]        .eml, .mbox, .txt를 inbox/로
        python3 mail.py fetch 서버 내주소 [--days 7]     메일 서버에서 읽기 전용으로 가져오기
        python3 mail.py survey                           누가, 어떤 메일을 보내는지 세어 보기
"""
import argparse
import email
import getpass
import hashlib
import imaplib
import json
import mailbox
import re
from collections import Counter
from datetime import date, datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime, parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INBOX, QUEUE, SEEN = ROOT / "inbox", ROOT / "queue.json", ROOT / ".seen"
DAYS = "월화수목금토일"
SECRET = re.compile(r"인증\s*(번호|코드)|비밀번호.{0,6}(재설정|변경)|보안\s*코드|verification code|one-time|\bOTP\b|password reset", re.I)
MASKS = [
    (r"https?://([^/\s>\"')]+)[^\s>\"')]*", r"(링크: \1)"),
    (r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "(메일 주소)"),
    (r"\b\d{6}-[1-8]\d{6}\b", "(주민등록번호)"),
    (r"(?<!\d)(\+82[- ]?|0)1[016-9][- .]?\d{3,4}[- .]?\d{4}(?!\d)", "(전화번호)"),
    (r"(?<!\d)0\d{1,2}[- .)]\d{3,4}[- .]\d{4}(?!\d)", "(전화번호)"),
    (r"(?<![\d,:-])(?!\d{4}-\d\d-\d\d)\d(?:[- ]?\d){9,18}(?![\d,:-])", "(긴 번호)"),
]


class Text(HTMLParser):
    """HTML 메일에서 글자만 꺼낸다."""
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("style", "script", "title")
        if tag in ("br", "p", "div", "tr", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        self.skip -= tag in ("style", "script", "title") and self.skip > 0
        if tag in ("p", "div", "tr", "li"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(re.sub(r"\s+", " ", data))


def body_of(message):
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        text = part.get_content()
    except (LookupError, UnicodeError):  # 메일에 적힌 글자 방식이 틀린 경우
        text = part.get_payload(decode=True).decode("utf-8", "replace")
    if part.get_content_type() == "text/html":
        parser = Text()
        parser.feed(text)
        text = "".join(parser.parts)
    lines = [line.strip() for line in text.splitlines() if not line.lstrip().startswith(">")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def mask(text):
    for pattern, word in MASKS:
        text = re.sub(pattern, word, text)
    return text


def convert(message):
    """메일 하나를 (구분용 번호, 글)로 바꾼다. 비밀이 든 메일은 글 대신 None을 준다."""
    name, address = parseaddr(str(message["from"] or ""))
    if "@" not in address:  # 주소 없이 이름만 적힌 경우
        name, address = name or address, ""
    subject, body = str(message["subject"] or "(제목 없음)"), body_of(message)
    try:
        day = parsedate_to_datetime(str(message["date"])).astimezone().date()
    except (TypeError, ValueError):
        day = date.today()
    key = hashlib.sha256(f"{message['message-id']}{address}{subject}{body}".encode()).hexdigest()[:16]
    if SECRET.search(subject + "\n" + body):
        return key, None
    auto = message["list-unsubscribe"] or re.search(r"no-?reply|do-?not-?reply", address, re.I)
    domain = address.rpartition("@")[2]
    head = [f"보낸 사람: {mask(name) or '이름 없음'}" + (f" ({domain})" if domain else ""),
            f"받은 날: {day} ({DAYS[day.weekday()]})", f"보낸 방식: {'자동 발송' if auto else '사람'}",
            f"제목: {mask(subject)}"]
    return key, "\n".join(head) + "\n\n" + mask(body)[:4000] + "\n"


def load(path):
    if path.is_dir():
        for child in sorted(path.iterdir()):
            if child.suffix.lower() in (".eml", ".mbox", ".txt"):
                yield from load(child)
    elif path.suffix.lower() == ".mbox":
        for item in mailbox.mbox(path):
            yield email.message_from_bytes(item.as_bytes(), policy=policy.default)
    elif path.suffix.lower() == ".txt":  # 복사해 붙인 메일. 위쪽에 "제목: …", "보낸 사람: …", "받은 날: 2027-01-04"를 적는다.
        lines, message = path.read_text(encoding="utf-8").strip().splitlines(), EmailMessage()
        names = {"제목": "Subject", "보낸 사람": "From", "받은 날": "Date"}
        while lines and (m := re.match(r"(제목|보낸 사람|받은 날)\s*:\s*(.+)", lines[0])):
            value = m[2].strip()
            if m[1] == "받은 날":
                value = format_datetime(datetime.fromisoformat(value[:10]).astimezone())
            message[names[m[1]]] = value
            lines.pop(0)
        message.set_content("\n".join(lines))
        yield message
    else:
        yield email.message_from_bytes(path.read_bytes(), policy=policy.default)


def save(messages, dry=False):
    seen = set(SEEN.read_text().split()) if SEEN.exists() else set()
    queue = json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []
    numbers = [int(m.group(1)) for job in queue if (m := re.search(r"/m(\d+)\.txt", job["mail"]))]
    number, count = max(numbers, default=0), Counter()
    for message in messages:
        key, text = convert(message)
        if key in seen:
            count["이미 가져옴"] += 1
            continue
        seen.add(key)
        if text is None:
            count["비밀이 있어 건너뜀"] += 1
            continue
        count["가져옴"] += 1
        number += 1
        if dry:
            print(f"----- m{number:03}.txt\n{text}")
            continue
        INBOX.mkdir(exist_ok=True)
        (INBOX / f"m{number:03}.txt").write_text(text, encoding="utf-8")
        queue.append({"mail": f"inbox/m{number:03}.txt", "done": False})
    if not dry:
        QUEUE.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        SEEN.write_text("\n".join(sorted(seen)) + "\n")
    print(", ".join(f"{name} {n}통" for name, n in count.items()) or "메일이 없습니다.")


def fetch(server, address, days, most, sender):
    """읽기 전용으로 연다. 메일을 지우거나 읽음으로 바꾸지 않고, 비밀번호는 저장하지 않는다."""
    since = date.today() - timedelta(days=days)
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[since.month - 1]
    query = ["SINCE", f"{since.day:02}-{month}-{since.year}"] + (["FROM", f'"{sender}"'] if sender else [])
    with imaplib.IMAP4_SSL(server) as box:
        box.login(address, getpass.getpass("앱 비밀번호 (화면에 보이지 않습니다): ").replace(" ", ""))
        box.select("INBOX", readonly=True)
        for number in box.search(None, *query)[1][0].split()[-most:]:
            data = box.fetch(number, "(BODY.PEEK[])")[1]
            yield email.message_from_bytes(data[0][1], policy=policy.default)


def survey():
    senders, ways = Counter(), Counter()
    files = sorted(INBOX.glob("*.txt"))
    for path in files:
        head = dict(line.split(": ", 1) for line in path.read_text(encoding="utf-8").split("\n\n")[0].splitlines() if ": " in line)
        senders[head.get("보낸 사람", "?")] += 1
        ways[head.get("보낸 방식", "?")] += 1
        print(f"{path.name}  {head.get('받은 날', '?')}  {head.get('보낸 사람', '?')}  |  {head.get('제목', '?')}")
    print(f"\n모두 {len(files)}통: " + ", ".join(f"{k} {n}통" for k, n in ways.most_common()))
    print("자주 보내는 곳: " + ", ".join(f"{k} {n}통" for k, n in senders.most_common(5)))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("paths", nargs="+", type=Path)
    add.add_argument("--dry", action="store_true", help="저장하지 않고 바뀐 글만 본다")
    get = commands.add_parser("fetch")
    get.add_argument("server")
    get.add_argument("address")
    get.add_argument("--days", type=int, default=7)
    get.add_argument("--max", type=int, default=20)
    get.add_argument("--sender", default="", help="이 말이 들어간 보낸 사람만")
    commands.add_parser("survey")
    args = parser.parse_args()
    if args.command == "add":
        save((message for path in args.paths for message in load(path)), args.dry)
    elif args.command == "fetch":
        save(fetch(args.server, args.address, args.days, args.max, args.sender))
    else:
        survey()


if __name__ == "__main__":
    main()
