# 작업 사본 만들기(원본은 손대지 않음). 사용: python -X utf8 spider_workcopy.py 원본경로
# 마지막 줄 JSON: {"work": 사본, "kind": "word"|"hwp", "reused": bool} 또는 {"error": 이유}(종료코드 2·3·4)
# .docx → 같은 폴더 <이름>_수정안_YYYYMMDD.docx 복사. 이미 있으면 그대로 이어 쓴다(작업본 덮어쓰기 규칙).
# .hwpx·.hwp → spider_hwpnorm.py(60초 제한)로 hwpx 정규화 → header.xml trackchageConfig flags |= 1(변경 내용 기록 켬) → spider_repack.py로 다시 묶기pack_preserve
import sys, os, re, json, shutil, zipfile, datetime, subprocess
REPACK = compile(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spider_repack.py"), encoding="utf8").read(), "spider_repack.py", "exec")   # hwpx 다시 묶기(바뀐 항목만 새로 압축)
HERE = os.path.dirname(os.path.abspath(__file__))
src = os.path.abspath(sys.argv[1]); stem, ext = os.path.splitext(src); ext = ext.lower()
if ext not in (".docx", ".hwpx", ".hwp") or not os.path.isfile(src):
    print(json.dumps({"error": "열 수 없는 파일(.docx·.hwpx·.hwp만): " + src}, ensure_ascii=False)); sys.exit(2)
kind = "word" if ext == ".docx" else "hwp"
base = re.sub(r"_수정안_\d{8}$", "", stem)
work = base + "_수정안_" + datetime.date.today().strftime("%Y%m%d") + (".docx" if kind == "word" else ".hwpx")
if os.path.exists(work):
    print(json.dumps({"work": work, "kind": kind, "reused": True}, ensure_ascii=False)); sys.exit(0)
if kind == "word":
    shutil.copyfile(src, work)
else:
    mid = work + ".norm.hwpx"; pidf = work + ".pid"
    p = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(HERE, "spider_hwpnorm.py"), src, mid, pidf], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf8")
    try:
        so, se = p.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        p.kill(); so, se = "timeout", ""
        if os.path.exists(pidf):
            subprocess.run(["taskkill", "/PID", open(pidf).read().strip(), "/T", "/F"], capture_output=True)
    if os.path.exists(pidf):
        os.remove(pidf)
    if "ok" not in so.split() or not os.path.exists(mid):
        if os.path.exists(mid):
            os.remove(mid)
        print(json.dumps({"error": "한글 변환 실패(" + (so.strip() or se.strip()[-200:]) + "). 암호 문서면 한글에서 암호를 풀고 hwpx로 저장한 뒤 다시"}, ensure_ascii=False)); sys.exit(3)
    with zipfile.ZipFile(mid) as z:
        hdr = z.read("Contents/header.xml").decode("utf8")
    m = re.search(r'<hh:trackchageConfig flags="(\d+)"', hdr)
    if not m:
        os.remove(mid); print(json.dumps({"error": "header.xml에 trackchageConfig가 없음"}, ensure_ascii=False)); sys.exit(4)
    new = hdr[:m.start(1)] + str(int(m.group(1)) | 1) + hdr[m.end(1):]
    exec(REPACK, {"SRC": mid, "CHANGED": {"Contents/header.xml": new.encode("utf8")}, "OUT": work})
    os.remove(mid)
print(json.dumps({"work": work, "kind": kind, "reused": False}, ensure_ascii=False))
