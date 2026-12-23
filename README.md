# 하네스 엔지니어링 교과서: 내 메일과 일정으로 매일 쓸 비서 만들기

자기 데이터로 AI 비서를 직접 만들어 쓰며 하네스 엔지니어링을 배우는 한국어 교재입니다. 웹에서 바로 보기: https://itsdanieldev.github.io/lets-learn-harness-engineering/

| 경로 | 내용 |
|---|---|
| `index.html` | 교재 전체. 파일 하나로 동작합니다 |
| `starter/` | 학습자가 받는 빈 폴더와 실습 도우미 `lab.py`. 나머지 도구와 장마다 설치할 파일(`parts.zip`)은 빌드할 때 `assistant/`에서 가져옵니다 |
| `assistant/` | 예시 비서 1. 책에 나오는 하네스 코드의 원본입니다 |
| `example-shop/` | 예시 비서 2. 온라인 도자기 가게 |
| `src/` | 본문, 그림, 빌드 스크립트 |

본문이나 실습 파일을 고친 뒤에는 다시 빌드합니다. 내려받기 파일도 이때 함께 만들어집니다.

```
python3 src/build.py
```
