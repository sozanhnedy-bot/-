# World News — Official X API integration

## What changed in this branch

- Added `XOfficialTrendsClient.kt`, a direct Android HTTP client for X API v2:
  - `GET https://api.x.com/2/trends/by/woeid/23424802`
  - Requests `trend_name` and `tweet_count`
  - Parses the official response into a small typed model
  - Rejects oversized responses and uses bounded network timeouts
- The connector accepts an OAuth access token at runtime. It does not contain a token, client secret, login automation, or ApiDirect dependency.

## Important operating limits

- This is the connector foundation only. It is not yet wired into RadarActivity or WorkManager, and it has not been built or tested against a live X developer account.
- X's current official pricing page lists Trends at **US$0.010 per request**. One Egypt refresh is therefore about one cent; 24 refreshes/day would be about US$7.20 over a 30-day month, before any other API usage. Prices can change; check the X Developer Console before enabling polling.
- X API uses prepaid credits and per-endpoint pricing. Do not enable auto-recharge. Add a hard monthly request cap and a visible spending estimate before scheduling.
- The access token must come from a supported X OAuth flow. Never ask the user to paste a password, OTP, session cookie, or client secret into the app or chat. Never commit tokens to GitHub.
- This endpoint returns trends, not a full firehose of posts. Topic verification and story sourcing remain separate steps.
- No automatic posting is enabled by this change.

## Next integration steps

1. Implement X OAuth with the supported authorization flow and secure token lifecycle.
2. Add an opt-in refresh scheduler with a conservative cap, backoff, logs, and an immediate stop switch.
3. Connect official trend results to the existing Radar UI without deleting the existing Google Trends/RSS sources.
4. Add independent source verification before a topic can become a publishable story.
5. Implement each social platform's official publishing integration separately, with secrets held server-side.

## Official X documentation

- Trends by WOEID: https://docs.x.com/x-api/trends/get-trends-by-woeid
- Pay-per-use pricing: https://docs.x.com/x-api/getting-started/pricing
