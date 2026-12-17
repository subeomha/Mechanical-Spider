# 시험 1: 작업 사본. docx 복사 / hwpx·hwp → hwpx 사본에 기록 비트(flags 홀수) / 원본 바이트 그대로 / 두 번째 실행은 재사용 / 우리가 띄운 한글이 남지 않음.
import xml.etree.ElementTree as ET
import sys, os, json, subprocess, zipfile, re, hashlib, shutil, datetime
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.dirname(SK)
FX = os.path.join(WS, "_test", "fixtures"); T = os.path.join(WS, "_test", "t1")
shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
today = datetime.date.today().strftime("%Y%m%d")
hwp_before = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Hwp.exe"], capture_output=True, text=True, encoding="cp949", errors="replace").stdout.count("Hwp.exe")
for name in ["sample.docx", "sample.hwpx", "sample.hwp"]:
    src = os.path.join(T, name); shutil.copyfile(os.path.join(FX, name), src)
    before = hashlib.sha256(open(src, "rb").read()).hexdigest()
    cmd = [sys.executable, "-X", "utf8", os.path.join(SK, "scripts", "spider_workcopy.py"), src]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf8", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    o = json.loads(r.stdout.strip().splitlines()[-1])
    kind = "word" if name.endswith(".docx") else "hwp"
    exp = os.path.join(T, "sample_수정안_" + today + (".docx" if kind == "word" else ".hwpx"))
    assert os.path.normcase(o["work"]) == os.path.normcase(exp), o
    assert o["kind"] == kind and o["reused"] is False, o
    assert hashlib.sha256(open(src, "rb").read()).hexdigest() == before, "원본이 바뀜: " + name
    if kind == "hwp":
        with zipfile.ZipFile(o["work"]) as z:
            hdr = z.read("Contents/header.xml").decode("utf8")
        fl = re.findall(r'<hh:trackchageConfig flags="(\d+)"', hdr)
        assert fl and int(fl[0]) & 1 == 1, fl
        with zipfile.ZipFile(o["work"]) as z_:   # hwpx 구조 점검: 압축 손상 없음, mimetype 맨 앞·무압축, XML 모두 읽힘
            assert z_.testzip() is None and z_.namelist()[0] == "mimetype" and z_.getinfo("mimetype").compress_type == 0, z_.namelist()[:3]
            [ET.fromstring(z_.read(n_)) for n_ in z_.namelist() if n_.endswith(".xml")]
    r2 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf8", timeout=120)
    assert json.loads(r2.stdout.strip().splitlines()[-1])["reused"] is True, r2.stdout
    os.remove(o["work"])
    print("통과", name, flush=True)
bad = os.path.join(T, "x.txt"); open(bad, "w").write("x")
r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SK, "scripts", "spider_workcopy.py"), bad], capture_output=True, text=True, encoding="utf8")
assert r.returncode == 2 and "error" in r.stdout, r.stdout
hwp_after = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Hwp.exe"], capture_output=True, text=True, encoding="cp949", errors="replace").stdout.count("Hwp.exe")
assert hwp_after == hwp_before, ("남은 한글", hwp_before, hwp_after)
print("t1 모두 통과")
