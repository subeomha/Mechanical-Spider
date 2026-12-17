# 시험 4: spider_dock.py. 가짜 문서 창(800×600)·가짜 패널 창을 띄우고 ① 패널이 문서 오른쪽에 같은 높이로 붙는지 ② 문서 이동을 따라가는지 ③ 문서 최소화 때 패널도 최소화 ④ 문서 창 닫으면 dock이 끝나는지.
import sys, os, subprocess, time, ctypes, ctypes.wintypes
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
u = ctypes.windll.user32; r = ctypes.wintypes.RECT(); q = ctypes.wintypes.RECT()
TK = "import tkinter as t; w = t.Tk(); w.title('%s'); w.geometry('%s'); w.mainloop()"
doc = subprocess.Popen([sys.executable, "-c", TK % ("spider-test-doc", "800x600+100+100")])
pan = subprocess.Popen([sys.executable, "-c", TK % ("spider-test-panel · run", "300x300+1200+100")])
dk = None
try:
    hd = 0; hp = 0
    for k in range(40):
        hd = u.FindWindowW(None, "spider-test-doc"); hp = u.FindWindowW(None, "spider-test-panel · run")
        if hd and hp:
            break
        time.sleep(0.25)
    assert hd and hp
    dk = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(SK, "scripts", "spider_dock.py"), "spider-test-panel", str(hd), "0", "x"])
    time.sleep(1.5)
    u.GetWindowRect(hd, ctypes.byref(r)); u.GetWindowRect(hp, ctypes.byref(q))
    assert abs(q.left - r.right) <= 2 and q.top == r.top and (q.bottom - q.top) == (r.bottom - r.top), ((r.left, r.top, r.right, r.bottom), (q.left, q.top, q.right, q.bottom))
    u.SetWindowPos(hd, 0, 150, 160, r.right - r.left, r.bottom - r.top, 0x0014); time.sleep(1)
    u.GetWindowRect(hd, ctypes.byref(r)); u.GetWindowRect(hp, ctypes.byref(q))
    assert abs(q.left - r.right) <= 2 and q.top == r.top, "이동 따라가기"
    u.ShowWindow(hd, 6); time.sleep(1)
    assert u.IsIconic(hp), "최소화 따라가기"
    u.ShowWindow(hd, 9); time.sleep(1)
    assert not u.IsIconic(hp), "복원 따라가기"
    doc.kill(); time.sleep(1.5)
    assert dk.poll() is not None, "문서 창 닫힌 뒤 dock 종료"
    print("t4 통과")
finally:   # 실패해도 가짜 창·dock이 남지 않게(남으면 출력 관을 붙잡아 시험이 멈춘다)
    for pr in (doc, pan, dk):
        if pr is not None and pr.poll() is None:
            pr.kill()
