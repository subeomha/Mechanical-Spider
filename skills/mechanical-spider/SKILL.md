---
name: mechanical-spider
description: 한글(.hwp·.hwpx)·Word(.docx) 문서를 실제 한글·Word 창에 띄우고 오른쪽에 붙은 패널(인라인AI 방식)에서 지시하면 Claude가 변경 내용 기록으로 문서를 직접 고친다 — 고치는 모습이 문서 창에서 바로 보이고 수락·거절은 패널에서. "문서 띄워서 같이 고치자", "한글 파일 실시간 편집", "Word 문서 패널", "inline AI처럼", "spider"를 말하면 먼저 부른다.
---

# Mechanical-Spider — 실제 한글·Word 창 + 옆 패널 실시간 편집

## 쓰는 법
1. 문서 열기: `python -X utf8 "%USERPROFILE%\.claude\skills\mechanical-spider\scripts\spider_open.py" "문서 경로"`
   - 원본은 그대로 두고 같은 폴더에 `<이름>_수정안_YYYYMMDD.(docx|hwpx)` 작업 사본을 만들어 연다(.hwp는 hwpx로). 같은 날 다시 열면 그 사본을 이어 쓴다.
   - 우리 한글·Word 인스턴스를 새로 띄운다. 사용자가 이미 띄운 창·문서는 건드리지 않는다.
2. 패널에서 지시하거나, 이 채팅에서 지시받으면 같은 도구로 고친다:
   - `python -X utf8 "%USERPROFILE%\.claude\skills\mechanical-spider\scripts\spider_do.py" read` → 문단 목록
   - `… spider_do.py replace --old "문서에서 한 곳만 가리키는 원문" --new "새 글"` (전부면 `--all`, 따옴표 많으면 `--stdin`에 JSON)
   - `… spider_do.py replace_selection --new "새 글"` → 사용자가 문서에서 고른 부분
   - `… spider_do.py changes` → 변경 목록
   - `… spider_do.py insert_image --path 그림 --after "그 앞 문단의 글"` → 그 문단 뒤에 그림(변경 기록으로 남음)
   - `… spider_do.py peek 파일` → 첨부 문서(docx·hwpx·hwp·pdf·xlsx·txt)의 글
   - 긴 문서는 `read`가 문단마다 앞 60자만 보여 준다. 고칠 곳은 `read --find 글` 또는 `read --from N --to M`.
   - 패널에서 파일을 첨부(클립 단추·끌어 놓기·붙여넣기)하면 참고 자료·양식·넣을 그림으로 쓴다.
   - 편집 전 반드시 `read`. `ambiguous:n`이면 원문을 더 길게, `not_found`면 read로 다시 확인. `--new`의 줄바꿈은 새 문단(한글은 앞 문단 모양을 이어받음, 거절하면 문단이 다시 합쳐짐). 여러 줄은 `--stdin` JSON으로.
   - `… spider_do.py fill_cell --old "작품명" --new "글"` → 양식 표에서 이름 칸 오른쪽의 빈 칸 채우기
   - **여러 곳(3곳 넘음)은 한 번에**: `… spider_do.py batch --file ops.txt`(`@15` 문단 바꾸기·`@15+` 뒤에 넣기·`@15 삭제`·`@15 표`·`@15 칸`, 한 줄 = 한 문단) → 저장 1번, 새 문단·표는 문서 안 같은 종류 서식으로
   - **넓은 범위 고쳐 쓰기·채우기**: `… spider_do.py rewrite --from N --to M --task "지시" [--ref 참고파일]... [--images 그림]...`(일꾼 출력을 받는 대로 블록마다 문서에 넣음 — 인라인AI처럼 몇 초 안에 편집이 보이기 시작. 패널에서 '전체·양식·채워' 같은 쓰기 지시는 패널 Claude 없이 서버가 바로 처리. 참고 자료는 일꾼끼리 캐시를 나눠 읽어 비용이 일꾼 수만큼 늘지 않음, 글·표·표 칸·그림 모두) → 구간을 나눠 Claude 여러 개가 동시에 쓰고 한 번에 반영
   - 패널만 다시 띄우기: 같은 문서로 `spider_open.py`를 다시 실행(문서 창이 살아 있으면 그 창에 붙음)
3. 수락·거절: 패널 "변경 n건" 막대, 또는 한글·Word의 검토 메뉴.
4. 끝내기: 패널 창을 닫으면 서버가 끝나고 문서 창은 남는다(작업 사본은 저장된 상태).

## Claude가 할 일(이 스킬을 부르면)
1. 사용자가 말한 문서 경로로 `spider_open.py`를 실행한다(시간이 걸리면 run_in_background). 마지막 줄 JSON의 `run`을 기억한다. `error`면 그 문구를 그대로 알린다.
2. 한글(.hwp·.hwpx)이면 실행 전에 "같은 문서를 한글에서 열어 두었다면 저장 후 닫아 달라"고 한 줄 안내한다(작업 사본을 쓰므로 원본은 안전하지만, 같은 사본이 열려 있으면 저장이 막힌다).
3. 이 채팅에서 편집 지시가 오면 `spider_do.py --run <run> read`로 읽고 `replace`로 고친다. 고친 내용은 문서 창에 변경 기록(빨강 취소선 삭제·초록 삽입·왼쪽 변경 막대)으로 바로 보이고, 문서 화면이 바뀐 자리로 옮겨 가 그 부분을 반전 선택해 보여 준다(여러 곳이면 0.6초 간격). 패널 목록에도 뜬다.
4. 수락·거절은 사용자에게 맡긴다. 사용자가 "다 수락해"라고 하면 `spider_do.py changes`로 id를 모아 패널의 "모두 수락"을 쓰라고 안내하거나 `POST /_api/doc {"cmd":"decide",...}`로 처리한다.

## 규칙
- 원본 덮어쓰기 금지, 작업 사본만 고친다. 스크립트는 def 없이 인라인.
- 종료는 브리지가 알려 준 우리 PID만. 모든 Hwp.exe를 끄는 변환 도구는 쓰지 않는다 — 암호 .hwp면 사용자에게 한글에서 암호를 풀고 hwpx로 저장해 달라고 한다.
- 한글 COM: 호출 전후 `SetMessageBoxMode(0x00011011)`, pyhwpx `find_replace_all`·`GetTextFile` 쓰지 않음(대화상자로 멈춤), 찾기는 최종본 보기에서. 평소 보기는 `ViewOptionTrackChangeFinalMemo`(메모 및 변경 내용 최종본) — `…Inline`은 최종본을 풀지 못해 지운 글이 안 보임. XML로 수락·거절한 구역은 `hp:linesegarray`를 지운다(낡은 줄 배치 때문에 한글이 뒤 문단·표를 잘라 읽음).

## 문제 해결
| 증상 | 확인 |
|---|---|
| 패널이 안 붙음 | `runs\…\doc.json`의 hwnd, dock 프로세스(python spider_dock.py) 살아 있는지 |
| "응답 없음" 오류 | `runs\…\bridge.log`. 30초 뒤 우리 창만 닫고 다시 연다 |
| "문서를 45초 안에 열지 못했습니다" + bridge.log에 `gen_py\…\HAction.py…temp` FileNotFoundError | win32com 형식 라이브러리 캐시(`%TEMP%\gen_py\3.12`)의 한글 폴더가 사라진 것(두 창을 거의 동시에 열 때 생김, 2026-12-17). `python -c "from win32com.client import gencache; gencache.EnsureModule('{7D2B6F3C-1D95-4E0C-BF5A-5EE564186FBC}', 0, 1, 0, bForDemand=False)"`로 통째로 다시 만들고 다시 연다 |
| 지시해도 반응 없음 | `runs\…\claude.log`, `claude` 경로(`SPIDER_CLAUDE`) |
