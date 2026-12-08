#!/usr/bin/env node
import crypto from "node:crypto";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import process from "node:process";

function argument(name, fallback = null) {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] ?? fallback : fallback;
}

async function loadPlaywright() {
  try {
    return await import("playwright");
  } catch {}
  try {
    const requireFromWorkspace = createRequire(path.join(process.cwd(), "package.json"));
    const module = await import(requireFromWorkspace.resolve("playwright"));
    return module.chromium ? module : module.default;
  } catch {}
  return null;
}

const url = argument("--url");
const geometryPath = argument("--geometry");
const htmlPath = argument("--html");
const outputPath = argument("--out", geometryPath);
const executablePath = argument("--executable-path", process.env.PLAYWRIGHT_CHROME_PATH || null);
if (!url || !geometryPath || !htmlPath || !outputPath) {
  console.error("Usage: measure-geometry.mjs --url <url> --geometry <geometry-audit.json> --html <dist/index.html> [--out <path>] [--executable-path <path>]");
  process.exit(2);
}

const playwright = await loadPlaywright();
if (!playwright) {
  console.error("Playwright is unavailable. Install it in the active workspace before measuring geometry.");
  process.exit(2);
}

const geometryFile = path.resolve(geometryPath);
const htmlFile = path.resolve(htmlPath);
const outputFile = path.resolve(outputPath);
const payload = JSON.parse(await fs.readFile(geometryFile, "utf8"));
const viewport = payload.contract_viewport;
if (!Number.isFinite(viewport?.width) || !Number.isFinite(viewport?.height)) {
  console.error("geometry-audit.json needs a numeric contract_viewport");
  process.exit(2);
}

const browser = await playwright.chromium.launch({headless: true, executablePath: executablePath || undefined});
try {
  const page = await browser.newPage({viewport});
  await page.goto(url, {waitUntil: "networkidle", timeout: 30000});
  const actual = await page.evaluate(() => {
    const rect = (selector) => document.querySelector(selector).getBoundingClientRect();
    const rail = rect(".rail");
    const sidebar = rect(".workspace-sidebar");
    const featureGrid = rect(".feature-grid");
    const hero = rect(".feature-card.hero");
    const compact = rect(".feature-card.compact");
    const records = rect(".records");
    const railMessage = rect('[data-rail="message"]');
    const railCreate = rect('[data-rail="create"]');
    const railProfile = rect('[data-rail="profile"]');
    const railTools = rect(".rail-tools");
    return {
      viewport_css: {width: innerWidth, height: innerHeight},
      anchors_px: {
        rail_width: rail.width,
        workspace_sidebar_width: sidebar.width,
        workspace_sidebar_right: sidebar.right,
        feature_grid_left: featureGrid.left,
        feature_grid_right: featureGrid.right,
        hero_top: hero.top,
        hero_height: hero.height,
        compact_top: compact.top,
        compact_height: compact.height,
        records_top: records.top,
        rail_message_top: railMessage.top,
        rail_create_top: railCreate.top,
        rail_profile_top: railProfile.top,
        main_left_gutter: featureGrid.left - sidebar.right,
        rail_tools_bottom: railTools.bottom,
        rail_bottom_safe_area: innerHeight - railTools.bottom,
      },
    };
  });
  const horizontal = new Set(["rail_width", "workspace_sidebar_width", "workspace_sidebar_right", "feature_grid_left", "feature_grid_right", "main_left_gutter"]);
  actual.anchors_ratio = Object.fromEntries(Object.entries(actual.anchors_px).map(([name, value]) => [name, value / (horizontal.has(name) ? actual.viewport_css.width : actual.viewport_css.height)]));
  const htmlBytes = await fs.readFile(htmlFile);
  const root = path.dirname(outputFile);
  const sourceHtml = path.relative(root, htmlFile) || path.basename(htmlFile);
  payload.actual = actual;
  payload.measurement = {
    coordinate_system: "viewport_css_top_left",
    source_url: url,
    source_html: sourceHtml,
    source_html_sha256: crypto.createHash("sha256").update(htmlBytes).digest("hex"),
    executable_path: executablePath,
    captured_at: new Date().toISOString(),
  };
  await fs.mkdir(path.dirname(outputFile), {recursive: true});
  await fs.writeFile(outputFile, `${JSON.stringify(payload, null, 2)}\n`);
  console.log(JSON.stringify({ok: true, output: outputFile, actual, measurement: payload.measurement}, null, 2));
} finally {
  await browser.close();
}
