# 시험 자료: 세 문단(둘째는 300자 긴 문단) + 2×2 표(첫 칸 "칸 안의 글") + 끝 문단. Word·한글 각각, 한글은 hwpx와 hwp 둘 다.
import os, sys, shutil
import win32com.client as wc
from pyhwpx import Hwp
FX = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "_test", "fixtures")
os.makedirs(FX, exist_ok=True)
LONG = "긴 문단 " + "가나다라마바사아자차카타파하 " * 20
w = wc.DispatchEx("Word.Application"); w.Visible = False
try:
    doc = w.Documents.Add()
    doc.Content.Text = "첫 문단의 원래 글입니다.\r" + LONG.strip() + "\r둘째 문단은 그대로 둡니다.\r끝 문단입니다."
    t = doc.Tables.Add(doc.Paragraphs.Item(3).Range, 2, 2)
    t.Cell(1, 1).Range.Text = "칸 안의 글"
    doc.SaveAs2(os.path.join(FX, "sample.docx"), 16)
    doc.Close(0)
finally:
    w.Quit()
hwp = Hwp(new=True, visible=False); h = hwp.hwp
try:
    h.SetMessageBoxMode(0x00011011)
    hwp.insert_text("첫 문단의 원래 글입니다."); hwp.BreakPara()
    hwp.insert_text(LONG.strip()); hwp.BreakPara()
    hwp.insert_text("둘째 문단은 그대로 둡니다."); hwp.BreakPara()
    hwp.create_table(2, 2); hwp.insert_text("칸 안의 글"); h.HAction.Run("Cancel"); h.HAction.Run("MoveDocEnd")
    hwp.insert_text("끝 문단입니다.")
    hwp.save_as(os.path.join(FX, "sample.hwpx"), "HWPX")
    hwp.save_as(os.path.join(FX, "sample.hwp"), "HWP")
finally:
    try:
        hwp.clear(1)
    except Exception:
        pass
    hwp.quit()
print("시험 자료", sorted(os.listdir(FX)))
