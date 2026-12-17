# Mechanical-Spider 통신 규약

## 문서 브리지 명령(spider_bridge.py, 표준 입력 JSON 한 줄 → 응답 JSON 한 줄)

| cmd | 인자 | data | 오류 |
|---|---|---|---|
| `ping` | — | `{"pong":true}` | |
| `read` | — | `{"paras":[{"i","cell","text"}]}` 지운 글 제외 | |
| `find_count` | `old` | `{"count"}` | |
| `replace` | `old,new,all?` | `{"count"}` 바꾼 곳 수 | `not_found`, `ambiguous:n`, `self_overlap`(all인데 new에 old 포함) |
| `select_text` | `text, view?` | `{"found"}` 찾은 글을 문서에서 선택(패널 카드 클릭) | |
| `selection` | — | `{"has","text"}` 사용자의 현재 선택을 읽고 기억 | |
| `replace_selection` | `new` | `{"count":1}` | `no_selection`, `reselect_failed`, `multi_para`(한글: 여러 문단 선택) |
| `insert_image` | `path, after?, width?(mm)` | `{"count":1,"width_mm"}` `after` 글이 든 문단(없으면 고른 자리의 문단) 뒤 새 문단에 그림, 본문 폭 안(20–150mm) | `not_image`, `not_found`, `ambiguous:n`, `no_anchor` |
| `changes` | — | `{"items":[{"id","kind":"ins"/"del","text","cell","pair","paraend"}]}` 그림은 `[그림]`, 빈 문단 나눔은 `[새 문단]` | |
| `decide` | `ids, action:"accept"/"reject"` | `{"done":[..],"skipped":[..],"hwnd"}` 한글: 버리는 쪽의 그림 개체째 지움, 문단 나눔을 버리면 다음 문단을 붙임 | |
| `nav` | `dir:"next"/"prev"` | `{"moved"}` | |
| `save` | — | `{"saved"}` | |
| `detach` | — | 저장 뒤 프로그램은 열어 둔 채 브리지만 끝남 | |
| `quit` | — | 저장 뒤 문서 닫고 프로그램 종료 | |

## 서버 API(spider_server.js, 127.0.0.1, 헤더 `X-Spider-Key` 필수)

| 메서드·경로 | 본문 | 동작 |
|---|---|---|
| `GET /` | — | `panel/index.html`, `__SPIDER_KEY__`·`__SPIDER_TITLE__`를 채워 보냄 |
| `GET /panel.css` `/panel.js` `/logo.png` | — | 정적 파일(이 셋만) |
| `GET /_api/events?from=N` | — | `{"events":[...], "next":M}` (events.jsonl N줄부터) |
| `GET /_api/state` | — | `{"ready","kind","name","work","busy","confirm"}` |
| `POST /_api/doc` | `{cmd,...}` | 브리지 명령 중계(허용 목록), 바꾸는 명령 뒤 `edit`·`changes` 사건 기록, 확인 모드면 `proposal` |
| `POST /_api/upload` | 파일 원본 바이트, 헤더 `X-File-Name`(URL 인코딩) | 첨부 저장 `RUN\attach\<시각>_<이름>`, 30MB·정해진 확장자(그림·docx·hwpx·hwp·pdf·xlsx·txt·md·csv·json)만, 이름의 폴더 부분은 버림 → `{"ok","file","name","size"}` |
| `POST /_api/ask` | `{text, sel?, files?}` | `claude -p` 작업 시작. `files`는 upload가 돌려준 `file`(attach 폴더 안만 받음) |
| `POST /_api/stop` | — | 작업 중지(`taskkill /T /F` 그 작업 PID) |
| `POST /_api/mode` | `{confirm}` | 편집 전 확인하기 켜기·끄기 |
| `POST /_api/proposal` | `{pid, action:"apply"/"drop"}` | 제안 적용·버리기 |
| `POST /_api/new` | — | `new` 사건 기록(최근 대화 맥락을 여기서 끊음) |
| `POST /_api/reveal` | — | `explorer /select,작업사본` |
| `POST /_api/closed` | — | 문서 창 닫힘(dock이 보냄): 브리지 종료, `doc_closed` 사건 |
| `POST /_api/reopen` | — | 브리지 다시 시작(열리면 서버가 새 창 핸들로 dock도 다시 띄움) |
| `POST /_api/shutdown` | — | 패널 닫힘(dock이 보냄): `detach` 뒤 서버 종료(문서 창은 남김) |

## 사건 종류(events.jsonl)

doc, user(`files` 첨부 이름), busy, step, say, reply, edit, changes, proposal, proposal_done, error, doc_closed, new

- `selection`: 고른 범위 앞뒤의 문단 기호·칸 끝(Word `\r`·`\x07`)은 빼고 돌려준다. 한글은 다음 줄 첫머리까지 끈 선택을 앞 문단 끝에서 멈춘다.
- 바꾸기·선택 바꾸기 뒤 브리지는 바뀐 자리(지운 글~넣은 글)를 선택해 문서 화면을 그 자리로 옮긴다. 여러 곳이면 0.6초 간격.
- dock(`spider_dock.py`)은 서버가 문서가 열릴 때마다 띄운다(숨김 모드 제외).

## 토큰 사용(2026-12-17)

- `claude -p`를 지시마다 새로 띄운다(`--resume` 안 씀). 예전 대화 전체와 문서 `read` 결과가 다음 지시마다 다시 들어가 쌓이던 것을 없앴다. 맥락은 `new` 사건 뒤 최근 대화 3번(각 300자)만 지시 앞에 붙인다.
- 실행 인자: `--setting-sources ""`(사용자 설정·플러그인·CLAUDE.md·스킬 목록 안 읽음), `--tools Read,Bash`, `--disable-slash-commands`, 빈 MCP, 훅 끔. 같은 짧은 질문 1회 입력이 57,214 → 5,777토큰(scratchpad `tok/measure.py`).
- `spider_do.py read`: 80문단 넘는 문서는 문단마다 앞 60자만, `--find 글`(앞뒤 1문단 포함)·`--from N --to M`·`--full`로 필요한 곳만 읽는다.
- 지시마다 사용량을 `RUN\usage.jsonl`(input·cache_read·output·cost·turns)에 남긴다.

## 첨부(2026-12-17)

- 패널: 입력창 왼쪽 클립 단추, 창에 끌어 놓기, 입력창에 붙여넣기(캡처 그림) → `/_api/upload` → 칩(그림은 미리보기). 보낼 때 이름만 `files`로.
- Claude에게는 `[첨부 파일] - 이름: 경로`로 간다. 문서는 `spider_do.py peek 경로`(docx·hwpx·hwp·pdf·xlsx·txt 글 뽑기, 3만 자까지, .hwp는 우리 숨김 한글로 변환·그 PID만 종료), 그림은 Read로 보고, 문서에 넣을 때는 `insert_image`.
- 그림은 `after` 문단 바로 다음 문단의 앞머리에 그림+문단 나눔으로 넣는다(앞 문단 끝에 넣으면 고친 글의 삽입 기록과 한 변경으로 묶여 그림만 거절할 수 없음). 마지막 문단이거나 다음이 표 칸이면 앞 문단 끝에 넣는다.
- 지시마다 도구 호출·결과(각 600·400자)를 `RUN\tools.jsonl`에 남긴다(실패 원인 보기용).
- 패널 작업의 cwd는 실행 폴더라 `spider_do.py`는 `--run` 없이 그 폴더의 `server.json`을 쓴다. 명령은 Bash 한 번에 하나(셸 변수·`;`·`&&`로 묶으면 Claude Code 안전 검사에 막힘).

## 최종 확인에서 고친 동작(2026-12-17)
- 자동 선택 무시: 브리지가 replace·replace_selection·insert_image·nav·decide 뒤에 바뀐 자리를 보이려고 잡은 선택은 기억해 두고, `selection`이 같은 범위를 돌려주면 `has:false`(Word는 고른 범위 안 삭제 표시 글자를 빼고 넘김). 패널 카드 클릭(`select_text`)은 사용자 선택으로 본다.
- 이어 열기: 문서 ready 때 `changes` 사건을 바로 보내 남은 변경이 처음부터 막대에 보임.
- 멈추기: `/_api/stop`이 작업에 `stopped` 표시를 붙이고, 그 뒤 패널 Claude(`from:"panel"`, 승인된 제안 제외)의 `/_api/doc` 요청은 `{error:"stopped"}`로 거부. 이미 들어가 버린 편집이면 error 사건으로 "변경 목록에서 거절" 안내.
- 선택 칩 X: 뺀 글은 문서에서 다른 곳을 고르기 전까지 입력창 포커스 때 다시 붙지 않음.
- 작업 사본 폴더 열기: `explorer /select,"경로"`를 `windowsVerbatimArguments`로 넘김(경로에 공백이 있으면 Node 기본 따옴표 처리로는 탐색기가 '문서' 폴더를 엶).

## 한글 여러 문단 넣기(2026-12-17)
- `replace`의 `new`에 줄바꿈이 있으면 줄마다 `BreakPara` 뒤 `InsertText`로 새 문단을 만든다. 새 문단은 앞 문단의 문단·글자 모양을 이어받는다.
- 변경 목록에는 줄마다 삽입 하나(`paraend` true)가 생긴다. 모두 거절하면 `decide`가 문단을 다시 합쳐 원래 글과 같아진다(`_probe\probe_hwp_multiline.py`: 거절 뒤 read 동일, 수락 뒤 문단 +2).
- `replace_selection`은 여전히 한 문단 안에서만(`newline`).

## 양식 칸 채우기 `fill_cell`(2026-12-17)
- `{"cmd":"fill_cell","old":"이름 칸 글","new":"넣을 글"}`: `old`가 든 표 칸의 오른쪽 칸 끝에 `new`를 넣는다(빈 칸은 `replace`로 가리킬 수 없음). 한글은 `TableRightCell` → `MoveListEnd` → `InsertText`, Word는 `Cell.Next`의 칸 끝 기호 앞.
- 오류: `not_found`, `ambiguous:n`(표 칸 안에서 셈), `no_cell`(오른쪽 칸 없음), `newline`. 변경 기록 삽입 하나로 남고 거절하면 빈 칸으로 돌아감(`_probe\probe_fill_cell.py`).

## 붙기 모드와 실행 폴더 이름(2026-12-17)
- `spider_open.py`를 같은 문서로 다시 실행했을 때 서버는 꺼졌고 그 실행의 `doc.json` pid가 아직 살아 있는 Hwp.exe·WINWORD.EXE면 `SPIDER_ATTACH=pid`로 서버를 띄워 그 창에 패널만 다시 붙인다. 브리지는 한글이면 ROT의 `!HwpObject.` 중 창 PID와 `Path`가 모두 맞는 인스턴스, Word면 `GetObject(작업 사본)`의 창 PID를 확인한다. 못 찾으면 `attach_not_found`(종료코드 5).
- 붙기는 처음 한 번만(서버가 `SPIDER_ATTACH`를 지움). 패널의 '다시 열기'는 새로 띄운다.
- 서버 코드를 고친 뒤 열린 문서에 새 코드를 적용하려면 `/_api/shutdown`(문서 창은 남김) → 옛 패널 Edge·`spider_dock.py`를 PID로 종료 → `spider_open.py` 다시 실행.
- 실행 폴더 이름은 문서 이름에서 영문·숫자·한글·`._-` 밖의 글자를 `_`로 바꾸고 40자에서 자른 뒤 끝의 `._`를 지운다. 공백·괄호·따옴표가 든 긴 이름이 40자에서 잘려 끝이 공백이 되면 Windows가 폴더 이름 끝 공백을 지워 `server.log` 경로가 어긋났다(분야1 양식 시험에서 발견).

## 묶음 편집 `batch`와 구간 동시 작성 `rewrite`(2026-12-17, 속도·서식·표)
### 왜
- 실측(18쪽 분야1 기획서): 패널 지시 "전체 내용을 서술식으로 다시 바꿔봐"가 412초. 첫 편집까지 173초(패널 Claude가 한꺼번에 고칠 방법을 찾다 셸 안전 검사에 4번 막힘), 나머지 239초는 153건을 건마다 도구 호출 1번씩.
- 문서 프로그램 쪽은 병목이 아님: 바꾸기 0.22초, 변경 목록 0.08초, `spider_do.py` 시작 0.26초.
- 편집마다 전체 변경 목록을 사건 기록에 다시 써서 `events.jsonl`이 4.4 MB까지 커짐 → 묶음은 변경 목록 사건 1번.
### `batch`
- `{"cmd":"batch","ops":[...]}`. op 종류: `p`(문단 n 글 바꾸기, 줄바꿈 = 새 문단), `after`(문단 n 뒤 새 문단), `del`(문단 지우기), `table_after`(문단 n 뒤 새 표, `rows`), `cells`(표 칸 문단 n부터 오른쪽·아래로 채우기, 빈 값은 건너뜀, 표 끝이면 줄 추가), `old`/`all`(글 바꾸기), `cell`(이름 칸 오른쪽 채우기), 공통 `like`(이 문단 서식으로).
- 번호 편집은 문단 번호가 큰 것부터 적용해 위쪽 번호·찾기 순번이 바뀌지 않게 함. 같은 문단 뒤에 넣는 것은 준 순서대로 놓이게 나중 것부터. 글 편집(`old`·`cell`)은 맨 나중.
- 한글: 문단 n은 글 앞 150자를 문서 처음부터 순번대로 찾아 그 문단 앞머리로 감(빈 문단은 바로 위 글 있는 문단에서 문단 수만큼 내려감, 사이에 표·다른 목록이 끼면 `blank_para`). 표·그림이 든 문단은 `p`·`del` 불가(`object_para`).
- 저장 1번. 응답 `{"count", "errors":[{"op":번호,"error"}], "formatted"}`. 실측: 한글 7종 0.86초(서식 맞춤 다시 열기 포함), Word 5종 0.69초, 채우기 글 18건 2.8초(건마다 부를 때 약 25초).
### 서식 맞추기(한글은 XML, Word는 서식 복사)
- 문단 종류 = 앞머리 기호: □(h1)·ㅇ(h2)·-(h3)··(h4)·※(note)·[그림 n]/<표 n>(cap)·나머지(body). 새로 생긴 문단은 문서 안 같은 종류 중 가장 흔한 문단 모양·스타일·글자 모양 번호를 받음(`like`가 있으면 그 문단). 본문(body) 줄은 `after`면 앞 문단 서식, 그 밖에는 물려받은 서식 그대로. 첫 줄이 원래 문단과 같은 종류면 그대로.
- 문서에 없는 종류(h3·h4·note·cap)는 위 단계(h2, 없으면 h1) 문단 모양을 `header.xml`에 복제해 새 번호로 만듦: 내어쓰기 = 그 줄 앞머리(공백+기호+공백) 글자 폭(양식이 " ㅇ " 폭 3051로 내어쓰기를 맞추는 방식, 전각 1em·반각 0.5em), `<hp:default>` 쪽은 두 배(양식 실측), 캡션은 가운데·내어쓰기 0.
- 한글은 넣은 표시가 든 문단만 고침(같은 글의 기존 문단은 안 건드림) → 줄 배치 캐시 지우고 `spider_repack.py` → 다시 열기 1번. Word는 기록을 잠시 끄고 문단 스타일·문단 서식·글자 서식을 복사(넣기 자체는 삽입 기록).
### 표
- 한글: 기록 켠 상태에서 `TableCreate`(pyhwpx `create_table`) → 표 전체가 삽입 하나(`insertBegin`이 표 앞, 칸 글은 안쪽 삽입). 변경 목록은 `[표]` 한 건으로 보이고 안쪽 칸 삽입은 숨김. 거절하면 `<hp:tbl>`을 통째로 지움, 수락하면 안쪽 칸 표시까지 지움. 거절·수락 모두 원래 글과 같음/hwpx 구조 점검 통과(`_probe\probe_batch.py`).
- 새 표 서식: 문서의 기존 표(2줄·2칸 이상 첫 표)에서 첫 줄은 왼쪽 위 칸(머리·이름 칸), 나머지는 오른쪽 아래 칸(내용 칸)의 테두리·배경(`borderFillIDRef`)·문단·글자 모양. 표를 품은 문단은 기존 표를 품은 문단 모양. Word는 `doc.Tables.Item(1)` 스타일·칸 글자·문단 서식·배경.
### `rewrite`(서버)
- `{"cmd":"rewrite","r_from","r_to","task","ref_text","images","chunks"}`. 서버가 범위를 읽어 max(무게 18당 1구간, □ 큰 항목 수)개(최대 `SPIDER_WORKERS`=8)로 나눔. 무게는 글 문단 1, 양식의 작성 안내 문단('…작성'·'…기술'·'※')은 글이 크게 늘어나므로 3. □ 큰 항목 머리에서 끊는 것을 우선하고, 가장 무거운 구간이 먼저 출발(첫 일꾼은 캐시를 만들며 몇 초 앞서 감).
- 구간마다 도구 없는 `claude -p`(일꾼, `--tools ""`, effort `SPIDER_WORKER_EFFORT`=low)를 띄움. **토큰 절약(2026-12-17)**: 일꾼 지시·지시문·문서 차례·그림 목록·참고 자료를 한 파일(`worker_shared_*.txt`)로 만들어 모든 일꾼에게 `--append-system-prompt-file` + `--exclude-dynamic-system-prompt-sections`로 똑같이 줌 → 첫 일꾼이 응답을 시작하면(캐시 생성) 나머지가 출발해 참고 자료를 캐시 읽기 요금으로 씀. 사용자 메시지에는 자기 구간 문단만. 첫 일꾼 출발 뒤 약 8초 기다림.
- 일꾼 답 형식: `@번호`·`@번호+`·`@번호 삭제`·`@번호 표`·`@번호 칸`(기존 표 칸 채우기)·`@번호 그림 파일이름`, 그리고 블록 안 `[그림: 파일이름 width=mm]` 줄 = 그 앞 줄 뒤에 그림(캡션은 다음 줄). 그림은 `--images`(또는 그림 파일을 `--ref`)로 넘긴 것만.
- 그림은 글·표 batch를 반영한 뒤 `insert_image`로 넣음. 자리 글 후보를 차례로 시도(일꾼이 준 앞 줄 → 그 끝 30자 → 문단 n → 앞 문단 8개, 빈 문단·지운 문단 건너뜀).
- **받는 대로 반영(2026-12-17, 인라인AI 녹화 기준)**: 일꾼 출력을 조각(`--include-partial-messages`의 `text_delta`)으로 받아, 블록 하나가 끝나면(다음 `@머리`가 오면, 같은 번호 블록은 묶어서) 바로 `batch`로 문서에 넣음. 문서 프로그램은 하나라 반영은 한 줄로 세우고, 앞 반영이 도는 동안 같은 일꾼의 블록이 쌓이면 한 batch로 묶음(같은 batch 안은 아래 문단부터라 번호가 안 엇갈림).
- 번호 옮기기는 브리지가 함: batch에 `skey`(이 묶음의 가장 큰 원래 번호)·`sreset`(첫 묶음)을 주면, 직전 묶음이 늘린 문단 수를 이번 준비 읽기에서 재어 `SH`에 쌓고 원래 번호 → 지금 번호로 옮김(p·삭제·칸은 앞 번호만, 뒤에 넣기는 같은 번호까지). p·삭제는 `expect`(원래 글)로 한 번 더 확인하고 다르면 ±40문단 안의 같은 글로.
- 반영 중에는 `nofmt`: 새 문단 서식(글 → 문단·글자 모양)을 브리지의 `PEND`에 모아 두고 다시 열지 않음, 반영 뒤 저장도 생략(다음 명령의 준비 저장이 함). 끝에 `batch {ops:[], skey:-1}` 한 번이 모은 서식을 몰아서 맞추고 다시 열기 1번.
- 그림은 그 블록을 넣은 바로 뒤에 넣음(일꾼이 쓰는 동안 문서 프로그램이 노는 틈에 — 한글 `InsertPicture`가 보이는 창에서 1장 약 0.8초라 끝에 몰면 그대로 기다림). 자리는 글(일꾼이 준 앞 줄 → 그 문단 → 앞쪽 문단)로 찾고, 여러 장은 `insert_image {items:[{path, cands, key, width}]}` 한 호출(준비 저장·끝 저장 1번, 최종본 보기 전환 1번). `skey`를 주면 브리지가 넣은 그림마다 `SH`에 (그 자리 원래 번호, 1)을 더해 뒤 번호를 옮김. 못 넣은 그림만 끝에 다시.
- 끝: `batch {ops:[], skey:-1, capnum:true}` 한 호출 = 미룬 서식 맞춤 + 캡션 번호(일꾼은 `[그림 #]`·`[표 #]`로 쓰고, 한글은 서식 맞춤 XML 처리에서 문서 순서대로 `#`를 번호로 바로 바꿈 — 이미 번호 있는 캡션도 순서에 셈, 서식 짝 찾기는 캡션 번호를 뺀 글로) + 다시 열기 1번. Word이거나 글 조각이 나뉘어 못 바꾼 캡션만 다시 읽어 문단 번호(`p`)로 바꿈(글로 찾으면 '캡션 1'이 '캡션 13'에도 걸림).
- 변경 목록은 2초마다(Word는 8초) 갱신, 패널 카드는 끝에 1장. 확인 모드는 예전처럼 다 모아서 제안 1건.
- 끝부분 실측(지난 실제 실행의 일꾼 답을 보이는 창에서 다시 틀기, `_probe/fake_worker.js` `REPLAY_DIR`): 마지막 일꾼 끝 → 완료 카드 13.1초 → 3.0초(그림 7장 끝에 한 장씩 약 6초·캡션 찾아 바꾸기 1.3초가 빠짐). 남은 것은 마지막 일꾼의 마지막 블록 반영(표가 있으면 약 2초)과 서식 맞춤 0.5초.
- Word 준비 읽기·변경 목록은 리비전·문단을 열거자(`for rv in doc.Revisions`)로 돎: `Revisions.Item(k)`는 매번 앞에서부터 찾아 리비전 72개에 12.5초 → 2초(`_probe/probe_word_read_cost2.py`). Word 받는 대로 반영 시험 161초 → 43초.
- 그림 자리 후보는 앞 줄 전체 → 앞 30자 → 끝 30자 순(한글 자동 교정이 줄 끝을 바꿈: '2026.11.24)' → '2026.11.24.)', 끝 30자만 쓰던 때 그림이 8문단 위로 감). 같은 그림을 두 구간이 넣으면 먼저 온 것만 넣고 뒤의 것은 바로 아래 캡션 줄과 함께 버림(`rewrite_last.json`의 `dup_images`), 일꾼 지시에도 '그림 하나는 문서 전체에서 한 곳에만'.
- 실제 재시험(2026-12-17 20시, 빈 양식·첨부 11개·같은 지시): 54.0초·0.84달러, 첫 변경 6.9초, 마지막 일꾼 끝 → 완료 2.5초, 그림 8장 모두 쓰는 도중에 넣음, 캡션 그림 1–8·표 1–3, 못 넣은 곳 0. 전체 시간은 가장 늦은 일꾼(51.4초)이 정함.
- 진단: `RUN\rewrite_last.json`의 `calls`(문서 프로그램 호출마다 [명령, 건수, 시작, 걸린 초])·`tail`(쓰기 끝·서식·그림·나머지 초).
- 진단: 일꾼 답 원문 `RUN\worker_k.txt`, 못 넣은 곳 `RUN\rewrite_last.json`.
- 일꾼이 같은 문단을 고치는 블록(`@번호`·삭제·칸)을 두 번 쓰면(초안 → 고쳐 쓴 판) 마지막 것만 씀. 그림 폭 20mm 미만은 무시(2026-12-17 최종 시험: 초안이 먼저 들어가 정답 블록이 `not_found`, 그림 3장이 한곳에 몰림 → 고친 뒤 재시험 못 넣은 곳 0, 그림 7장 모두 캡션 바로 위, 53.0초·0.80달러).
- 표 상자 바로 아래 빈 문단(위가 표·칸이라 위에서 못 내려감)은 아래쪽 글 문단을 찾아 `MovePrevParaBegin`으로 올라감(전에는 `blank_para` 오류).
- 남의 구간 번호·표/그림 문단 바꾸기는 버림.
- 실측: 44문단 구간 일꾼 1개 23초(low)·35초(medium).
- **빠른 길**: 패널 지시가 넓게 쓰기·고쳐 쓰기(채워·작성·다듬·문체·요약·바꿔 줘 등)이고 질문이 아니며, 고른 부분이 있거나 '전체·문서·양식·채워'가 들어 있으면 패널 Claude 없이 서버가 바로 rewrite(첨부 문서는 `peek`으로 참고 자료, 그림은 images). 아니면 예전처럼 패널 Claude.
- 속도 실측(같은 빈 양식·첨부 10개·같은 지시, 패널 지시 한 번): 98초·1.00달러(패널 Claude 경유, 끝에 한 번에 반영) → 59.7초·0.82달러(빠른 길 + 받는 대로 반영, 첫 변경 약 5초 뒤) → 46.6초·0.80달러(무게 나누기·무거운 구간 먼저). 반영 줄 시험(가짜 일꾼, 279문단 문서 290건): 블록마다 따로 101.7초 → 묶음 17.9초, 제자리 243/244(남은 1건은 같은 글 두 곳). 시험 `_probe/probe_stream_apply.py`·`fake_worker.js`·`probe_fast_route.py`·`probe_blank_below_box.py`.
- 비용 실측(빈 양식 채우기, 참고 자료 약 4만 5천 토큰): 캐시 공유 전 일꾼 6개 2.55달러·62.6초 → 공유 뒤 0.86달러·56초(그림 7장 포함). 패널 지시 한 번(첨부 10개)으로 패널 Claude 포함 1.00달러·98초(고치기 전 1.29달러·213초: 첨부 직접 읽기·반복 스캔 24회).
