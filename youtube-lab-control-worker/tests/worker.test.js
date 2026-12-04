import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import worker from "../src/index.js";

const TOKEN = "test-only-admin-token";

class MemoryD1 {
  constructor(rows = []) {
    this.rows = rows.map((row) => ({ ...row }));
  }

  prepare(sql) {
    let values = [];
    const statement = {
      bind: (...args) => {
        values = args;
        return statement;
      },
      all: async () => {
        if (sql.includes("GROUP BY status")) {
          const counts = new Map();
          for (const row of this.rows) counts.set(row.status, (counts.get(row.status) || 0) + 1);
          return { results: [...counts].map(([status, count]) => ({ status, count })) };
        }
        if (sql.startsWith("SELECT * FROM tasks WHERE 1=1")) {
          let rows = [...this.rows];
          if (sql.includes("title LIKE ?")) {
            const needle = String(values[0] || "").replaceAll("%", "").toLowerCase();
            rows = rows.filter((row) => row.title.toLowerCase().includes(needle) || row.id.includes(needle));
          }
          if (sql.includes("AND status = ?")) rows = rows.filter((row) => row.status === values[values.length - 2]);
          const limit = Number(values.at(-1));
          rows.sort((a, b) => String(a.scheduled_at || a.created_at).localeCompare(String(b.scheduled_at || b.created_at)));
          return { results: rows.slice(0, limit) };
        }
        return { results: [] };
      },
      first: async () => {
        if (sql.startsWith("SELECT COUNT(*) AS n")) return { n: this.rows.length };
        if (sql.startsWith("SELECT * FROM tasks WHERE id = ?")) return this.rows.find((row) => row.id === values[0]) || null;
        return null;
      },
      run: async () => {
        if (sql.startsWith("INSERT INTO tasks")) {
          const [id, title, url, status, scheduled_at, delay_seconds, notes, created_at, updated_at] = values;
          this.rows.push({ id, title, url, status, scheduled_at, delay_seconds, notes, created_at, updated_at });
          return { success: true };
        }
        if (sql.startsWith("UPDATE tasks SET")) {
          const [title, url, notes, scheduled_at, delay_seconds, status, updated_at, id] = values;
          const row = this.rows.find((item) => item.id === id);
          if (row) Object.assign(row, { title, url, notes, scheduled_at, delay_seconds, status, updated_at });
          return { success: true };
        }
        return { success: true };
      }
    };
    return statement;
  }
}

function env(rows = []) {
  return { ADMIN_TOKEN: TOKEN, DB: new MemoryD1(rows) };
}
function request(path, { method = "GET", body, token = TOKEN, origin = "https://sozanhnedy-bot.github.io" } = {}) {
  const headers = new Headers({ Origin: origin });
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (body !== undefined) headers.set("Content-Type", "application/json");
  return new Request(`https://worker.test${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body)
  });
}

 test("rejects API access without a bearer token and never queries D1", async () => {
  const database = new MemoryD1();
  const response = await worker.fetch(request("/api/tasks", { token: "" }), { ADMIN_TOKEN: TOKEN, DB: database });
  assert.equal(response.status, 401);
  assert.deepEqual(await response.json(), { error: "Unauthorized" });
  assert.equal(database.rows.length, 0);
});

test("answers browser preflight with the configured origin and allowed auth header", async () => {
  const response = await worker.fetch(new Request("https://worker.test/api/tasks", {
    method: "OPTIONS",
    headers: { Origin: "https://sozanhnedy-bot.github.io", "Access-Control-Request-Headers": "authorization,content-type" }
  }), env());
  assert.equal(response.status, 204);
  assert.equal(response.headers.get("Access-Control-Allow-Origin"), "https://sozanhnedy-bot.github.io");
  assert.match(response.headers.get("Access-Control-Allow-Headers"), /Authorization/i);
});

test("creates a record and lists it through the authenticated API", async () => {
  const bindings = env();
  const created = await worker.fetch(request("/api/tasks", {
    method: "POST",
    body: { title: "Review item", url: "https://example.com/ref", notes: "Test" }
  }), bindings);
  assert.equal(created.status, 201);
  const { id } = await created.json();
  assert.ok(id);
  assert.equal(bindings.DB.rows.length, 1);
  assert.equal(bindings.DB.rows[0].status, "pending");

  const listed = await worker.fetch(request("/api/tasks?limit=3000"), bindings);
  assert.equal(listed.status, 200);
  const result = await listed.json();
  assert.equal(result.tasks.length, 1);
  assert.equal(result.tasks[0].id, id);
  assert.equal(result.limit, 3000);
});

test("rejects malformed records and invalid delay values", async () => {
  const bindings = env();
  const missingTitle = await worker.fetch(request("/api/tasks", { method: "POST", body: { title: "  " } }), bindings);
  assert.equal(missingTitle.status, 400);
  const invalidUrl = await worker.fetch(request("/api/tasks", { method: "POST", body: { title: "Valid", url: "javascript:alert(1)" } }), bindings);
  assert.equal(invalidUrl.status, 400);
  const invalidDelay = await worker.fetch(request("/api/tasks", { method: "POST", body: { title: "Valid", delaySeconds: 604801 } }), bindings);
  assert.equal(invalidDelay.status, 400);
  assert.equal(bindings.DB.rows.length, 0);
});

test("delay update stores a future schedule and scheduled status", async () => {
  const bindings = env();
  const created = await worker.fetch(request("/api/tasks", { method: "POST", body: { title: "Delay me" } }), bindings);
  const { id } = await created.json();
  const before = Date.now();
  const updated = await worker.fetch(request(`/api/tasks/${id}`, {
    method: "PATCH",
    body: { delaySeconds: 60, status: "scheduled" }
  }), bindings);
  assert.equal(updated.status, 200);
  const row = bindings.DB.rows[0];
  assert.equal(row.status, "scheduled");
  assert.equal(row.delay_seconds, 60);
  const scheduledMs = new Date(row.scheduled_at).getTime();
  assert.ok(scheduledMs >= before + 59_000);
  assert.ok(scheduledMs <= Date.now() + 61_000);
});

test("limits creation to 3,000 stored records", async () => {
  const existing = Array.from({ length: 3000 }, (_, index) => ({ id: `id-${index}`, title: "Existing", url: "", status: "pending", scheduled_at: null, delay_seconds: 0, notes: "", created_at: "2026-01-01T00:00:00.000Z", updated_at: "2026-01-01T00:00:00.000Z" }));
  const bindings = env(existing);
  const response = await worker.fetch(request("/api/tasks", { method: "POST", body: { title: "One too many" } }), bindings);
  assert.equal(response.status, 409);
  assert.match((await response.json()).error, /3000/);
  assert.equal(bindings.DB.rows.length, 3000);
});

test("dashboard keeps the token in a password field and sends it only as a bearer header", async () => {
  const html = await readFile(new URL("../../youtube-lab.html", import.meta.url), "utf8");
  assert.match(html, /id="token" type="password"/);
  assert.match(html, /Authorization':'Bearer '\+token\(\)/);
  assert.doesNotMatch(html, /localStorage|sessionStorage/);
  assert.doesNotMatch(html, /[?&](?:token|api_key)=/i);
});
