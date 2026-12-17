// Mechanical-Spider 패널: 사건(events.jsonl)을 0.4초마다 받아 그리고, 지시·선택·수락·거절을 서버에 보낸다.
const KEY = document.querySelector('meta[name="spider-key"]').content;
const $ = (s) => document.querySelector(s), log = $("#log"), ta = $("#q"), send = $("#send");
const CHEV = '<svg viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>', CHECK = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></svg>';
const STOP = '<svg viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="1"/></svg>', UP = send.innerHTML;
const CLIP = '<svg viewBox="0 0 24 24"><path d="m21.4 11.1-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/></svg>';
const XI = '<svg viewBox="0 0 24 24"><path d="M18 6 6 18M6 6l12 12"/></svg>', OKI = '<svg viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></svg>';
let open = true, think = null;
let from = 0, busy = false, sel = "", items = [], kind = "", files = [];   // files: 올린 첨부 {file, name, img}
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = (p, body) => fetch(p, { method: "POST", headers: { "Content-Type": "application/json", "X-Spider-Key": KEY }, body: JSON.stringify(body || {}) }).then((r) => r.json());
function add(html, cls) { const d = document.createElement("div"); d.className = "msg " + (cls || ""); d.innerHTML = html; if (think && think.parentNode === log) log.insertBefore(d, think); else log.appendChild(d); log.scrollTop = log.scrollHeight; return d; }
function setBusy(on) { busy = on; send.innerHTML = on ? STOP : UP; send.setAttribute("aria-label", on ? "멈추기" : "보내기");
  if (on && !think) { think = document.createElement("div"); think.className = "think"; think.innerHTML = "<span>작업 중</span><i></i><i></i><i></i>"; log.appendChild(think); log.scrollTop = log.scrollHeight; }
  if (!on && think) { think.remove(); think = null; } }
function groups(list) {
  const byId = new Map(list.map((i) => [String(i.id), i])), used = new Set(), out = [];
  const paired = new Set(list.filter((i) => i.kind === "del" && i.pair && byId.has(String(i.pair))).map((i) => String(i.pair)));   // Word는 넣은 글이 지운 글보다 앞에 오므로 짝을 먼저 표시
  for (const i of list) { if (used.has(String(i.id)) || paired.has(String(i.id))) continue;
    if (i.kind === "del" && i.pair && byId.has(String(i.pair))) { const p = byId.get(String(i.pair)); used.add(String(i.id)); used.add(String(p.id)); out.push({ ids: [i.id, p.id], del: i.text, ins: p.text, cell: i.cell }); }
    else { used.add(String(i.id)); out.push({ ids: [i.id], del: i.kind === "del" ? i.text : "", ins: i.kind === "ins" ? i.text : "", cell: i.cell }); } }
  return out;
}
function cardHtml(g, acts) { return '<div class="t">' + (g.del ? "<del>" + esc(g.del) + "</del>" : "") + (g.del && g.ins ? " " : "") + (g.ins ? "<ins>" + esc(g.ins) + "</ins>" : "") + "</div>" + (acts || ""); }
function drawChanges() {
  const gs = groups(items); $("#cN").textContent = gs.length; $("#changes").classList.toggle("hide", gs.length === 0); $("#clist").hidden = gs.length === 0 || !open;
  const box = $("#clist"); box.innerHTML = "";
  for (const g of gs) { const d = document.createElement("div"); d.className = "card"; d.innerHTML = cardHtml(g, '<div class="acts"><button class="btn" data-a="reject">' + XI + '거절</button><button class="btn pri" data-a="accept">' + OKI + '수락</button></div>');
    d.querySelector(".t").onclick = () => api("/_api/doc", { cmd: "select_text", text: g.ins || g.del, view: g.ins ? "final" : "inline" });
    d.querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => api("/_api/doc", { cmd: "decide", ids: g.ids, action: b.dataset.a })));
    box.appendChild(d); }
}
function render(ev) {
  switch (ev.type) {
    case "doc": kind = ev.kind; $("#docName").textContent = ev.name; $("#docChip").className = "chip " + ev.kind; $("#dot").classList.add("on"); document.querySelectorAll(".banner.closed").forEach((x) => (x.closest(".msg") || x).remove()); break;   // 다시 열린 뒤 남은 "다시 열기" 버튼을 또 누르면 문서가 둘 뜸
    case "user": add((ev.sel ? '<span class="q">' + esc(ev.sel.length > 120 ? ev.sel.slice(0, 120) + "…" : ev.sel) + "</span>" : "") + (ev.files && ev.files.length ? '<span class="att-list">' + ev.files.map((f) => '<span class="fchip">' + CLIP + esc(f) + "</span>").join("") + "</span>" : "") + esc(ev.text), "user"); break;
    case "new": log.innerHTML = ""; break;
    case "busy": setBusy(ev.on); break;
    case "step": add((ev.fail ? "" : CHECK) + "<span>" + esc(ev.label) + "</span>" + CHEV, "step" + (ev.fail ? " fail" : "")); break;
    case "say": case "reply": add(esc(ev.text).replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>").replace(/`([^`\n]+)`/g, "<code>$1</code>").replace(/^( *)[-*] /gm, (m, sp) => sp + (sp ? "◦ " : "• ")), "ai"); break;   // Claude 답글의 굵게·코드·목록 표시만 옮김(나머지는 글 그대로)
    case "edit": add('<div class="card hist"><div class="from">' + (ev.from === "panel" ? "패널 지시" : "채팅에서 편집") + " · " + esc(ev.count) + "곳</div>" + cardHtml({ del: ev.old, ins: ev.new }) + "</div>"); break;
    case "changes": items = ev.items || []; drawChanges(); break;
    case "proposal": { const d = add('<div class="card"><div class="from">편집 제안 · 확인 필요</div>' + cardHtml({ del: ev.old, ins: ev.new }, '<div class="acts"><button class="btn" data-a="drop">버리기</button><button class="btn pri" data-a="apply">적용</button></div>') + "</div>");
      d.querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => { d.querySelectorAll("button").forEach((x) => (x.disabled = true)); api("/_api/proposal", { pid: ev.pid, action: b.dataset.a }); })); break; }
    case "proposal_done": add((ev.action === "applied" ? CHECK + "<span>제안 적용 완료</span>" : "<span>제안 버림</span>"), "step"); break;
    case "error": add(esc(ev.text), "err"); break;
    case "doc_closed": { $("#dot").classList.remove("on"); const d = add('<div class="banner closed"><span style="flex:1">문서 창이 닫혔습니다.</span><button class="btn pri">다시 열기</button></div>'); d.querySelector("button").onclick = () => { api("/_api/reopen"); d.remove(); }; break; }
  }
}
async function poll() { try { const r = await fetch("/_api/events?from=" + from, { headers: { "X-Spider-Key": KEY } }).then((x) => x.json()); if (from === 0 && r.events.length > 3) log.classList.add("instant"); for (const ev of r.events) render(ev); if (log.classList.contains("instant")) log.querySelectorAll(".msg").forEach((m) => (m.style.animation = "none")), log.classList.remove("instant"); from = r.next; } catch (_) {} setTimeout(poll, 400); }
async function submit() {
  if (busy) return api("/_api/stop");
  const text = ta.value.trim(); if (!text && !files.length) return;
  if (files.some((f) => f.up)) return;   // 올리는 중
  const r = await api("/_api/ask", { text, sel, files: files.map((f) => f.file) }); if (r.ok) { ta.value = ""; ta.style.height = ""; sel = ""; $("#selChip").hidden = true; files = []; drawFiles(); }
}
// 첨부: 단추·끌어 놓기·붙여넣기 → 서버에 원본 그대로 올리고 칩으로 보임. 보낼 때 파일 이름 목록만 지시와 함께 감
function drawFiles() {
  document.querySelectorAll(".chip.fileatt").forEach((x) => x.remove());
  files.forEach((f) => { const c = document.createElement("span"); c.className = "chip fileatt" + (f.up ? " up" : "");
    c.innerHTML = (f.img ? '<img alt="" src="' + f.img + '">' : CLIP) + "<span>" + esc(f.name) + (f.up ? " · 올리는 중" : "") + '</span><button class="x" aria-label="첨부 빼기">' + XI + "</button>";
    c.querySelector(".x").onclick = () => { files = files.filter((x) => x !== f); if (f.img) URL.revokeObjectURL(f.img); drawFiles(); };
    $(".chips").appendChild(c); });
}
async function upload(list) {
  for (const fl of list) {
    if (fl.size > 30 * 1024 * 1024) { add(esc(fl.name) + ": 30MB를 넘어 첨부하지 못했습니다.", "err"); continue; }
    const name = fl.name && fl.name !== "image.png" ? fl.name : "붙여넣은그림_" + new Date().toTimeString().slice(0, 8).replace(/:/g, "") + ".png";
    const f = { name, up: true, img: /^image\//.test(fl.type) ? URL.createObjectURL(fl) : "" }; files.push(f); drawFiles();
    try { const r = await fetch("/_api/upload", { method: "POST", headers: { "X-Spider-Key": KEY, "X-File-Name": encodeURIComponent(name), "Content-Type": "application/octet-stream" }, body: fl }).then((x) => x.json());
      if (r.ok) { f.file = r.file; f.up = false; } else { files = files.filter((x) => x !== f); add(esc(name) + ": " + esc(r.error || "첨부 실패"), "err"); }
    } catch (_) { files = files.filter((x) => x !== f); add(esc(name) + ": 첨부 실패", "err"); }
    drawFiles();
  }
  ta.focus();
}
let dismissed = "";   // X로 뺀 선택: 문서에서 다른 곳을 고르기 전까지 다시 붙이지 않음
ta.addEventListener("focus", async () => { const r = await api("/_api/doc", { cmd: "selection" }); if (r.ok && r.data.has && r.data.text.trim() && r.data.text !== dismissed) { sel = r.data.text; $("#selText").textContent = "선택한 글: " + sel; $("#selChip").hidden = false; } });
ta.addEventListener("input", () => { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 160) + "px"; });
ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } });
send.onclick = submit;
$("#attBtn").onclick = () => $("#attIn").click();
$("#attIn").onchange = (e) => { upload([...e.target.files]); e.target.value = ""; };
ta.addEventListener("paste", (e) => { const fs = [...(e.clipboardData || {}).files || []]; if (fs.length) { e.preventDefault(); upload(fs); } });
let dragN = 0;
document.addEventListener("dragenter", (e) => { if ([...e.dataTransfer.types].includes("Files")) { dragN++; $("#drop").hidden = false; } });
document.addEventListener("dragleave", () => { if (--dragN <= 0) { dragN = 0; $("#drop").hidden = true; } });
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => { e.preventDefault(); dragN = 0; $("#drop").hidden = true; if (e.dataTransfer.files.length) upload([...e.dataTransfer.files]); });
$("#selX").onclick = () => { dismissed = sel; sel = ""; $("#selChip").hidden = true; ta.focus(); };
$("#prevBtn").onclick = () => api("/_api/doc", { cmd: "nav", dir: "prev" });
$("#nextBtn").onclick = () => api("/_api/doc", { cmd: "nav", dir: "next" });
$("#cToggle").onclick = () => { open = !open; $("#cToggle").setAttribute("aria-expanded", String(open)); drawChanges(); };
$("#accAll").onclick = () => api("/_api/doc", { cmd: "decide", ids: items.map((i) => i.id), action: "accept" });
$("#rejAll").onclick = () => api("/_api/doc", { cmd: "decide", ids: items.map((i) => i.id), action: "reject" });
$("#mode").onclick = async () => { const on = $("#mode").getAttribute("aria-pressed") !== "true"; const r = await api("/_api/mode", { confirm: on }); $("#mode").setAttribute("aria-pressed", String(!!r.confirm)); };
$("#menuBtn").onclick = (e) => { e.stopPropagation(); $("#menu").hidden = !$("#menu").hidden; $("#menuBtn").setAttribute("aria-expanded", String(!$("#menu").hidden)); };
document.addEventListener("pointerdown", (e) => { if (!$("#menu").hidden && !e.target.closest("#menu,#menuBtn")) { $("#menu").hidden = true; $("#menuBtn").setAttribute("aria-expanded", "false"); } });   // 메뉴 바깥 아무 곳이나 누르면 닫힘
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#menu").hidden) { $("#menu").hidden = true; $("#menuBtn").setAttribute("aria-expanded", "false"); $("#menuBtn").focus(); } });
window.addEventListener("blur", () => { $("#menu").hidden = true; $("#menuBtn").setAttribute("aria-expanded", "false"); });   // 문서 창을 누르면(패널이 포커스를 잃으면) 닫힘
$("#menu").onclick = (e) => { const a = e.target.dataset.act; $("#menu").hidden = true; if (a === "new") { api("/_api/new"); log.innerHTML = ""; } if (a === "save") api("/_api/doc", { cmd: "save" }); if (a === "reveal") api("/_api/reveal"); };
poll();
