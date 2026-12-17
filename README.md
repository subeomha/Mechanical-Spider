<p align="center">
  <img src="Mechanical-Spider.png" alt="Mechanical Spider 로고" width="360">
</p>

# Mechanical Spider

Mechanical Spider는 한글(.hwp, .hwpx)과 Word(.docx) 문서를 실제 프로그램 창에서 고치는 Claude Code 스킬입니다. 문서 창 오른쪽에 지시 패널이 붙고, 패널에 지시하면 Claude가 문서를 변경 내용 기록으로 직접 고칩니다. 고친 자리는 문서 창에 빨간 취소선(지운 글)과 초록 글(넣은 글)로 표시되고, 수락과 거절은 패널의 변경 목록에서 합니다.

채팅 창에서 받은 글을 문서에 옮겨 붙이면 세 가지 문제가 생깁니다.
- 문단 모양, 글자 모양, 표 테두리 같은 양식 서식이 깨집니다.
- 무엇이 바뀌었는지 문서 안에서 확인할 방법이 없습니다.
- 바뀐 부분 가운데 일부만 받아들이기 어렵습니다.

따라서 Mechanical Spider는 글을 문서 프로그램 안에서 직접 넣고, 모든 편집을 한글과 Word의 변경 내용 기록으로 남깁니다. 새 문단과 표는 같은 문서 안의 같은 종류 문단과 표의 서식을 따릅니다.

![Mechanical Spider 아키텍처](docs/architecture.png)

## 작동 방식

1. **문서 열기**: `spider_open.py`가 원본 옆에 `<이름>_수정안_YYYYMMDD` 작업 사본을 만들고 변경 내용 기록을 켭니다. 원본은 바꾸지 않습니다. .hwp는 한글로 열어 .hwpx 사본으로 만듭니다.
2. **창 띄우기**: 한글이나 Word를 새로 띄워 작업 사본을 열고, Edge 앱 창으로 패널을 열어 문서 창 오른쪽에 붙입니다. 문서 창을 옮기거나 크기를 바꾸면 패널이 따라갑니다. 이미 열려 있던 다른 문서 창은 건드리지 않습니다.
3. **지시**: 패널에 지시를 쓰고, 필요하면 참고 자료, 양식, 넣을 그림을 첨부합니다. 문서에서 고른 부분이 있으면 그 부분이 대상이 됩니다.
4. **쓰기**
   - 짧은 수정과 질문은 패널 Claude(`claude -p`)가 문서를 읽고 `spider_do.py` 명령으로 고칩니다.
   - "채워 줘", "다듬어 줘"처럼 넓은 범위를 쓰는 지시는 패널 Claude를 거치지 않고 서버가 직접 처리합니다. 범위를 구간으로 나눠 일꾼 Claude 여러 개가 동시에 쓰고, 참고 자료는 일꾼끼리 캐시를 나눠 읽습니다.
5. **받는 대로 반영**: 일꾼 출력을 조각으로 받아, 문단 블록 하나가 끝날 때마다 문서에 넣습니다. 그림도 그 블록을 넣은 직후에 넣습니다. 따라서 일꾼이 쓰는 동안 문서 창에서 편집이 차례로 보입니다.
6. **마무리**: 쓰기가 끝나면 새 문단의 서식 맞춤과 캡션 번호 매기기를 한 번에 처리합니다. 수락과 거절은 사용자가 패널이나 한글, Word의 검토 메뉴에서 합니다.

## 문서 프로그램 연결

| 프로그램 | 연결 | 고치는 방법 |
|---|---|---|
| 한글 | COM(`pyhwpx`, `HAction`) | 최종본 보기에서 찾아 바꾸기, 표는 `TableCreate`, 서식 맞춤과 수락·거절은 .hwpx XML을 고친 뒤 다시 열기 |
| Word | COM(`win32com`) | `Range` 단위로 바꾸기, `Revisions`로 변경 목록 읽기와 수락·거절 |

- 한글 대화상자가 뜨면 작업이 멈추므로, 호출 전후에 `SetMessageBoxMode`로 대화상자를 끕니다.
- .hwpx를 다시 묶을 때는 바뀐 항목만 새로 압축하고 나머지 항목은 바이트 그대로 옮깁니다(`spider_repack.py`). 바뀐 항목이 없으면 원본과 같은 파일이 나옵니다.

## 시험 결과

빈 공모전 상세기획서 양식(.hwpx)에 참고 자료 3개와 그림 8장을 첨부하고 "양식을 채워 달라"고 한 번 지시해 측정했습니다. 표의 값은 2026년 12월 17일 판의 결과입니다.

| 지표 | 값 |
|---|---|
| 지시부터 완료까지(초) | 54.0 |
| 첫 편집이 문서에 보인 시점(초) | 6.9 |
| 마지막 일꾼이 끝난 뒤 완료까지(초) | 2.5 |
| 동시에 쓴 일꾼 수 | 6 |
| 반영한 편집 / 못 넣은 곳 | 39 / 0 |
| 넣은 그림 / 캡션 위 제자리에 들어간 그림 | 8 / 7 |
| 비용(달러) | 0.84 |

- 전체 시간은 가장 늦게 끝난 일꾼(51.4초)이 정했습니다.
- 그림 1장은 한글이 넣은 글의 끝을 자동으로 고쳐(`2026.11.24)` → `2026.11.24.)`) 자리 글을 찾지 못하고 8문단 위에 들어갔습니다. 이후 자리 글의 앞 30자로도 찾게 고쳤습니다.
- 같은 시험에서 두 구간이 같은 그림을 하나씩 넣은 일이 있어, 이후 같은 그림은 먼저 온 것만 넣게 고쳤습니다. 이 두 가지를 고친 판은 같은 일꾼 답을 다시 틀어 확인했고, 실제 Claude로 다시 측정하지는 않았습니다.
- 개선 전 판에서는 같은 양식에 첨부 10개로 같은 지시를 했을 때 98초, 1.00달러였습니다. 그때는 패널 Claude를 거쳐 끝에 한 번에 반영했습니다.

## 설치

```bash
git clone https://github.com/subeomha/Mechanical-Spider.git
```

```bash
cp -r Mechanical-Spider/skills/mechanical-spider ~/.claude/skills/
```

필요한 것:
- Windows와 한컴오피스 한글 또는 Microsoft Word: COM으로 창을 띄우고 고칩니다.
- Python 3과 패키지 `pywin32`, `pyhwpx`, `Pillow`. 첨부 PDF와 엑셀을 읽으려면 `pypdf`, `openpyxl`도 설치합니다.
- Node.js: 패널 서버용이며 추가로 설치할 패키지는 없습니다.
- Microsoft Edge: 패널을 앱 창으로 띄웁니다.
- 로그인된 `claude` 명령: 패널 Claude와 일꾼이 씁니다. 사용량은 쓰는 사람의 Claude 요금제에서 나갑니다.

```bash
pip install pywin32 pyhwpx Pillow pypdf openpyxl
```

- Claude Code를 다시 시작하면 `mechanical-spider`가 스킬 목록에 나타납니다. "문서 띄워서 같이 고치자"처럼 말하면 Claude가 스킬을 불러 문서를 엽니다.
- 직접 열 때는 아래 명령을 씁니다.

```bash
python -X utf8 ~/.claude/skills/mechanical-spider/scripts/spider_open.py "문서 경로"
```

## 명령

문서를 연 뒤 Claude Code 채팅에서도 같은 명령으로 문서를 고칠 수 있습니다. 모든 명령은 `spider_do.py` 뒤에 붙입니다.

| 명령 | 하는 일 |
|---|---|
| `read` | 문단 목록 읽기(`--find 글`, `--from N --to M`으로 좁히기) |
| `replace --old 원문 --new 새 글` | 문서에서 한 곳만 가리키는 원문 바꾸기 |
| `replace_selection --new 새 글` | 사용자가 문서에서 고른 부분 바꾸기 |
| `fill_cell --old 이름 칸 --new 글` | 양식 표에서 이름 칸 오른쪽의 빈 칸 채우기 |
| `insert_image --path 그림 --after 글` | 그 문단 뒤에 그림 넣기 |
| `batch --file ops.txt` | 여러 문단 바꾸기, 넣기, 지우기, 표, 표 칸을 한 번에 |
| `rewrite --from N --to M --task 지시` | 범위를 나눠 일꾼 여러 개가 동시에 쓰고 받는 대로 반영 |
| `changes` | 변경 목록 |
| `peek 파일` | 첨부 문서(docx, hwpx, hwp, pdf, xlsx, txt)의 글 |

## 안전 규칙

- 원본 파일은 바꾸지 않고 작업 사본만 고칩니다.
- 끝낼 때는 이 스킬이 띄운 한글, Word 프로세스만 프로세스 번호로 끕니다. 사용자가 먼저 열어 둔 창은 끄지 않습니다.
- 패널 서버는 127.0.0.1에만 열립니다. 모든 API 요청은 창마다 새로 만든 비밀 키와 주소 검사를 통과해야 합니다.
- 모든 편집은 변경 내용 기록으로 남으므로, 거절하면 원래 글로 돌아갑니다.

## 한계

- Windows 전용입니다. 한글과 Word를 COM으로 다루기 때문입니다.
- 암호가 걸린 .hwp는 열지 못합니다. 한글에서 암호를 풀고 .hwpx로 저장한 뒤 엽니다.
- Word는 한글보다 느립니다. 문단 블록 묶음을 한 번 넣는 데 평균 2.3초가 걸리고, 변경 목록은 8초마다 갱신합니다.
- 넓게 쓰기 지시로 판단하는 기준은 정해 둔 낱말("채워", "다듬어", "작성" 등)입니다. 이 낱말이 없는 지시는 패널 Claude를 거치므로 더 느립니다.

## 저장소 구조

```
skills/
  mechanical-spider/
    SKILL.md                 스킬 본체(쓰는 법, 규칙, 문제 해결)
    references/
      protocol.md            서버와 문서 브리지 명령 규격, 실측 기록
      design_tokens.md       패널 디자인 값
    scripts/
      spider_open.py         작업 사본, 서버, 문서 창, 패널 열기
      spider_workcopy.py     작업 사본 만들기와 변경 내용 기록 켜기
      spider_hwpnorm.py      .hwp → .hwpx 변환
      spider_server.js       패널 서버(127.0.0.1), Claude 실행, 받는 대로 반영
      spider_bridge.py       한글·Word COM 브리지
      spider_repack.py       .hwpx 다시 묶기
      spider_dock.py         패널을 문서 창 오른쪽에 붙이기
      spider_do.py           명령줄 편집 도구
      panel/                 패널 화면(index.html, panel.css, panel.js)
    tests/                   시험 자료 만들기와 시험 5개
docs/
  architecture.png           위 아키텍처 그림
  make_architecture.py       아키텍처 그림 생성 코드
```
