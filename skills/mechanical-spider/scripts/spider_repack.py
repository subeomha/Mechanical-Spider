# -*- coding: utf-8 -*-
# hwpx 다시 묶기: 바뀌지 않은 항목은 바이트 그대로 복사하고, 바뀐 항목만 새로 압축한다.
# 한글은 바뀌지 않은 항목까지 다시 압축한 파일을 거부하는 일이 있어, 원래 기록(머리·압축 자료)을 그대로 옮긴다.
# 쓰는 법(같은 프로세스): ns = {"SRC": 원본, "CHANGED": {항목 이름: bytes}, "OUT": 출력}; exec(REPACK_CODE, ns)
# 명령줄 점검: python spider_repack.py 원본.hwpx 출력.hwpx  → 아무것도 바꾸지 않고 다시 묶어 원본과 같은지 출력
import io, struct, zlib, zipfile, sys
if "SRC" not in globals():
    SRC, OUT, CHANGED = sys.argv[1], sys.argv[2], {}
raw = open(SRC, "rb").read()
zf = zipfile.ZipFile(io.BytesIO(raw))
cd0 = zf.start_dir
offs = sorted(zi.header_offset for zi in zf.infolist()) + [cd0]
nxt = {offs[k]: offs[k + 1] for k in range(len(offs) - 1)}
out, cent, seen, p, n_ent = bytearray(), bytearray(), set(), cd0, 0
while raw[p:p + 4] == b"PK\x01\x02":
    nl, el, cl = struct.unpack("<HHH", raw[p + 28:p + 34])
    rec = bytearray(raw[p:p + 46 + nl + el + cl])
    flg = struct.unpack("<H", rec[8:10])[0]
    name = bytes(rec[46:46 + nl]).decode("utf8" if flg & 0x800 else "cp437")
    loc = struct.unpack("<I", rec[42:46])[0]
    seen.add(name); n_ent += 1
    if name not in CHANGED:   # 그대로 복사(머리·자료·데이터 서술자까지), 중앙 기록은 위치만 고침
        rec[42:46] = struct.pack("<I", len(out))
        out += raw[loc:nxt[loc]]; cent += rec
    else:
        data = CHANGED[name]; meth = 0 if name == "mimetype" else 8
        if meth:
            co = zlib.compressobj(6, zlib.DEFLATED, -15); comp = co.compress(data) + co.flush()
        else:
            comp = data
        nb = name.encode("utf8"); f2 = 0x800 if any(c > 127 for c in nb) else 0
        tm, dt = struct.unpack("<HH", rec[12:16]); crc = zlib.crc32(data) & 0xFFFFFFFF
        cent += struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 20, 20, f2, meth, tm, dt, crc, len(comp), len(data), len(nb), 0, 0, 0, 0, 0, len(out)) + nb
        out += struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, f2, meth, tm, dt, crc, len(comp), len(data), len(nb), 0) + nb + comp
    p += 46 + nl + el + cl
for name, data in CHANGED.items():   # 새 항목(원본에 없던 것)
    if name in seen:
        continue
    co = zlib.compressobj(6, zlib.DEFLATED, -15); comp = co.compress(data) + co.flush()
    nb = name.encode("utf8"); f2 = 0x800 if any(c > 127 for c in nb) else 0; crc = zlib.crc32(data) & 0xFFFFFFFF
    cent += struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 20, 20, f2, 8, 0, 0x21, crc, len(comp), len(data), len(nb), 0, 0, 0, 0, 0, len(out)) + nb
    out += struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, f2, 8, 0, 0x21, crc, len(comp), len(data), len(nb), 0) + nb + comp
    n_ent += 1
c0 = len(out)
out += cent + struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, n_ent, n_ent, len(cent), c0, 0)
open(OUT, "wb").write(bytes(out))
if globals().get("__name__") == "__main__":
    print("원본과 같음" if bytes(out) == raw else "원본과 다름(압축 파일 끝 주석 등)", len(raw), len(out))
