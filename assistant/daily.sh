#!/bin/sh
# 하루치 메일을 처리한다. 비서에게 보여 주기 전에 멈추고 사람이 먼저 훑어본다.
# 사용법: sh daily.sh                                               originals/에 넣은 메일
#         sh daily.sh fetch imap.gmail.com 내주소@gmail.com --days 1   메일 서버에서 가져오기
cd "$(dirname "$0")" || exit 1
[ $# -gt 0 ] || set -- add originals
python3 mail.py "$@" || exit 1
git status --short inbox
printf '새 메일을 훑어보고, 보여 주기 싫은 파일은 inbox/에서 지우세요. 다 봤으면 Enter: '
read -r answer
git add -A
git diff --cached --quiet || git commit -qm "chore: add new mail"
python3 harness/loop.py || exit 1
python3 ics.py export
[ ! -f harness/morning.py ] || python3 harness/morning.py
