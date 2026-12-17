# Mechanical-Spider 열기. 사용: python -X utf8 spider_open.py "문서 경로"
# 작업 사본 → RUN 폴더 → 서버(문서 브리지 포함) → 문서 준비 대기 → Edge 앱 패널 → 창 붙이기. 마지막 줄 JSON {run, url, work}
import re, sys, os, json, socket, secrets, subprocess, time, datetime, shutil, glob, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); SK = os.path.dirname(HERE)
WS = os.environ.get("SPIDER_WS") or os.path.dirname(os.path.realpath(SK))
sys.stdout.reconfigure(encoding="utf-8")
src = os.path.abspath(sys.argv[1])
r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "spider_workcopy.py"), src], capture_output=True, text=True, encoding="utf8", timeout=150)
o = json.loads(r.stdout.strip().splitlines()[-1])
if "error" in o:
    print(json.dumps(o, ensure_ascii=False)); sys.exit(1)
work, kind = o["work"], o["kind"]
attach = 0
for sj in sorted(glob.glob(os.path.join(WS, "runs", "*", "server.json")), reverse=True):
    c = json.load(open(sj, encoding="utf8"))
    if os.path.normcase(c.get("work", "")) == os.path.normcase(work):
        try:
            st = json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/_api/state" % c["port"], headers={"X-Spider-Key": c["key"]}), timeout=2).read())
            if st.get("ready"):
                print(json.dumps({"run": os.path.dirname(sj), "url": "http://127.0.0.1:%d/" % c["port"], "work": work, "note": "이미 열려 있음"}, ensure_ascii=False)); sys.exit(0)
        except Exception:
            pass
        dj = os.path.join(os.path.dirname(sj), "doc.json")
        if not attach and os.path.exists(dj):
            dp = int(json.load(open(dj, encoding="utf8")).get("pid") or 0)
            im = subprocess.run(["tasklist", "/FI", "PID eq %d" % dp, "/FO", "CSV", "/NH"], capture_output=True, text=True, encoding="mbcs", errors="replace").stdout.lower()
            if dp and ('"hwp.exe"' in im if kind == "hwp" else '"winword.exe"' in im):
                attach = dp
run = os.path.join(WS, "runs", datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + re.sub(r"[^0-9A-Za-z가-힣._-]+", "_", os.path.splitext(os.path.basename(work))[0])[:40].strip("._"))   # 공백·괄호·따옴표는 _로(폴더 이름 끝 공백은 Windows가 지워 경로가 어긋남)
os.makedirs(run)
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); key = secrets.token_hex(16)
env = dict(os.environ, SPIDER_KEY=key, SPIDER_CLAUDE=shutil.which("claude") or os.path.expanduser(r"~\.local\bin\claude.exe"))
if attach:
    env["SPIDER_ATTACH"] = str(attach)
node = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
DET = 0x00000008 | 0x00000200
srv = subprocess.Popen([node, os.path.join(HERE, "spider_server.js"), run, str(port), kind, work], env=env, creationflags=DET, stdout=subprocess.DEVNULL, stderr=open(os.path.join(run, "server.log"), "w"))
json.dump({"port": port, "key": key, "pid": srv.pid, "work": work, "kind": kind}, open(os.path.join(run, "server.json"), "w", encoding="utf8"))
st = {}
for k in range(90):
    try:
        st = json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/_api/state" % port, headers={"X-Spider-Key": key}), timeout=2).read())
        if st.get("ready"):
            break
    except Exception:
        pass
    time.sleep(0.5)
if not st.get("ready"):
    subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)
    print(json.dumps({"error": "문서를 45초 안에 열지 못했습니다(run\\bridge.log 확인)", "run": run}, ensure_ascii=False)); sys.exit(1)
doc = json.load(open(os.path.join(run, "doc.json"), encoding="utf8"))
title = "Mechanical-Spider · " + os.path.basename(run)
url = "http://127.0.0.1:%d/" % port
edge = [x for x in [shutil.which("msedge"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"] if x and os.path.exists(x)][0]
prof = os.path.join(WS, "_edge_profile")
subprocess.Popen([edge, "--app=" + url, "--window-size=400,800", "--user-data-dir=" + prof, "--no-first-run", "--no-default-browser-check"], creationflags=DET)
# 패널 붙이기(spider_dock.py)는 서버가 문서 창이 열릴 때마다 띄운다(다시 열기 뒤에도 새 창을 따라가도록)
print(json.dumps(dict({"run": run, "url": url, "work": work}, **({"note": "열려 있던 문서 창(PID %d)에 패널만 다시 붙임" % attach} if attach else {})), ensure_ascii=False))
