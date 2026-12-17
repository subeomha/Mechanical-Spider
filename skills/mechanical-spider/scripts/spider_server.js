// Mechanical-Spider 서버: 패널(127.0.0.1)·spider_do.py ↔ 문서 브리지(spider_bridge.py)·Claude Code(claude -p).
// 사용: node spider_server.js RUN PORT word|hwp 작업사본
// 환경: SPIDER_KEY(필수), SPIDER_CLAUDE(claude 실행 파일), SPIDER_CLAUDE_PRE(시험용 가짜 응답기), SPIDER_HIDDEN=1(문서 창 숨김, 시험용), SPIDER_EFFORT, SPIDER_MODEL
// 보안: 127.0.0.1에만 묶음 · 모든 /_api는 X-Spider-Key + Host 검사 + (Origin 있으면) 같은 출처만 · 정적 파일은 정해 둔 셋만.
const http = require("http"), fs = require("fs"), path = require("path"), { spawn, execFile } = require("child_process");
const RUN = path.resolve(process.argv[2]), PORT = Number(process.argv[3]), KIND = process.argv[4], WORK = path.resolve(process.argv[5]);
const KEY = process.env.SPIDER_KEY || "", CLAUDE = process.env.SPIDER_CLAUDE || "claude";
const PRE = process.env.SPIDER_CLAUDE_PRE ? [process.env.SPIDER_CLAUDE_PRE] : [];
const HERE = __dirname, SK = path.dirname(HERE), ORIGIN = `http://127.0.0.1:${PORT}`, HOST = `127.0.0.1:${PORT}`;
const EV = path.join(RUN, "events.jsonl"), NAME = path.basename(WORK), DO = path.join(HERE, "spider_do.py");
// 토큰 아끼기(2026-12-17 측정, 같은 짧은 질문 1회 입력 토큰): 기본 57,214 → 도구 2개·스킬 끔 18,437 → 사용자 설정·플러그인·CLAUDE.md 안 읽음 5,777
const FAST = ["--settings", JSON.stringify({ disableAllHooks: true }), "--setting-sources", "", "--tools", "Read,Bash,Write", "--disable-slash-commands", "--strict-mcp-config", "--mcp-config", JSON.stringify({ mcpServers: {} }), "--no-chrome", "--effort", process.env.SPIDER_EFFORT || "medium"].concat(process.env.SPIDER_MODEL ? ["--model", process.env.SPIDER_MODEL] : []);
const ATT = path.join(RUN, "attach");
const TOOLS = ["Read", "Bash(python -X utf8 *spider_do.py*)"].join(",");
const STATIC = { "/panel.css": [path.join(HERE, "panel", "panel.css"), "text/css"], "/panel.js": [path.join(HERE, "panel", "panel.js"), "text/javascript"], "/logo.png": [path.join(SK, "assets", "logo.png"), "image/png"] };
const DOC_CMDS = ["read", "find_count", "replace", "select_text", "selection", "replace_selection", "changes", "decide", "nav", "save", "insert_image", "fill_cell", "batch"];
const MUT = new Set(["replace", "replace_selection", "decide", "insert_image", "fill_cell", "batch"]);
// 구간 일꾼(rewrite): 도구 없이 답만 내는 claude -p 여러 개를 동시에. 2026-12-17 측정: 44문단 구간 1개 effort low 23초·medium 35초(같은 내용을 패널 Claude가 한 건씩 고친 것은 412초)
const WORKER_EFFORT = process.env.SPIDER_WORKER_EFFORT || "low", MAXW = Number(process.env.SPIDER_WORKERS || 8);
const FASTW = ["--settings", JSON.stringify({ disableAllHooks: true }), "--setting-sources", "", "--tools", "", "--disable-slash-commands", "--strict-mcp-config", "--mcp-config", JSON.stringify({ mcpServers: {} }), "--no-chrome", "--effort", WORKER_EFFORT].concat(process.env.SPIDER_MODEL ? ["--model", process.env.SPIDER_MODEL] : []);
let workers = new Set();
let bridge = null, docInfo = null, pending = new Map(), seq = 0, job = null, confirmMode = false, proposals = [], lastSel = "", dockP = null;

function append(ev) { ev.t = Date.now() / 1000; fs.appendFileSync(EV, JSON.stringify(ev) + "\n"); }
function send(res, code, obj) { res.writeHead(code, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }); res.end(JSON.stringify(obj)); }
function startBridge() {
  const args = ["-X", "utf8", path.join(HERE, "spider_bridge.py"), KIND, WORK].concat(process.env.SPIDER_HIDDEN === "1" ? ["hidden"] : []);
  const b = spawn("python", args, { cwd: RUN, windowsHide: true }); bridge = b; let buf = "";
  b.stdout.setEncoding("utf8");
  b.stdout.on("data", (d) => { buf += d; let i; while ((i = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (!line) continue; let m; try { m = JSON.parse(line); } catch (_) { continue; }
    if (m.ready) { delete process.env.SPIDER_ATTACH; docInfo = m; fs.writeFileSync(path.join(RUN, "doc.json"), JSON.stringify(m)); append({ type: "doc", name: NAME, kind: KIND, hwnd: m.hwnd });
      if (process.env.SPIDER_HIDDEN !== "1") {   // 문서 창이 (다시) 열릴 때마다 새 창 핸들로 패널 붙이기를 띄움: 처음 열기·다시 열기·응답 없음 뒤 자동 재시작 모두
        if (dockP && dockP.exitCode === null) { try { dockP.kill(); } catch (_) {} }
        dockP = spawn("python", ["-X", "utf8", path.join(HERE, "spider_dock.py"), "Mechanical-Spider · " + path.basename(RUN), String(m.hwnd), String(PORT), KEY], { detached: true, windowsHide: true, stdio: "ignore" }); dockP.unref();
      }
      setTimeout(() => call("changes").then((ch) => { if (ch && ch.ok) append({ type: "changes", items: ch.data.items }); }), 0);   // 같은 날 이어 열면 사본에 남은 변경을 처음부터 막대에 보임
      continue; }
    const p = pending.get(m.id); if (p) { clearTimeout(p.timer); pending.delete(m.id); p.resolve(m); } } });
  b.stderr.on("data", (d) => fs.appendFileSync(path.join(RUN, "bridge.log"), d));
  b.on("exit", () => { if (bridge === b) { bridge = null; docInfo = null; } for (const [id, p] of pending) { clearTimeout(p.timer); p.resolve({ id, ok: false, error: "bridge_exit" }); } pending.clear(); });
}
function killDoc() {
  if (docInfo && docInfo.pid) execFile("taskkill", ["/PID", String(docInfo.pid), "/T", "/F"], () => {});
  if (bridge) execFile("taskkill", ["/PID", String(bridge.pid), "/T", "/F"], () => {});
  bridge = null; docInfo = null;
}
let CT = null;   // rewrite 중 문서 프로그램 호출 기록 [명령, 건수, 보낸 시각, 끝난 시각](진단, rewrite_last.json의 calls)
function call(cmd, args, ms) {
  return new Promise((resolve) => {
    if (!bridge || !docInfo) return resolve({ ok: false, error: "문서가 열려 있지 않습니다" });
    const id = ++seq;
    const timer = setTimeout(() => { pending.delete(id); append({ type: "error", text: "문서 프로그램이 " + Math.round((ms || 30000) / 1000) + "초 동안 응답하지 않아 우리가 띄운 창만 닫고 마지막 저장본으로 다시 엽니다." }); killDoc(); setTimeout(startBridge, 1500); resolve({ id, ok: false, error: "timeout" }); }, ms || 30000);
    const ts = Date.now(), ct = CT; pending.set(id, { resolve: (r) => { if (ct) ct.push([cmd, (args && (args.ops || args.items) || []).length, ts, Date.now()]); resolve(r); }, timer });
    bridge.stdin.write(JSON.stringify(Object.assign({}, args || {}, { id, cmd })) + "\n");
  });
}
async function doDoc(body) {
  const cmd = String(body.cmd || "");
  if (cmd === "rewrite") return rewrite(body);
  if (cmd === "batch" && !body.summary_new) body.summary_new = opsSummary(body.ops);
  if (!DOC_CMDS.includes(cmd)) return { ok: false, error: "알 수 없는 명령: " + cmd };
  if (body.from === "panel" && (!job || job.stopped) && !body.approved && cmd !== "selection") return { ok: false, error: "stopped" };   // 멈춘 뒤 남은 Claude 명령은 문서에 닿지 않게
  if (confirmMode && (cmd === "replace" || cmd === "replace_selection" || cmd === "insert_image" || cmd === "batch") && !body.approved) {
    if (cmd === "replace") { const c = await call("find_count", { old: body.old }); if (!c.ok) return c; if (c.data.count === 0) return { ok: false, error: "not_found" }; if (c.data.count > 1 && !body.all) return { ok: false, error: "ambiguous:" + c.data.count }; }
    const pid = "p" + (proposals.length + 1); proposals.push({ pid, body, state: "wait" });
    append({ type: "proposal", pid, cmd, old: cmd === "replace" ? body.old : cmd === "insert_image" ? (body.after || lastSel || "") : cmd === "batch" ? body.summary_old || "" : lastSel, new: cmd === "insert_image" ? "[그림] " + path.basename(String(body.path || "")).replace(/^\d{10,}_/, "") : cmd === "batch" ? (body.summary_new || "편집 " + (body.ops || []).length + "건") : body.new, from: body.from || "chat" });
    return { ok: true, data: { proposed: pid, note: "편집 전 확인 모드: 사용자가 패널에서 적용을 눌러야 문서에 반영됩니다." } };
  }
  if (cmd === "batch" && (body.ops || []).some((o) => o && "image_after" in o)) {
    const imgOps = body.ops.filter((o) => "image_after" in o), rest = body.ops.filter((o) => !("image_after" in o));
    const rd = await call("read"); if (!rd.ok) return rd; const P = rd.data.paras;
    const lastLine = (t) => String(t || "").split("\n").map((x) => x.trim()).filter(Boolean).pop() || "";
    // 그림 자리 후보: 일꾼이 준 앞 줄 → 문단 n → 앞쪽 문단(빈 문단·지운 문단 건너뜀). 앞 후보가 못 찾으면 다음 후보로
    const txtOf = (j) => { if (!P[j] || rest.some((x) => x.del === j)) return ""; const pp = rest.find((x) => x.p === j); return lastLine(pp ? pp.new : P[j].text); };
    const anc = imgOps.map((o) => { const n = Number(o.image_after), c = [];
      if (o.anchor) { c.push(String(o.anchor)); if (String(o.anchor).length > 30) c.push(String(o.anchor).slice(0, 30), String(o.anchor).slice(-30)); }
      for (let j = o.before_n ? n - 1 : n; j >= Math.max(0, n - 8); j--) c.push(txtOf(j));
      return [...new Set(c.map((t) => (t.length > 100 ? t.slice(-100) : t)).filter((t) => t.trim()))]; });
    let r = { ok: true, data: { count: 0, errors: [] } };
    if (rest.length) { r = await doDoc(Object.assign({}, body, { ops: rest, summary_new: body.summary_new })); if (!r.ok) return r; }
    const errs = ((r.data && r.data.errors) || []).slice();
    // 그림 여러 장을 한 호출로(2026-12-17: 한 장씩 부르면 장마다 문서 전체 저장 → 그림이 쌓일수록 느려져 7장에 약 6초). 뒤 자리부터 넣어 앞 번호가 안 밀리게, 같은 자리는 뒤 그림부터라 준 순서대로 놓임
    const items = imgOps.map((o, i) => ({ i, n: Number(o.image_after), path: o.path, width: o.width, cands: anc[i] })).sort((a, b) => b.n - a.n || b.i - a.i);
    const ri = await doDoc({ cmd: "insert_image", items: items.map(({ path: p_, width, cands }) => ({ path: p_, width, cands })), from: body.from, approved: body.approved, quiet: body.quiet });
    if (!ri.ok) for (const it of items) errs.push({ op: "image_after:" + it.n, error: ri.error });
    else (ri.data.results || []).forEach((x, j) => { if (typeof x === "string") errs.push({ op: "image_after:" + items[j].n, error: x }); });
    return { ok: true, data: Object.assign({}, r.data, { errors: errs, images: imgOps.length - errs.filter((e) => String(e.op).startsWith("image_after")).length }) };
  }
  const r = await call(cmd, body, cmd === "batch" ? 30000 + 1500 * (body.ops || []).length : cmd === "insert_image" && body.items ? 30000 + 4000 * body.items.length : 30000);
  if (body.from === "panel" && (!job || job.stopped) && !body.approved && r.ok && MUT.has(cmd) && cmd !== "decide") append({ type: "error", text: "멈추기 전에 이미 문서 프로그램에 들어간 편집 1건이 반영됐습니다. 아래 변경 목록에서 거절할 수 있습니다." });
  if (cmd === "selection" && r.ok && r.data.has) lastSel = r.data.text;
  if (r.ok && MUT.has(cmd) && !body.quiet) {   // quiet: 받는 대로 반영하는 rewrite가 블록마다 부름 → 카드·변경 목록은 rewrite가 모아서
    if (cmd !== "decide") append({ type: "edit", from: body.from || "chat", cmd, old: cmd === "replace" ? body.old : cmd === "insert_image" ? "" : cmd === "batch" ? body.summary_old || "" : lastSel, new: cmd === "insert_image" ? (body.items ? "[그림] " + r.data.count + "장" : "[그림] " + path.basename(String(body.path || "")).replace(/^\d{10,}_/, "")) : cmd === "batch" ? (body.summary_new || "") : body.new, count: r.data.count });
    const ch = await call("changes"); if (ch.ok) append({ type: "changes", items: ch.data.items });
  }
  if (cmd === "decide" && r.ok && r.data.skipped && r.data.skipped.length) append({ type: "error", text: "문단 나눔이 걸린 변경 " + r.data.skipped.length + "건은 한글 검토 메뉴에서 처리하세요." });
  return r;
}
function opsSummary(ops) {   // batch 한 건을 패널 카드 한 장으로: 종류별 곳 수
  const c = { p: 0, after: 0, del: 0, table_after: 0, cells: 0, old: 0, cell: 0, image_after: 0 };
  for (const o of ops || []) for (const k of Object.keys(c)) if (k in o) { c[k]++; break; }
  return ["문단 " + c.p + "곳 고침", c.after ? "새 문단 " + c.after + "곳" : "", c.del ? c.del + "곳 지움" : "", c.table_after ? "새 표 " + c.table_after + "개" : "", c.cells ? "표 칸 채우기 " + c.cells + "건" : "", c.image_after ? "그림 " + c.image_after + "장" : "", c.old ? "글 바꾸기 " + c.old + "건" : "", c.cell ? "이름 칸 채우기 " + c.cell + "건" : ""].filter((x) => x && !/^문단 0곳/.test(x)).join(" · ");
}
const WSYS = [
  "너는 문서 한 구간을 고쳐 쓰는 일꾼이다. 도구 없이 결과만 낸다. 다른 구간은 다른 일꾼이 같은 지시로 동시에 쓴다.",
  "출력은 아래 블록만(설명·머리말·코드 울타리 없이):",
  "@번호            → 다음 줄들이 그 문단의 새 글(한 줄 = 한 문단). 빈 블록이면 그 문단을 지운다(여러 문단을 한 문단으로 합칠 때 나머지 문단).",
  "@번호+           → 그 문단 뒤에 다음 줄들을 새 문단으로 넣는다.",
  "@번호 표         → 그 문단 뒤에 새 표. 다음 줄마다 한 행, 칸은 ' | '로 나눈다. 첫 행은 머리 행.",
  "@번호 칸         → 그 표 칸 문단부터 오른쪽·아래로 기존 표의 칸을 채운다. 다음 줄마다 한 행, 칸은 ' | '. 빈 값이면 그 칸은 건너뛴다.",
  "그림: @번호 또는 @번호+ 블록 안에서 그림이 놓일 줄에 '[그림: 파일이름]'(필요하면 '[그림: 파일이름 width=150]')을 한 줄로 쓴다. 그 바로 앞 줄 뒤에 그림이 들어가고, 캡션은 그 다음 줄에 쓴다. [넣을 수 있는 그림 파일]에 있는 이름만 쓴다. 그림 하나는 문서 전체에서 한 곳에만 들어간다: 다른 구간이 더 맞는 그림(차례를 보고 판단)은 쓰지 않는다. 그림만 넣을 때는 '@번호 그림 파일이름' = 문단 번호 바로 뒤.",
  "표 칸은 [표 번호]로 보이고 빈 칸은 (빈 칸)으로 보인다. 양식의 이름 칸(작품명·팀명 등)을 채울 때는 이름 칸이 아니라 그 바로 뒤 (빈 칸) 번호에 @번호로 쓴다. 이름 칸 글은 바꾸지 않는다.",
  "규칙: 바꾸지 않는 문단은 쓰지 않는다. [그림]·[표] 표시 문단은 고칠 수 없다(그 뒤에 넣는 것은 된다). 문단 번호는 주어진 구간 안의 번호만 쓴다.",
  "문서의 기호 체계(□ 큰 항목 → ㅇ 항목 → - 세부, 앞 공백 포함)를 지시가 바꾸라고 하지 않는 한 그대로 쓴다. 지시가 서술식이면 기호 없이 완결된 문장으로 쓰고, 같은 항목의 여러 줄은 한 문단으로 합친다(□ 제목과 [그림 n] 캡션은 둔다).",
  "그림·표 캡션 번호는 다른 구간과 겹치므로 '[그림 #] 제목'·'[표 #] 제목'처럼 #로 쓴다(번호는 서버가 문서 순서대로 매긴다). 본문에서 그림·표를 번호로 가리키지 않는다.",
  "사실·수치·고유명사는 원문과 참고 자료에 있는 것만 쓴다. 지어내지 않는다. 확인이 필요한 내용은 [확인 필요]로 표시한다. 한국어로 쓴다.",
].join("\n");
async function rewrite(body) {
  const t0 = Date.now(), from = body.from || "chat"; CT = [];
  if (from === "panel" && (!job || job.stopped)) return { ok: false, error: "stopped" };
  const rd = await call("read"); if (!rd.ok) return rd;
  const ps = rd.data.paras, lo = Number.isFinite(body.r_from) ? body.r_from : 0, hi = Number.isFinite(body.r_to) ? body.r_to : 1e9, task = String(body.task || "").trim();
  if (!task) return { ok: false, error: "task가 없습니다" };
  const sel = ps.filter((q) => q.i >= lo && q.i <= hi), live = sel.filter((q) => q.text.trim() && !q.obj);
  if (!live.length) return { ok: false, error: "empty_range" };
  const wt = (q) => (!q.text.trim() || q.obj ? 0 : /(작성|기술|서술|제시|기재|설명)\s*(한다|하시오|해\s*주\S*|바람|요망|할\s*것)?\s*[.)]?\s*$/.test(q.text.trim()) || /^\s*※/.test(q.text) ? 3 : 1);   // 양식의 작성 안내 문단은 글이 크게 늘어남 → 무게 3
  const W = live.reduce((t, q) => t + wt(q), 0), heads = live.filter((q) => /^\s*[□■◆◇▣]/.test(q.text)).length;   // 일꾼끼리 참고 자료 캐시를 나눠 쓰므로 구간을 늘려도 비용이 거의 안 늘어남 → 구간을 잘게(가장 긴 구간이 전체 시간을 정함)
  const K = Math.max(1, Math.min(Number(body.chunks) || Math.max(Math.ceil(W / 18), heads), MAXW)), target = Math.ceil(W / K);
  const chunks = []; let cur = [], cnt = 0;   // □ 큰 항목 머리에서 끊는 것을 우선(목표의 0.6배 넘었을 때), 너무 길면(1.5배) 아무 데서나
  for (const q of sel) {
    if (cur.length && ((/^\s*[□■◆◇▣]/.test(q.text) && cnt >= target * 0.6) || cnt >= target * 1.5)) { chunks.push(cur); cur = []; cnt = 0; }
    cur.push(q); cnt += wt(q);
  }
  if (cur.length) chunks.push(cur);
  chunks.sort((a, b) => b.reduce((t, q) => t + wt(q), 0) - a.reduce((t, q) => t + wt(q), 0));   // 가장 무거운 구간이 먼저 출발(첫 일꾼은 캐시를 만들며 몇 초 앞서 감)
  const outline = ps.filter((q) => /^\s*[□■◆◇▣]/.test(q.text)).map((q) => "[" + q.i + "] " + q.text.trim()).join("\n").slice(0, 3000);
  const line = (q) => (q.cell ? "[표 " : "[") + q.i + "] " + (q.obj ? "[" + q.obj + "] " : "") + (q.cell && !q.text.trim() ? "(빈 칸)" : q.text);
  append({ type: "say", text: "문단 " + sel[0].i + "–" + sel[sel.length - 1].i + "을 " + chunks.length + "구간으로 나눠 동시에 쓰고, 쓰는 대로 문서에 넣습니다." });
  const imgs = (Array.isArray(body.images) ? body.images : []).map(String).filter((p) => fs.existsSync(p)), usedImg = new Set(), dupImg = [];   // 같은 그림을 두 구간이 넣으면 먼저 온 것만(2026-12-17 실측: 시스템 구조도가 두 번)
  // 토큰 절약: 지시·차례·그림 목록·참고 자료를 모든 일꾼에게 똑같은 시스템 지시 파일로 준다 → 첫 일꾼이 만든 캐시를 나머지 일꾼이 캐시 읽기 요금으로 씀(2026-12-17 실측 0.345→0.024달러)
  const shared = path.join(RUN, "worker_shared_" + Date.now() + ".txt");
  fs.writeFileSync(shared, WSYS + "\n\n[지시]\n" + task + "\n\n[문서 차례(큰 항목)]\n" + outline
    + (imgs.length ? "\n\n[넣을 수 있는 그림 파일](이름만 보인다. 내용에 맞는 자리에 '@번호 그림 파일이름'으로 넣는다. 같은 그림은 문서 전체에서 한 번만, 자기 구간 내용과 맞는 그림만)\n" + imgs.map((p) => "- " + path.basename(p)).join("\n") : "")
    + (body.ref_text ? "\n\n[참고 자료]\n" + String(body.ref_text).slice(0, 400000) : ""), "utf8");
  const bad = [];
  const toOps = (blocks, own) => {   // 일꾼 답 블록 → 편집 목록. 자기 구간 밖 번호·표/그림 문단 바꾸기는 버림
    const ops = [], lastP = new Map();   // 같은 문단을 고치는 블록(@번호·삭제·칸)이 여러 번 오면 마지막 것만(일꾼이 고쳐 쓴 판, 2026-12-17 최종 시험: 첫 초안이 들어가 정답 블록이 not_found)
    blocks.forEach((b, i) => { if (b[1] === "p" || b[1] === "삭제" || b[1] === "칸") lastP.set(b[0], i); });
    for (const [i, [n, kd, ls, rest]] of blocks.entries()) {
      if ((kd === "p" || kd === "삭제" || kd === "칸") && lastP.get(n) !== i) continue;
      while (ls.length && !ls[ls.length - 1].trim()) ls.pop();
      const q = own.get(n); if (!q) { bad.push(n); continue; }
      if ((kd === "p" || kd === "삭제") && q.obj) { bad.push(n); continue; }
      if (kd === "그림") { const nm = rest.replace(/\s*width=\d+\s*/, "").trim(), wd = (rest.match(/width=(\d+)/) || [])[1]; const ip = imgs.find((p) => path.basename(p) === nm) || imgs.find((p) => nm && path.basename(p).includes(nm)); if (!ip) { bad.push(n); continue; } if (usedImg.has(ip)) { dupImg.push(n); continue; } usedImg.add(ip); ops.push(Object.assign({ image_after: n, path: ip }, wd >= 20 ? { width: Number(wd) } : {})); continue; }
      if (kd === "칸") { const rows = ls.filter((l) => l.trim()).map((l) => l.split("|").map((c) => c.trim())); if (rows.length && q.cell) ops.push({ cells: n, rows }); else bad.push(n); continue; }
      if (kd === "표") { const rows = ls.filter((l) => l.trim()).map((l) => l.split("|").map((c) => c.trim())); if (rows.length) ops.push({ table_after: n, rows }); continue; }
      if (kd === "after" || kd === "p") {   // 블록 안 '[그림: 이름]' 줄 → 그 앞 줄 뒤에 그림
        const keep = []; let skipCap = false;
        for (const l of ls) { if (skipCap && /^\s*\[그림\s*(#|\d+)\]/.test(l)) { skipCap = false; continue; } skipCap = false;   // 겹친 그림의 캡션 줄도 버림
          const im = l.match(/^\s*\[그림:\s*(.+?)\s*(?:width=(\d+))?\s*\]\s*$/); if (!im) { keep.push(l); continue; }
          const ip = imgs.find((x) => path.basename(x) === im[1]) || imgs.find((x) => path.basename(x).includes(im[1])); const prev = keep.filter((x) => x.trim()).pop();
          if (!ip) { bad.push(n); continue; }
          if (usedImg.has(ip)) { dupImg.push(n); skipCap = true; continue; } usedImg.add(ip);
          ops.push(Object.assign({ image_after: n, path: ip }, prev ? { anchor: prev.trim() } : kd === "p" ? { before_n: true } : {}, Number(im[2]) >= 20 ? { width: Number(im[2]) } : {})); }
        const hadImg = keep.length !== ls.length; ls.length = 0; ls.push(...keep);
        if (hadImg && kd === "p" && !ls.join("").trim()) continue;   // 그림만 단 블록: 문단은 그대로
      }
      if (kd === "after") { if (ls.join("").trim()) ops.push({ after: n, new: ls.join("\n") }); continue; }
      if (kd === "삭제" || !ls.join("").trim()) { ops.push({ del: n, expect: q.text }); continue; }
      if (ls.join("\n") !== q.text) ops.push({ p: n, new: ls.join("\n"), expect: q.text });
    }
    return ops;
  };
  // 받는 대로 반영(인라인AI처럼): 블록 하나가 끝나면(다음 @머리가 오면) 바로 문서에 넣는다. 문서 프로그램은 하나라 반영은 한 줄로 세우고,
  // 앞 반영이 도는 동안 같은 일꾼의 블록이 쌓이면 한 batch로 묶는다(같은 batch 안은 아래 문단부터 넣으므로 번호가 안 엇갈림).
  // 앞쪽 편집으로 늘어난 문단 수만큼 뒤 번호를 옮기는 일은 브리지가 한다(skey, 다음 준비 읽기에서 잼). p·삭제는 원래 글(expect)로 한 번 더 확인.
  // 그림은 자리 글로 찾으므로 끝에 한 번에. 확인 모드는 편집 전 제안 카드 1장이어야 하므로 예전처럼 다 모아서 한 번에.
  const live2 = !confirmMode;
  let lastCh = 0, nGroups = 0, nBatch = 0, nImgCall = 0, busy = false, idle = null; const allOps = [], errs = [], pend = [], imgLater = [];
  const pump = async () => {
    if (busy || !pend.length) { if (!busy && idle) idle(); return; }
    busy = true; const w0 = pend[0].w, take = [];
    for (let i = 0; i < pend.length && take.length < 20; ) { if (pend[i].w === w0) take.push(pend.splice(i, 1)[0]); else i++; }
    const ops = [].concat(...take.map((g) => g.ops)), key = Math.max(...take.map((g) => g.n));
    try {
      if (!(from === "panel" && (!job || job.stopped))) {
        const r = ops.length ? await doDoc({ cmd: "batch", ops, from, quiet: true, nofmt: true, skey: key, sreset: nBatch + nImgCall === 0 }) : { ok: true, data: {} }; if (ops.length) nBatch++;
        if (!r.ok) errs.push({ op: "문단 " + take[0].n + "–" + key, error: r.error }); else for (const e of (r.data && r.data.errors) || []) errs.push(e);
        nGroups += take.length;
        const im = [].concat(...take.map((g) => g.imgs || []));
        if (im.length && r.ok) {   // 그림은 그 블록을 넣은 바로 뒤에(일꾼이 쓰는 동안 문서 프로그램이 노는 틈에 — 끝에 몰면 1장 약 0.8초를 그대로 기다림). 자리는 글로 찾으므로 번호가 밀려도 됨, 못 넣으면 끝에 다시
          const last = (t) => String(t || "").split("\n").map((x) => x.trim()).filter(Boolean).pop() || "";
          const txtAt = (j) => { let t = null; for (const o of allOps) { if (o.del === j) t = ""; else if (o.p === j) t = last(o.new); } return t === null ? (ps[j] && !ps[j].obj ? last(ps[j].text) : "") : t; };
          const items = im.map((o, k) => { const c = []; if (o.anchor) { c.push(o.anchor); if (o.anchor.length > 30) c.push(o.anchor.slice(0, 30), o.anchor.slice(-30)); }   // 앞 30자도: 한글 자동 교정이 줄 끝을 바꿈(예: '2026.11.24)' → '2026.11.24.)')
            for (let j = o.before_n ? o.image_after - 1 : o.image_after; j >= Math.max(0, o.image_after - 8); j--) c.push(txtAt(j));
            return { k, n: o.image_after, key: o.before_n ? o.image_after - 1 : o.image_after, path: o.path, width: o.width, cands: [...new Set(c.map((t) => (t.length > 100 ? t.slice(-100) : t)).filter((t) => t.trim()))] }; })
            .sort((a, b) => b.n - a.n || b.k - a.k);
          const ri = await call("insert_image", { items: items.map(({ key: k_, path: p_, width, cands }) => ({ key: k_, path: p_, width, cands })), skey: key, sreset: nBatch + nImgCall === 0 }, 30000 + 4000 * items.length); nImgCall++;
          if (!ri.ok) imgLater.push(...im); else (ri.data.results || []).forEach((x, j) => { if (typeof x === "string") imgLater.push(im[items[j].k]); });
        }
        if (Date.now() - lastCh > (KIND === "word" ? 8000 : 2000)) { lastCh = Date.now(); const ch = await call("changes"); if (ch.ok) append({ type: "changes", items: ch.data.items }); }   // Word는 변경 목록 한 번이 수 초(리비전 COM)라 덜 자주
      }
    } catch (e) { errs.push({ op: "문단 " + key, error: String(e) }); }
    busy = false; pump();
  };
  const applyGroup = (w, n0, ops) => { if (!ops.length) return; allOps.push(...ops); if (!live2) return;
    const im = ops.filter((o) => "image_after" in o), rest = ops.filter((o) => !("image_after" in o));
    if (rest.length || im.length) { pend.push({ w, n: n0, ops: rest, imgs: im }); pump(); } };
  let warm = null; const warmed = new Promise((r) => (warm = r));
  const HEAD = /^@(\d+)(\+)?\s*(삭제|표|칸|그림)?\s*(.*?)\s*$/;
  const runOne = (ch, k) => new Promise((resolve) => {
    const own = new Map(ch.map((q) => [q.i, q]));
    const w = spawn(CLAUDE, [...PRE, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", ...FASTW, "--append-system-prompt-file", shared, "--exclude-dynamic-system-prompt-sections"], { cwd: RUN, windowsHide: true }); workers.add(w);
    let buf = "", res = null, acc = "", seen = 0, grp = [], curB = null;
    const flush = () => { if (grp.length) { applyGroup(k, grp[0][0], toOps(grp, own)); grp = []; } };
    const feed = (ln) => { if (/^```/.test(ln.trim())) return; const m = ln.match(HEAD);
      if (m && (m[3] || !m[4])) { const n = Number(m[1]); if (grp.length && grp[0][0] !== n) flush(); curB = [n, m[2] ? "after" : m[3] || "p", [], m[4] || ""]; grp.push(curB); } else if (curB) curB[2].push(ln); };
    const eat = (final) => { let j; while ((j = acc.indexOf("\n", seen)) >= 0) { feed(acc.slice(seen, j).replace(/\r$/, "")); seen = j + 1; } if (final) { if (seen < acc.length) feed(acc.slice(seen)); seen = acc.length; flush(); } };
    w.stdout.setEncoding("utf8");
    w.stdout.on("data", (d) => { buf += d; if (k === 0 && /"type":"(stream_event|assistant)"/.test(d)) warm();   // 첫 일꾼 응답이 시작되면 캐시가 생긴 것 → 나머지 출발
      let i; while ((i = buf.indexOf("\n")) >= 0) { const ln = buf.slice(0, i); buf = buf.slice(i + 1);
        if (ln.includes('"type":"result"')) { try { res = JSON.parse(ln); } catch (_) {} continue; }
        if (ln.includes('"text_delta"')) { try { const e = JSON.parse(ln); const dl = e.event && e.event.delta; if (dl && dl.type === "text_delta") { acc += dl.text; eat(false); } } catch (_) {} } } });
    w.stderr.on("data", (d) => fs.appendFileSync(path.join(RUN, "claude.log"), d));
    w.on("exit", () => { workers.delete(w); if (k === 0) warm(); if (!res && buf.includes('"type":"result"')) { try { res = JSON.parse(buf.trim()); } catch (_) {} }
      const j = res || {}, u = j.usage || {};
      if (!acc && j.result) acc = String(j.result);   // 조각 출력이 없었으면 마지막 답으로
      eat(true);
      fs.appendFileSync(path.join(RUN, "usage.jsonl"), JSON.stringify({ t: Date.now() / 1000, worker: k + 1, input: u.input_tokens || 0, cache_write: u.cache_creation_input_tokens || 0, cache_read: u.cache_read_input_tokens || 0, output: u.output_tokens || 0, cost: j.total_cost_usd || 0, sec: Math.round((Date.now() - t0) / 100) / 10 }) + "\n");
      try { fs.writeFileSync(path.join(RUN, "worker_" + (k + 1) + ".txt"), acc, "utf8"); } catch (_) {}   // 진단용: 일꾼 답 원문
      resolve(acc); });
    w.stdin.end("[맡은 구간: 문단 " + ch[0].i + "–" + ch[ch.length - 1].i + "]\n" + ch.map(line).join("\n") + "\n\n이 구간만 @블록으로 답한다.");
  });
  let doneN = 0;
  const fin = (ch, txt) => { doneN++; append({ type: "step", label: "구간 " + doneN + "/" + chunks.length + " 작성 완료 (문단 " + ch[0].i + "–" + ch[ch.length - 1].i + ")", fail: !txt.trim() }); return txt; };
  const first = runOne(chunks[0], 0).then((txt) => fin(chunks[0], txt));
  if (chunks.length > 1) await Promise.race([warmed, new Promise((r) => setTimeout(r, 30000))]);
  await Promise.all([first, ...chunks.slice(1).map((ch, kk) => runOne(ch, kk + 1).then((txt) => fin(ch, txt)))]);
  try { fs.unlinkSync(shared); } catch (_) {}
  if (!allOps.length) return { ok: false, error: "no_edits", data: { chunks: chunks.length, seconds: (Date.now() - t0) / 1000 } };
  const summary = opsSummary(allOps) + " (구간 " + chunks.length + "개 동시 작성)";
  if (!live2) {
    if (from === "panel" && (!job || job.stopped)) return { ok: false, error: "stopped" };
    const r = await doDoc({ cmd: "batch", ops: allOps, from, summary_old: "", summary_new: summary });
    return { ok: !!r.ok, error: r.error, data: Object.assign({}, r.data || {}, { chunks: chunks.length, ops: allOps.length, dropped: bad.length, seconds: Math.round((Date.now() - t0) / 100) / 10 }) };
  }
  if (busy || pend.length) await new Promise((r) => { idle = r; });
  const tl = { idle: Date.now() };   // 끝부분 단계별 시각(진단)
  if (from === "panel" && (!job || job.stopped)) return { ok: false, error: "stopped" };
  // 끝(2026-12-17 개편): 미룬 서식 맞춤 + 캡션 번호('[그림 #]'·'[표 #]' → 문서 순서대로, 이미 번호가 있는 캡션도 셈)를 한 호출·다시 열기 1번으로(한글은 XML에서 바로).
  // 그림은 블록마다 이미 넣었음. 못 바꾼 캡션(Word·나뉜 글)·못 넣은 그림이 있을 때만 다시 읽어 찾아 바꾸기·그림 넣기
  const fm = await call("batch", { ops: [], skey: -1, sreset: nBatch + nImgCall === 0, capnum: true }, 120000);
  tl.fmt = Date.now();
  const capLeft = !(fm.ok && fm.data.capnum) || fm.data.capnum[1] > 0;
  if (capLeft || imgLater.length) {
    const rdC = await call("read");
    if (rdC.ok && capLeft) { const cn = {}, ren = [];
      for (const q of rdC.data.paras) { const t = q.text.replace(/\x00/g, "").trim(), m = t.match(/^\[(그림|표)\s*(\d+|#)\]/); if (!m) continue;
        cn[m[1]] = (cn[m[1]] || 0) + 1; if (m[2] === "#") ren.push({ p: q.i, new: q.text.replace(/\x00/g, "").replace(/\[(그림|표)\s*#\]/, "[" + m[1] + " " + cn[m[1]] + "]"), expect: q.text }); }   // 문단 번호로(글로 찾으면 '캡션 1'이 '캡션 13'에도 걸려 ambiguous)
      if (ren.length) { const rr = await call("batch", { ops: ren }, 30000 + 1500 * ren.length); for (const e of (rr.data && rr.data.errors) || []) errs.push(Object.assign({ caption: true }, e)); } }
    if (rdC.ok && imgLater.length) {   // 블록마다 넣다 못 넣은 그림: 원래 번호 → 지금 번호, 후보 = 일꾼이 준 앞 줄 → 그 문단 → 앞쪽 문단(캡션 번호 바꾸기는 글이 안 늘어 번호 그대로)
      const sh = (fm.ok && fm.data.sh) || [], P = rdC.data.paras;
      const items = imgLater.map((o, k) => { const n = o.image_after + sh.reduce((t, [m, d]) => t + (m <= o.image_after ? d : 0), 0), c = [];
        if (o.anchor) { const a = String(o.anchor).trim(); c.push(a); if (a.length > 30) c.push(a.slice(0, 30), a.slice(-30)); }
        for (let j = o.before_n ? n - 1 : n; j >= Math.max(0, n - 8); j--) if (P[j] && !P[j].obj) c.push(P[j].text.replace(/\x00/g, "").trim());
        return { k, n, path: o.path, width: o.width, cands: [...new Set(c.map((t) => (t.length > 100 ? t.slice(-100) : t)).filter((t) => t.trim()))] }; })
        .sort((a, b) => b.n - a.n || b.k - a.k);
      const ri = await call("insert_image", { items: items.map(({ path: p_, width, cands }) => ({ path: p_, width, cands })) }, 30000 + 4000 * items.length);
      if (!ri.ok) for (const it of items) errs.push({ op: "image_after:" + imgLater[it.k].image_after, error: ri.error });
      else (ri.data.results || []).forEach((x, j) => { if (typeof x === "string") errs.push({ op: "image_after:" + imgLater[items[j].k].image_after, error: x }); });
      if (ri.ok) tl.iprof = ri.data.prof;
    }
  }
  tl.img = Date.now();
  try { fs.writeFileSync(path.join(RUN, "rewrite_last.json"), JSON.stringify({ errors: errs, dropped: bad, dup_images: dupImg, seconds: (Date.now() - t0) / 1000, calls: (CT || []).map(([c, n, a, b]) => [c, n, (a - t0) / 1000, (b - a) / 1000]), tail: { write: (tl.idle - t0) / 1000, fmt: (tl.fmt - tl.idle) / 1000, img: (tl.img - tl.fmt) / 1000, cap: (Date.now() - tl.img) / 1000, iprof: tl.iprof } }, null, 1), "utf8"); } catch (_) {} CT = null;
  append({ type: "edit", from, cmd: "batch", old: "", new: summary, count: allOps.length - errs.length });
  const ch = await call("changes"); if (ch.ok) append({ type: "changes", items: ch.data.items });
  return { ok: true, data: { chunks: chunks.length, ops: allOps.length, applied_groups: nGroups, batches: nBatch, errors: errs, dropped: bad.length, formatted: fm.ok ? fm.data.formatted || 0 : fm.error, seconds: Math.round((Date.now() - t0) / 100) / 10 } };
}
function sysPrompt() {
  return [
    "너는 Mechanical-Spider 문서 편집 도우미다. 사용자는 오른쪽 패널에서 지시하고 왼쪽 " + (KIND === "hwp" ? "한글" : "Word") + " 창에서 편집 결과를 실시간으로 본다.",
    "문서: " + NAME + " (작업 사본, 원본은 따로 있다). 모든 편집은 변경 내용 기록으로 남고 사용자가 수락·거절한다.",
    "문서 도구(작업 폴더가 이 문서의 실행 폴더라 --run 없이): python -X utf8 \"" + DO + "\" <명령>",
    "명령은 이 형식 그대로 Bash로 부른다. 셸 변수·$( )·;·&&·파이프·heredoc·python -c로 묶지 않는다(안전 검사에 막힘). 쓰는 법은 여기 적힌 것이 전부라 spider_do.py를 읽어 볼 필요 없다.",
    "  read [--find 글] [--from N --to M] — 문단 목록([번호] 글, 표 칸은 [표 번호], 표·그림이 든 문단은 [표]/[그림]). 긴 문서는 앞 60자 요약이 나오니 고칠 곳만 --find·범위로 다시 읽는다",
    "속도 규칙(가장 중요): 고칠 곳이 3곳 넘으면 replace를 여러 번 부르지 않는다.",
    "  (가) 넓은 범위를 같은 방식으로 고치는 지시(문체 바꾸기·다듬기·요약·줄이기·참고 자료로 채우기·그림 넣기 등): read 없이 바로 rewrite --from N --to M --task \"구체적 지시\" [--ref 참고파일]... [--images 그림폴더나 파일]... 한 번(서버가 문서를 읽는다). 서버가 구간을 나눠 Claude 여러 개로 동시에 쓰고 쓰는 대로 문서에 넣는다(--chunks는 주지 않는다). 문서 전체면 --from 0, 이름 칸(작품명·팀명)도 rewrite가 같이 채운다. --task에는 사용자 요구(문체·분량·표·그림·지킬 것)를 그대로 담는다. 결과 JSON의 errors가 비었으면 다시 읽지 않고 바로 답한다. errors가 있으면 그 번호 근처만 read --from --to로 보고 batch 한 번으로 고친 뒤 끝낸다(전체 재확인·반복 스캔 금지).",
    "  (나) 정해진 여러 곳: Write로 이 실행 폴더에 ops.txt를 쓰고 batch --file ops.txt 한 번. ops.txt 형식: '@15' 다음 줄들 = 문단 15의 새 글(한 줄 = 한 문단, 빈 블록 = 문단 지우기) / '@15+' = 문단 15 뒤에 새 문단 / '@15 삭제' / '@15 표' 다음 줄마다 한 행 'a | b | c'(첫 행 머리) = 문단 15 뒤에 새 표 / '@15 칸' 다음 줄마다 한 행 = 표 칸 문단 15부터 오른쪽·아래로 채우기(빈 칸 건너뜀) / '@15 그림 그림경로 width=120' = 문단 15 뒤에 그림 / 머리 끝에 like=12 = 문단 12 서식으로.",
    "  새 문단·새 표의 서식은 문서 안 같은 종류(□·ㅇ·-·캡션, 기존 표)에 맞춰 자동으로 입혀진다. 기호 체계(□ → ㅇ → -, 앞 공백 포함)는 문서를 따른다.",
    "  replace --old \"원문\" --new \"새 글\" [--all] — 한두 곳만 고칠 때. 원문은 문서에서 한 곳만 가리키게 앞뒤 글을 붙인다(한 문단 안). ambiguous:n이면 더 길게 다시.",
    "  글에 큰따옴표가 들어 있으면 그 인자만 작은따옴표로 감싼다(--old '…\"…\"…').",
    "  replace_selection --new \"새 글\" — 사용자가 문서에서 고른 부분을 바꾼다",
    "  changes — 변경 목록",
    "  insert_image --path 그림경로 --after \"그림을 넣을 자리 바로 앞 문단의 글\" [--width mm] — 그 문단 뒤 새 문단에 그림(본문 폭 안). --after 없으면 사용자가 고른 자리 뒤",
    "  fill_cell --old \"이름 칸 글\" --new \"글\" — 양식 표에서 이름 칸(작품명 등) 오른쪽 빈 칸 채우기",
    "  peek 파일경로 — 첨부 문서(docx·hwpx·hwp·pdf·xlsx·txt)의 글. 그림 첨부는 Read로 본다",
    "첨부 파일이 오면(토큰 절약이 가장 중요): 참고 자료로 넓게 쓰거나 채우는 지시는 첨부를 직접 Read·peek하지 않고 rewrite --ref 첨부경로(문서·글 파일마다)와 --images 첨부경로(그림마다)로 넘긴다 — 일꾼들이 캐시를 나눠 읽는다. 한두 곳 고치는 지시에서만 필요한 부분을 peek으로 본다. '양식대로'는 첨부 양식의 항목 순서·제목·문체를 따른다. 그림 한 장만 넣으라면 insert_image.",
    "규칙: (나)·replace 전에는 read로 자리를 확인한다(rewrite는 read 없이, 고른 부분만 고치는 지시는 replace_selection). 이미 읽은 부분은 다시 읽지 않는다. 지시한 범위만 고친다. 사실·수치를 지어내지 않는다." + (KIND === "hwp" ? " 한글 문서에서 --new의 줄바꿈은 새 문단이 된다." : ""),
    "proposed가 돌아오면 사용자가 패널에서 적용해야 반영된다고 알린다. 도구 사이 짧은 안내와 답 모두 한국어로 쓴다(영어 금지). 답은 1–3문장: 무엇을 몇 곳 고쳤는지.",
  ].join("\n");
}
function stepLabel(c) {
  if (c.name === "Read") return "파일 읽기 완료: " + path.basename(String((c.input && c.input.file_path) || ""));
  const cmd = String((c.input && c.input.command) || ""), m = cmd.match(/spider_do\.py"?\s+(?:--run\s+(?:"[^"]*"|\S+)\s+)?(\w+)/), sub = m ? m[1] : "";
  if (confirmMode && (sub === "replace" || sub === "replace_selection")) return (sub === "replace" ? "편집 제안 완료 " : "선택 영역 편집 제안 완료 ") + NAME;   // 확인 모드는 문서를 아직 안 고침
  return ({ read: "문서 스캔 완료", find_count: "문서 찾기 완료", replace: "문서 편집 완료 " + NAME, batch: "문서 편집 완료 " + NAME, rewrite: "구간 동시 작성·반영 완료 " + NAME, replace_selection: "선택 영역 편집 완료 " + NAME, selection: "선택 영역 읽기 완료", changes: "변경 내용 확인 완료" })[sub] || "작업 완료";
}
function startJob(text, sel, files) {
  // 토큰 아끼기: 이전 대화를 통째로 잇지 않고(--resume 안 씀) 지시마다 새로 시작, 최근 대화 3번만 짧게 붙임. "새 대화"(new 사건) 뒤로만
  let hist = []; try { const evs = fs.readFileSync(EV, "utf8").trim().split("\n").map((l) => { try { return JSON.parse(l); } catch (_) { return {}; } });
    let st = 0; evs.forEach((e, k) => { if (e.type === "new") st = k + 1; });
    for (const e of evs.slice(st)) { if (e.type === "user") hist.push(["사용자", e.text]); if (e.type === "reply" || e.type === "say") { if (hist.length && hist[hist.length - 1][0] === "도우미") hist[hist.length - 1][1] = e.text; else hist.push(["도우미", e.text]); } }
    hist = hist.slice(0, -1).slice(-6); } catch (_) {}
  const cut = (s, n) => (String(s).length > n ? String(s).slice(0, n) + "…" : String(s));
  let prompt = (hist.length ? "[최근 대화 — 맥락만, 다시 하지 말 것]\n" + hist.map(([w, t]) => w + ": " + cut(t, 300)).join("\n") + "\n\n" : "")
    + (files && files.length ? "[첨부 파일]\n" + files.map((f) => "- " + f.name + ": " + f.path).join("\n") + "\n\n" : "")
    + (sel ? "[사용자가 문서에서 고른 부분]\n" + sel + "\n\n" : "") + "[지시]\n" + text + (sel ? "\n(고른 부분을 고치라는 뜻이면 replace_selection을 쓴다.)" : "");
  const args = [...PRE, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", ...FAST, "--allowedTools", TOOLS, "--append-system-prompt", sysPrompt(), "--exclude-dynamic-system-prompt-sections"];   // 지시마다 같은 시스템 지시 → 캐시 읽기 요금
  const p = spawn(CLAUDE, args, { cwd: RUN, windowsHide: true, env: Object.assign({}, process.env, { SPIDER_FROM: "panel" }) });
  job = { p, tools: new Map(), lastSay: "" }; append({ type: "busy", on: true });
  let b = ""; p.stdout.setEncoding("utf8");
  p.stdout.on("data", (d) => { b += d; let i; while ((i = b.indexOf("\n")) >= 0) { const line = b.slice(0, i); b = b.slice(i + 1); let e; try { e = JSON.parse(line); } catch (_) { continue; }
    if (e.type === "system" && e.subtype === "init" && e.session_id) { fs.writeFileSync(path.join(RUN, "session.json"), JSON.stringify({ session_id: e.session_id })); continue; }
    const content = (e.message && e.message.content) || [];
    for (const c of content) { if (c.type === "tool_use") fs.appendFileSync(path.join(RUN, "tools.jsonl"), JSON.stringify({ use: c.name, input: cut(JSON.stringify(c.input), 600) }) + "\n"); if (c.type === "tool_result") fs.appendFileSync(path.join(RUN, "tools.jsonl"), JSON.stringify({ result: cut(typeof c.content === "string" ? c.content : JSON.stringify(c.content), 400), error: !!c.is_error }) + "\n"); }   // 실패한 도구 원인 보기용(짧게)
    if (e.type === "assistant") for (const c of content) { if (c.type === "text" && c.text.trim()) { if (/[가-힣]/.test(c.text)) append({ type: "say", text: c.text }); job.lastSay = c.text; } /* 한글 없는 중간 안내(영어)는 패널에 안 띄움 */ if (c.type === "tool_use") job.tools.set(c.id, stepLabel(c)); }
    if (e.type === "user") for (const c of content) if (c.type === "tool_result" && job.tools.has(c.tool_use_id)) { append({ type: "step", label: job.tools.get(c.tool_use_id), fail: !!c.is_error }); job.tools.delete(c.tool_use_id); }
    if (e.type === "result") { const u = e.usage || {}; fs.appendFileSync(path.join(RUN, "usage.jsonl"), JSON.stringify({ t: Date.now() / 1000, input: (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0) + (u.cache_read_input_tokens || 0), cache_read: u.cache_read_input_tokens || 0, output: u.output_tokens || 0, cost: e.total_cost_usd || 0, turns: e.num_turns || 0 }) + "\n"); }
    if (e.type === "result" && (e.result || "").trim() !== job.lastSay.trim()) append({ type: "reply", text: e.result || "" });
  } });
  p.stderr.on("data", (d) => fs.appendFileSync(path.join(RUN, "claude.log"), d));
  p.on("exit", () => { job = null; append({ type: "busy", on: false }); });
  p.stdin.end(prompt);
}
// 빠른 길(2026-12-17, 인라인AI 녹화 기준): 넓게 쓰기·고쳐 쓰기 지시는 패널 Claude(시작 약 12초 + 마무리 답 약 30초, 0.18달러)를 거치지 않고 서버가 바로 rewrite.
// 고른 부분이 있으면 그 문단들만, 없으면 '전체·문서·양식·채워' 같은 말이 있을 때 문서 전체. 질문·한두 곳 고치기·그림 한 장 넣기는 예전처럼 패널 Claude.
const WRITE_RE = /(채워|채우|작성|써\s*줘|써\s*주|다시\s*써|고쳐\s*써|다듬|윤문|문체|개조식|서술식|요약|줄여|늘려|보강|번역|맞춤법|바꿔\s*줘|고쳐\s*줘)/;
const WIDE_RE = /(전체|전부|모두|문서|양식|채워|채우|처음부터|빈\s*칸)/;
const ASK_RE = /[?？]\s*$|(알려|뭐야|무엇|어디|몇\s|설명해|찾아|확인해)/;
const IMG_EXT = [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"];
function fastRoute(text, sel) { return !confirmMode && WRITE_RE.test(text) && !ASK_RE.test(text) && (!!sel || WIDE_RE.test(text)); }
function fastJob(text, sel, files) {
  job = { p: null, tools: new Map(), lastSay: "", fast: true }; const me = job; append({ type: "busy", on: true });
  (async () => {
    try {
      const body = { cmd: "rewrite", task: text + (files.length ? "\n(첨부 참고 자료에 있는 사실·수치만 쓴다. '양식대로'면 첨부 양식의 항목 순서·제목·문체를 따른다.)" : ""), from: "panel" };
      const imgs = files.filter((f) => IMG_EXT.includes(path.extname(f.path).toLowerCase())), refs = files.filter((f) => !imgs.includes(f));
      if (imgs.length) body.images = imgs.map((f) => f.path);
      if (refs.length) body.ref_text = (await Promise.all(refs.map((f) => new Promise((ok) => execFile("python", ["-X", "utf8", DO, "peek", f.path], { cwd: RUN, windowsHide: true, maxBuffer: 64 * 1024 * 1024 }, (e, out) => ok("=== " + f.name + " ===\n" + String(out || "").slice(0, 200000))))))).join("\n\n");
      if (sel) {   // 고른 부분의 첫 줄·끝 줄이 든 문단 → 그 범위만
        const rd = await call("read"), ls = String(sel).split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
        if (rd.ok && ls.length) { const P = rd.data.paras, a = P.find((q) => q.text.includes(ls[0].slice(0, 40))), b = [...P].reverse().find((q) => q.text.includes(ls[ls.length - 1].slice(-40)));
          if (a) { body.r_from = a.i; body.r_to = b && b.i >= a.i ? b.i : a.i; } }
      }
      const r = await rewrite(body);
      if (me.stopped) return;
      const d = r.data || {}, ne = (d.errors || []).length;
      append({ type: "reply", text: r.ok ? "편집 " + (d.ops - ne) + "건을 반영했습니다(구간 " + d.chunks + "개 동시 작성, " + d.seconds + "초" + (ne ? ", 못 넣은 곳 " + ne + "건" : "") + "). 변경 목록에서 수락·거절할 수 있습니다." : r.error === "no_edits" ? "바꿀 곳을 찾지 못했습니다. 고칠 범위나 내용을 조금 더 구체적으로 알려 주세요." : "작업을 끝내지 못했습니다: " + r.error });
    } catch (e) { append({ type: "error", text: "작업 중 오류: " + String(e) }); }
    finally { if (job === me) job = null; append({ type: "busy", on: false }); }
  })();
}
function readBody(req) { return new Promise((ok) => { let s = ""; req.setEncoding("utf8"); req.on("data", (d) => { s += d; if (s.length > 2e6) req.destroy(); }); req.on("end", () => { try { ok(JSON.parse(s || "{}")); } catch (_) { ok({}); } }); }); }

if (!fs.existsSync(EV)) fs.writeFileSync(EV, "");
startBridge();
http.createServer(async (req, res) => {
  const u = new URL(req.url, ORIGIN);
  if (req.headers.host !== HOST) return send(res, 403, { error: "host" });
  if (req.method === "GET" && (u.pathname === "/" || STATIC[u.pathname])) {
    if (u.pathname === "/") { const h = fs.readFileSync(path.join(HERE, "panel", "index.html"), "utf8").replace("__SPIDER_KEY__", KEY).replace(/__SPIDER_TITLE__/g, "Mechanical-Spider · " + path.basename(RUN)); res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" }); return res.end(h); }
    const [f, ct] = STATIC[u.pathname]; res.writeHead(200, { "Content-Type": ct }); return res.end(fs.readFileSync(f));
  }
  if (!u.pathname.startsWith("/_api/")) { res.writeHead(404); return res.end(); }
  if (req.headers["x-spider-key"] !== KEY) return send(res, 403, { error: "key" });
  if (req.headers.origin && req.headers.origin !== ORIGIN) return send(res, 403, { error: "origin" });
  if (req.method === "GET" && u.pathname === "/_api/events") {
    const from = Number(u.searchParams.get("from") || 0), lines = fs.readFileSync(EV, "utf8").split("\n").filter(Boolean);
    return send(res, 200, { events: lines.slice(from).map((l) => JSON.parse(l)), next: lines.length });
  }
  if (req.method === "GET" && u.pathname === "/_api/state") return send(res, 200, { ready: !!docInfo, kind: KIND, name: NAME, work: WORK, busy: !!job, confirm: confirmMode });
  if (req.method !== "POST") return send(res, 405, { error: "method" });
  if (req.method === "POST" && u.pathname === "/_api/upload") {   // 첨부: 원본 바이트 그대로, 30MB까지, 정해 둔 형식만, RUN\attach 안에만 저장
    let name = ""; try { name = decodeURIComponent(String(req.headers["x-file-name"] || "")); } catch (_) {}
    name = path.basename(name).replace(/[\\/:*?"<>|\x00-\x1f]/g, "_").slice(-120);
    const ext = path.extname(name).toLowerCase();
    if (!name || ![".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".docx", ".hwpx", ".hwp", ".pdf", ".xlsx", ".xlsm", ".txt", ".md", ".csv", ".tsv", ".json"].includes(ext)) return send(res, 400, { error: "형식을 받을 수 없습니다: " + (ext || "확장자 없음") });
    const chunks = []; let size = 0, over = false;
    req.on("data", (d) => { size += d.length; if (size > 30 * 1024 * 1024) { over = true; req.destroy(); } else chunks.push(d); });
    return req.on("end", () => { if (over) return send(res, 413, { error: "30MB를 넘습니다" }); fs.mkdirSync(ATT, { recursive: true }); const fn = Date.now() + "_" + name; fs.writeFileSync(path.join(ATT, fn), Buffer.concat(chunks)); send(res, 200, { ok: true, file: fn, name, size }); });
  }
  const body = await readBody(req);
  if (u.pathname === "/_api/doc") return send(res, 200, await doDoc(body));
  if (u.pathname === "/_api/ask") { if (job) return send(res, 409, { error: "busy" });
    const files = (Array.isArray(body.files) ? body.files : []).map((f) => path.resolve(ATT, path.basename(String(f)))).filter((f) => fs.existsSync(f)).map((f) => ({ name: path.basename(f).replace(/^\d+_/, ""), path: f }));
    const text = String(body.text || "").trim() || (files.length ? "첨부한 파일을 확인해 줘." : ""); if (!text) return send(res, 400, { error: "empty" });
    append({ type: "user", text, sel: body.sel || "", files: files.map((f) => f.name) }); if (fastRoute(text, body.sel || "")) fastJob(text, body.sel || "", files); else startJob(text, body.sel || "", files); return send(res, 200, { ok: true }); }
  if (u.pathname === "/_api/stop") { if (job) job.stopped = true; if (job && job.p) execFile("taskkill", ["/PID", String(job.p.pid), "/T", "/F"], () => {}); for (const w of workers) execFile("taskkill", ["/PID", String(w.pid), "/T", "/F"], () => {}); return send(res, 200, { ok: true }); }
  if (u.pathname === "/_api/mode") { confirmMode = !!body.confirm; return send(res, 200, { ok: true, confirm: confirmMode }); }
  if (u.pathname === "/_api/proposal") {
    const p = proposals.find((x) => x.pid === body.pid && x.state === "wait"); if (!p) return send(res, 404, { error: "proposal" });
    p.state = body.action === "apply" ? "applied" : "dropped";
    const r = body.action === "apply" ? await doDoc(Object.assign({}, p.body, { approved: true })) : { ok: true };
    append({ type: "proposal_done", pid: p.pid, action: p.state, ok: r.ok, error: r.error }); return send(res, 200, r);
  }
  if (u.pathname === "/_api/new") { try { fs.unlinkSync(path.join(RUN, "session.json")); } catch (_) {} append({ type: "new" }); return send(res, 200, { ok: true }); }
  if (u.pathname === "/_api/reveal") { execFile("explorer", ['/select,"' + WORK + '"'], { windowsVerbatimArguments: true }, () => {}); /* 경로에 공백이 있으면 기본 따옴표 처리로는 탐색기가 '문서'를 엶 */ return send(res, 200, { ok: true }); }
  if (u.pathname === "/_api/closed") { if (bridge) execFile("taskkill", ["/PID", String(bridge.pid), "/T", "/F"], () => {}); bridge = null; docInfo = null; append({ type: "doc_closed" }); return send(res, 200, { ok: true }); }
  if (u.pathname === "/_api/reopen") { if (!bridge) startBridge(); return send(res, 200, { ok: true }); }
  if (u.pathname === "/_api/shutdown") { send(res, 200, { ok: true }); for (const w of workers) execFile("taskkill", ["/PID", String(w.pid), "/T", "/F"], () => {}); if (job && job.p) execFile("taskkill", ["/PID", String(job.p.pid), "/T", "/F"], () => {}); await call(process.env.SPIDER_HIDDEN === "1" ? "quit" : "detach"); return setTimeout(() => process.exit(0), 300); }   // 숨김(시험) 모드는 보이지 않는 창이 남지 않게 종료
  return send(res, 404, { error: "path" });
}).listen(PORT, "127.0.0.1");
