# 시험 3: 서버 API·보안·사건 기록·확인 모드·가짜 claude·문서 창 닫힘. 한글 문서(숨김)로 시험한다.
import urllib.parse, urllib.error, sys, os, json, subprocess, shutil, socket, secrets, time, urllib.request, urllib.error
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); WS = os.path.dirname(SK)
T = os.path.join(WS, "_test", "t3"); shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
src = os.path.join(T, "sample.hwpx"); shutil.copyfile(os.path.join(WS, "_test", "fixtures", "sample.hwpx"), src)
work = json.loads(subprocess.run([sys.executable, "-X", "utf8", os.path.join(SK, "scripts", "spider_workcopy.py"), src], capture_output=True, text=True, encoding="utf8").stdout.strip().splitlines()[-1])["work"]
RUN = os.path.join(T, "run"); os.makedirs(RUN)
s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close(); KEY = secrets.token_hex(16)
json.dump({"port": PORT, "key": KEY, "work": work, "kind": "hwp"}, open(os.path.join(RUN, "server.json"), "w", encoding="utf8"))
env = dict(os.environ, SPIDER_KEY=KEY, SPIDER_HIDDEN="1", SPIDER_CLAUDE="node", SPIDER_CLAUDE_PRE=os.path.join(SK, "tests", "fake_claude.js"))
FL = os.path.join(T, "fake_log.jsonl")
if os.path.exists(FL):
    os.remove(FL)
env["FAKE_LOG"] = FL
srv = subprocess.Popen(["node", os.path.join(SK, "scripts", "spider_server.js"), RUN, str(PORT), "hwp", work], env=env)
B = "http://127.0.0.1:%d" % PORT
st = {}
for k in range(120):
    try:
        st = json.loads(urllib.request.urlopen(urllib.request.Request(B + "/_api/state", headers={"X-Spider-Key": KEY}), timeout=2).read())
        if st.get("ready"):
            break
    except Exception:
        pass
    time.sleep(0.5)
assert st.get("ready"), st
codes = []
for hdr in [{}, {"X-Spider-Key": "wrong"}, {"X-Spider-Key": KEY, "Origin": "http://evil.example"}]:
    try:
        urllib.request.urlopen(urllib.request.Request(B + "/_api/doc", data=b'{"cmd":"read"}', method="POST", headers=dict(hdr, **{"Content-Type": "application/json"})), timeout=5); codes.append(200)
    except urllib.error.HTTPError as e:
        codes.append(e.code)
assert codes == [403, 403, 403], codes
DO = [sys.executable, "-X", "utf8", os.path.join(SK, "scripts", "spider_do.py"), "--run", RUN]
r = subprocess.run(DO + ["read"], capture_output=True, text=True, encoding="utf8", timeout=60)
assert r.returncode == 0 and "첫 문단의 원래 글입니다." in r.stdout and "[표" in r.stdout, r.stdout
r = subprocess.run(DO + ["replace", "--old", "원래 글", "--new", "채팅이 고친 글"], capture_output=True, text=True, encoding="utf8", timeout=60)
assert r.returncode == 0 and '"count": 1' in r.stdout, r.stdout
r = subprocess.run(DO + ["replace", "--stdin"], input=json.dumps({"old": "끝 문단", "new": "따옴표 \"포함\" 글"}, ensure_ascii=False), capture_output=True, text=True, encoding="utf8", timeout=60)
assert r.returncode == 0, r.stdout
post = urllib.request.Request(B + "/_api/mode", data=b'{"confirm":true}', method="POST", headers={"X-Spider-Key": KEY, "Content-Type": "application/json"}); urllib.request.urlopen(post, timeout=5)
r = subprocess.run(DO + ["replace", "--old", "둘째 문단은", "--new", "둘째 문단도"], capture_output=True, text=True, encoding="utf8", timeout=60)
assert '"proposed": "p1"' in r.stdout, r.stdout
r = subprocess.run(DO + ["read"], capture_output=True, text=True, encoding="utf8", timeout=60)
assert "둘째 문단은" in r.stdout, "확인 모드인데 바로 반영됨"
urllib.request.urlopen(urllib.request.Request(B + "/_api/proposal", data=b'{"pid":"p1","action":"apply"}', method="POST", headers={"X-Spider-Key": KEY, "Content-Type": "application/json"}), timeout=60)
r = subprocess.run(DO + ["read"], capture_output=True, text=True, encoding="utf8", timeout=60)
assert "둘째 문단도" in r.stdout, r.stdout
urllib.request.urlopen(urllib.request.Request(B + "/_api/ask", data=json.dumps({"text": "요약해줘"}, ensure_ascii=False).encode("utf8"), method="POST", headers={"X-Spider-Key": KEY, "Content-Type": "application/json"}), timeout=5)
time.sleep(3)
evs = [json.loads(x) for x in open(os.path.join(RUN, "events.jsonl"), encoding="utf8")]
types = [e["type"] for e in evs]
for need in ["doc", "edit", "changes", "proposal", "proposal_done", "user", "busy", "step", "reply"]:
    assert need in types, (need, types)
assert [e for e in evs if e["type"] == "step"][0]["label"] == "문서 스캔 완료"
assert types.index("changes") < types.index("edit"), ("문서가 열리자마자 변경 목록을 보내야 함(이어 열기)", types[:6])
assert json.load(open(os.path.join(RUN, "session.json")))["session_id"] == "fake-session-1"
# 첨부(2026-12-17): 정해진 형식만, 이름의 폴더 부분은 버림, 지시에 첨부 경로·최근 대화가 붙고 --resume은 안 씀, 사용량이 usage.jsonl에
up = urllib.request.urlopen(urllib.request.Request(B + "/_api/upload", data="참고 문장입니다".encode("utf8"), method="POST", headers={"X-Spider-Key": KEY, "X-File-Name": urllib.parse.quote("..\\..\\참고.txt")}), timeout=5)
upr = json.loads(up.read()); assert upr["ok"] and upr["name"] == "참고.txt", upr
assert os.path.isfile(os.path.join(RUN, "attach", upr["file"]))
try:
    urllib.request.urlopen(urllib.request.Request(B + "/_api/upload", data=b"MZ", method="POST", headers={"X-Spider-Key": KEY, "X-File-Name": "x.exe"}), timeout=5); assert False, "exe가 올라감"
except urllib.error.HTTPError as e:
    assert e.code == 400
try:
    urllib.request.urlopen(urllib.request.Request(B + "/_api/upload", data=b"a", method="POST", headers={"X-File-Name": "a.txt"}), timeout=5); assert False, "열쇠 없이 올라감"
except urllib.error.HTTPError as e:
    assert e.code in (401, 403)
urllib.request.urlopen(urllib.request.Request(B + "/_api/ask", data=json.dumps({"text": "이 양식대로", "files": [upr["file"], "..\\server.json"]}, ensure_ascii=False).encode("utf8"), method="POST", headers={"X-Spider-Key": KEY, "Content-Type": "application/json"}), timeout=5)
time.sleep(3)
logs = [json.loads(x) for x in open(FL, encoding="utf8")]
assert all("--resume" not in g["argv"] for g in logs), "resume이 남음"
assert "--setting-sources" in logs[-1]["argv"] and "--tools" in logs[-1]["argv"], logs[-1]["argv"]
last = logs[-1]["input"]
assert "[첨부 파일]" in last and os.path.join(RUN, "attach", upr["file"]) in last and "server.json" not in last, last
assert "[최근 대화" in last and "요약해줘" in last, last
u = [json.loads(x) for x in open(os.path.join(RUN, "usage.jsonl"), encoding="utf8")]
assert u[-1]["input"] == 5010 and u[-1]["output"] == 30, u[-1]
assert [e for e in (json.loads(x) for x in open(os.path.join(RUN, "events.jsonl"), encoding="utf8")) if e["type"] == "user"][-1]["files"] == ["참고.txt"]
# 회귀(2026-12-17 최종 확인): 멈춘 뒤(작업 없음) 남은 패널 Claude 명령이 문서를 고치던 문제 → 거부
st = json.loads(urllib.request.urlopen(urllib.request.Request(B + "/_api/doc", data=json.dumps({"cmd": "replace", "old": "끝", "new": "x", "from": "panel"}).encode(), method="POST", headers={"X-Spider-Key": KEY, "Content-Type": "application/json"}), timeout=30).read())
assert st.get("error") == "stopped", st
print("t3 첨부·토큰 설정 통과")
doc = json.load(open(os.path.join(RUN, "doc.json")))
subprocess.run(["taskkill", "/PID", str(doc["pid"]), "/F"], capture_output=True)
urllib.request.urlopen(urllib.request.Request(B + "/_api/closed", data=b"{}", method="POST", headers={"X-Spider-Key": KEY, "Content-Type": "application/json"}), timeout=5)
time.sleep(1)
assert "doc_closed" in [json.loads(x)["type"] for x in open(os.path.join(RUN, "events.jsonl"), encoding="utf8")]
urllib.request.urlopen(urllib.request.Request(B + "/_api/shutdown", data=b"{}", method="POST", headers={"X-Spider-Key": KEY, "Content-Type": "application/json"}), timeout=5)
srv.wait(timeout=20)
print("t3 모두 통과")
