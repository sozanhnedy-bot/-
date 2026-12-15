# Social chain: where it stands

Written 2025-12-15, end of the night session. Read this before touching the social
workflow. It says what is live, what is blocked, and what was already tried.

## What is live

`publish-social.yml` runs pick -> write -> gate -> publish -> record, on a schedule
(05:20, 11:20, 17:20 UTC), on any push that changes `data/news.json`, and by hand
with an optional `topic_url` input.

- `scripts/pick_topic.py` picks one story, says why, and records what it rejected
  and which word rejected it. It hard-excludes politics, sectarian and football
  material, matching Arabic stems after stripping the prefixes وال بال كال فال لل ال
  و ب ك ف ل, so "للحرب" is caught by "حرب".
- `scripts/write_social_post.py` writes the piece using the same publisher fetch
  and model call as `scripts/daily_article.py`, then gates it: the source page
  must actually yield text, every digit must appear in that text, Arabic
  majority, length limits, publisher named inline, no links, no insults, and an
  output backstop that refuses any mention of a military action, a named armed
  group or a religious community.
- `scripts/social_run_log.py` writes `data/social-chain-log.json` so the outcome
  of a run can be read from the repository without the Actions log.
- `scripts/publish_social.py` posts to X then Facebook, one piece per platform
  per day, and only when the two secrets below exist.

## Blocked: nothing has ever been published

`data/social-publish-state.json` does not exist, and that file is written only on a
successful post. Every run reports:

    X publishing is not configured; skipped.
    Facebook Page publishing is not configured; skipped.

`X_USER_ACCESS_TOKEN`, `FB_PAGE_ACCESS_TOKEN` and `FB_PAGE_ID` are empty in this
repository. Until they are set, the chain stops after the gate and the finished
piece sits in `data/social-drafts.json` for a person to publish.

## Blocked: most of the archive cannot be read

Of 254 items in `data/news.json`, 234 point at `news.google.com/rss/articles/...`
and yield no article text at all, so the gate can never ground a piece from them.
10 of the 19 feeds in `data/news_sources.json` are Google News search feeds.

Already tried, so it is not worth repeating blindly:

- Base64-decoding the `CBMi...` path segment no longer works: the payload decodes
  to 220 bytes that contain no URL (Google now encrypts the article id).
- Fetching the link returns HTTP 200 with a JavaScript redirect and no publisher
  URL in the HTML (the only absolute URLs are image hosts).
- So resolving these requires Google's undocumented `batchexecute` call, which
  Google can change or block at any time.

## Next, in order

1. Stop counting aggregator items as candidates: mark them at ingest in
   `scripts/update_news.py` (a `usable: false` flag plus the reason) so the
   archive is honest, and have the picker skip them silently instead of
   rejecting 234 items per run.
2. Replace the 10 Google News search feeds in `data/news_sources.json` with the
   publishers' own feeds. That is the real fix: the other nine feeds already in
   that file give publisher URLs that fetch and parse.
3. If a resolver is still wanted, do it as a bounded job with a stored result per
   item, never inline in the picker, and fail closed.
4. Only then decide whether the chain should call the X and Facebook APIs at all,
   or hand the finished piece to the route that already publishes his account.

## How it was verified

The picker was run against this repository's own `data/news.json` with the
committed code: the France24 story about a 650k fine was rejected with
"مستبعد: موضوع سياسة — الكلمة المطابقة: «حرب»" before the writer was called, and
the piece that run 68 did write was refused by the new backstop with
"النص يذكر طائفة أو دين («المسلمين») فلا يُنشر".
