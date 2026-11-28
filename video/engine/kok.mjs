// node kok.mjs <voice> <speed> <out.wav> "<text>"
import { writeFileSync } from "node:fs";
const [voice, speed, out, text] = process.argv.slice(2);
const base = "https://hexgrad-kokoro-tts.hf.space/gradio_api"; const session = Math.random().toString(36).slice(2);
const j = await fetch(`${base}/queue/join`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ data: [text, voice, Number(speed), false], fn_index: 4, session_hash: session, event_data: null }) });
if (!j.ok) { console.log(voice, "queue", j.status); process.exit(1); }
const ev = await (await fetch(`${base}/queue/data?session_hash=${session}`)).text();
const done = ev.split("\n").filter(l => l.startsWith("data:")).map(l => JSON.parse(l.slice(5))).find(m => m.msg === "process_completed");
const url = done?.success && done.output?.data?.[0]?.url;
if (!url) { console.log(voice, "no audio", JSON.stringify(done ?? {}).slice(0, 300)); process.exit(1); }
writeFileSync(out, Buffer.from(await (await fetch(url)).arrayBuffer())); console.log(voice, "ok");
