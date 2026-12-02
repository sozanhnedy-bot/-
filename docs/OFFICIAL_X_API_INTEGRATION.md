# World News — free public X link testing

## Agreed direction

This branch now prioritizes a **free, user-supplied public X link** workflow. The user pastes a normal HTTPS link to a public post or X page into Radar. World News attempts a standard public-page request and reports:

- HTTP result and final URL after a small number of safe redirects
- Public page title and available description metadata
- A short text excerpt only when the page exposes one publicly
- A clear limitation message when X requires login, blocks access, or returns no readable public content

The Android implementation only accepts HTTPS links on `x.com` and `twitter.com` hosts. Redirects are checked at every hop and may not leave those hosts. Responses are size-limited and network timeouts are bounded.

## Cost and privacy

- This workflow does **not** call X API, does not require an X developer account, API key, OAuth token, credit card, or paid subscription.
- It does not automate login, use cookies, bypass CAPTCHA, evade anti-bot protections, or defeat X access restrictions.
- The user supplies the URL and initiates each test. No background polling is enabled by this link-inspection feature.
- The old ApiDirect controls are removed from the Radar screen, and opening Radar cancels the legacy scheduled ApiDirect monitor.
- The app reads only what the public page returns to an ordinary HTTPS request. X may return a login wall or block the request; the app must report that honestly.

## What this test does not prove

- A successful HTTP response is not proof that the post or claim is true.
- A page title or metadata excerpt is not guaranteed to include the full post, replies, media, or engagement.
- This first stage is a public-link access and metadata inspection, not a complete fact-check and not automatic trend discovery.
- If X does not expose the content publicly, the user can still open the link in the official X app/browser and provide a separate accessible source for verification.

## Next free stages

1. Test links supplied by the user and record the access result.
2. For readable topics, search independent public news/RSS sources and compare at least two credible sources before marking a claim as verified.
3. Keep a manual review/publish decision; do not automatically publish unverified claims.
4. Keep Google Trends and the existing RSS/news feeds as separate sources.

No paid X API integration or automatic X polling is included in this direction.
