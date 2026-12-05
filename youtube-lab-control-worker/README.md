# YouTube Lab Cloud Control Worker

This service provides **administrative record management only**. It stores task records in Cloudflare D1 and supports create, list, pause, administrative resume, schedule and delay updates. It does not open YouTube pages, generate views, or automate engagement.

## Cloud resources

- Worker: `youtube-lab-control`
- D1 database: `youtube-lab-control`
- D1 binding: `DB`
- Required secret: `ADMIN_TOKEN`
- Record limit: 3,000
- Optional image route: `/api/ai/image` using the Cloudflare Workers AI binding (`@cf/black-forest-labs/flux-1-schnell`)
- Image quota: 25 images globally and 5 per network connection per UTC day; no paid fallback

The D1 database and Worker have been provisioned in the connected Cloudflare account. The schema and 3,000-record database trigger are applied. The Worker is deployed with the `DB` binding.

- API base URL: `https://youtube-lab-control.sozanhnedy.workers.dev`
- Allowed browser origin: `https://sozanhnedy-bot.github.io`

## Set the administrator token

The API intentionally rejects all `/api/*` requests until `ADMIN_TOKEN` is configured.

In Cloudflare Dashboard:
1. Open **Workers & Pages** and select `youtube-lab-control`.
2. Open **Settings → Variables and Secrets**.
3. Add a secret named `ADMIN_TOKEN` with a long, unique random value.
4. Save and deploy the updated Worker.
5. Enter the same value in the YouTube Lab page's administrator token field.

Do not put this token in GitHub, source files, or public messages.

## Local deployment

From this directory, install Wrangler if needed, then run:

```sh
npx wrangler secret put ADMIN_TOKEN
npx wrangler deploy
```

The D1 binding and database ID are already declared in `wrangler.toml`.

## API

- `GET /api/tasks?limit=3000`
- `POST /api/tasks`
- `PATCH /api/tasks/:id`

Task-management routes require `Authorization: Bearer <ADMIN_TOKEN>`. The image route is separately rate-limited by the daily quotas above.

Image generation accepts `POST /api/ai/image` with `{ "prompt": "..." }`; `GET /api/ai/image` returns the current daily quota. Generated images use the Workers AI binding and the Worker reserves quota before calling the model. The source does not call the paid Black Forest Labs API.

Statuses are administrative labels. `running` means marked active in the dashboard; it does not launch an external action. A delay sets the record's scheduled timestamp, but no background execution or browser automation is started.
