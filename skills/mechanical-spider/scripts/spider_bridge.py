# 문서 브리지: 우리가 새로 띄운 Word/한글 하나를 COM으로 붙잡고 표준 입력 JSON 줄 명령을 처리한다(한 스레드, def 없음).
# 사용: python -X utf8 spider_bridge.py word|hwp 작업사본 [hidden]
# 규칙: 남의 창·프로세스는 건드리지 않는다. 한글 호출 전후 SetMessageBoxMode(0x00011011). 바꾸는 명령마다 작업 사본 저장.
import sys, os, re, json, html, time, zipfile, ctypes, ctypes.wintypes, traceback
REPACK = compile(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spider_repack.py"), encoding="utf8").read(), "spider_repack.py", "exec")   # hwpx 다시 묶기(바뀐 항목만 새로 압축)
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
OUT = sys.stdout; sys.stdout = sys.stderr   # win32com 캐시 안내 등 잡출력은 오류 출력으로, 응답만 OUT으로
KIND, WORK = sys.argv[1], os.path.abspath(sys.argv[2]); VIS = not (len(sys.argv) > 3 and sys.argv[3] == "hidden")
MB = 0x00011011
# 문단 종류(앞머리 기호): 새로 넣은 문단은 문서 안 같은 종류 문단 중 가장 흔한 서식을 입힘(batch). 위에서부터 먼저 맞는 것
CLS_RE = [("h1", r"\s*[□■◆◇▣]"), ("h2", r"\s*[ㅇ○◦●∘]"), ("h3", r"\s*[-–—]"), ("h4", r"\s*[·•∙*]"), ("note", r"\s*[※＊]"), ("cap", r"\s*[\[<〈(]?\s*(그림|표|Fig\.?|Table)\s*\d")]
u32 = ctypes.windll.user32; pidv = ctypes.wintypes.DWORD()
ATT = int(os.environ.get("SPIDER_ATTACH") or 0)   # 패널만 다시 띄울 때: 앞 세션이 띄워 둔 문서 프로그램 PID(같은 작업 사본이 열려 있어야 붙음)
if ATT:
    import pythoncom, win32com.client as w32
    pythoncom.CoInitialize(); tgt = None
    if KIND == "word":
        d0 = w32.GetObject(WORK); u32.GetWindowThreadProcessId(int(d0.ActiveWindow.Hwnd), ctypes.byref(pidv))
        tgt = d0 if pidv.value == ATT else None
    else:
        rot = pythoncom.GetRunningObjectTable(); ctx = pythoncom.CreateBindCtx(0)
        for mk in rot.EnumRunning():
            if mk.GetDisplayName(ctx, None).startswith("!HwpObject."):
                o = w32.gencache.EnsureDispatch(rot.GetObject(mk).QueryInterface(pythoncom.IID_IDispatch))
                u32.GetWindowThreadProcessId(int(o.XHwpWindows.Item(0).WindowHandle), ctypes.byref(pidv))
                if pidv.value == ATT and os.path.normcase(str(o.Path)) == os.path.normcase(WORK):
                    tgt = o
    if tgt is None:
        print("attach_not_found: PID %d에 작업 사본이 열려 있지 않음" % ATT, file=sys.stderr, flush=True); sys.exit(5)
if KIND == "word":
    import win32com.client as wc
    if ATT:
        doc = tgt; app = doc.Application; doc.TrackRevisions = True
    else:
        app = wc.DispatchEx("Word.Application"); app.Visible = VIS
        doc = app.Documents.Open(WORK); doc.TrackRevisions = True
    hwnd = int(doc.ActiveWindow.Hwnd) if ATT else int(app.ActiveWindow.Hwnd)
else:
    from pyhwpx import Hwp
    if ATT:
        hwp = Hwp(new=False, visible=True, register_module=False); hwp.hwp = tgt; h = tgt   # pyhwpx는 마지막 등록 한글에 붙으므로 고른 인스턴스로 바꿔 끼움
        h.SetMessageBoxMode(MB)
        hwnd = int(h.XHwpWindows.Item(0).WindowHandle)
    else:
        hwp = Hwp(new=True, visible=VIS); h = hwp.hwp
        h.SetMessageBoxMode(MB)
        hwnd = int(h.XHwpWindows.Item(0).WindowHandle)
        hwp.open(WORK); h.SetMessageBoxMode(MB)
    h.HAction.Run("ViewOptionTrackChangeFinalMemo")
    ps = h.HParameterSet.HFindReplace
u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pidv))
print(json.dumps({"ready": True, "kind": KIND, "hwnd": hwnd, "pid": pidv.value, "work": WORK, "track": bool(doc.TrackRevisions) if KIND == "word" else bool(h.IsTrackChange)}, ensure_ascii=False), file=OUT, flush=True)
SH = []; LASTB = None   # 받는 대로 반영: (원래 문단 번호, 늘어난 문단 수) 목록, 직전 묶음의 (번호, 반영 전 문단 수)
PEND = []; PEND_T = 0   # 서식 맞춤을 미룬 새 문단(글 → 서식)·새 표 수(nofmt batch, 받는 대로 반영할 때 다시 열기를 끝에 한 번만)
sel = None; auto = None   # auto: 브리지가 바뀐 자리를 보여 주려고 스스로 만든 선택(사용자 선택이 아님)
for line in sys.stdin:
    if not line.strip():
        continue
    req = json.loads(line); rid = req.get("id"); cmd = req.get("cmd"); res = {"id": rid, "ok": True, "data": {}}
    try:
        paras = None; dels = []; sections = []
        # --- 공통 준비: 지운 글을 뺀 문단 목록(paras), Word 삭제 기록 위치(dels) ---
        if cmd in ("read", "find_count", "replace", "changes", "decide", "insert_image", "fill_cell", "batch"):
            if KIND == "hwp":
                h.SetMessageBoxMode(MB); hwp.save_as(WORK, "HWPX"); h.SetMessageBoxMode(MB)
                with zipfile.ZipFile(WORK) as z:
                    names = [nm for _, nm in sorted((int(re.findall(r"\d+", nm)[0]), nm) for nm in z.namelist() if re.match(r"Contents/section\d+\.xml$", nm))]
                    sections = [(nm, z.read(nm).decode("utf8")) for nm in names]
                paras = []
                for nm, t in sections:
                    t = re.sub(r'<hp:deleteBegin Id="(\d+)"[^>]*/>.*?<hp:deleteEnd Id="\1"[^>]*/>', "\x00", t, flags=re.S)   # 지운 글 자리 = 경계(\x00): 최종본 보기에서 찾기가 숨은 지운 글을 가로지르지 못함
                    stack = []; tbl = 0; intext = False; currun = ""
                    for m in re.finditer(r"<(/?)hp:(p|tbl|t|run|pic)\b([^>]*?)(/?)>|([^<]+)|<[^>]+>", t):
                        if m.group(5) is not None:
                            if intext and stack:
                                q = paras[stack[-1]]; q["text"] += html.unescape(m.group(5))
                                if not q["cp"]:
                                    q["cp"] = currun
                            continue
                        if m.group(2) is None:
                            if stack and m.group(0).startswith("<hp:ctrl"):   # 필드(하이퍼링크 등) 경계도 찾기가 못 넘음
                                paras[stack[-1]]["text"] += "\x00"
                            continue
                        close = m.group(1) == "/"; tag = m.group(2); selfc = m.group(4) == "/"
                        if tag == "p":
                            if not close and not selfc:   # 서식 번호(문단 모양 pp·스타일 st·글자 모양 cp)와 표·그림 포함(obj)도 기억: 새 문단 서식 맞추기·표/그림 문단 보호에 씀
                                at = dict(re.findall(r'(\w+)="([^"]*)"', m.group(3)))
                                paras.append({"i": len(paras), "cell": tbl > 0, "text": "", "pp": at.get("paraPrIDRef", ""), "st": at.get("styleIDRef", ""), "cp": "", "cp0": "", "obj": ""}); stack.append(len(paras) - 1)
                            elif close and stack:
                                q = paras[stack.pop()]; q["raw"] = q["text"]; q["text"] = q["text"].replace("\x00", "")
                        elif tag == "tbl" and not selfc:
                            if not close and stack:
                                paras[stack[-1]]["obj"] = paras[stack[-1]]["obj"] or "표"
                            tbl += -1 if close else 1
                        elif tag == "pic" and not close and stack:
                            paras[stack[-1]]["obj"] = paras[stack[-1]]["obj"] or "그림"
                        elif tag == "run" and not close:
                            mm = re.search(r'charPrIDRef="(\d+)"', m.group(3)); currun = mm.group(1) if mm else ""
                            if stack and not paras[stack[-1]]["cp0"]:
                                paras[stack[-1]]["cp0"] = currun
                        elif tag == "t":
                            intext = (not close) and (not selfc)
            else:
                dels = [(rg_.Start, rg_.End) for rv in doc.Revisions if rv.Type == 2 for rg_ in [rv.Range]]   # 열거자로(Item(k)는 매번 앞에서부터 찾아 리비전 72개에 12.5초 → 2초, probe_word_read_cost2.py)
                paras = []
                for k, p_ in enumerate(doc.Paragraphs, 1):
                    rg = p_.Range; s0 = rg.Start; tx = rg.Text
                    keep = "".join(ch for j, ch in enumerate(tx) if not any(a <= s0 + j < b for a, b in dels))
                    paras.append({"i": k - 1, "cell": bool(rg.Information(12)), "text": keep.rstrip("\r\x07"), "pp": "", "st": "", "cp": "", "cp0": "", "obj": "그림" if rg.InlineShapes.Count else ("표" if rg.Tables.Count and not rg.Information(12) else "")})
        # --- 명령 ---
        if cmd == "ping":
            res["data"] = {"pong": True}
        elif cmd == "read":
            res["data"] = {"paras": [{k: v for k, v in q.items() if k != "raw"} for q in paras]}
        elif cmd in ("find_count", "replace"):
            old = req["old"]; new = req.get("new", ""); cnt = sum(q["text"].count(old) for q in paras)
            res["data"] = {"count": cnt}
            if cmd == "replace":
                if cnt == 0:
                    res = {"id": rid, "ok": False, "error": "not_found"}
                elif cnt > 1 and not req.get("all"):
                    res = {"id": rid, "ok": False, "error": "ambiguous:%d" % cnt}
                elif req.get("all") and old in new:
                    res = {"id": rid, "ok": False, "error": "self_overlap"}
                elif KIND == "hwp":
                    done = 0; spots = []   # 바꾼 자리(목록, 시작 문단·글자, 끝 문단·글자): 영상처럼 화면이 따라가며 선택해 보여 줌
                    h.HAction.Run("ViewOptionTrackChangeFinal"); h.HAction.Run("MoveDocBegin")
                    for k in range(cnt if req.get("all") else 1):
                        h.HAction.GetDefault("RepeatFind", ps.HSet)
                        ps.FindString = old; ps.IgnoreMessage = 1; ps.Direction = h.FindDir("Forward"); ps.FindRegExp = 0; ps.MatchCase = 1
                        found = h.HAction.Execute("RepeatFind", ps.HSet); h.SetMessageBoxMode(MB)
                        if not found or not h.SelectionMode:
                            break
                        sp = h.GetSelectedPos(); h.HAction.Run("Delete")
                        for j, ln in enumerate(new.replace("\r\n", "\n").replace("\r", "\n").split("\n")):   # 줄바꿈 = 새 문단(BreakPara, 앞 문단 모양을 이어받음). 거절하면 decide가 paraend 변경을 문단 합침으로 되돌림
                            if j:
                                h.HAction.Run("BreakPara")
                            if ln:
                                act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", ln); act.Execute(pset)
                        ep = h.GetPos(); spots.append((sp[1], sp[2], sp[3], ep[1], ep[2])); done += 1
                    h.HAction.Run("ViewOptionTrackChangeFinalMemo"); h.SetMessageBoxMode(MB)   # 지운 글·넣은 글이 함께 보이는 보기(열 때 기본)
                    hwp.save_as(WORK, "HWPX"); h.SetMessageBoxMode(MB)
                    for k, (li, sa, so, ea, eo) in enumerate(spots):   # 지운 글~넣은 글을 선택 → 한글이 그 자리로 화면을 옮김(probe_follow.py)
                        if k:
                            time.sleep(0.6)
                        h.SetPos(li, sa, so); h.SelectText(sa, so, ea, eo)
                    res["data"] = {"count": done}
                else:
                    hits = []   # Word Find는 표 칸 끝에서 같은 자리를 되풀이해 찾으므로(probe_word_cellfind.py) 문단 글에서 직접 찾고 Range로 확인
                    for k, p_ in enumerate(doc.Paragraphs, 1):
                        prg = p_.Range; s0 = prg.Start; tx = prg.Text; j = tx.find(old)
                        while j >= 0:
                            s = s0 + j; e = s + len(old)
                            if doc.Range(s, e).Text == old and not any(a < e and s < b for a, b in dels):
                                hits.append((s, e))
                            j = tx.find(old, j + 1)
                    use = sorted(hits[: (len(hits) if req.get("all") else 1)])
                    for s, e in reversed(use):
                        doc.Range(s, e).Text = new.replace("\n", "\r")
                    doc.Save()
                    for k, (s, e) in enumerate(use):   # Word는 넣은 글이 원래 자리, 지운 글이 바로 뒤(probe_word_follow.py) → 앞선 바꾸기만큼 밀린 자리
                        if k:
                            time.sleep(0.6)
                        a = s + k * len(new); rg = doc.Range(a, a + len(new) + (e - s)); rg.Select(); app.ActiveWindow.ScrollIntoView(rg, True)
                    res["data"] = {"count": min(len(hits), len(hits) if req.get("all") else 1)}
        elif cmd == "fill_cell":   # 양식 칸 채우기: old(이름 칸 글)가 든 표 칸의 오른쪽 칸 끝에 new를 넣음. 빈 칸은 replace로 가리킬 수 없어서
            old = str(req.get("old") or ""); new = str(req.get("new") or ""); cnt = sum(q["text"].count(old) for q in paras if q["cell"]) if old else 0
            if cnt == 0:
                res = {"id": rid, "ok": False, "error": "not_found"}
            elif cnt > 1:
                res = {"id": rid, "ok": False, "error": "ambiguous:%d" % cnt}
            elif "\n" in new or "\r" in new:
                res = {"id": rid, "ok": False, "error": "newline"}
            elif KIND == "hwp":
                h.HAction.Run("ViewOptionTrackChangeFinal"); h.HAction.Run("MoveDocBegin"); h.HAction.GetDefault("RepeatFind", ps.HSet)
                ps.FindString = old; ps.IgnoreMessage = 1; ps.Direction = h.FindDir("Forward"); ps.FindRegExp = 0; ps.MatchCase = 1
                ok = bool(h.HAction.Execute("RepeatFind", ps.HSet)) and bool(h.SelectionMode); h.SetMessageBoxMode(MB); h.HAction.Run("Cancel")
                moved = ok and bool(h.HAction.Run("TableRightCell"))
                if not moved:
                    h.HAction.Run("ViewOptionTrackChangeFinalMemo"); res = {"id": rid, "ok": False, "error": "no_cell"}
                else:
                    h.HAction.Run("MoveListEnd"); sp = h.GetPos()
                    act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", new); act.Execute(pset); ep = h.GetPos()
                    h.HAction.Run("ViewOptionTrackChangeFinalMemo"); h.SetMessageBoxMode(MB); hwp.save_as(WORK, "HWPX"); h.SetMessageBoxMode(MB)
                    h.SetPos(*sp); h.SelectText(sp[1], sp[2], ep[1], ep[2]); res["data"] = {"count": 1}
            else:
                rg = doc.Content; ok = bool(rg.Find.Execute(old[:250], True, False, False, False, False, True, 0)) and bool(rg.Information(12))
                nx = rg.Cells.Item(1).Next if ok else None
                if nx is None:
                    res = {"id": rid, "ok": False, "error": "no_cell"}
                else:
                    r = nx.Range; r.MoveEnd(1, -1); a = r.End; r.InsertAfter(new); doc.Save()
                    rr = doc.Range(a, a + len(new)); rr.Select(); app.ActiveWindow.ScrollIntoView(rr, True); res["data"] = {"count": 1}
        elif cmd == "batch":   # 여러 편집 한 번에(속도): 문단 번호 편집은 아래쪽 문단부터(위쪽 번호·찾기 순번이 안 바뀜), 저장 1번, 새 문단·표는 문서 안 같은 종류의 서식으로
            # op: {"p":n,"new"} 문단 n 글 바꾸기(줄바꿈=새 문단) | {"after":n,"new"} 문단 n 뒤에 새 문단 | {"del":n} 문단 지우기
            #     {"table_after":n,"rows":[[..]]} 문단 n 뒤에 새 표 | {"cells":n,"rows":[[..]]} 칸 문단 n부터 오른쪽·아래로 칸 채우기(빈 값은 건너뜀)
            #     {"old","new","all"} 글 바꾸기(맨 나중에) | {"cell":"이름 칸 글","new"} 오른쪽 칸 채우기(맨 나중에) | "like":n 이 문단 서식으로
            ops = list(req.get("ops") or []); out = [None] * len(ops); newl = []; tbls = 0; plan = []; late = []
            cnt_t = {}   # (종류, 칸 여부, pp, st, cp) → [문단 수, 첫 문단 번호]
            for q in paras:
                if q["obj"] or not q["text"].strip():
                    continue
                kk = (next((nm for nm, rx in CLS_RE if re.match(rx, q["text"])), "body"), q["cell"], q["pp"], q["st"], q["cp"] or q["cp0"])
                cnt_t.setdefault(kk, [0, q["i"]]); cnt_t[kk][0] += 1
            tmpl = {}
            for _, kk in sorted(((v[0], kk) for kk, v in cnt_t.items()), reverse=True):
                tmpl.setdefault(kk[:2], cnt_t[kk][1])   # 종류별 가장 흔한 서식의 첫 문단 번호
            if req.get("skey") is not None:   # 받는 대로 반영: 원래 문단 번호 → 지금 번호(앞 묶음들이 늘린 문단 수만큼 뒤로). 직전 묶음이 늘린 수는 이번 준비 읽기에서 잰다(따로 읽지 않음)
                if req.get("sreset"):
                    SH = []; LASTB = None
                if LASTB is not None:
                    SH = SH + [(LASTB[0], len(paras) - LASTB[1])]; LASTB = None
                for op in ops:
                    for t_ in ("p", "del", "cells", "after", "table_after"):
                        if t_ in op and str(op[t_]).lstrip("-").isdigit():
                            n_ = int(op[t_]); op[t_] = n_ + sum(d_ for m_, d_ in SH if m_ < n_ or (m_ == n_ and t_ in ("after", "table_after")))
                if ops:
                    LASTB = (int(req["skey"]), len(paras))
                res["data"]["sh"] = SH; res["data"]["nb"] = len(paras)   # nb: 이 묶음 반영 전 문단 수(그림 번호 옮기기용)
            for k, op in enumerate(ops):
                typ = next((t_ for t_ in ("p", "after", "del", "table_after", "cells", "old", "cell") if t_ in op), "")
                if typ in ("old", "cell"):
                    late.append((k, typ, op)); continue
                if not typ:
                    out[k] = "unknown_op"; continue
                n = int(op[typ])
                if typ in ("p", "del") and str(op.get("expect") or "").strip() and 0 <= n < len(paras) and paras[n]["text"] != op["expect"]:
                    near = sorted((abs(j - n), j) for j in range(max(0, n - 40), min(len(paras), n + 41)) if paras[j]["text"] == op["expect"])   # 앞쪽 편집으로 문단이 밀렸으면 같은 글을 가까운 곳에서
                    if not near:
                        out[k] = "moved:%d" % n; continue
                    n = near[0][1]; op = dict(op); op[typ] = n; ops[k] = op
                if not 0 <= n < len(paras):
                    out[k] = "no_para:%d" % n; continue
                if typ == "p" and paras[n]["cell"] and not paras[n]["text"].strip() and n > 0 and paras[n - 1]["cell"] and paras[n - 1]["text"].strip() and "\n" not in str(op.get("new") or ""):
                    late.append((k, "cell", {"cell": paras[n - 1]["text"].strip(), "new": op.get("new") or ""})); continue   # 이름 칸 옆 빈 칸: 표 안에서는 문단 이동이 옆 칸으로 안 넘어가므로 이름 칸 오른쪽 채우기로
                if typ in ("p", "del") and paras[n]["obj"]:
                    out[k] = "object_para:%d" % n; continue   # 표·그림이 든 문단은 글 바꾸기·지우기로 건드리지 않음
                w = {"after": 0, "table_after": 0, "cells": 1, "p": 2, "del": 3}[typ]
                plan.append((-n, w, -k if w == 0 else k, k, typ))   # 같은 문단 뒤에 넣는 것은 나중 것부터(바로 뒤에 넣으므로 결과가 준 순서대로)
            wdup = {}   # Word: 서식 틀을 편집 전에 복사해 둠(아래쪽 편집으로 문단 번호가 밀려도 그대로)
            if KIND == "word":
                for ti in set(list(tmpl.values()) + [int(o["like"]) for o in ops if str(o.get("like", "")).lstrip("-").isdigit()] + [-pl[0] for pl in plan]):
                    if 0 <= ti < doc.Paragraphs.Count:
                        P_ = doc.Paragraphs.Item(ti + 1); wdup[ti] = (P_.Style, P_.Format.Duplicate, P_.Range.Characters.Item(1).Font.Duplicate)
            else:
                h.HAction.Run("ViewOptionTrackChangeFinal")
            for nn, w, _, k, typ in sorted(plan):
                n = -nn; q = paras[n]; op = ops[k]; lines = str(op.get("new") or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
                lk = int(op["like"]) if str(op.get("like", "")).lstrip("-").isdigit() else None
                rows = [[("" if c_ is None else str(c_)) for c_ in r_] for r_ in (op.get("rows") or [])]
                if KIND == "hwp":
                    j = n; up = True   # 문단 n 앞머리로: 글 앞 150자를 문서 처음부터 순번대로 찾음. 빈 문단은 바로 위 글 있는 문단에서 문단 수만큼 내려감
                    while j >= 0 and not paras[j]["text"].strip():
                        j -= 1
                    if j < 0 or (j < n and (q["cell"] or any(paras[x]["cell"] != q["cell"] or paras[x]["obj"] for x in range(j, n)))):
                        jd = n   # 위에 표·그림이 끼어 내려갈 수 없으면(표 상자 바로 아래 빈 문단) 아래쪽 글 있는 문단에서 올라감
                        while jd < len(paras) and not paras[jd]["text"].strip():
                            jd += 1
                        if q["cell"] or jd >= len(paras) or any(paras[x]["cell"] != q["cell"] or paras[x]["obj"] for x in range(n, jd + 1)):
                            out[k] = ("blank_cell:%d" if q["cell"] else "blank_para:%d") % n; continue   # 빈 표 칸은 위 문단에서 내려가 찾을 수 없음(앞 칸 끝에 붙어 버림) → 'cells'·'cell'로
                        j = jd; up = False
                    ok = False; segs = paras[j].get("raw", paras[j]["text"]).split("\x00")
                    tries = []   # 찾을 글: 경계(지운 글·필드) 안쪽 조각 중 긴 것부터 3개, 각각 앞 150자(긴 조각은 40자도)
                    for _, ix in sorted(((len(sg.strip()), -ix) for ix, sg in enumerate(segs) if sg.strip()), reverse=True)[:3]:
                        tries += [(segs[-ix][:150], -ix)] + ([(segs[-ix][:40], -ix)] if len(segs[-ix]) > 40 else [])
                    for anc, ix in tries:
                        occ = sum(sg.count(anc) for x in paras[:j] for sg in x.get("raw", x["text"]).split("\x00")) + sum(sg.count(anc) for sg in segs[:ix])
                        h.HAction.Run("MoveDocBegin")
                        for _ in range(occ + 1):
                            h.HAction.GetDefault("RepeatFind", ps.HSet)
                            ps.FindString = anc; ps.IgnoreMessage = 1; ps.Direction = h.FindDir("Forward"); ps.FindRegExp = 0; ps.MatchCase = 1
                            ok = bool(h.HAction.Execute("RepeatFind", ps.HSet)) and bool(h.SelectionMode); h.SetMessageBoxMode(MB)
                            if not ok:
                                break
                        if ok:
                            break
                    if not ok:
                        out[k] = "not_found:%d" % n; continue
                    sp = h.GetSelectedPos(); h.HAction.Run("Cancel"); h.SetPos(sp[1], sp[2], 0)
                    for _ in range(abs(n - j)):
                        h.HAction.Run("MoveNextParaBegin" if up else "MovePrevParaBegin")
                    if typ == "p":
                        h.HAction.Run("MoveSelParaEnd"); s2 = h.GetSelectedPos()
                        if h.SelectionMode and s2[0] and (s2[2], s2[3]) != (s2[5], s2[6]):
                            h.HAction.Run("Delete")
                        else:
                            h.HAction.Run("Cancel")
                        for jj, ln in enumerate(lines):
                            if jj:
                                h.HAction.Run("BreakPara")
                            if ln:
                                act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", ln); act.Execute(pset)
                        newl += [(ln, q["cell"], lk, "first" if jj == 0 else "p", n) for jj, ln in enumerate(lines)]
                    elif typ == "after":
                        h.HAction.Run("MoveParaEnd"); p1 = h.GetPos(); h.HAction.Run("MoveNextParaBegin"); p2 = h.GetPos()
                        if p2[0] == p1[0] and p2[1] > p1[1]:   # 다음 문단 앞머리에 넣음(앞 문단 끝에 붙이면 앞의 고친 글과 한 변경으로 묶임)
                            for ln in lines:
                                if ln:
                                    act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", ln); act.Execute(pset)
                                h.HAction.Run("BreakPara")
                        else:
                            h.SetPos(*p1)
                            for ln in lines:
                                h.HAction.Run("BreakPara")
                                if ln:
                                    act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", ln); act.Execute(pset)
                        newl += [(ln, q["cell"], lk, "after", n) for ln in lines]
                    elif typ == "del":
                        p1 = h.GetPos(); h.HAction.Run("MoveSelNextParaBegin"); p2 = h.GetPos()
                        if h.SelectionMode and p2[0] == p1[0] and p2[1] > p1[1]:
                            h.HAction.Run("Delete")
                        else:
                            h.HAction.Run("Cancel"); out[k] = "last_para:%d" % n; continue
                    elif typ == "table_after":
                        nc = max([len(r_) for r_ in rows] or [0])
                        if not rows or not nc:
                            out[k] = "empty_table"; continue
                        h.HAction.Run("MoveParaEnd"); h.HAction.Run("BreakPara"); hwp.create_table(len(rows), nc, treat_as_char=True, header=True)
                        for ri, r_ in enumerate(rows):
                            for ci in range(nc):
                                if ri or ci:
                                    h.HAction.Run("TableRightCell")
                                for jj, ln in enumerate((r_[ci] if ci < len(r_) else "").split("\n")):
                                    if jj:
                                        h.HAction.Run("BreakPara")
                                    if ln:
                                        act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", ln); act.Execute(pset)
                        h.HAction.Run("Cancel"); tbls += 1
                    elif typ == "cells":
                        if not q["cell"]:
                            out[k] = "not_cell:%d" % n; continue
                        vals = [c_ for r_ in rows for c_ in r_]; ok = True
                        for vi, v in enumerate(vals):
                            if vi and not h.HAction.Run("TableRightCell"):   # 표 끝: 줄을 더해 이어 채움
                                ok = bool(h.HAction.Run("TableAppendRow")) and bool(h.HAction.Run("TableRightCell"))
                                if not ok:
                                    out[k] = "table_end:%d" % vi; break
                            if v == "":
                                continue
                            h.HAction.Run("MoveListBegin"); h.HAction.Run("MoveSelListEnd"); s2 = h.GetSelectedPos()
                            if h.SelectionMode and s2[0] and (s2[2], s2[3]) != (s2[5], s2[6]):
                                h.HAction.Run("Delete")
                            else:
                                h.HAction.Run("Cancel")
                            for jj, ln in enumerate(v.split("\n")):
                                if jj:
                                    h.HAction.Run("BreakPara")
                                if ln:
                                    act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", ln); act.Execute(pset)
                        h.HAction.Run("Cancel")
                        if not ok:
                            continue
                else:
                    P_ = doc.Paragraphs.Item(n + 1); rg = P_.Range; tx = rg.Text; a0 = rg.Start; e0 = rg.End - (len(tx) - len(tx.rstrip("\r\x07"))); npi = []
                    if typ == "p":
                        doc.Range(a0, e0).Text = "\r".join(lines); npi = [(n + jj, ln, "first" if jj == 0 else "p") for jj, ln in enumerate(lines)]
                    elif typ == "after":
                        doc.Range(e0, e0).InsertAfter("\r" + "\r".join(lines)); npi = [(n + 1 + jj, ln, "after") for jj, ln in enumerate(lines)]
                    elif typ == "del":
                        if rg.Tables.Count and not q["cell"] or rg.InlineShapes.Count:
                            out[k] = "object_para:%d" % n; continue
                        rg.Delete()
                    elif typ == "table_after":
                        nc = max([len(r_) for r_ in rows] or [0])
                        if not rows or not nc:
                            out[k] = "empty_table"; continue
                        tt = doc.Tables.Item(1) if doc.Tables.Count else None
                        doc.Range(e0, e0).InsertAfter("\r\r"); tb = doc.Tables.Add(doc.Paragraphs.Item(n + 2).Range, len(rows), nc)   # 넣은 빈 문단을 표로(원래 문단 끝 표시는 표 뒤에 남겨 거절해도 뒤 표와 붙지 않음)
                        for ri, r_ in enumerate(rows):
                            for ci in range(nc):
                                tb.Cell(ri + 1, ci + 1).Range.Text = (r_[ci] if ci < len(r_) else "").replace("\n", "\r")
                        doc.TrackRevisions = False   # 서식 입히기는 기록하지 않음(넣은 표 자체가 이미 삽입 기록)
                        tb.Borders.Enable = True
                        if tt is not None:   # 문서의 첫 표 모양을 따름(줄별 머리/본문 칸 글자·문단 모양)
                            try:
                                tb.Style = tt.Style
                            except Exception:
                                pass
                            for ri in range(len(rows)):
                                for ci in range(nc):
                                    try:
                                        sc = tt.Cell(min(ri, 1, tt.Rows.Count - 1) + 1, min(ci, tt.Columns.Count - 1) + 1)
                                        dc = tb.Cell(ri + 1, ci + 1); dc.Range.Font = sc.Range.Characters.Item(1).Font.Duplicate; dc.Range.ParagraphFormat = sc.Range.ParagraphFormat.Duplicate; dc.Shading.BackgroundPatternColor = sc.Shading.BackgroundPatternColor
                                    except Exception:
                                        pass
                        doc.TrackRevisions = True; tbls += 1
                    elif typ == "cells":
                        if not q["cell"]:
                            out[k] = "not_cell:%d" % n; continue
                        c0 = rg.Cells.Item(1); tb = rg.Tables.Item(1); ok = True
                        for vi, v in enumerate([c_ for r_ in rows for c_ in r_]):
                            if vi:
                                nx = c0.Next
                                if nx is None:
                                    tb.Rows.Add(); nx = c0.Next
                                if nx is None:
                                    out[k] = "table_end:%d" % vi; ok = False; break
                                c0 = nx
                            if v != "":
                                cr = c0.Range; cr.MoveEnd(1, -1); cr.Text = v.replace("\n", "\r")
                        if not ok:
                            continue
                    if npi:   # 새 문단 서식: like → 같은 종류(기호) 문단 → 뒤에 넣은 본문 줄은 앞 문단 서식, 첫 줄이 같은 종류면 그대로
                        doc.TrackRevisions = False
                        for pi, ln, mode in npi:
                            c = next((nm for nm, rx in CLS_RE if re.match(rx, ln)), "body")
                            ti = lk if lk is not None else (tmpl.get((c, q["cell"])) if c != "body" else (n if mode == "after" else None))
                            if mode == "first" and lk is None and c == next((nm for nm, rx in CLS_RE if re.match(rx, q["text"])), "body"):
                                ti = None
                            if ti is not None and ti in wdup and pi < doc.Paragraphs.Count:
                                try:
                                    P2 = doc.Paragraphs.Item(pi + 1); P2.Style = wdup[ti][0]; P2.Format = wdup[ti][1]; P2.Range.Font = wdup[ti][2]
                                except Exception:
                                    pass
                        doc.TrackRevisions = True
                out[k] = out[k] or "ok"
            for k, typ, op in late:   # 글 기준 편집은 번호 편집 뒤에(찾을 글은 그대로라 순서 무관)
                old = str(op.get(typ) or ""); new = str(op.get("new") or "").replace("\r\n", "\n").replace("\r", "\n")
                cnt = sum(q["text"].count(old) for q in paras if (q["cell"] or typ == "old")) if old else 0
                if cnt == 0:
                    out[k] = "not_found"; continue
                if cnt > 1 and not (typ == "old" and op.get("all")):
                    out[k] = "ambiguous:%d" % cnt; continue
                n0 = next((q["i"] for q in paras if old in q["text"]), None)   # 서식 맞추기용: 바뀐 글이 있던 문단
                if typ == "old" and n0 is not None and "\n" in new:
                    newl += [(ln, paras[n0]["cell"], None, "first" if jj == 0 else "p", n0) for jj, ln in enumerate(new.split("\n"))]
                if KIND == "hwp":
                    h.HAction.Run("MoveDocBegin"); done = 0
                    for _ in range(cnt if typ == "old" else 1):
                        h.HAction.GetDefault("RepeatFind", ps.HSet)
                        ps.FindString = old; ps.IgnoreMessage = 1; ps.Direction = h.FindDir("Forward"); ps.FindRegExp = 0; ps.MatchCase = 1
                        if not (bool(h.HAction.Execute("RepeatFind", ps.HSet)) and bool(h.SelectionMode)):
                            break
                        h.SetMessageBoxMode(MB)
                        if typ == "cell":
                            h.HAction.Run("Cancel")
                            if not h.HAction.Run("TableRightCell"):
                                break
                            h.HAction.Run("MoveListEnd")
                        else:
                            h.HAction.Run("Delete")
                        for jj, ln in enumerate(new.split("\n")):
                            if jj:
                                h.HAction.Run("BreakPara")
                            if ln:
                                act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", ln); act.Execute(pset)
                        done += 1
                    out[k] = "ok" if done else "not_found"
                else:
                    hits = []
                    for kk2, p_ in enumerate(doc.Paragraphs, 1):
                        prg = p_.Range; s0 = prg.Start; tx = prg.Text; jx = tx.find(old)
                        while jx >= 0:
                            if doc.Range(s0 + jx, s0 + jx + len(old)).Text == old:
                                hits.append((s0 + jx, s0 + jx + len(old)))
                            jx = tx.find(old, jx + 1)
                    hits = hits[: (len(hits) if typ == "old" and op.get("all") else 1)]
                    for s, e in reversed(hits):
                        if typ == "cell":
                            nx = doc.Range(s, e).Cells.Item(1).Next
                            if nx is not None:
                                r = nx.Range; r.MoveEnd(1, -1); r.InsertAfter(new.replace("\n", "\r"))
                        else:
                            doc.Range(s, e).Text = new.replace("\n", "\r")
                    out[k] = "ok" if hits else "not_found"
            if KIND == "hwp":
                h.HAction.Run("ViewOptionTrackChangeFinalMemo")
                if not (req.get("nofmt") and req.get("skey") is not None):   # 받는 대로 반영 중에는 저장을 다음 명령의 준비 저장에 맡김(끝의 서식 맞춤 batch가 저장)
                    h.SetMessageBoxMode(MB); hwp.save_as(WORK, "HWPX"); h.SetMessageBoxMode(MB)
                rs = []   # 새 문단마다 맞출 서식: ("w", 글, pp, st, cp) 틀 문단 서식 / ("d", 글, 종류, 칸, 줄, pp, st, cp) 문서에 없는 종류 → 위 단계 문단 모양을 복제
                for ln, cell, lk, mode, n in newl:
                    c = next((nm for nm, rx in CLS_RE if re.match(rx, ln)), "body")
                    ti = lk if lk is not None else (tmpl.get((c, cell)) if c != "body" else (n if mode == "after" else None))
                    if mode == "first" and lk is None and c == next((nm for nm, rx in CLS_RE if re.match(rx, paras[n]["text"])), "body"):
                        ti = None
                    if ti is None and lk is None and c in ("h3", "h4", "note", "cap") and (c, cell) not in tmpl and ln.strip():
                        base = tmpl.get(("h2", cell), tmpl.get(("h1", cell), n))
                        rs.append(("d", ln.strip(), c, cell, ln, paras[base]["pp"], paras[base]["st"], paras[base]["cp"] or paras[base]["cp0"]))
                    elif ti is not None and 0 <= ti < len(paras) and ln.strip():
                        rs.append(("w", ln.strip(), paras[ti]["pp"], paras[ti]["st"], paras[ti]["cp"] or paras[ti]["cp0"]))
                if req.get("nofmt"):   # 받는 대로 반영: 서식은 모아 두고 다시 열지 않음(끝의 batch 한 번이 몰아서 맞춤)
                    PEND = PEND + rs; PEND_T += tbls; rs = []; tb_ = 0
                else:
                    rs = PEND + rs; tb_ = PEND_T + tbls; PEND = []; PEND_T = 0
                capn = {}; capfix = 0; capleft = 0   # capnum: 캡션 번호 [그림 #]·[표 #]를 문서 순서대로 XML에서 바로(찾아 바꾸기 0번, 같은 다시 열기 1번)
                if rs or tb_ or req.get("capnum"):   # 서식 맞추기(XML): 새로 넣은 문단(넣은 표시가 든 문단)의 문단·글자 모양 번호를 틀 문단 것으로, 새 표는 문서의 기존 표 칸 모양으로 → 한 번 다시 열기
                    want = {}; hdr = None; derived = {}
                    for r_ in rs:
                        if r_[0] == "w":
                            want.setdefault(re.sub(r"^\[(그림|표)\s*(\d+|#)\]", r"[\1 #]", r_[1].strip()), []).append(r_[2:5]); continue   # 캡션 번호는 짝 찾기에서 뺌(끝 서식 맞춤과 같은 호출에서 [그림 #] → [그림 3])
                        _, key_, c, cell, ln, bpp, bst, cpq = r_
                        if (c, cell) not in derived:
                            # 내어쓰기 = 이 줄 앞머리(공백+기호+공백) 글자 폭(양식이 쓰는 방식), 캡션은 가운데·내어쓰기 0
                            derived[(c, cell)] = None
                            if hdr is None:
                                with zipfile.ZipFile(WORK) as z:
                                    hdr = z.read("Contents/header.xml").decode("utf8")
                            bm = re.search(r'<hh:paraPr id="%s"[ >].*?</hh:paraPr>' % bpp, hdr, flags=re.S)
                            hm = re.search(r'<hh:charPr id="%s" height="(\d+)"' % cpq, hdr); em = int(hm.group(1)) if hm else 1000
                            cm_ = re.search(r'<hh:paraProperties itemCnt="(\d+)"', hdr)
                            if bm and cm_ and "</hh:paraProperties>" in hdr:
                                nid = max(int(x) for x in re.findall(r'<hh:paraPr id="(\d+)"', hdr)) + 1
                                iv = 0 if c == "cap" else -sum(em if ord(ch) > 0x2000 else em // 2 for ch in re.match(r"\s*\S+\s*", ln).group(0))
                                blk = bm.group(0).replace('id="%s"' % bpp, 'id="%d"' % nid, 1)
                                if c == "cap":
                                    blk = re.sub(r'horizontal="\w+"', 'horizontal="CENTER"', blk, count=1)
                                pt_ = blk.split("<hp:default>")   # case 값은 HwpUnitChar, default 값은 그 두 배(양식 실측)
                                pt_ = [re.sub(r'<hc:intent value="-?\d+"', '<hc:intent value="%d"' % (iv * (2 if x_ else 1)), s_) for x_, s_ in enumerate(pt_)]
                                if c == "cap":
                                    pt_ = [re.sub(r'<hc:left value="-?\d+"', '<hc:left value="0"', s_) for s_ in pt_]
                                hdr = hdr.replace("</hh:paraProperties>", "<hp:default>".join(pt_) + "</hh:paraProperties>", 1).replace(cm_.group(0), '<hh:paraProperties itemCnt="%d"' % (int(cm_.group(1)) + 1), 1)
                                derived[(c, cell)] = (str(nid), bst, cpq)
                        if derived[(c, cell)]:
                            want.setdefault(re.sub(r"^\[(그림|표)\s*(\d+|#)\]", r"[\1 #]", key_.strip()), []).append(derived[(c, cell)])
                    with zipfile.ZipFile(WORK) as z:
                        secs = [(nm, z.read(nm).decode("utf8")) for nm in names]
                    changed = {"Contents/header.xml": hdr.encode("utf8")} if hdr is not None and any(derived.values()) else {}; fixed = 0
                    for nm, t in secs:
                        rep = []; rep_tc = []; stack = []; indel = False; intext = False
                        for m in re.finditer(r"<hp:(delete|insert)(Begin|End)\b[^>]*/>|<(/?)hp:(p|run|t)\b([^>]*?)(/?)>|([^<]+)|<[^>]+>", t):
                            if m.group(1):
                                if m.group(1) == "delete":
                                    indel = m.group(2) == "Begin"
                                elif stack:
                                    stack[-1]["ins"] = True
                                continue
                            if m.group(7) is not None:
                                if intext and stack and not indel:
                                    stack[-1]["tx"] += html.unescape(m.group(7)); stack[-1]["tn"].append((m.start(7), m.end(7)))
                                continue
                            tag = m.group(4); close = m.group(3) == "/"; selfc = m.group(6) == "/"
                            if tag == "p":
                                if not close and not selfc:
                                    stack.append({"tag": (m.start(), m.end()), "runs": [], "tx": "", "ins": False, "tn": []})
                                elif close and stack:
                                    P = stack.pop(); key = re.sub(r"^\[(그림|표)\s*(\d+|#)\]", r"[\1 #]", P["tx"].strip())
                                    cm_ = re.match(r"^\[(그림|표)\s*(\d+|#)\]", P["tx"].strip()) if req.get("capnum") else None
                                    if cm_:
                                        capn[cm_.group(1)] = capn.get(cm_.group(1), 0) + 1
                                        if cm_.group(2) == "#":
                                            for a_, b_ in P["tn"]:
                                                if re.search(r"\[(그림|표)\s*#\]", t[a_:b_]):
                                                    rep.append((a_, b_, re.sub(r"\[(그림|표)\s*#\]", "[%s %d]" % (cm_.group(1), capn[cm_.group(1)]), t[a_:b_], count=1))); capfix += 1; break
                                            else:
                                                capleft += 1   # 글 조각이 나뉘어 못 바꿈 → 서버가 찾아 바꾸기로
                                    if P["ins"] and want.get(key):
                                        pp_, st_, cp_ = want[key].pop(0)
                                        s_, e_ = P["tag"]; tg = t[s_:e_]
                                        if pp_:
                                            tg = re.sub(r'paraPrIDRef="\d+"', 'paraPrIDRef="%s"' % pp_, tg)
                                        if st_:
                                            tg = re.sub(r'styleIDRef="\d+"', 'styleIDRef="%s"' % st_, tg)
                                        rep.append((s_, e_, tg))
                                        for s_, e_ in P["runs"]:
                                            if cp_:
                                                rep.append((s_, e_, re.sub(r'charPrIDRef="\d+"', 'charPrIDRef="%s"' % cp_, t[s_:e_])))
                                        fixed += 1
                            elif tag == "run" and not close and stack:
                                stack[-1]["runs"].append((m.start(), m.end()))
                            elif tag == "t":
                                intext = not close and not selfc
                        if tb_:   # 새 표(넣은 표시 안에서 시작한 표)를 문서의 기존 표(2줄·2칸 이상 첫 표) 칸 모양으로
                            allt = [(m.start(), m.group(0)) for m in re.finditer(r"<hp:tbl\b[^>]*>", t)]
                            news = [s_ for s_, tg in allt if re.search(r'<hp:insertBegin Id="(\d+)"[^>]*/>(?:(?!<hp:insertEnd Id="\1").)*$', t[max(0, s_ - 400):s_], flags=re.S)]
                            olds = [(s_, tg) for s_, tg in allt if s_ not in news and int((re.search(r'rowCnt="(\d+)"', tg) or [0, 0])[1]) >= 2 and int((re.search(r'colCnt="(\d+)"', tg) or [0, 0])[1]) >= 2]
                            if news and olds:
                                ot = t[olds[0][0]: t.find("</hp:tbl>", olds[0][0])]; tc_ = {}
                                for cm in re.finditer(r"<hp:tc\b([^>]*)>(.*?)</hp:tc>", ot, flags=re.S):
                                    ad = re.search(r'<hp:cellAddr colAddr="(\d+)" rowAddr="(\d+)"', cm.group(2)); pq = re.search(r'paraPrIDRef="(\d+)"', cm.group(2)); rq = re.search(r'charPrIDRef="(\d+)"', cm.group(2)); bq = re.search(r'borderFillIDRef="(\d+)"', cm.group(1))
                                    if ad:
                                        tc_[(int(ad.group(2)), int(ad.group(1)))] = (bq.group(1) if bq else None, pq.group(1) if pq else None, rq.group(1) if rq else None)
                                orow = max([r_ for r_, c_ in tc_] or [0]); ocol = max([c_ for r_, c_ in tc_] or [0])
                                hp0 = t.rfind("<hp:p ", 0, olds[0][0]); hpp = re.search(r'paraPrIDRef="(\d+)"', t[hp0:t.find(">", hp0)]) if hp0 >= 0 else None
                                for s_ in news:
                                    e_ = t.find("</hp:tbl>", s_)
                                    if "<hp:tbl" in t[s_ + 5:e_]:
                                        continue   # 표 안의 표는 건드리지 않음
                                    hp1 = t.rfind("<hp:p ", 0, s_)   # 표를 품은 문단: 기존 표를 품은 문단 모양(앞 문단의 내어쓰기를 물려받지 않게)
                                    if hpp and hp1 >= 0:
                                        rep_tc.append((hp1, t.find(">", hp1) + 1, re.sub(r'paraPrIDRef="\d+"', 'paraPrIDRef="%s"' % hpp.group(1), t[hp1:t.find(">", hp1) + 1])))
                                    for cm in re.finditer(r"<hp:tc\b[^>]*>.*?</hp:tc>", t[s_:e_], flags=re.S):
                                        ad = re.search(r'<hp:cellAddr colAddr="(\d+)" rowAddr="(\d+)"', cm.group(0))
                                        if not ad:
                                            continue
                                        src = tc_.get((0, 0) if int(ad.group(2)) == 0 else (orow, ocol))   # 첫 줄 = 기존 표 왼쪽 위 칸(머리·이름 칸) 모양, 나머지 = 오른쪽 아래 칸(내용 칸) 모양
                                        if not src:
                                            continue
                                        cs, ce = s_ + cm.start(), s_ + cm.end(); seg = t[cs:ce]
                                        if src[0]:
                                            seg = re.sub(r'^(<hp:tc\b[^>]*?)borderFillIDRef="\d+"', r'\g<1>borderFillIDRef="%s"' % src[0], seg)
                                        if src[1]:
                                            seg = re.sub(r'paraPrIDRef="\d+"', 'paraPrIDRef="%s"' % src[1], seg)
                                        if src[2]:
                                            seg = re.sub(r'charPrIDRef="\d+"', 'charPrIDRef="%s"' % src[2], seg)
                                        rep_tc.append((cs, ce, seg))
                                    fixed += 1
                        rep = [r_ for r_ in rep if not any(a_ <= r_[0] < b_ for a_, b_, _ in rep_tc)] + rep_tc   # 새 표 칸 안의 문단 바꿈은 칸 바꿈에 맡김(겹침 방지)
                        if rep:
                            rep.sort()
                            for s_, e_, tg in reversed(rep):
                                t = t[:s_] + tg + t[e_:]
                            changed[nm] = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", t, flags=re.S).encode("utf8")
                    if changed:
                        pos = h.GetPos(); tmp = WORK + ".fmt.hwpx"
                        exec(REPACK, {"SRC": WORK, "CHANGED": changed, "OUT": tmp})
                        h.Clear(1); os.replace(tmp, WORK)
                        h.SetMessageBoxMode(MB); hwp.open(WORK); h.SetMessageBoxMode(MB); h.HAction.Run("ViewOptionTrackChangeFinalMemo")
                        try:
                            h.SetPos(pos[0], pos[1], pos[2])
                        except Exception:
                            pass
                    res["data"]["formatted"] = fixed; res["data"]["capnum"] = [capfix, capleft]; res["data"]["hwnd"] = int(h.XHwpWindows.Item(0).WindowHandle)
            else:
                doc.Save()
            res["data"].update({"count": sum(1 for o in out if o == "ok"), "errors": [{"op": k, "error": o} for k, o in enumerate(out) if o != "ok"]})
        elif cmd == "select_text":
            txt = req["text"]
            if KIND == "hwp":
                h.HAction.Run("ViewOptionTrackChangeFinal" if req.get("view", "final") == "final" else "ViewOptionTrackChangeFinalMemo"); h.HAction.Run("MoveDocBegin")
                h.HAction.GetDefault("RepeatFind", ps.HSet)
                ps.FindString = txt; ps.IgnoreMessage = 1; ps.Direction = h.FindDir("Forward"); ps.FindRegExp = 0; ps.MatchCase = 1
                found = bool(h.HAction.Execute("RepeatFind", ps.HSet)) and bool(h.SelectionMode); h.SetMessageBoxMode(MB)
                h.HAction.Run("ViewOptionTrackChangeFinalMemo")
            else:
                rg = doc.Content; found = bool(rg.Find.Execute(txt[:250], True, False, False, False, False, True, 0))
                if found:
                    doc.Range(rg.Start, rg.Start + len(txt)).Select()
            res["data"] = {"found": found}
        elif cmd == "insert_image":   # 그림 넣기: --after 글이 든 문단(또는 고른 자리의 문단) 뒤에 새 문단을 만들고 그림을 본문 폭 안으로. 변경 기록으로 남음
            # items=[{path, cands:[자리 글 후보…], width}]: 여러 장을 한 번에(준비 읽기 1번·저장 1번). 그림 문단은 글이 없어 자리 글 개수가 안 바뀌므로 처음 읽은 문단으로 후보를 고름
            items = req.get("items"); single = items is None
            if single:
                items = [{"path": req.get("path", ""), "cands": [str(req.get("after") or "")], "width": req.get("width")}]
            outs = []; ep = None; wsel = None; prof = [0.0, 0.0, 0.0, time.time()]   # 진단: 찾기·넣기·저장 초
            if req.get("skey") is not None:   # 받는 대로 반영 중 그림: 번호 옮기기 표(SH)에 앞 묶음이 늘린 수를 먼저 올리고, 넣은 그림마다 (그 자리 원래 번호, 1)
                if req.get("sreset"): SH = []; LASTB = None
                if LASTB is not None: SH = SH + [(LASTB[0], len(paras) - LASTB[1])]; LASTB = None
            if KIND == "hwp":
                h.HAction.Run("ViewOptionTrackChangeFinal")   # 최종본 보기 전환은 여러 장에 한 번(장마다 전환하면 문서 전체를 두 번씩 다시 배치해 1장 약 0.9초)
            from PIL import Image
            for it in items:
                ip = os.path.abspath(str(it.get("path", ""))); wmm = float(it.get("width") or 0); cands = [str(x) for x in (it.get("cands") or [""])]
                if not os.path.isfile(ip) or os.path.splitext(ip)[1].lower() not in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff"):
                    outs.append("not_image"); continue
                after = None; why = "not_found"
                for cd in cands:
                    if not cd:
                        if single and sel is not None:
                            after = ""; break
                        why = "no_anchor" if single else "blank_anchor"; continue
                    cnt = sum(q["text"].count(cd) for q in paras)
                    if cnt == 1:
                        after = cd; break
                    why = "ambiguous:%d" % cnt if cnt > 1 else "not_found"
                if after is None:
                    outs.append(why); continue
                hit = [q for q in paras if after and after in q["text"]]
                with Image.open(ip) as im:
                    pw, ph = im.size; dpi = float((im.info.get("dpi") or (96, 96))[0] or 96)
                wmm = max(20.0, min(wmm or pw * 25.4 / dpi, 150.0)); hmm = wmm * ph / pw
                if KIND == "word":
                    pr = doc.Paragraphs.Item(hit[0]["i"] + 1).Range if after else doc.Range(sel[1], sel[1]).Paragraphs.Item(1).Range
                    # 그림+문단 기호를 다음 문단 앞머리에 넣는다: 문단 끝에 넣으면 바로 앞의 고친 글과 한 변경으로 묶여 그림만 거절할 수 없음
                    nxt = pr.End < doc.Content.End - 1 and bool(doc.Range(pr.End, pr.End).Information(12)) == bool(pr.Information(12))
                    if nxt:
                        pos = pr.End; doc.Range(pos, pos).InsertBefore("\r"); shp = doc.InlineShapes.AddPicture(ip, False, True, doc.Range(pos, pos)); pos -= 1
                    else:
                        pos = pr.End - 1; doc.Range(pos, pos).InsertAfter("\r"); shp = doc.InlineShapes.AddPicture(ip, False, True, doc.Range(pos + 1, pos + 1))
                    shp.LockAspectRatio = -1
                    tw = doc.PageSetup.PageWidth - doc.PageSetup.LeftMargin - doc.PageSetup.RightMargin; shp.Width = min(wmm * 72 / 25.4, tw)
                    wsel = (pos, pos + 2); outs.append(round(shp.Width * 25.4 / 72, 1))
                else:
                    ok = True; t_ = time.time()
                    if after:
                        h.HAction.Run("MoveDocBegin"); h.HAction.GetDefault("RepeatFind", ps.HSet)
                        ps.FindString = after; ps.IgnoreMessage = 1; ps.Direction = h.FindDir("Forward"); ps.FindRegExp = 0; ps.MatchCase = 1
                        ok = bool(h.HAction.Execute("RepeatFind", ps.HSet)) and bool(h.SelectionMode); h.SetMessageBoxMode(MB); h.HAction.Run("Cancel")
                    else:
                        h.SetPos(sel[4], sel[5], sel[6])
                    if not ok:
                        outs.append("not_found"); continue
                    prof[0] += time.time() - t_; t_ = time.time()
                    h.HAction.Run("MoveParaEnd"); p1 = h.GetPos(); h.HAction.Run("MoveNextParaBegin"); p2 = h.GetPos()
                    if p2[0] == p1[0] and p2[1] > p1[1]:   # 다음 문단 앞머리에 그림+문단 나눔(앞 문단 끝에 넣으면 고친 글과 한 변경으로 묶임)
                        hwp.insert_picture(ip, treat_as_char=True, embedded=True, sizeoption=1, width=int(round(wmm)), height=int(round(hmm))); ep = h.GetPos(); h.HAction.Run("BreakPara")
                    else:   # 마지막 문단이거나 다음이 다른 목록(표 칸 등)
                        h.SetPos(*p1); h.HAction.Run("BreakPara")
                        hwp.insert_picture(ip, treat_as_char=True, embedded=True, sizeoption=1, width=int(round(wmm)), height=int(round(hmm))); ep = h.GetPos()
                    outs.append(int(round(wmm))); prof[1] += time.time() - t_
            if KIND == "hwp":
                h.HAction.Run("ViewOptionTrackChangeFinalMemo")
            done_ = [o for o in outs if not isinstance(o, str)]
            if req.get("skey") is not None:
                SH = SH + [(int(items[k_].get("key", 0)), 1) for k_ in range(len(outs)) if not isinstance(outs[k_], str)]
            if done_:
                if KIND == "word":
                    doc.Save(); rg = doc.Range(wsel[0], wsel[1]); rg.Select(); app.ActiveWindow.ScrollIntoView(rg, True)
                else:
                    t_ = time.time(); h.SetMessageBoxMode(MB); hwp.save_as(WORK, "HWPX"); h.SetMessageBoxMode(MB); prof[2] = time.time() - t_
                    h.SetPos(ep[0], ep[1], 0); h.SelectText(ep[1], 0, ep[1], ep[2])
                sel = None
            if single:
                if done_:
                    res["data"] = {"count": 1, "width_mm": done_[0]}
                else:
                    res = {"id": rid, "ok": False, "error": outs[0]}
            else:
                res["data"] = {"count": len(done_), "results": outs, "sh": SH, "prof": [round(x, 2) for x in prof[:3]] + [round(time.time() - prof[3], 2)]}
        elif cmd == "selection":
            if KIND == "hwp":
                sp = tuple(h.GetSelectedPos())
                has = bool(sp[0]) and h.SelectionMode != 0 and sp != auto   # 편집 뒤 보여 주려고 잡은 선택이 그대로면 사용자 선택이 아님
                if has and sp[5] == sp[2] + 1 and sp[6] == 0:   # 다음 줄 첫머리까지 끌면 문단 끝이 선택에 들어감 → 지우면 문단이 합쳐지므로 앞 문단 끝에서 멈춤
                    h.SetPos(sp[1], sp[2], sp[3]); h.HAction.Run("MoveParaEnd"); pe = h.GetPos()
                    sp = (sp[0], sp[1], sp[2], sp[3], sp[1], sp[2], pe[2]); h.SetPos(sp[1], sp[2], sp[3]); h.SelectText(sp[2], sp[3], sp[2], pe[2])
                txt = hwp.get_selected_text(keep_select=True) if has else ""
                sel = sp if has else None
            else:
                s, e = app.Selection.Start, app.Selection.End
                if (s, e) == auto:   # 편집 뒤 보여 주려고 잡은 선택이 그대로면 사용자 선택이 아님
                    e = s
                for k in range(4):   # 문단 끝까지 끌면 문단 기호(\r)·칸 끝(\x07)이 들어가 바꾸면 아래 문단·표 칸과 합쳐짐(_probe\probe_word_selpara.py) → 앞뒤 기호 제외
                    if e > s and doc.Range(e - 1, e).Text in ("\r", "\x07", "\n", "\x0b"):
                        e -= 1
                    if e > s and doc.Range(s, s + 1).Text in ("\r", "\x07", "\n", "\x0b"):
                        s += 1
                has = e > s; txt = ""
                if has:   # 고른 범위에 지운 글(변경 기록)이 섞이면 그 글은 빼고 넘김
                    rr = doc.Range(s, e).Revisions; dl = [(rr.Item(k).Range.Start, rr.Item(k).Range.End) for k in range(1, rr.Count + 1) if rr.Item(k).Type == 2]
                    txt = "".join(ch for j, ch in enumerate(doc.Range(s, e).Text) if not any(a <= s + j < b for a, b in dl))
                sel = (s, e) if has else None
            res["data"] = {"has": has, "text": txt}
        elif cmd == "replace_selection":
            new = req["new"]
            if sel is None:
                res = {"id": rid, "ok": False, "error": "no_selection"}
            elif KIND == "hwp":
                if "\n" in new or "\r" in new:
                    res = {"id": rid, "ok": False, "error": "newline"}
                elif sel[5] != sel[2]:
                    res = {"id": rid, "ok": False, "error": "multi_para"}   # 여러 문단을 한 글로 바꾸면 문단이 합쳐짐 → 문단마다 replace로
                else:
                    h.SetPos(sel[1], sel[2], sel[3]); h.SelectText(sel[2], sel[3], sel[5], sel[6])
                    now = h.GetSelectedPos()
                    if tuple(now) != tuple(sel):
                        h.HAction.Run("Cancel"); res = {"id": rid, "ok": False, "error": "reselect_failed"}
                    else:
                        h.HAction.Run("Delete")
                        act = h.CreateAction("InsertText"); pset = act.CreateSet(); act.GetDefault(pset); pset.SetItem("Text", new); act.Execute(pset)
                        ep = h.GetPos(); h.SetMessageBoxMode(MB); hwp.save_as(WORK, "HWPX"); h.SetMessageBoxMode(MB)
                        h.SetPos(sel[1], sel[2], sel[3]); h.SelectText(sel[2], sel[3], ep[1], ep[2])
                        sel = None; res["data"] = {"count": 1}
            else:
                doc.Range(sel[0], sel[1]).Text = new.replace("\n", "\r"); doc.Save()
                rg = doc.Range(sel[0], sel[0] + len(new) + (sel[1] - sel[0])); rg.Select(); app.ActiveWindow.ScrollIntoView(rg, True)
                sel = None; res["data"] = {"count": 1}
        if cmd in ("changes", "decide"):
            items = []
            if KIND == "hwp":
                for nm, t in sections:
                    inner = []   # 새로 넣은 표 안쪽 변경(칸 글)은 표 한 건에 딸린 것이라 목록에서 뺌
                    for m in re.finditer(r'<hp:(insert|delete)Begin Id="(\d+)"[^>]*/>', t):
                        if any(a_ <= m.start() < b_ for a_, b_ in inner):
                            continue
                        e = re.search(r'<hp:%sEnd Id="%s"[^>]*/>' % (m.group(1), m.group(2)), t[m.end():])
                        if not e:
                            continue
                        seg = t[m.end(): m.end() + e.start()]
                        if "<hp:tbl" in seg:
                            inner.append((m.end(), m.end() + e.start())); seg = re.sub(r"<hp:tbl\b.*?</hp:tbl>", "[표]", seg, flags=re.S)
                        after = t[m.end() + e.end(): m.end() + e.end() + 80]
                        pm = re.match(r'<hp:insertBegin Id="(\d+)"', after) if m.group(1) == "delete" else None
                        before_tbl = len(re.findall(r"<hp:tbl\b", t[:m.start()])) - t[:m.start()].count("</hp:tbl>")
                        label = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<hp:pic\b.*?</hp:pic>", "[그림]", seg, flags=re.S)))
                        if not label and 'paraend="1"' in e.group(0):
                            label = "[새 문단]" if m.group(1) == "insert" else "[문단 합침]"
                        items.append({"id": m.group(2), "kind": m.group(1)[:3], "text": label, "cell": before_tbl > 0, "pair": pm.group(1) if pm else None, "paraend": 'paraend="1"' in e.group(0), "sec": nm})
            else:
                for k, rv in enumerate(doc.Revisions, 1):   # 열거자로(Item(k)는 리비전이 쌓이면 매우 느림), 범위는 한 번만 받음
                    rty = rv.Type
                    if rty in (1, 2):
                        rr_ = rv.Range; tx = rr_.Text
                        if rr_.Tables.Count and "\x07" in tx:   # 넣은 표: 칸 끝 기호를 칸 나눔으로
                            tx = "[표] " + tx.replace("\r\x07", " | ").replace("\x07", "").replace("\r", " ").strip()
                        if rr_.InlineShapes.Count:   # 그림은 글에서 개체 문자 하나(\x01·/)로 나옴 → 표시용 이름으로
                            tx = "[그림]" + (tx[:-1] if tx[-1:] in ("\x01", "/") else tx).rstrip("\r")
                        items.append({"id": k, "kind": "ins" if rty == 1 else "del", "text": "[새 문단]" if tx == "\r" else tx.rstrip("\r") or tx, "cell": bool(rr_.Information(12)), "pair": None, "paraend": False, "s": rr_.Start, "e": rr_.End})
                for a in items:
                    if a["kind"] == "del":
                        for b in items:
                            if b["kind"] == "ins" and (b["s"] == a["e"] or b["e"] == a["s"]):
                                a["pair"] = b["id"]
            if cmd == "changes":
                res["data"] = {"items": [{k: v for k, v in it.items() if k not in ("sec", "s", "e")} for it in items]}
        if cmd == "decide":
            ids = [str(x) for x in req["ids"]]; action = req["action"]; done = []; skipped = []
            if KIND == "hwp":
                pos = h.GetPos(); changed = {}
                for nm, t in sections:
                    hit = False
                    for it in [it for it in items if it["sec"] == nm and it["id"] in ids]:
                        b = re.search(r'<hp:%sBegin Id="%s"[^>]*/>' % ("insert" if it["kind"] == "ins" else "delete", it["id"]), t)
                        e = re.search(r'<hp:%sEnd Id="%s"[^>]*/>' % ("insert" if it["kind"] == "ins" else "delete", it["id"]), t)
                        if not b or not e:
                            continue
                        drop = (it["kind"] == "ins") == (action == "reject")
                        seg = t[b.end():e.start()]
                        if drop:   # 버리는 쪽: 표·그림 개체는 통째로, 글자는 지움(그 밖의 태그 짜임은 둠)
                            seg = re.sub(r"(^|>)[^<]*", r"\1", re.sub(r"<hp:pic\b.*?</hp:pic>", "", re.sub(r"<hp:tbl\b.*?</hp:tbl>", "", seg, flags=re.S), flags=re.S))
                        elif "<hp:tbl" in seg:   # 표를 남김: 표 안쪽 칸 글의 넣은 표시도 함께 지움
                            seg = re.sub(r'<hp:insert(?:Begin|End)\b[^>]*/>', "", seg)
                        if it["paraend"] and drop:   # 문단 나눔을 버림 = 다음 문단을 이 문단에 붙임(_probe\probe_hwp_image.py)
                            mm = re.match(r"((?:</hp:t>)?(?:</hp:run>)?)(?:<hp:linesegarray>.*?</hp:linesegarray>)?</hp:p><hp:p\b[^>]*>", t[e.end():], flags=re.S)
                            if not mm:
                                skipped.append(it["id"]); continue
                            t = t[:b.start()] + seg + mm.group(1) + t[e.end() + mm.end():]
                        else:
                            t = t[:b.start()] + seg + t[e.end():]
                        done.append(it["id"]); hit = True
                    if hit:   # 글 길이가 바뀌면 줄 배치 캐시(linesegarray)가 낡아 한글이 그 뒤를 잘라 읽음(probe_decide_loss.py) → 그 구역에서 지우면 한글이 다시 계산
                        t = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", t, flags=re.S)
                        changed[nm] = t.encode("utf8")
                if changed:
                    tmp = WORK + ".decide.hwpx"
                    exec(REPACK, {"SRC": WORK, "CHANGED": changed, "OUT": tmp})
                    h.Clear(1); os.replace(tmp, WORK)
                    h.SetMessageBoxMode(MB); hwp.open(WORK); h.SetMessageBoxMode(MB)
                    h.HAction.Run("ViewOptionTrackChangeFinalMemo")
                    try:
                        h.SetPos(pos[0], pos[1], pos[2])
                    except Exception:
                        pass
                res["data"] = {"done": done, "skipped": skipped, "hwnd": int(h.XHwpWindows.Item(0).WindowHandle)}
            else:
                for k in sorted([int(x) for x in ids], reverse=True):
                    if 1 <= k <= doc.Revisions.Count:
                        rv = doc.Revisions.Item(k)
                        if action == "accept":
                            rv.Accept()
                        else:
                            rv.Reject()
                        done.append(k)
                doc.Save()
                res["data"] = {"done": done, "skipped": skipped, "hwnd": hwnd}
        elif cmd == "nav":
            if KIND == "hwp":
                moved = bool(h.HAction.Run("TrackChangeNext" if req.get("dir") == "next" else "TrackChangePrev"))
            else:
                r = app.Selection.NextRevision() if req.get("dir") == "next" else app.Selection.PreviousRevision()
                moved = r is not None
            res["data"] = {"moved": moved}
        elif cmd == "save":
            if KIND == "hwp":
                h.SetMessageBoxMode(MB); hwp.save_as(WORK, "HWPX"); h.SetMessageBoxMode(MB)
            else:
                doc.Save()
            res["data"] = {"saved": WORK}
        elif cmd in ("detach", "quit"):
            if KIND == "hwp":
                h.SetMessageBoxMode(MB); hwp.save_as(WORK, "HWPX")
                if cmd == "quit":
                    h.Clear(1); hwp.quit()
            else:
                doc.Save()
                if cmd == "quit":
                    doc.Close(0); app.Quit()
        elif cmd not in ("ping", "read", "find_count", "replace", "select_text", "selection", "replace_selection", "changes", "decide", "insert_image", "fill_cell", "batch"):
            res = {"id": rid, "ok": False, "error": "unknown_cmd:" + str(cmd)}
    except Exception as ex:
        res = {"id": rid, "ok": False, "error": "%s: %s" % (type(ex).__name__, str(ex)[:300])}
        sys.stderr.write(traceback.format_exc()); sys.stderr.flush()
    if res.get("ok") and cmd in ("replace", "replace_selection", "insert_image", "nav", "decide", "fill_cell", "batch"):   # 브리지가 만든 선택 기억(패널 카드를 눌러 고른 select_text는 사용자 선택으로 둠)
        try:
            auto = tuple(h.GetSelectedPos()) if KIND == "hwp" else (app.Selection.Start, app.Selection.End)
        except Exception:
            auto = None
    print(json.dumps(res, ensure_ascii=False), file=OUT, flush=True)
    if cmd in ("detach", "quit"):
        break
else:   # 입력이 끊김(부른 쪽이 비정상 종료): 숨김(시험) 인스턴스는 남기지 않는다. 보이는 창은 사용자가 보는 문서라 그대로 둔다(편집마다 저장됨).
    if not VIS:
        try:
            if KIND == "word":
                doc.Close(0); app.Quit()
            else:
                h.Clear(1); hwp.quit()
        except Exception:
            pass
