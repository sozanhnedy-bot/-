"""Record what the chain actually did in this run, in a file the repository keeps.

The Actions log needs a login to read; data/social-chain-log.json does not. It is
committed by .github/workflows/publish-social.yml, so the outcome of every run
(what was picked and why, whether the gate passed, whether each platform took
the post, and the publisher's own error line) can be read straight from the repo.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOG_PATH = DATA / "social-chain-log.json"
MAX_LOG_LINES = 12
RECENT_KEPT = 12


def load_json(path: Path, fallback: dict) -> dict:
    if not path.is_file():
        return fallback
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return fallback
    return loaded if isinstance(loaded, dict) else fallback


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarise one chain run into data/social-chain-log.json")
    parser.add_argument("--publish-log", default="publish.log")
    parser.add_argument("--publish-exit", type=int, default=-1)
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds").replace("+00:00", "Z")

    pick = load_json(DATA / "topic-pick.json", {})
    drafts = load_json(DATA / "social-drafts.json", {"items": []})
    state = load_json(DATA / "social-publish-state.json", {"platforms": {}})
    consumed = {
        str(item) for item in load_json(DATA / "social-consumed.json", {}).get("consumed", []) if item
    }
    previous = load_json(LOG_PATH, {})

    lines: list[str] = []
    log_path = Path(args.publish_log)
    if log_path.is_file():
        text = log_path.read_text(encoding="utf-8", errors="replace")
        lines = [line.strip() for line in text.splitlines() if line.strip()][-MAX_LOG_LINES:]

    error_line = next((line for line in lines if "failed" in line.casefold()), "")
    # The publisher says «مفيش جديد» when every draft in the file was already
    # passed in an earlier run. That is not a pass and not a publication: the run
    # did nothing, and the log has to say so instead of borrowing the old verdict.
    nothing_new = any("مفيش جديد" in line for line in lines)
    pending_items = [
        item for item in (load_json(DATA / "social-drafts.json", {"items": []}).get("items") or [])
        if isinstance(item, dict) and str(item.get("id") or "") not in consumed
    ]
    # The workflow skips the publish step entirely when every draft is spent, so
    # there is no publisher log to read. An empty log with nothing pending is the
    # same statement: this run had nothing new.
    if not lines and not pending_items:
        nothing_new = True
    platforms = {}
    for name, entry in (state.get("platforms") or {}).items():
        if isinstance(entry, dict):
            platforms[name] = {"date": entry.get("date"), "post_id": entry.get("post_id")}

    # The pick file carries the verdict only when the writer made a model attempt.
    # When it reuses an older passed draft, the drafts file is the truth.
    draft_items = [item for item in drafts.get("items") or [] if isinstance(item, dict)]
    gate_verdict = pick.get("gate")
    if nothing_new:
        gate_verdict = {"passed": False, "reason": "مفيش جديد", "problems": [], "from": "consumed"}
        if not lines:
            lines = ["مفيش جديد: لا توجد مسودة جديدة منذ آخر نشر، ولم يُنشر شيء في هذه الجولة."]
    elif not gate_verdict and drafts.get("gate") == "passed" and draft_items:
        gate_verdict = {"passed": True, "reason": "", "problems": [], "from": "drafts"}
    if not gate_verdict:
        gate_verdict = {"passed": False, "reason": "لم يصل إلى الفحص"}

    chosen = pick.get("chosen") if isinstance(pick.get("chosen"), dict) else None
    record = {
        "run_at": stamp,
        "attempted_at": stamp,
        "run_id": os.environ.get("GITHUB_RUN_ID", ""),
        "run_number": os.environ.get("GITHUB_RUN_NUMBER", ""),
        "event": os.environ.get("GITHUB_EVENT_NAME", ""),
        "topic": None if chosen is None else {
            "id": chosen.get("id"),
            "title": chosen.get("title"),
            "source_name": chosen.get("source_name"),
            "url": chosen.get("url"),
            "score": chosen.get("score"),
            "forced": chosen.get("forced"),
            "reasons": chosen.get("reasons") or [],
        },
        "pick_reason": pick.get("reason"),
        "trend_note": pick.get("trend_note"),
        "rejected": pick.get("rejected") or {},
        "gate": gate_verdict,
        "drafts_ready": len([
            item for item in drafts.get("items") or []
            if isinstance(item, dict) and str(item.get("id") or "") not in consumed
        ]),
        "drafts_archived": len(draft_items),
        "publish": {
            "exit_code": args.publish_exit,
            "error": error_line,
            "lines": lines,
        },
        "platforms": platforms,
    }

    material = (
        nothing_new
        or record["drafts_ready"] > 0
        or bool(record["gate"].get("passed"))
        or bool(record["gate"].get("attempted"))
        or args.publish_exit != 0
        or bool(error_line)
        or platforms != (previous.get("platforms") or {})
    )
    if not material:
        print("[log] nothing changed in this run; log left as it is")
        return 0

    recent = [entry for entry in previous.get("recent") or [] if isinstance(entry, dict)]
    recent.append({
        "at": stamp,
        "topic_id": record["topic"]["id"] if record["topic"] else None,
        "gate": record["gate"].get("passed"),
        "publish_exit": args.publish_exit,
        "platforms": platforms,
        "error": error_line,
    })
    record["recent"] = recent[-RECENT_KEPT:]

    LOG_PATH.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[log] wrote data/social-chain-log.json | gate={record['gate'].get('passed')} publish_exit={args.publish_exit}")
    if error_line:
        print(f"[log] publisher error: {error_line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
