# 한글 문서를 우리 한글(숨김)로 열어 hwpx로 다시 저장한다(.hwp 변환 겸 정규화). 시작하자마자 우리 한글의 PID를 PIDFILE에 쓴다(시간 초과 때 그 PID만 종료).
# 사용: python -X utf8 spider_hwpnorm.py 원본 출력.hwpx PIDFILE   → 성공하면 표준 출력에 ok
import sys, os, ctypes, ctypes.wintypes
from pyhwpx import Hwp
src, out, pidfile = sys.argv[1], sys.argv[2], sys.argv[3]
hwp = Hwp(new=True, visible=False)
h = hwp.hwp
pid = ctypes.wintypes.DWORD()
ctypes.windll.user32.GetWindowThreadProcessId(h.XHwpWindows.Item(0).WindowHandle, ctypes.byref(pid))
open(pidfile, "w").write(str(pid.value))
try:
    h.SetMessageBoxMode(0x00011011)
    ok = hwp.open(src)
    h.SetMessageBoxMode(0x00011011)
    ok2 = hwp.save_as(out, "HWPX") if ok else False
    print("ok" if ok and ok2 and os.path.exists(out) else "fail", flush=True)
finally:
    try:
        hwp.clear(1)
    except Exception:
        pass
    hwp.quit()
