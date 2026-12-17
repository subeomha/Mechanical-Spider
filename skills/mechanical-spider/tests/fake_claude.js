// 시험용 claude -p 흉내: stream-json으로 init·도구 사용·결과를 내보낸다. 실제 도구는 실행하지 않는다.
let input = ""; process.stdin.on("data", d => input += d); process.stdin.on("end", () => {
  const out = (o) => process.stdout.write(JSON.stringify(o) + "\n");
  out({ type: "system", subtype: "init", session_id: "fake-session-1" });
  out({ type: "assistant", message: { content: [{ type: "tool_use", id: "tu1", name: "Bash", input: { command: 'python -X utf8 "x/spider_do.py" read' } }] } });
  out({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: "tu1", content: "[0] ..." }] } });
  out({ type: "assistant", message: { content: [{ type: "text", text: "받은 지시: " + input.slice(-20) }] } });
  if (process.env.FAKE_LOG) require("fs").appendFileSync(process.env.FAKE_LOG, JSON.stringify({ argv: process.argv.slice(2), input }) + "\n");   // 시험이 받은 인자·지시를 확인
  out({ type: "result", subtype: "success", result: "완료: " + input.slice(-20), usage: { input_tokens: 10, cache_read_input_tokens: 5000, output_tokens: 30 }, total_cost_usd: 0.01, num_turns: 2 });
});
