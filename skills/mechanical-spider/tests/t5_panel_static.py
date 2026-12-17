# 시험 5: 패널 정적 점검. 디자인 토큰 값이 css에 그대로 있는지, js가 쓰는 API 경로가 서버에 있는지, html에 자리표시가 남지 않게 서버가 채우는지(자리표시 문자열 존재 확인).
import os, re
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); P = os.path.join(SK, "scripts", "panel")
css = open(os.path.join(P, "panel.css"), encoding="utf8").read(); js = open(os.path.join(P, "panel.js"), encoding="utf8").read(); htm = open(os.path.join(P, "index.html"), encoding="utf8").read()
srv = open(os.path.join(SK, "scripts", "spider_server.js"), encoding="utf8").read()
for tok in ["#FBFCF9", "#DAE9DB", "#EAF1EA", "#A7C5AC", "#141413", "#6E7271", "#4B695E", "#444847", "#E01B24", "#00812F", "#C87137", "#0082E5", "#2B579A", "border-radius:16px", "border-radius:24px", "border-radius:6px", "height:45px", "1.62", "1.65", "Pretendard"]:
    assert tok.lower() in css.lower(), "토큰 없음: " + tok
for api in set(re.findall(r'"/_api/(\w+)', js)):
    assert '"/_api/' + api + '"' in srv, "서버에 없는 API: " + api
assert "__SPIDER_KEY__" in htm and "__SPIDER_TITLE__" in htm
assert "prefers-reduced-motion" in css
print("t5 통과")
