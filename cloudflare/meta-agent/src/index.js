import puppeteer from "@cloudflare/puppeteer";

const headers = { "content-type": "application/json; charset=utf-8" };
const reply = (body, status = 200) => new Response(JSON.stringify(body), { status, headers });
const key = id => "job:" + id;

async function getJob(env, id) {
  return env.META_AGENT_KV.get(key(id), "json");
}
async function saveJob(env, job) {
  await env.META_AGENT_KV.put(key(job.id), JSON.stringify(job), { expirationTtl: 86400 });
}
function authorized(request, env) {
  return Boolean(env.AGENT_API_TOKEN) &&
    request.headers.get("authorization") === "Bearer " + env.AGENT_API_TOKEN;
}

async function inspectMeta(job, env) {
  let browser;
  try {
    browser = await puppeteer.launch(env.BROWSER);
    const page = await browser.newPage();
    await page.setViewport({ width: 1365, height: 900 });
    await page.goto("https://www.meta.ai/", { waitUntil: "domcontentloaded", timeout: 45000 });
    await new Promise(resolve => setTimeout(resolve, 2000));
    const info = await page.evaluate(() => {
      const body = (document.body?.innerText || "").slice(0, 4000);
      const composers = [...document.querySelectorAll("textarea,input,[contenteditable='true']")]
        .filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; })
        .map(el => ({ tag: el.tagName.toLowerCase(), placeholder: el.getAttribute("placeholder") || el.getAttribute("aria-label") || "" }));
      return {
        title: document.title,
        url: location.href,
        visibleComposerCount: composers.length,
        loginLikely: /log in|sign in|تسجيل الدخول/i.test(body),
        verificationLikely: /captcha|security check|confirm you're human/i.test(body),
        excerpt: body.slice(0, 1000)
      };
    });
    const screenshot = await page.screenshot({ type: "jpeg", quality: 65 });
    await env.META_AGENT_KV.put("shot:" + job.id, screenshot, { expirationTtl: 1800 });
    return {
      status: info.verificationLikely ? "blocked_for_human_check" :
        info.loginLikely ? "needs_login" :
        info.visibleComposerCount ? "interface_detected" : "meta_opened",
      pageInfo: info,
      screenshotPath: "/v1/jobs/" + job.id + "/screenshot",
      note: "Inspection only. No login, CAPTCHA bypass, prompt submission, or claim of generated output."
    };
  } finally {
    if (browser) await browser.close().catch(() => {});
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: {
      "access-control-allow-origin": "*",
      "access-control-allow-methods": "GET,POST,OPTIONS",
      "access-control-allow-headers": "authorization,content-type"
    }});
    if (!authorized(request, env)) return reply({ error: "Unauthorized" }, 401);

    if (request.method === "GET" && url.pathname === "/health") {
      return reply({ ok: true, service: "world-news-meta-agent" });
    }
    if (request.method === "POST" && url.pathname === "/v1/jobs") {
      let body;
      try { body = await request.json(); } catch { return reply({ error: "Invalid JSON" }, 400); }
      const prompt = typeof body.prompt === "string" ? body.prompt.trim() : "";
      if (!prompt || prompt.length > 4000) return reply({ error: "prompt must be 1-4000 characters" }, 400);
      const job = {
        id: crypto.randomUUID(), prompt, kind: body.kind === "image" ? "image" : "prepare",
        status: "queued", createdAt: new Date().toISOString(), result: null, error: null
      };
      await saveJob(env, job);
      return reply({ job }, 201);
    }
    const shot = url.pathname.match(/^\/v1\/jobs\/([a-f0-9-]+)\/screenshot$/i);
    if (request.method === "GET" && shot) {
      const data = await env.META_AGENT_KV.get("shot:" + shot[1], "arrayBuffer");
      return data ? new Response(data, { headers: { "content-type": "image/jpeg", "cache-control": "no-store" } })
        : reply({ error: "Screenshot expired or unavailable" }, 404);
    }
    const inspect = url.pathname.match(/^\/v1\/jobs\/([a-f0-9-]+)\/inspect$/i);
    if (request.method === "POST" && inspect) {
      const job = await getJob(env, inspect[1]);
      if (!job) return reply({ error: "Job not found or expired" }, 404);
      if (job.status === "running") return reply({ error: "Already running" }, 409);
      job.status = "running"; await saveJob(env, job);
      try { job.result = await inspectMeta(job, env); job.status = job.result.status; }
      catch (error) { job.status = "failed"; job.error = String(error?.message || error).slice(0, 500); }
      job.updatedAt = new Date().toISOString(); await saveJob(env, job);
      return reply({ job });
    }
    const match = url.pathname.match(/^\/v1\/jobs\/([a-f0-9-]+)$/i);
    if (request.method === "GET" && match) {
      const job = await getJob(env, match[1]);
      return job ? reply({ job }) : reply({ error: "Job not found or expired" }, 404);
    }
    return reply({ error: "Not found" }, 404);
  }
};
