const corsHeaders = {
  "Access-Control-Allow-Origin": "https://sozanhnedy-bot.github.io",
  "Access-Control-Allow-Methods": "GET,POST,PATCH,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type,Authorization",
  "Access-Control-Max-Age": "86400"
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", ...corsHeaders }
  });
}
function validUrl(value) {
  if (!value) return true;
  try { const u = new URL(value); return u.protocol === "https:" || u.protocol === "http:"; }
  catch { return false; }
}
function iso(value) {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
}
async function authorized(request, env) {
  const expected = env.ADMIN_TOKEN;
  const supplied = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
  if (!expected || !supplied) return false;
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(expected)),
    crypto.subtle.digest("SHA-256", enc.encode(supplied))
  ]);
  const x = new Uint8Array(a), y = new Uint8Array(b);
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

const DAILY_IMAGE_CAP = 25;
const DAILY_IP_CAP = 5;
const FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell";

async function hashClientIp(request) {
  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(ip));
  return Array.from(new Uint8Array(digest)).map(value => value.toString(16).padStart(2, '0')).join('');
}

async function imageStatus(env) {
  const day = new Date().toISOString().slice(0, 10);
  const row = await env.DB.prepare("SELECT images FROM ai_daily_usage WHERE day = ?").bind(day).first();
  return { day, imagesUsed: Number(row?.images || 0), dailyLimit: DAILY_IMAGE_CAP, model: FLUX_MODEL, freeTierOnly: true };
}

async function generateImage(request, env) {
  if (request.method === "GET") {
    if (!env.DB) return json({ error: "Database binding DB is missing" }, 503);
    return json(await imageStatus(env));
  }
  if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
  if (!env.AI || !env.DB) return json({ error: "Workers AI or D1 binding is missing" }, 503);
  let body;
  try { body = await request.json(); } catch { return json({ error: "أرسل طلب JSON صالحًا." }, 400); }
  const prompt = String(body.prompt || "").trim();
  if (prompt.length < 8 || prompt.length > 1200) return json({ error: "وصف الصورة يجب أن يكون بين 8 و1200 حرف." }, 400);
  const day = new Date().toISOString().slice(0, 10);
  const ipHash = await hashClientIp(request);
  const ipReservation = await env.DB.prepare(
    "INSERT INTO ai_ip_daily_usage (day, ip_hash, images) VALUES (?, ?, 1) ON CONFLICT(day, ip_hash) DO UPDATE SET images = images + 1 WHERE images < ? RETURNING images"
  ).bind(day, ipHash, DAILY_IP_CAP).first();
  if (!ipReservation) return json({ error: "وصلت إلى حد هذا الاتصال اليومي: 5 صور. حاول بعد إعادة ضبط الحصة.", quota: await imageStatus(env) }, 429);

  const reservation = await env.DB.prepare(
    "INSERT INTO ai_daily_usage (day, images) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET images = images + 1 WHERE images < ? RETURNING images"
  ).bind(day, DAILY_IMAGE_CAP).first();
  if (!reservation) {
    await env.DB.prepare("UPDATE ai_ip_daily_usage SET images = MAX(images - 1, 0) WHERE day = ? AND ip_hash = ?").bind(day, ipHash).run();
    return json({ error: "انتهت الحصة المجانية اليومية للصور. تتجدد عند منتصف الليل UTC.", quota: await imageStatus(env) }, 429);
  }
  try {
    const result = await env.AI.run(FLUX_MODEL, { prompt, steps: 4 });
    if (!result || typeof result.image !== "string" || !result.image.length) throw new Error("The image model returned no image.");
    return json({
      ok: true,
      image: result.image,
      mimeType: "image/jpeg",
      model: FLUX_MODEL,
      quota: { day, imagesUsed: Number(reservation.images), dailyLimit: DAILY_IMAGE_CAP, perConnectionUsed: Number(ipReservation.images), perConnectionLimit: DAILY_IP_CAP, freeTierOnly: true }
    });
  } catch (error) {
    await env.DB.prepare("UPDATE ai_daily_usage SET images = MAX(images - 1, 0) WHERE day = ?").bind(day).run();
    await env.DB.prepare("UPDATE ai_ip_daily_usage SET images = MAX(images - 1, 0) WHERE day = ? AND ip_hash = ?").bind(day, ipHash).run();
    const detail = String(error?.message || error).slice(0, 180);
    return json({ error: "تعذر إنشاء الصورة. قد تكون حصة Workers AI المجانية اليومية قد انتهت.", detail }, 503);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders });
    if (url.pathname === "/api/ai/image") {
      try { return await generateImage(request, env); }
      catch (error) { return json({ error: "AI image service error", detail: String(error?.message || error).slice(0, 180) }, 500); }
    }
    if (!url.pathname.startsWith("/api/")) return json({ ok: true, service: "YouTube Lab Control API", mode: "administrative-only", imageService: "FLUX.1 schnell free quota" });
    if (!(await authorized(request, env))) return json({ error: "Unauthorized" }, 401);
    if (!env.DB) return json({ error: "Database binding DB is missing" }, 503);

    try {
      if (url.pathname === "/api/tasks" && request.method === "GET") {
        const requestedLimit = Number(url.searchParams.get("limit") || 3000);
        const limit = Number.isFinite(requestedLimit) ? Math.min(3000, Math.max(1, Math.floor(requestedLimit))) : 3000;
        const q = (url.searchParams.get("q") || "").trim().slice(0, 100);
        const status = url.searchParams.get("status") || "all";
        const allowedStatuses = ["all","pending","scheduled","paused","running","completed","cancelled"];
        if (!allowedStatuses.includes(status)) return json({ error: "حالة البحث غير معروفة" }, 400);
        let sql = "SELECT * FROM tasks WHERE 1=1";
        const args = [];
        if (q) { sql += " AND (title LIKE ? OR CAST(id AS TEXT) LIKE ?)"; args.push("%" + q + "%", "%" + q + "%"); }
        if (status !== "all") { sql += " AND status = ?"; args.push(status); }
        sql += " ORDER BY COALESCE(scheduled_at, created_at) ASC LIMIT ?";
        args.push(limit);
        const rows = await env.DB.prepare(sql).bind(...args).all();
        const counts = await env.DB.prepare("SELECT status, COUNT(*) AS count FROM tasks GROUP BY status").all();
        return json({ tasks: rows.results || [], counts: counts.results || [], limit });
      }

      if (url.pathname === "/api/tasks" && request.method === "POST") {
        const body = await request.json();
        const title = String(body.title || "").trim().slice(0, 160);
        const link = String(body.url || "").trim().slice(0, 2048);
        const notes = String(body.notes || "").trim().slice(0, 1000);
        const requestedSchedule = iso(body.scheduledAt);
        const delay = Number(body.delaySeconds || 0);
        const scheduledAt = requestedSchedule || (delay > 0 ? new Date(Date.now() + delay * 1000).toISOString() : null);
        if (!title) return json({ error: "العنوان مطلوب" }, 400);
        if (!validUrl(link)) return json({ error: "الرابط يجب أن يبدأ بـ http أو https" }, 400);
        if (requestedSchedule === undefined) return json({ error: "موعد الجدولة غير صحيح" }, 400);
        if (!Number.isInteger(delay) || delay < 0 || delay > 604800) return json({ error: "التأجيل يجب أن يكون بين 0 و604800 ثانية" }, 400);
        const count = await env.DB.prepare("SELECT COUNT(*) AS n FROM tasks").first();
        if ((count?.n || 0) >= 3000) return json({ error: "وصلت إلى الحد الأقصى وهو 3000 سجل" }, 409);
        const id = crypto.randomUUID();
        const now = new Date().toISOString();
        const state = scheduledAt || delay > 0 ? "scheduled" : "pending";
        await env.DB.prepare("INSERT INTO tasks (id,title,url,status,scheduled_at,delay_seconds,notes,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)")
          .bind(id,title,link,state,scheduledAt,delay,notes,now,now).run();
        return json({ ok: true, id }, 201);
      }

      const match = url.pathname.match(/^\/api\/tasks\/([a-f0-9-]+)$/i);
      if (match && request.method === "PATCH") {
        const id = match[1];
        const body = await request.json();
        const allowed = ["pending","scheduled","paused","running","completed","cancelled"];
        const status = body.status;
        if (status && !allowed.includes(status)) return json({ error: "حالة غير معروفة" }, 400);
        const current = await env.DB.prepare("SELECT * FROM tasks WHERE id = ?").bind(id).first();
        if (!current) return json({ error: "السجل غير موجود" }, 404);
        const title = body.title === undefined ? current.title : String(body.title).trim().slice(0,160);
        const link = body.url === undefined ? current.url : String(body.url).trim().slice(0,2048);
        const notes = body.notes === undefined ? current.notes : String(body.notes).trim().slice(0,1000);
        let scheduledAt = body.scheduledAt === undefined ? current.scheduled_at : iso(body.scheduledAt);
        const delay = body.delaySeconds === undefined ? current.delay_seconds : Number(body.delaySeconds);
        if (body.delaySeconds !== undefined && body.scheduledAt === undefined && delay > 0)
          scheduledAt = new Date(Date.now() + delay * 1000).toISOString();
        if (!title || !validUrl(link) || scheduledAt === undefined || !Number.isInteger(delay) || delay < 0 || delay > 604800)
          return json({ error: "بيانات السجل غير صحيحة" }, 400);
        await env.DB.prepare("UPDATE tasks SET title=?,url=?,notes=?,scheduled_at=?,delay_seconds=?,status=?,updated_at=? WHERE id=?")
          .bind(title,link,notes,scheduledAt,delay,status || current.status,new Date().toISOString(),id).run();
        return json({ ok: true });
      }
      return json({ error: "Not found" }, 404);
    } catch (error) {
      const detail = String(error?.message || error);
      if (detail.includes("maximum of 3000 tasks reached")) return json({ error: "وصلت إلى الحد الأقصى وهو 3000 سجل" }, 409);
      return json({ error: "Internal error", detail: detail.slice(0, 180) }, 500);
    }
  }
};