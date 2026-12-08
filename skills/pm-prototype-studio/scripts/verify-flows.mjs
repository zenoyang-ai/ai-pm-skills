#!/usr/bin/env node
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import process from "node:process";

function argument(name, fallback = null) {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] ?? fallback : fallback;
}

function emit(payload, asJson) {
  if (asJson) console.log(JSON.stringify(payload, null, 2));
  else console.log(`flow: ${payload.passed ? "passed" : "failed"}`);
}

const flowPath = argument("--flow") ?? process.argv.find((item) => item.endsWith(".json"));
const baseUrl = argument("--base-url", "");
const executablePath = argument("--executable-path", process.env.PLAYWRIGHT_CHROME_PATH || null);
const outputPath = argument("--out");
const asJson = process.argv.includes("--json");
if (!flowPath) {
  emit({passed: false, errors: ["Usage: verify-flows.mjs <flow.json> [--base-url <url>] --json"]}, asJson);
  process.exit(2);
}

let flow;
try {
  flow = JSON.parse(await fs.readFile(flowPath, "utf8"));
} catch (error) {
  emit({passed: false, errors: [`Could not read flow JSON: ${error}`]}, true);
  process.exit(2);
}

const flowDirectory = path.dirname(path.resolve(flowPath));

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

const playwright = await loadPlaywright();
if (!playwright) {
  emit({passed: false, errors: ["Playwright is unavailable. Install it in the active workspace before verifying flows."]}, asJson);
  process.exit(2);
}

function target(page, step) {
  if (step.test_id) return page.getByTestId(step.test_id);
  if (step.label) return page.getByLabel(step.label, {exact: step.exact ?? true});
  if (step.placeholder) return page.getByPlaceholder(step.placeholder, {exact: step.exact ?? true});
  if (step.role) return page.getByRole(step.role, {name: step.name, exact: step.exact ?? true});
  throw new Error("A step needs test_id, label, placeholder, or role");
}

const startedAt = new Date().toISOString();
const viewport = flow.viewport ?? {width: 1440, height: 900};
const screenshots = [];
let browser;
const results = [];
let passed = true;
let destination = flow.url;
try {
  browser = await playwright.chromium.launch({headless: true, executablePath: executablePath || undefined});
  const page = await browser.newPage({viewport});
  destination = baseUrl ? new URL(flow.url, baseUrl).toString() : flow.url;
  await page.goto(destination, {waitUntil: "networkidle", timeout: 30000});
  await page.addStyleTag({content: "*, *::before, *::after { animation: none !important; transition: none !important; caret-color: transparent !important; }"});
  for (const [index, step] of (flow.steps ?? []).entries()) {
    try {
      if (step.action === "click") await target(page, step).click();
      else if (step.action === "fill") await target(page, step).fill(String(step.value ?? ""));
      else if (step.action === "press") await target(page, step).press(step.key);
      else if (step.action === "wait") await page.waitForTimeout(Number(step.ms ?? 0));
      else if (step.action === "expect_visible") await target(page, step).waitFor({state: "visible"});
      else if (step.action === "expect_text") await page.getByText(step.text, {exact: step.exact ?? false}).first().waitFor({state: "visible"});
      else if (step.action === "expect_attribute") {
        if (!step.attribute) throw new Error("An expect_attribute step needs attribute");
        const actual = await target(page, step).getAttribute(step.attribute);
        const expected = Object.prototype.hasOwnProperty.call(step, "value") ? step.value : null;
        if (actual !== expected) throw new Error(`Expected ${step.attribute}=${expected}, received ${actual}`);
      }
      else if (step.action === "screenshot") {
        if (!step.path) throw new Error("A screenshot step needs path");
        const screenshotPath = path.isAbsolute(step.path) ? step.path : path.join(flowDirectory, step.path);
        await fs.mkdir(path.dirname(screenshotPath), {recursive: true});
        await page.screenshot({path: screenshotPath, fullPage: false});
        screenshots.push(screenshotPath);
      }
      else throw new Error(`Unsupported action: ${step.action}`);
      results.push({index, passed: true, action: step.action});
    } catch (error) {
      passed = false;
      results.push({index, passed: false, action: step.action, error: String(error)});
      if (flow.stop_on_failure !== false) break;
    }
  }
} catch (error) {
  passed = false;
  results.push({index: null, passed: false, action: browser ? "navigate" : "browser", error: String(error)});
} finally {
  if (browser) await browser.close();
}
const payload = {passed, flow_path: path.resolve(flowPath), url: flow.url, resolved_url: destination, base_url: baseUrl || null, viewport, browser: "chromium", executable_path: executablePath, started_at: startedAt, finished_at: new Date().toISOString(), screenshots, steps: results};
if (outputPath) {
  await fs.mkdir(path.dirname(path.resolve(outputPath)), {recursive: true});
  await fs.writeFile(outputPath, `${JSON.stringify(payload, null, 2)}\n`);
}
emit(payload, asJson);
process.exit(passed ? 0 : 1);
