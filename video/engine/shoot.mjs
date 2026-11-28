// node shoot.mjs --url <url> --out <file.png> [--w 1920 --h 1080 --scale 2] [--wait 2500] [--eval "<js run before the shot>"] [--full]
// Crisp, permission-free screenshots of pages that need no login (our dashboard at 127.0.0.1:8766) in headless Chrome.
// --eval runs in the page (e.g. click a tab or select a case), then the shot waits --wait ms more. --full captures the whole page height.
import { spawn } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : d; };
const URL_ = arg("url"), OUT = resolve(arg("out")), W = Number(arg("w", 1920)), H = Number(arg("h", 1080)), SCALE = Number(arg("scale", 2));
const WAIT = Number(arg("wait", 2500)), EVAL = arg("eval", ""), FULL = process.argv.includes("--full");
mkdirSync(dirname(OUT), { recursive: true });
const port = 9800 + Math.floor(Math.random() * 150), profile = join(tmpdir(), `shoot-${port}`);
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", ["--headless=new", "--hide-scrollbars",
  "--force-color-profile=srgb", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
try {
  let target;
  for (let i = 0; i < 80 && !target; i++) { await sleep(250); try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page"); } catch {} }
  const ws = new WebSocket(target.webSocketDebuggerUrl); await new Promise(r => { ws.onopen = r; });
  let id = 0; const waiting = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m.result ?? m.error); waiting.delete(m.id); } };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: SCALE, mobile: false });
  await send("Page.enable"); await send("Runtime.enable");
  await send("Page.navigate", { url: URL_ }); await sleep(WAIT);
  if (EVAL) { const r = await send("Runtime.evaluate", { expression: EVAL, awaitPromise: true }); if (r.exceptionDetails) throw new Error("eval: " + r.exceptionDetails.exception?.description); await sleep(WAIT); }
  const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: FULL });
  writeFileSync(OUT, Buffer.from(shot.data, "base64")); console.log(`shot → ${OUT}`); ws.close();
} finally { chrome.kill(); setTimeout(() => { try { rmSync(profile, { recursive: true, force: true }); } catch {} }, 500); }
