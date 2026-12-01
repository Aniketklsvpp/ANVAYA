import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const DASHBOARD_URL = process.env.ANVAYA_DASHBOARD_URL ?? "http://127.0.0.1:5173/";
const CDP_PORT = Number(process.env.ANVAYA_E2E_CDP_PORT ?? "9229");

function findBrowserExecutable() {
  const candidates = [
    process.env.ANVAYA_E2E_BROWSER,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
  ].filter(Boolean);

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return null;
}

class CdpClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.exceptions = [];
    this.consoleErrors = [];
  }

  async connect() {
    await new Promise((resolve, reject) => {
      this.ws.addEventListener("open", resolve, { once: true });
      this.ws.addEventListener("error", reject, { once: true });
    });
    this.ws.addEventListener("message", (event) => {
      const msg = JSON.parse(String(event.data));
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) {
          reject(new Error(`CDP error: ${msg.error.message}`));
        } else {
          resolve(msg.result);
        }
        return;
      }
      if (msg.method === "Runtime.exceptionThrown") {
        this.exceptions.push(JSON.stringify(msg.params.exceptionDetails));
      } else if (msg.method === "Runtime.consoleAPICalled" && msg.params?.type === "error") {
        const text = (msg.params.args ?? []).map((a) => a.value ?? a.description ?? "").join(" ");
        this.consoleErrors.push(text);
      }
    });
  }

  send(method, params = {}) {
    const id = this.nextId++;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
    });
  }

  async evalJs(expression) {
    const result = await this.send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (result.exceptionDetails) {
      throw new Error(`Page eval error: ${JSON.stringify(result.exceptionDetails)}`);
    }
    return result.result?.value;
  }

  close() {
    this.ws.close();
  }
}

async function waitFor(fn, timeoutMs = 10000, intervalMs = 150) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const val = await fn();
    if (val) return val;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new Error("Timed out waiting for condition in headless browser E2E.");
}

async function main() {
  const browserPath = findBrowserExecutable();
  if (!browserPath) {
    throw new Error("No Chromium/Edge browser binary found for headless E2E.");
  }

  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "anvaya-cdp-"));
  const proc = spawn(
    browserPath,
    [
      "--headless=new",
      "--disable-gpu",
      `--remote-debugging-port=${CDP_PORT}`,
      "--no-first-run",
      "--no-default-browser-check",
      `--user-data-dir=${userDataDir}`,
      DASHBOARD_URL,
    ],
    { stdio: "ignore" },
  );

  let cdp = null;
  try {
    const target = await waitFor(async () => {
      try {
        const res = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`);
        const pages = await res.json();
        return pages.find((p) => p.type === "page" && p.webSocketDebuggerUrl);
      } catch {
        return null;
      }
    }, 10000);

    cdp = new CdpClient(target.webSocketDebuggerUrl);
    await cdp.connect();
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");

    const statusBadge = await waitFor(async () => {
      return cdp.evalJs(`(() => {
        const text = document.body?.innerText ?? "";
        if (!text.includes("ANVAYA")) return null;
        if (text.includes("Loading supervisor console")) return null;
        const headerBadge = document.querySelector(".topbar-meta .badge")?.textContent?.trim() ?? "";
        if (!headerBadge || headerBadge.includes("connecting")) return null;
        return headerBadge;
      })()`);
    }, 12000);

    const hasBackendError = await cdp.evalJs(
      `document.body.innerText.includes("Backend Connection Error")`,
    );
    if (hasBackendError) {
      const errText = await cdp.evalJs(`document.querySelector('[role="alert"]')?.innerText`);
      throw new Error(`Dashboard loaded with Backend Connection Error: ${errText}`);
    }

    // 1. Live Operations: verify table + click row + check CallDetailsPanel + PatientJourneyPanel
    const opsSummary = await cdp.evalJs(`(() => {
      const rows = Array.from(document.querySelectorAll("table tbody tr"));
      if (rows.length > 0) rows[0].click();
      return {
        rowCount: rows.length,
        hasCallDetails: document.body.innerText.includes("Call Details") || document.body.innerText.includes("CALL-"),
        hasJourneyPanel: document.body.innerText.includes("Patient Journey"),
      };
    })()`);

    // 2. Escalation Centre: switch tab, perform claim & resolve if a queued/open button is present
    await cdp.evalJs(`(() => {
      const btn = Array.from(document.querySelectorAll(".nav-tab")).find((b) => b.textContent.includes("Escalation Centre"));
      btn?.click();
    })()`);

    await waitFor(() =>
      cdp.evalJs(`document.body.innerText.includes("Escalation Centre")`),
    );

    const escActionResult = await cdp.evalJs(`(async () => {
      const claimBtn = Array.from(document.querySelectorAll("button")).find(
        (b) => b.textContent?.includes("Acknowledge & Assign to Me") && !b.disabled
      );
      let claimed = false;
      if (claimBtn) {
        claimBtn.click();
        claimed = true;
        await new Promise((r) => setTimeout(r, 700));
      }
      const resolveBtn = Array.from(document.querySelectorAll("button")).find(
        (b) => b.textContent?.trim() === "Resolve Escalation" && !b.disabled
      );
      let resolved = false;
      if (resolveBtn) {
        resolveBtn.click();
        resolved = true;
        await new Promise((r) => setTimeout(r, 700));
      }
      return {
        claimed,
        resolved,
        hasCardsOrEmpty: document.querySelectorAll("button").length > 0 || document.body.innerText.includes("No active escalations"),
      };
    })()`);

    // 3. Audit History & Analytics tabs
    await cdp.evalJs(`(() => {
      const btn = Array.from(document.querySelectorAll(".nav-tab")).find((b) => b.textContent.includes("Audit History"));
      btn?.click();
    })()`);
    const auditOk = await waitFor(() =>
      cdp.evalJs(
        `document.body.innerText.includes("Audit") || document.body.innerText.includes("No audit")`,
      ),
    );

    await cdp.evalJs(`(() => {
      const btn = Array.from(document.querySelectorAll(".nav-tab")).find((b) => b.textContent.includes("Analytics"));
      btn?.click();
    })()`);
    const analyticsOk = await waitFor(() =>
      cdp.evalJs(`document.body.innerText.includes("Analytics")`),
    );

    // 4. Verify zero raw JWTs exposed in DOM text
    const leakedJwt = await cdp.evalJs(
      `/eyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\./.test(document.body.innerText)`,
    );
    if (leakedJwt) {
      throw new Error("Security violation: JWT-shaped token rendered into dashboard DOM.");
    }
    if (cdp.exceptions.length > 0 || cdp.consoleErrors.length > 0) {
      throw new Error(
        `Browser runtime/console errors detected: exceptions=${cdp.exceptions.join("; ")} consoleErrors=${cdp.consoleErrors.join("; ")}`,
      );
    }

    console.log(
      JSON.stringify({
        browser: path.basename(browserPath),
        url: DASHBOARD_URL,
        statusBadge,
        opsSummary,
        escActionResult,
        auditOk: Boolean(auditOk),
        analyticsOk: Boolean(analyticsOk),
        leakedJwt: false,
      }),
    );
  } finally {
    cdp?.close();
    proc.kill("SIGKILL");
    try {
      fs.rmSync(userDataDir, { recursive: true, force: true });
    } catch {
      // ignore temp lock on Windows exit
    }
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
