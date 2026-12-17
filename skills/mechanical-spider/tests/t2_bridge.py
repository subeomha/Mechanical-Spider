# 시험 2: 브리지 명령 전부. 사용: python -X utf8 tests\t2_bridge.py word|hwp
import xml.etree.ElementTree as ET, zipfile
import sys, os, json, subprocess, shutil, re, datetime, time
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); WS = os.path.dirname(SK)
KIND = sys.argv[1]; ext = ".docx" if KIND == "word" else ".hwpx"
T = os.path.join(WS, "_test", "t2_" + KIND); shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
src = os.path.join(T, "sample" + ext); shutil.copyfile(os.path.join(WS, "_test", "fixtures", "sample" + ext), src)
wc_ = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SK, "scripts", "spider_workcopy.py"), src], capture_output=True, text=True, encoding="utf8", timeout=120)
work = json.loads(wc_.stdout.strip().splitlines()[-1])["work"]
p = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(SK, "scripts", "spider_bridge.py"), KIND, work, "hidden"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf8")
ready = json.loads(p.stdout.readline()); assert ready.get("ready") and ready["pid"] > 0 and ready["hwnd"] > 0, ready
n = 0
log = []
steps = [
    ({"cmd": "read"}, "read0"),
    ({"cmd": "find_count", "old": "원래 글"}, "count1"),
    ({"cmd": "replace", "old": "원래 글", "new": "AI가 고친 글"}, "rep1"),
    ({"cmd": "read"}, "read1"),
    ({"cmd": "replace", "old": "원래 글", "new": "x"}, "rep_deleted"),
    ({"cmd": "replace", "old": "문단", "new": "x"}, "rep_amb"),
    ({"cmd": "replace", "old": "칸 안의 글", "new": "칸을 고친 글"}, "rep_cell"),
    ({"cmd": "replace", "old": ("가나다라마바사아자차카타파하 " * 20).strip(), "new": "긴 문단을 줄였습니다."}, "rep_long"),
    ({"cmd": "changes"}, "ch1"),
]
res = {}
for req, tag in steps:
    n += 1; req["id"] = n
    p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush()
    res[tag] = json.loads(p.stdout.readline()); print(tag, json.dumps(res[tag], ensure_ascii=False)[:160], flush=True)
texts0 = [q["text"] for q in res["read0"]["data"]["paras"]]
assert any("첫 문단의 원래 글입니다." in t for t in texts0), texts0
assert any(q["cell"] and "칸 안의 글" in q["text"] for q in res["read0"]["data"]["paras"]), "표 칸 읽기"
assert res["count1"]["data"]["count"] == 1
assert res["rep1"]["ok"] and res["rep1"]["data"]["count"] == 1
t1 = " ".join(q["text"] for q in res["read1"]["data"]["paras"])
assert "AI가 고친 글" in t1 and "원래 글" not in t1, t1
assert res["rep_deleted"]["ok"] is False and res["rep_deleted"]["error"] == "not_found", "지운 글을 다시 찾으면 안 됨"
assert res["rep_amb"]["ok"] is False and res["rep_amb"]["error"].startswith("ambiguous:"), res["rep_amb"]
assert res["rep_cell"]["ok"] and res["rep_long"]["ok"]
items = res["ch1"]["data"]["items"]
dels = [i for i in items if i["kind"] == "del"]; inss = [i for i in items if i["kind"] == "ins"]
assert len(dels) == 3 and len(inss) == 3 and all(d["pair"] for d in dels), items
cell_del = [d for d in dels if d["text"] == "칸 안의 글"][0]
first_del = [d for d in dels if d["text"] == "원래 글"][0]
steps2 = [
    ({"cmd": "decide", "ids": [cell_del["id"], cell_del["pair"]], "action": "reject"}, "rej_cell"),
    ({"cmd": "changes"}, "ch2"),
    ({"cmd": "decide", "ids": [first_del["id"], first_del["pair"]], "action": "accept"}, "acc_first"),
    ({"cmd": "read"}, "read2"),
    ({"cmd": "changes"}, "ch3"),
    ({"cmd": "select_text", "text": "끝 문단"}, "sel_set"),
    ({"cmd": "selection"}, "sel"),
    ({"cmd": "replace_selection", "new": "마지막 문단"}, "rep_sel"),
    ({"cmd": "selection"}, "sel_after_edit"),
    ({"cmd": "nav", "dir": "next"}, "nav"),
    ({"cmd": "read"}, "read3"),
]
for req, tag in steps2:
    n += 1; req["id"] = n
    p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush()
    res[tag] = json.loads(p.stdout.readline()); print(tag, json.dumps(res[tag], ensure_ascii=False)[:160], flush=True)
assert res["rej_cell"]["ok"] and len(res["ch2"]["data"]["items"]) == 4, res["ch2"]
if KIND == "hwp":
    assert res["rej_cell"]["data"]["hwnd"] == ready["hwnd"], "다시 열어도 창 핸들 유지"
t2 = " ".join(q["text"] for q in res["read2"]["data"]["paras"])
assert "칸 안의 글" in t2 and "칸을 고친 글" not in t2 and "AI가 고친 글" in t2, t2
assert len(res["ch3"]["data"]["items"]) == 2, res["ch3"]
assert res["sel_set"]["data"]["found"] and res["sel"]["data"]["has"] and "끝 문단" in res["sel"]["data"]["text"], res["sel"]
assert res["rep_sel"]["ok"], res["rep_sel"]
t3 = " ".join(q["text"] for q in res["read3"]["data"]["paras"])
assert "마지막 문단입니다." in t3 and "끝 문단" not in t3, t3
# 회귀(2026-12-17 최종 확인): 바꾼 뒤 보여 주려고 브리지가 잡은 선택을 패널이 사용자 선택으로 읽어 "선택한 글: 지운 글+넣은 글" 칩이 붙던 문제
assert res["sel_after_edit"]["ok"] and not res["sel_after_edit"]["data"]["has"], res["sel_after_edit"]
print("auto_sel 통과", flush=True)
# 회귀(2026-12-17): 여러 줄짜리 긴 문단 변경을 수락하면 낡은 줄 배치 정보 때문에 한글이 그 뒤 문단·표를 잘라 읽던 문제
n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "changes"}) + "\n"); p.stdin.flush(); ch4 = json.loads(p.stdout.readline())
n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "decide", "ids": [i["id"] for i in ch4["data"]["items"]], "action": "accept"}) + "\n"); p.stdin.flush(); acc = json.loads(p.stdout.readline())
n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "read"}) + "\n"); p.stdin.flush(); r4 = json.loads(p.stdout.readline())
assert acc["ok"] and len(r4["data"]["paras"]) == len(res["read3"]["data"]["paras"]), ("수락 뒤 문단 수가 줄면 안 됨", len(r4["data"]["paras"]), len(res["read3"]["data"]["paras"]))
t4 = " ".join(q["text"] for q in r4["data"]["paras"])
assert "긴 문단을 줄였습니다." in t4 and "마지막 문단입니다." in t4 and "칸 안의 글" in t4, t4
print("acc_all 통과", flush=True)
# 회귀(2026-12-17): 문단 끝까지 끌어 고른 선택을 바꾸면 문단 기호까지 지워져 아래 문단·표 칸과 합쳐지던 문제
if KIND == "word":
    import win32com.client
    d = win32com.client.GetObject(work); pr = d.Paragraphs(1).Range; d.Application.Selection.SetRange(pr.Start + 1, pr.End)
    n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "selection"}) + "\n"); p.stdin.flush(); sl = json.loads(p.stdout.readline())
    assert sl["data"]["has"] and not sl["data"]["text"].endswith(("\r", "\x07")), sl
    n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "replace_selection", "new": "선택 바꿈."}, ensure_ascii=False) + "\n"); p.stdin.flush(); rs = json.loads(p.stdout.readline())
    n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "read"}) + "\n"); p.stdin.flush(); r5 = json.loads(p.stdout.readline())
    assert rs["ok"] and len(r5["data"]["paras"]) == len(r4["data"]["paras"]), ("선택 바꾸기 뒤 문단 수 유지", len(r5["data"]["paras"]), len(r4["data"]["paras"]))
    print("sel_paraend 통과", flush=True)
    d = pr = None   # 시험이 잡은 COM 참조를 놓아야 Word가 바로 끝남
# 그림 넣기(2026-12-17): 고른 문단 뒤 새 문단에 그림 → 변경 목록에 [그림] → 거절하면 문단 수 원래대로 → 다시 넣고 수락하면 한 문단 늘고 변경 0
from PIL import Image
img = os.path.join(T, "그림.png"); Image.new("RGB", (400, 250), (200, 210, 230)).save(img)
r0 = len((r5 if KIND == "word" else r4)["data"]["paras"]); seq = []
for req in [{"cmd": "insert_image", "path": os.path.join(T, "없음.txt"), "after": "마지막 문단입니다"}, {"cmd": "insert_image", "path": img, "after": "마지막 문단입니다", "width": 50}, {"cmd": "read"}, {"cmd": "changes"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); seq.append(json.loads(p.stdout.readline()))
assert seq[0]["error"] == "not_image" and seq[1]["ok"] and len(seq[2]["data"]["paras"]) == r0 + 1, seq[:3]
pic = [i["id"] for i in seq[3]["data"]["items"] if i["text"].startswith("[그림]") or i["text"] == "[새 문단]"]
assert pic and any(i["text"].startswith("[그림]") for i in seq[3]["data"]["items"]), seq[3]
for req in [{"cmd": "decide", "ids": pic, "action": "reject"}, {"cmd": "read"}, {"cmd": "insert_image", "path": img, "after": "마지막 문단입니다"}, {"cmd": "changes"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); seq.append(json.loads(p.stdout.readline()))
assert seq[4]["ok"] and not seq[4]["data"]["skipped"] and len(seq[5]["data"]["paras"]) == r0, ("그림 거절 뒤 문단 수", seq[4], len(seq[5]["data"]["paras"]), r0)
for req in [{"cmd": "decide", "ids": [i["id"] for i in seq[7]["data"]["items"]], "action": "accept"}, {"cmd": "read"}, {"cmd": "changes"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); seq.append(json.loads(p.stdout.readline()))
assert seq[8]["ok"] and len(seq[9]["data"]["paras"]) == r0 + 1 and not seq[10]["data"]["items"], ("그림 수락", seq[8], len(seq[9]["data"]["paras"]), seq[10])
print("insert_image 통과", flush=True)
# 회귀(2026-12-17 실제 화면): 문단 끝을 고친 바로 뒤에 그림을 넣으면 문단 나눔이 고친 글과 한 변경으로 묶여, 그림만 거절해도 빈 문단이 남던 문제
seq = []
for req in [{"cmd": "replace", "old": "마지막 문단입니다.", "new": "마지막 문단임."}, {"cmd": "insert_image", "path": img, "after": "마지막 문단임"}, {"cmd": "changes"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); seq.append(json.loads(p.stdout.readline()))
pic = [i["id"] for i in seq[2]["data"]["items"] if i["text"].startswith("[그림]") or i["text"] == "[새 문단]"]
txt = [i for i in seq[2]["data"]["items"] if i["text"].startswith("마지막 문단임")]
assert seq[0]["ok"] and seq[1]["ok"] and pic and txt and not any(i["paraend"] for i in txt), ("그림 나눔이 고친 글에 묶임", seq[2])
for req in [{"cmd": "decide", "ids": pic, "action": "reject"}, {"cmd": "read"}, {"cmd": "changes"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); seq.append(json.loads(p.stdout.readline()))
assert seq[3]["ok"] and len(seq[4]["data"]["paras"]) == r0 + 1, ("그림만 거절 뒤 문단 수", len(seq[4]["data"]["paras"]), r0 + 1)
assert any(i["text"].startswith("마지막 문단임") for i in seq[5]["data"]["items"]) and not any(i["text"].startswith("[그림]") for i in seq[5]["data"]["items"]), seq[5]
print("img_after_edit 통과", flush=True)
if KIND == "hwp":
    n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "replace", "old": "마지막", "new": "줄\n바꿈"}, ensure_ascii=False) + "\n"); p.stdin.flush()
    assert json.loads(p.stdout.readline())["ok"], "한글 줄바꿈 = 새 문단(2026-12-17 허용)"
    n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "read"}) + "\n"); p.stdin.flush()
    assert len(json.loads(p.stdout.readline())["data"]["paras"]) == r0 + 2, "줄바꿈 뒤 문단 하나 늘어남"
    print("multiline 통과", flush=True)
# 묶음 편집(2026-12-17): 앞 변경을 모두 수락 → batch 1번(문단 바꾸기 여러 줄·뒤에 넣기·지우기·새 표·칸 채우기) → 결과 → 전부 거절하면 원래 글
bq = []
for req in [{"cmd": "changes"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); bq.append(json.loads(p.stdout.readline()))
for req in [{"cmd": "decide", "ids": [i["id"] for i in bq[0]["data"]["items"]], "action": "accept"}, {"cmd": "read"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); bq.append(json.loads(p.stdout.readline()))
P0 = bq[2]["data"]["paras"]; T0 = [q["text"] for q in P0]
body = [q["i"] for q in P0 if not q["cell"] and not q["obj"] and q["text"].strip()]
cell = next(q["i"] for q in P0 if q["cell"] and q["text"].strip())
ops = [{"p": body[0], "new": "□ 묶음 첫 줄\n ㅇ 묶음 둘째 줄"}, {"after": body[1], "new": "   - 뒤에 넣은 줄"}, {"del": body[-1]},
       {"table_after": body[1], "rows": [["구분", "전", "후"], ["속도", "느림", "빠름"]]}, {"cells": cell, "rows": [["칸 묶음 글"]]}]
t0 = time.time()
for req in [{"cmd": "batch", "ops": ops}, {"cmd": "read"}, {"cmd": "changes"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); bq.append(json.loads(p.stdout.readline()))
assert bq[3]["ok"] and not bq[3]["data"]["errors"], bq[3]
T1 = [q["text"] for q in bq[4]["data"]["paras"]]
for w in ["□ 묶음 첫 줄", " ㅇ 묶음 둘째 줄", "   - 뒤에 넣은 줄", "구분", "빠름", "칸 묶음 글"]:
    assert w in T1, ("batch 결과에 없음", w, T1)
assert T0[body[-1]] not in T1, "지운 문단이 남음"
for req in [{"cmd": "decide", "ids": [i["id"] for i in bq[5]["data"]["items"]], "action": "reject"}, {"cmd": "read"}]:
    n += 1; req["id"] = n; p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush(); bq.append(json.loads(p.stdout.readline()))
assert [q["text"] for q in bq[7]["data"]["paras"]] == T0, ("batch 전부 거절 뒤 원래와 다름", [q["text"] for q in bq[7]["data"]["paras"]], T0)
print("batch 통과 %.1f초" % (time.time() - t0), flush=True)
n += 1; p.stdin.write(json.dumps({"id": n, "cmd": "quit"}) + "\n"); p.stdin.flush()
json.loads(p.stdout.readline()); p.wait(timeout=30)
for k in range(20):   # 프로그램 종료는 몇 초 걸릴 수 있음
    alive = subprocess.run(["tasklist", "/FI", "PID eq %d" % ready["pid"]], capture_output=True, text=True, encoding="cp949", errors="replace").stdout
    if str(ready["pid"]) not in alive:
        break
    time.sleep(0.5)
assert str(ready["pid"]) not in alive, "우리가 띄운 프로그램이 남음"
if KIND == "hwp":
    with zipfile.ZipFile(work) as z_:   # hwpx 구조 점검: 압축 손상 없음, mimetype 맨 앞·무압축, XML 모두 읽힘
        assert z_.testzip() is None and z_.namelist()[0] == "mimetype" and z_.getinfo("mimetype").compress_type == 0, z_.namelist()[:3]
        [ET.fromstring(z_.read(n_)) for n_ in z_.namelist() if n_.endswith(".xml")]
print("t2", KIND, "모두 통과")
