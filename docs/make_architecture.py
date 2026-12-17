# -*- coding: utf-8 -*-
# Mechanical-Spider README 아키텍처 그림.
# 양식: 가로 7.1 in, 0~100 등비율 좌표, 글자 3단(9.0 / 8.0 / 7.2 pt), 회색 머리띠 + 원 번호, 점선 구획, 구획 사이 꺾쇠,
# 연한 면 상자, 직각 꺾은 화살, 실제 화면 썸네일(screen_document.png, screen_panel.png), 저장 전 글자 겹침 검사.
# 사용: python -X utf8 make_architecture.py [출력.png]
import os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import patches
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "architecture.png")
plt.rcParams.update({"font.family": ["Arial", "Malgun Gothic"], "axes.unicode_minus": False})

T_HEAD, T_BODY, T_SMALL = 9.0, 8.0, 7.2
INK, INK2, EDGE, DASH, BG, BAND, CHEV, RED = "#1F1F1F", "#595959", "#404040", "#808080", "#F2F2F2", "#D9D9D9", "#A6A6A6", "#C00000"
NAVY_L, OCHRE_L, PURPLE_L, LINE = "#DCE6F2", "#F6ECD2", "#E4DDEC", "#7F7F7F"
W, H = 100.0, 66.0
fig = plt.figure(figsize=(7.1, 7.1 * H / W))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.set_aspect("equal"); ax.axis("off")

# ── 구역: 머리띠 + 범위 줄 + 점선 구획 + 꺾쇠 ──
COLS = [(1.5, 23.0), (27.0, 49.5), (53.5, 75.0), (79.0, 98.5)]
HEADS = ["① 문서 열기", "② 지시", "③ 동시 작성", "④ 반영·검토"]
SCOPE = ["원본은 그대로, 사본에 기록", "패널에 글과 첨부", "구간마다 일꾼 Claude", "변경 내용 기록으로 표시"]
TOP, BOT = 64.5, 19.0
for (x0, x1), name, sc in zip(COLS, HEADS, SCOPE):
    ax.add_patch(patches.Rectangle((x0, TOP - 4.0), x1 - x0, 4.0, fc=BAND, ec="none", zorder=1))
    ax.text((x0 + x1) / 2, TOP - 2.0, name, fontsize=T_HEAD, fontweight="bold", color=INK, ha="center", va="center", zorder=3)
    ax.text((x0 + x1) / 2, TOP - 5.9, sc, fontsize=T_SMALL, color=INK2, ha="center", va="center", zorder=3)
    ax.add_patch(patches.FancyBboxPatch((x0, BOT), x1 - x0, TOP - 7.6 - BOT, boxstyle="round,pad=0,rounding_size=0.8",
                                        fc="none", ec=DASH, lw=1.1, ls=(0, (4, 3)), zorder=1))
for (_, a1), (b0, _) in zip(COLS[:-1], COLS[1:]):
    cx, cy = (a1 + b0) / 2, 55.0   # 화살이 지나지 않는 높이
    ax.add_patch(patches.Polygon([(cx - 0.9, cy + 2.2), (cx + 0.9, cy), (cx - 0.9, cy - 2.2)], closed=False, fill=False, ec=CHEV, lw=2.0, zorder=2))

BOXES = {}
# 상자: (이름, x0, y0, x1, y1, 면색, 굵은 첫 줄, 나머지 줄)
SPEC = [   # 같은 줄(위·가운데·아래)의 상자는 높이와 줄 수를 맞춘다
    ("orig", 3.0, 47.5, 21.5, 55.0, "white", "원본 문서", ".hwp · .hwpx · .docx"),
    ("split", 55.0, 47.5, 73.5, 55.0, OCHRE_L, "구간 나누기", "무거운 구간 먼저 시작"),
    ("copy", 3.0, 35.5, 21.5, 44.0, NAVY_L, "작업 사본", "이름_수정안_날짜\n변경 내용 기록 켬"),
    ("final", 80.5, 35.5, 97.0, 44.0, PURPLE_L, "마무리 한 번", "새 문단 서식 맞춤\n캡션 번호 매기기"),
    ("open", 3.0, 21.5, 21.5, 30.5, NAVY_L, "한글·Word 새 창", "오른쪽에 패널 붙임\n창을 옮기면 따라감"),
    ("wide", 28.5, 21.5, 48.0, 30.5, OCHRE_L, "넓게 쓰기 지시", "채워 줘, 다듬어 줘\n서버가 직접 나눠 씀"),
    ("apply", 55.0, 21.5, 73.5, 30.5, OCHRE_L, "블록이 끝나는 대로 반영", "글 · 표 · 표 칸 · 그림\n그림은 블록 직후에 넣음"),
    ("decide", 80.5, 21.5, 97.0, 30.5, "white", "수락·거절", "패널 변경 목록\n한글·Word 검토 메뉴"),
]
for key, x0, y0, x1, y1, fc, head, rest in SPEC:
    ax.add_patch(patches.FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle="round,pad=0,rounding_size=0.6", fc=fc, ec=EDGE, lw=0.8, zorder=2))
    nl = rest.count("\n") + 1
    yc = (y0 + y1) / 2 + nl * 0.95
    ax.text((x0 + x1) / 2, yc, head, fontsize=T_BODY, fontweight="bold", color=INK, ha="center", va="center", zorder=3)
    ax.text((x0 + x1) / 2, yc - 1.25 - nl * 0.95, rest, fontsize=T_SMALL, color=INK2, ha="center", va="center", linespacing=1.25, zorder=3)
    BOXES[key] = (x0, y0, x1, y1)

# 일꾼 Claude: 앞 카드 + 뒤 두 장(보이는 가장자리만 그려 글자와 겹치지 않게)
FX0, FY0, FX1, FY1 = 56.0, 35.5, 72.0, 44.0
for dx, fc in [(1.8, "#EDEDED"), (0.9, "#F6ECD2")]:
    ax.add_patch(patches.Polygon([(FX0 + dx, FY1), (FX0 + dx, FY1 + dx), (FX1 + dx, FY1 + dx), (FX1 + dx, FY0 + dx), (FX1, FY0 + dx), (FX1, FY1)],
                                 closed=True, fc=fc, ec=LINE, lw=0.8, joinstyle="round", zorder=2))
ax.add_patch(patches.FancyBboxPatch((FX0, FY0), FX1 - FX0, FY1 - FY0, boxstyle="round,pad=0,rounding_size=0.6", fc="white", ec=EDGE, lw=0.8, zorder=2.2))
ax.text((FX0 + FX1) / 2, (FY0 + FY1) / 2 + 1.9, "일꾼 Claude × N", fontsize=T_BODY, fontweight="bold", color=INK, ha="center", va="center", zorder=3)
ax.text((FX0 + FX1) / 2, (FY0 + FY1) / 2 - 1.25, "동시에 작성\n참고 자료 캐시 공유", fontsize=T_SMALL, color=INK2, ha="center", va="center", linespacing=1.25, zorder=3)
BOXES["work"] = (FX0, FY0, FX1 + 1.8, FY1 + 1.8)

# ── 실제 화면 썸네일 ──
pan = Image.open(os.path.join(HERE, "screen_panel.png")); doc = Image.open(os.path.join(HERE, "screen_document.png"))
ph = 20.0; pw = ph * pan.width / pan.height
dw = 15.5; dh = dw * doc.height / doc.width
DX0, DY0 = (80.5 + 97.0 - dw) / 2, 47.6
PX0, PY0 = 28.8, 34.6
ax.imshow(pan, extent=(PX0, PX0 + pw, PY0, PY0 + ph), zorder=2, interpolation="lanczos")
ax.add_patch(patches.Rectangle((PX0, PY0), pw, ph, fill=False, ec=LINE, lw=0.8, zorder=3))
ax.text(PX0 + pw + 0.9, 52.2, "패널", fontsize=T_BODY, fontweight="bold", color=INK, ha="left", va="center", zorder=3)
ax.text(PX0 + pw + 0.9, DY0 - 1.6, "지시 입력\n파일 첨부\n변경 목록", fontsize=T_SMALL, color=INK2, ha="left", va="center", linespacing=1.35, zorder=3)   # ④ 설명 줄과 같은 높이
ax.text(PX0 + pw + 0.9, 38.5, "짧은 수정은\n패널의\nClaude가\n처리", fontsize=T_SMALL, color=INK2, ha="left", va="center", linespacing=1.25, zorder=3)   # 가운데 줄 상자 설명과 같은 높이
ax.imshow(doc, extent=(DX0, DX0 + dw, DY0, DY0 + dh), zorder=2, interpolation="lanczos")
ax.add_patch(patches.Rectangle((DX0, DY0), dw, dh, fill=False, ec=LINE, lw=0.8, zorder=3))
ax.text(DX0 + dw / 2, DY0 - 1.6, "지운 글 빨강, 넣은 글 초록", fontsize=T_SMALL, color=INK2, ha="center", va="center", zorder=3)
BOXES["pan"] = (PX0, PY0, PX0 + pw, PY0 + ph); BOXES["doc"] = (DX0, DY0, DX0 + dw, DY0 + dh)

# ── 직각 꺾은 화살(끝점은 도형 좌표에서) ──
ARW = dict(arrowstyle="-|>", color=EDGE, lw=1.0, mutation_scale=9, shrinkA=0, shrinkB=0)
CX = {k: (v[0] + v[2]) / 2 for k, v in BOXES.items()}   # 상자 가운데 x
PATHS = [
    [(CX["orig"], BOXES["orig"][1]), (CX["copy"], BOXES["copy"][3])],
    [(CX["copy"], BOXES["copy"][1]), (CX["open"], BOXES["open"][3])],
    [(BOXES["open"][2], 26.0), (25.0, 26.0), (25.0, 44.5), (PX0, 44.5)],
    [(BOXES["wide"][2], 26.0), (51.5, 26.0), (51.5, 51.25), (BOXES["split"][0], 51.25)],
    [(CX["split"], BOXES["split"][1]), (CX["split"], BOXES["work"][3])],
    [(CX["split"], BOXES["work"][1]), (CX["apply"], BOXES["apply"][3])],
    [(BOXES["apply"][2], 26.0), (77.0, 26.0), (77.0, DY0 + dh / 2), (DX0, DY0 + dh / 2)],
    [(CX["final"], BOXES["final"][1]), (CX["decide"], BOXES["decide"][3])],
]
for pts in PATHS:
    for a, b in zip(pts[:-2], pts[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=EDGE, lw=1.0, solid_capstyle="butt", zorder=1.5)
    an = ax.annotate("", xy=pts[-1], xytext=pts[-2], arrowprops=ARW, zorder=1.6); an.set_gid("꺾은 화살")

# ── 아래 띠: 구성 프로그램 ──
ax.add_patch(patches.FancyBboxPatch((1.5, 1.5), 97.0, 13.0, boxstyle="round,pad=0,rounding_size=0.8", fc=BG, ec=LINE, lw=0.8, zorder=0))
ax.text(3.0, 12.4, "구성 프로그램", fontsize=T_BODY, fontweight="bold", color=INK, ha="left", va="center", zorder=3)
ax.text(19.5, 12.4, "모두 이 컴퓨터 안에서 실행, 서버는 127.0.0.1과 창마다 새 비밀 키로만 받음", fontsize=T_SMALL, color=INK2, ha="left", va="center", zorder=3)
LANE = [("패널", "Edge 앱 창\npanel.js"), ("spider_server.js", "Node 서버\nclaude -p 실행"), ("spider_bridge.py", "COM 브리지\nspider_repack.py"), ("한글 · Word", "작업 사본\n변경 내용 기록")]
LX = [(3.0, 23.0), (28.0, 48.0), (53.0, 73.0), (78.0, 97.0)]
for (x0, x1), (head, rest) in zip(LX, LANE):
    ax.add_patch(patches.FancyBboxPatch((x0, 2.8), x1 - x0, 7.4, boxstyle="round,pad=0,rounding_size=0.6", fc="white", ec=EDGE, lw=0.8, zorder=2))
    ax.text((x0 + x1) / 2, 8.3, head, fontsize=T_BODY, fontweight="bold", color=INK, ha="center", va="center", zorder=3)
    ax.text((x0 + x1) / 2, 5.0, rest, fontsize=T_SMALL, color=INK2, ha="center", va="center", linespacing=1.2, zorder=3)
for (_, a1), (b0, _) in zip(LX[:-1], LX[1:]):
    ax.annotate("", xy=(b0, 6.5), xytext=(a1, 6.5), arrowprops=dict(arrowstyle="<|-|>", color=EDGE, lw=1.0, mutation_scale=9, shrinkA=0, shrinkB=0), zorder=2)

# ── 점검: 글자끼리 겹침 ──
fig.canvas.draw(); rd = fig.canvas.get_renderer()
bbs = [(t.get_text()[:12], t.get_window_extent(rd).expanded(1.0, 1.0)) for t in ax.texts if t.get_text().strip()]
hits = [(a[0], b[0]) for i, a in enumerate(bbs) for b in bbs[i + 1:] if a[1].overlaps(b[1])]
print("글자 겹침", len(hits), hits[:6])
if not globals().get("NO_SAVE"):
    fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.06); print("저장", OUT)
