#!/usr/bin/env node
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import nodePath from "node:path";
import process from "node:process";

function argument(name, fallback = null) {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] ?? fallback : fallback;
}

function output(payload, asJson) {
  if (asJson) {
    console.log(JSON.stringify(payload, null, 2));
  } else if (payload.ok) {
    console.log(`captured: ${payload.path}`);
  } else {
    console.error(`error: ${payload.error}`);
  }
}

function classifyError(phase, error) {
  if (phase === "navigation") return "navigation_failed";
  if (phase === "screenshot") return "screenshot_failed";
  if (String(error).toLowerCase().includes("browser")) return "browser_failed";
  return "runtime_failed";
}

const url = argument("--url");
const outDir = argument("--out", "screenshots/actual");
const name = argument("--name", "screen");
const viewportText = argument("--viewport", "1440x900");
const executablePath = argument("--executable-path", process.env.PLAYWRIGHT_CHROME_PATH || null);
const outputJson = argument("--out-json");
const asJson = process.argv.includes("--json");
const [widthText, heightText] = viewportText.split("x");
const width = Number(widthText);
const height = Number(heightText);

if (!url || !Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1) {
  output({ok: false, error: "Usage: --url <url> --out <dir> --name <name> --viewport <width>x<height>"}, asJson);
  process.exit(2);
}

async function loadPlaywright() {
  try {
    return await import("playwright");
  } catch {}
  try {
    const requireFromWorkspace = createRequire(nodePath.join(process.cwd(), "package.json"));
    const module = await import(requireFromWorkspace.resolve("playwright"));
    return module.chromium ? module : module.default;
  } catch {}
  return null;
}

const playwright = await loadPlaywright();
if (!playwright) {
  output({ok: false, error: "Playwright is unavailable. Install it in the active workspace before capturing screens."}, asJson);
  process.exit(2);
}

const path = `${outDir.replace(/\/$/, "")}/${name}.png`;
await fs.mkdir(outDir, {recursive: true});
let browser;
let phase = "browser";
try {
  browser = await playwright.chromium.launch({headless: true, executablePath: executablePath || undefined});
  const page = await browser.newPage({viewport: {width, height}, deviceScaleFactor: 1});
  phase = "navigation";
  await page.goto(url, {waitUntil: "networkidle", timeout: 30000});
  await page.addStyleTag({content: "*, *::before, *::after { animation: none !important; transition: none !important; caret-color: transparent !important; }"});
  phase = "screenshot";
  await page.screenshot({path, fullPage: false});
  const payload = {ok: true, path, url, viewport: {width, height}, executable_path: executablePath};
  if (outputJson) {
    await fs.mkdir(nodePath.dirname(nodePath.resolve(outputJson)), {recursive: true});
    await fs.writeFile(outputJson, `${JSON.stringify(payload, null, 2)}\n`);
  }
  output(payload, asJson);
} catch (error) {
  output({ok: false, error: String(error), error_type: classifyError(phase, error), url, viewport: {width, height}, executable_path: executablePath}, true);
  process.exitCode = 2;
} finally {
  if (browser) await browser.close();
}
