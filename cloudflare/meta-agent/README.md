# World News Cloud Meta Agent

This is a cloud-side service, separate from the Android APK.

## MVP capabilities
- Authenticated job creation and status retrieval.
- Cloud-hosted Chromium through Cloudflare Browser Run.
- Opens only the official Meta AI website.
- Detects likely login / verification screens and visible composer controls.
- Stores a temporary screenshot in KV.

This first commit is the cloud job and browser-connectivity foundation, not yet a full image-generation agent. Browser Run identifies its sessions as automated and Meta may block them. The service intentionally does not bypass login, CAPTCHA, bot checks, or rate limits, and does not pretend that an image was generated.

## Setup (free tier only)
1. Create a Cloudflare KV namespace named WORLD_NEWS_META_AGENT.
2. Replace the placeholder ID in wrangler.jsonc with the namespace ID.
3. Run npm install in this directory.
4. Set a random secret with npx wrangler secret put AGENT_API_TOKEN.
5. Deploy with npm run deploy.

No credentials belong in Git or the Android APK. Browser Run has limited free capacity; check the current dashboard limits before repeated use. No paid top-ups are configured.

## API
Every endpoint requires Authorization: Bearer <AGENT_API_TOKEN>.
- GET /health
- POST /v1/jobs with JSON { "kind": "image", "prompt": "..." }
- POST /v1/jobs/{id}/inspect
- GET /v1/jobs/{id}
- GET /v1/jobs/{id}/screenshot

Jobs expire after 24 hours; screenshots expire after 30 minutes.
