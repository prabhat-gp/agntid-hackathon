// node render.mjs --page <file.html> [--query "b=..."] [--fps 30] [--scale 1] [--w 1920 --h 1080] [--out dir] [--stills 0,2.5,9] [--workers 4]
// Renders a composition frame by frame in headless Chrome: seek(t), wait two frames, screenshot.
// --scale 2 doubles the pixel size (4K for 1920x1080). The page must define window.seek(t), window.LENGTH and set window.READY.
// --workers N splits the frames across N headless Chrome processes (frame i goes to worker i % N); files keep global numbering.
import { spawn } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : d; };
const PAGE = resolve(arg("page")), FPS = Number(arg("fps", 30)), SCALE = Number(arg("scale", 2)), QUERY = arg("query", "");
const stills = arg("stills") ? arg("stills").split(",").map(Number) : null;
const outDir = resolve(arg("out", stills ? "stills" : "frames"));
const WORKERS = Number(arg("workers", 1)), PART = arg("part");   // PART "k/N" = internal worker slice
if (!PART) { rmSync(outDir, { recursive: true, force: true }); mkdirSync(outDir, { recursive: true }); }

if (WORKERS > 1 && !PART && !stills) {
  const t0 = Date.now(), base = process.argv.slice(2).filter((a, i, all) => a !== "--workers" && all[i - 1] !== "--workers");
  const codes = await Promise.all(Array.from({ length: WORKERS }, (_, k) => new Promise(done => {
    const child = spawn(process.execPath, [new URL(import.meta.url).pathname, ...base, "--part", `${k}/${WORKERS}`], { stdio: ["ignore", "pipe", "inherit"] });
    child.stdout.on("data", d => process.stdout.write(`[w${k}] ${d}`));
    child.on("exit", done);
  })));
  if (codes.some(c => c !== 0)) { console.error("a render worker failed:", codes); process.exit(1); }
  console.log(`all ${WORKERS} workers done in ${((Date.now() - t0) / 1000).toFixed(0)} s → ${outDir}`);
  process.exit(0);
}
const [partK, partN] = PART ? PART.split("/").map(Number) : [0, 1];

const port = 9000 + Math.floor(Math.random() * 700) + partK * 7, profile = join(tmpdir(), `reel-render-${port}`);
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", ["--headless=new", "--hide-scrollbars",
  "--force-color-profile=srgb", "--font-render-hinting=none", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
try {
  let target;
  for (let i = 0; i < 80 && !target; i++) { await sleep(250); try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page"); } catch {} }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => { ws.onopen = r; });
  let id = 0; const waiting = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m.result ?? m.error); waiting.delete(m.id); } };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await send("Emulation.setDeviceMetricsOverride", { width: Number(arg("w", 1920)), height: Number(arg("h", 1080)), deviceScaleFactor: SCALE, mobile: false });
  await send("Page.enable"); await send("Runtime.enable");
  await send("Page.navigate", { url: "file://" + PAGE + (QUERY ? "?" + QUERY : "") });
  for (let i = 0; i < 60; i++) { await sleep(250); const r = await send("Runtime.evaluate", { expression: "!!window.READY", returnByValue: true }); if (r.result?.value) break; if (i === 59) { const e = await send("Runtime.evaluate", { expression: "window.ERR || 'no error recorded'", returnByValue: true }); throw new Error("page never set READY: " + e.result?.value); } }
  const len = (await send("Runtime.evaluate", { expression: "window.LENGTH", returnByValue: true })).result.value;
  const times = stills ?? Array.from({ length: Math.round(FPS * len) }, (_, i) => i / FPS);
  const t0 = Date.now();
  for (const [i, t] of times.entries()) {
    if (i % partN !== partK) continue;
    const r = await send("Runtime.evaluate", { expression: `seek(${t}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))`, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(`seek(${t}): ${r.exceptionDetails.exception?.description}`);
    const shot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(outDir, stills ? `t${t.toFixed(2)}.png` : `${String(i).padStart(5, "0")}.png`), Buffer.from(shot.data, "base64"));
    if (!stills && i % 60 === 0) process.stdout.write(`${i}/${times.length} ${((Date.now() - t0) / 1000 / (i + 1)).toFixed(2)} s/frame\n`);
  }
  const mine = times.filter((_, i) => i % partN === partK).length;
  console.log(`${mine}${partN > 1 ? ` of ${times.length}` : ""} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s → ${outDir}`);
  ws.close();
} finally {
  chrome.kill();
  setTimeout(() => { try { rmSync(profile, { recursive: true, force: true }); } catch {} }, 500);
}
