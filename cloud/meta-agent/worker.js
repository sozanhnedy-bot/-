/**
 * World News Meta Agent Broker
 * Cloudflare Worker + KV. This is the task broker, not a Meta scraper.
 * A separate, policy-compliant browser runner must claim jobs and execute
 * only supported actions in Meta's public UI. Never bypass login/CAPTCHA.
 */
const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store" }
  });

const id = () => crypto.randomUUID();

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return json({ ok: true, service: "world-news-meta-agent-broker", version: 1 });
    }

    const auth = request.headers.get("authorization") || "";
    if (!env.AGENT_TOKEN || auth !== `Bearer ${env.AGENT_TOKEN}`) {
      return json({ error: "unauthorized" }, 401);
    }
    if (!env.AGENT_JOBS) return json({ error: "AGENT_JOBS KV binding is missing" }, 503);

    if (request.method === "POST" && url.pathname === "/v1/jobs") {
      let body;
      try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
      const prompt = typeof body.prompt === "string" ? body.prompt.trim() : "";
      const task = body.task === "generate_image" ? "generate_image" : "";
      if (!prompt || prompt.length > 4000 || !task) {
        return json({ error: "task must be generate_image and prompt must be 1-4000 chars" }, 400);
      }
      const jobId = id();
      const job = {
        id: jobId, task, prompt, status: "queued",
        createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(),
        note: "Awaiting a separately configured compliant browser runner."
      };
      await env.AGENT_JOBS.put(`job:${jobId}`, JSON.stringify(job), { expirationTtl: 604800 });
      await env.AGENT_JOBS.put("queue:" + jobId, jobId, { expirationTtl: 86400 });
      return json({ jobId, status: job.status }, 202);
    }

    if (request.method === "POST" && url.pathname === "/v1/runner/claim") {
      const listed = await env.AGENT_JOBS.list({ prefix: "queue:", limit: 1 });
      if (!listed.keys.length) return json({ job: null });
      const queueKey = listed.keys[0].name;
      const jobId = await env.AGENT_JOBS.get(queueKey);
      await env.AGENT_JOBS.delete(queueKey);
      const raw = await env.AGENT_JOBS.get(`job:${jobId}`);
      if (!raw) return json({ job: null });
      const job = JSON.parse(raw);
      if (job.status !== "queued") return json({ job: null });
      job.status = "claimed";
      job.updatedAt = new Date().toISOString();
      await env.AGENT_JOBS.put(`job:${jobId}`, JSON.stringify(job), { expirationTtl: 604800 });
      return json({ job });
    }

    const match = url.pathname.match(/^\/v1\/jobs\/([0-9a-f-]{36})(?:\/(result))?$/i);
    if (match && request.method === "GET" && !match[2]) {
      const raw = await env.AGENT_JOBS.get(`job:${match[1]}`);
      return raw ? json(JSON.parse(raw)) : json({ error: "not_found" }, 404);
    }
    if (match && request.method === "PUT" && match[2]) {
      let body;
      try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
      const raw = await env.AGENT_JOBS.get(`job:${match[1]}`);
      if (!raw) return json({ error: "not_found" }, 404);
      const job = JSON.parse(raw);
      if (!["claimed", "queued"].includes(job.status)) return json({ error: "invalid_state" }, 409);
      const resultUrl = typeof body.resultUrl === "string" ? body.resultUrl : "";
      const error = typeof body.error === "string" ? body.error.slice(0, 500) : "";
      if (!resultUrl && !error) return json({ error: "resultUrl_or_error_required" }, 400);
      if (resultUrl && (!resultUrl.startsWith("https://") || resultUrl.length > 2000)) {
        return json({ error: "resultUrl_must_be_https" }, 400);
      }
      job.status = error ? "failed" : "completed";
      job.resultUrl = resultUrl || null;
      job.error = error || null;
      job.updatedAt = new Date().toISOString();
      await env.AGENT_JOBS.put(`job:${match[1]}`, JSON.stringify(job), { expirationTtl: 604800 });
      return json({ id: job.id, status: job.status });
    }
    return json({ error: "not_found" }, 404);
  }
};
