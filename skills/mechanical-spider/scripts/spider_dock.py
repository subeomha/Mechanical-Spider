# 패널 창을 문서 창 오른쪽에 붙여 둔다(0.25초마다). 사용: python -X utf8 spider_dock.py 패널제목앞부분 문서HWND 서버포트 키
# 문서 창 최대화 → 풀어서 오른쪽에 패널 자리(폭 W)를 만든다. 최소화 → 패널도 최소화. 문서 창 닫힘 → /_api/closed 후 끝. 패널 닫힘(찾은 뒤 사라짐) → /_api/shutdown 후 끝.
import sys, time, json, ctypes, ctypes.wintypes, urllib.request
title, doc, port, key = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
u = ctypes.windll.user32; W = 400
r = ctypes.wintypes.RECT(); mi = (ctypes.c_long * 10)(); mi[0] = 40
buf = ctypes.create_unicode_buffer(512)
panel = 0; seen_panel = False; last = None; shrunk = False; hidden = False; note = None
for tick in range(10 ** 9):
    if not u.IsWindow(doc):
        note = "closed"; break
    if not panel or not u.IsWindow(panel):
        if seen_panel:
            note = "shutdown"; break
        panel = 0; h = 0
        for k in range(5000):
            h = u.FindWindowExW(None, h, None, None)
            if not h:
                break
            u.GetWindowTextW(h, buf, 512)
            if buf.value.startswith(title) and u.IsWindowVisible(h):
                panel = h; seen_panel = True; break
        if not panel:
            if tick > 240:
                break
            time.sleep(0.25); continue
    if u.IsIconic(doc):
        if not hidden:
            u.ShowWindow(panel, 6); hidden = True
        time.sleep(0.25); continue
    if hidden:
        u.ShowWindow(panel, 4); hidden = False; last = None
    if u.IsZoomed(doc):
        u.ShowWindow(doc, 9); shrunk = False
    u.GetWindowRect(doc, ctypes.byref(r))
    u.GetMonitorInfoW(u.MonitorFromWindow(doc, 2), mi)
    wr = mi[7]
    if r.right + W > wr and not shrunk:
        u.SetWindowPos(doc, 0, r.left, r.top, max(600, wr - W - r.left), r.bottom - r.top, 0x0014)
        shrunk = True; u.GetWindowRect(doc, ctypes.byref(r))
    pos = (min(r.right, wr - W), r.top, W, r.bottom - r.top)
    if pos != last:
        u.SetWindowPos(panel, 0, pos[0], pos[1], pos[2], pos[3], 0x0014); last = pos
    time.sleep(0.25)
if note and port:
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/_api/%s" % (port, note), data=b"{}", method="POST", headers={"X-Spider-Key": key, "Content-Type": "application/json"}), timeout=5)
    except Exception:
        pass
