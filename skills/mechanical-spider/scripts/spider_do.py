# Mechanical-Spider 명령 도구(패널의 Claude 작업과 이 Claude Code 채팅이 같이 씀).
# 사용: python -X utf8 spider_do.py [--run RUN폴더] 명령 [--old 글] [--new 글] [--all] [--stdin]
#   명령: read | find_count | replace | replace_selection | selection | changes | save | insert_image | fill_cell | batch | rewrite | peek
#   fill_cell --old "이름 칸 글(작품명 등)" --new "넣을 글" — 그 칸 오른쪽 표 칸 끝에 넣음(빈 칸 채우기)
#   read [--find 글] [--from N] [--to M] [--full] — 문단 목록. 긴 문서(80문단 넘음)는 문단마다 앞 60자만, 전체는 범위·찾기·--full로
#   insert_image --path 그림 [--after "그림을 넣을 문단의 글"] [--width mm] — --after 없으면 사용자가 고른 자리 뒤
#   peek 파일 — 첨부 파일(docx·hwpx·hwp·pdf·xlsx·txt·md·csv)의 글을 뽑아 보여 줌(문서 서버 없이 동작). 그림은 Read로 본다
#   --stdin: 표준 입력의 JSON({"old":..,"new":..})을 인자로 씀(따옴표·줄바꿈이 많은 글)
#   batch --file 편집목록 — 여러 편집을 한 번에(문서 아래쪽부터 적용, 저장 1번, 새 문단·표는 문서 안 같은 종류 서식). 파일 형식:
#     @15        다음 줄들로 문단 15 바꾸기(한 줄 = 한 문단, 빈 블록이면 문단 15 지우기)
#     @15+       문단 15 뒤에 다음 줄들을 새 문단으로
#     @15 삭제   문단 15 지우기
#     @15 표     문단 15 뒤에 새 표(다음 줄마다 한 행, 칸은 ' | '로 나눔)
#     @15 칸     표 칸 문단 15부터 오른쪽·아래로 칸 채우기(다음 줄마다 한 행, ' | ', 빈 칸은 건너뜀)
#     @15 그림 경로 [width=mm]  문단 15 뒤에 그림(문서 프로그램이 넣은 뒤 다른 편집과 함께 기록)
#     @15 like=12  (어느 머리에나) 새 문단을 문단 12 서식으로
#     .json 파일이면 [{"p":15,"new":..},{"after":..},{"del":..},{"table_after":..,"rows":[[..]]},{"cells":..,"rows":..},{"old":..,"new":..,"all":true},{"cell":"이름 칸","new":..}]
#   rewrite --from N --to M --task "지시" [--ref 참고파일]... [--images 그림폴더|파일]... [--chunks K] — 범위를 구간으로 나눠 Claude 여러 개가 동시에 고쳐 쓰고 한 번에 반영(문체 바꾸기·다듬기·채우기처럼 넓은 범위)
#   --run 없으면 WS\runs 안에서 가장 최근 server.json을 쓴다. 종료코드 0=성공, 1=문서 오류, 2=인자 오류
import sys, os, json, glob, re, html, zipfile, subprocess, tempfile, urllib.request, urllib.error
sys.stdout.reconfigure(encoding="utf-8")
args = sys.argv[1:]; run = None
if "--run" in args:   # --run은 어느 자리에 와도 먼저 뗀다(peek 앞에 붙여 부르는 경우)
    i = args.index("--run"); run = args[i + 1]; del args[i:i + 2]
if not run and os.path.exists("server.json"):   # 패널 작업은 cwd가 실행 폴더라 --run 없이 짧게 부름
    run = os.getcwd()
if args[:1] == ["peek"]:   # 첨부 파일 글 뽑기: 서버를 거치지 않음. 너무 길면 3만 자에서 자름
    if len(args) < 2 or not os.path.isfile(args[1]):
        print("파일이 없습니다:", args[1:2]); sys.exit(2)
    f = os.path.abspath(args[1]); ext = os.path.splitext(f)[1].lower(); lines = []; tmp = None
    if ext == ".hwp":   # 옛 한글은 우리 숨김 한글로 hwpx로 바꿔 읽음(그 PID만 종료)
        tmp = tempfile.mkdtemp(prefix="spider_peek_"); out = os.path.join(tmp, "p.hwpx"); pidf = os.path.join(tmp, "pid")
        try:
            subprocess.run([sys.executable, "-X", "utf8", os.path.join(os.path.dirname(os.path.abspath(__file__)), "spider_hwpnorm.py"), f, out, pidf], capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            if os.path.exists(pidf):
                subprocess.run(["taskkill", "/PID", open(pidf).read().strip(), "/F"], capture_output=True)
        if not os.path.exists(out):
            print("한글 파일을 열지 못했습니다(암호·손상 확인)"); sys.exit(1)
        f, ext = out, ".hwpx"
    if ext == ".docx":
        t = zipfile.ZipFile(f).read("word/document.xml").decode("utf8")
        for m in re.finditer(r"<w:p[ >].*?</w:p>", t, flags=re.S):
            tx = "".join(html.unescape(x) for x in re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", m.group(0)))
            lines.append(("[그림] " if "<w:drawing" in m.group(0) else "") + tx)
    elif ext == ".hwpx":
        z = zipfile.ZipFile(f)
        for nm in [n for _, n in sorted((int(re.findall(r"\d+", n)[0]), n) for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n))]:
            t = z.read(nm).decode("utf8"); stack = []; intext = False
            for m in re.finditer(r"<(/?)hp:(p|t|pic)\b[^>]*?(/?)>|([^<]+)|<[^>]+>", t):
                if m.group(4) is not None:
                    if intext and stack:
                        lines[stack[-1]] += html.unescape(m.group(4))
                elif m.group(2) == "p" and not m.group(3):
                    if m.group(1):
                        stack.pop() if stack else None
                    else:
                        lines.append(""); stack.append(len(lines) - 1)
                elif m.group(2) == "pic" and not m.group(1) and stack:
                    lines[stack[-1]] += "[그림]"
                elif m.group(2) == "t":
                    intext = not m.group(1) and not m.group(3)
    elif ext == ".pdf":
        import pypdf
        for k, pg in enumerate(pypdf.PdfReader(f).pages):
            lines.append("--- %d쪽 ---" % (k + 1)); lines += (pg.extract_text() or "").splitlines()
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        for ws in wb.worksheets:
            lines.append("--- 시트 %s ---" % ws.title)
            for k, row in enumerate(ws.iter_rows(values_only=True)):
                if k >= 300:
                    lines.append("(300행까지만)"); break
                lines.append("\t".join("" if v is None else str(v) for v in row))
    elif ext in (".txt", ".md", ".csv", ".tsv", ".json"):
        lines = open(f, encoding="utf-8", errors="replace").read().splitlines()
    elif ext in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"):
        print("그림 파일입니다. Read 도구로 직접 보고, 문서에 넣으려면 insert_image --path를 쓰세요."); sys.exit(0)
    else:
        print("읽을 수 없는 형식:", ext); sys.exit(1)
    out = "\n".join(lines); print(out[:30000] + ("\n…(%d자 중 3만 자까지)" % len(out) if len(out) > 30000 else ""))
    if tmp:
        import shutil; shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(0)
if not run:
    WS = os.environ.get("SPIDER_WS") or os.path.dirname(os.path.dirname(os.path.realpath(os.path.dirname(os.path.abspath(__file__)))))
    cands = sorted(glob.glob(os.path.join(WS, "runs", "*", "server.json")), key=os.path.getmtime)
    if not cands:
        print("열린 문서가 없습니다. 먼저 spider_open.py 문서경로"); sys.exit(2)
    run = os.path.dirname(cands[-1])
cfg = json.load(open(os.path.join(run, "server.json"), encoding="utf8"))
if not args:
    print("명령이 없습니다"); sys.exit(2)
body = {"cmd": args[0], "from": os.environ.get("SPIDER_FROM", "chat")}
k = 1
while k < len(args):
    a = args[k]
    if a == "--all":
        body["all"] = True; k += 1
    elif a == "--stdin":
        sys.stdin.reconfigure(encoding="utf-8"); body.update(json.loads(sys.stdin.read())); k += 1
    elif a == "--find" and k + 1 < len(args):   # 따옴표 없이 띄어 쓴 검색어도 받음(다음 -- 인자 전까지)
        j = k + 1
        while j < len(args) and not args[j].startswith("--"):
            j += 1
        body["find"] = " ".join(args[k + 1:j]); k = j
    elif a in ("--old", "--new", "--path", "--after", "--width") and k + 1 < len(args):
        body[a[2:]] = args[k + 1]; k += 2
    elif a in ("--from", "--to") and k + 1 < len(args):   # 읽을 문단 범위("from"은 지시 출처 키라 r_ 붙임)
        body["r_" + a[2:]] = int(args[k + 1]); k += 2
    elif a == "--full":
        body["full"] = True; k += 1
    elif a == "--file" and k + 1 < len(args):   # 편집 목록 파일(.json 또는 @번호 형식)
        fp = args[k + 1]; k += 2; txt = open(fp, encoding="utf-8-sig").read()
        if fp.lower().endswith(".json"):
            jj = json.loads(txt); body["ops"] = jj["ops"] if isinstance(jj, dict) else jj
        else:
            blocks = []; cur = None
            for ln in txt.splitlines():
                mm = re.match(r"^@(\d+)(\+)?\s*(삭제|표|칸|그림)?\s*(.*?)\s*$", ln)
                if mm and (mm.group(3) or not mm.group(4) or re.fullmatch(r"like=\d+", mm.group(4))):
                    rest = mm.group(4) or ""; lk_ = re.search(r"like=(\d+)", rest)
                    cur = [int(mm.group(1)), "after" if mm.group(2) else (mm.group(3) or "p"), lk_.group(1) if lk_ else None, [], re.sub(r"\s*like=\d+\s*", " ", rest).strip()]; blocks.append(cur)
                elif cur is not None:
                    cur[3].append(ln)
            body["ops"] = []
            for n, kd, lk, ls, rest in blocks:
                while ls and not ls[-1].strip():
                    ls.pop()
                rows = [[c.strip() for c in l.split("|")] for l in ls if l.strip()]
                wd_ = re.search(r"width=(\d+)", rest)
                op = {"image_after": n, "path": os.path.abspath(re.sub(r"\s*width=\d+\s*", "", rest).strip().strip('"')), **({"width": int(wd_.group(1))} if wd_ else {})} if kd == "그림" else {"del": n} if kd == "삭제" or (kd == "p" and not "".join(ls).strip()) else {"table_after": n, "rows": rows} if kd == "표" else {"cells": n, "rows": rows} if kd == "칸" else {kd: n, "new": "\n".join(ls)}
                if lk:
                    op["like"] = int(lk)
                body["ops"].append(op)
    elif a in ("--task", "--chunks") and k + 1 < len(args):
        body[a[2:]] = args[k + 1]; k += 2
    elif a == "--images" and k + 1 < len(args):   # 넣을 그림: 폴더면 안의 그림 파일 전부
        ip_ = os.path.abspath(args[k + 1])
        body.setdefault("images", []).extend(sorted(os.path.join(ip_, f) for f in os.listdir(ip_) if f.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp"))) if os.path.isdir(ip_) else [ip_]); k += 2
    elif a == "--ref" and k + 1 < len(args) and args[k + 1].lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp")):   # 그림을 --ref로 넘겨도 넣을 그림으로
        body.setdefault("images", []).append(os.path.abspath(args[k + 1])); k += 2
    elif a == "--ref" and k + 1 < len(args):   # 참고 자료: peek과 같은 방식으로 글을 뽑아 일꾼에게 넘김(파일마다 4만 자까지)
        rp = subprocess.run([sys.executable, "-X", "utf8", os.path.abspath(__file__), "peek", args[k + 1]], capture_output=True, text=True, encoding="utf-8")
        body["ref_text"] = body.get("ref_text", "") + "\n\n[참고: %s]\n" % os.path.basename(args[k + 1]) + rp.stdout[:200000]; k += 2
    else:
        print("알 수 없는 인자:", a); sys.exit(2)
req = urllib.request.Request("http://127.0.0.1:%d/_api/doc" % cfg["port"], data=json.dumps(body, ensure_ascii=False).encode("utf8"), method="POST", headers={"Content-Type": "application/json", "X-Spider-Key": cfg["key"]})
try:
    res = json.loads(urllib.request.urlopen(req, timeout=900 if body["cmd"] in ("batch", "rewrite") else 90).read().decode("utf8"))
except urllib.error.URLError as e:
    print("서버에 닿지 않습니다(패널을 닫았나요?):", e); sys.exit(1)
if body["cmd"] == "read" and res.get("ok"):   # 토큰 아끼기: 찾기·범위로 필요한 곳만, 긴 문서는 앞부분만
    ps = res["data"]["paras"]; find = body.get("find"); lo = body.get("r_from", 0); hi = body.get("r_to", 10 ** 9)
    if find:
        near = set(k for q in ps if find in q["text"] for k in (q["i"] - 1, q["i"], q["i"] + 1))
        ps = [q for q in ps if q["i"] in near]
        if not ps:
            print("찾는 글이 없습니다:", find)
    ps = [q for q in ps if lo <= q["i"] <= hi]
    short = not find and "r_from" not in body and "r_to" not in body and not body.get("full") and len(ps) > 80
    for q in ps:
        tx = q["text"] if not short or len(q["text"]) <= 60 else q["text"][:60] + "…"
        print(("[표 %d] " if q["cell"] else "[%d] ") % q["i"] + ("[%s] " % q["obj"] if q.get("obj") else "") + tx)
    if short:
        print("(긴 문서 %d문단: 문단마다 앞 60자만 보임. 고칠 곳 전체 글은 read --from N --to M 또는 read --find 글)" % len(ps))
else:
    print(json.dumps(res, ensure_ascii=False))
sys.exit(0 if res.get("ok") else 1)
