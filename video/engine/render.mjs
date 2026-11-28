// node render.mjs --page <file.html> [--query "b=..."] [--fps 30] [--scale 2] [--out dir] [--stills 0,2.5,9]
// Renders a 1080x1920 composition frame by frame in headless Chrome: seek(t), wait two frames, screenshot.
// --scale 2 gives 2160x3840 PNGs. The page must define window.seek(t), window.LENGTH and set window.READY.
import { spawn } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : d; };
const PAGE = resolve(arg("page")), FPS = Number(arg("fps", 30)), SCALE = Number(arg("scale", 2)), QUERY = arg("query", "");
const stills = arg("stills") ? arg("stills").split(",").map(Number) : null;
const outDir = resolve(arg("out", stills ? "stills" : "frames"));
rmSync(outDir, { recursive: true, force: true }); mkdirSync(outDir, { recursive: true });

const port = 9000 + Math.floor(Math.random() * 800), profile = join(tmpdir(), `reel-render-${port}`);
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
    const r = await send("Runtime.evaluate", { expression: `seek(${t}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))`, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(`seek(${t}): ${r.exceptionDetails.exception?.description}`);
    const shot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(outDir, stills ? `t${t.toFixed(2)}.png` : `${String(i).padStart(5, "0")}.png`), Buffer.from(shot.data, "base64"));
    if (!stills && i % 60 === 0) process.stdout.write(`${i}/${times.length} ${((Date.now() - t0) / 1000 / (i + 1)).toFixed(2)} s/frame\n`);
  }
  console.log(`${times.length} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s → ${outDir}`);
  ws.close();
} finally {
  chrome.kill();
  setTimeout(() => { try { rmSync(profile, { recursive: true, force: true }); } catch {} }, 500);
}
