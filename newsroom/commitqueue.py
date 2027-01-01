"""دفع آمن للطابور من الوركفلوز: اقرا origin/main وقت الكوميت، وطبّق تغييرك إنت بس.

الحادثة (٢ يناير ٢٠٢٧): خطوات «ادفع الطابور» في الوركفلوز كانت بتعمل
git add/commit/pull --rebase/push على النسخة اللي التشغيلة بدأت بيها. إعادة
الـrebase بتحط نسختنا القديمة فوق main، فبتمسح اللي حصل بعد بدايتنا:
0044 اتنشر ٠١:٤٩:٤٦ ونسخته رجعت blocked بعد ٢٨ ثانية، ودمج مقالات الوكيل فشل
٥ مرات، وجولة المنسّق وقعت. الباتش ده بيحوّل الدفع لـcommit_paths اللي بيدمج
بند بند بدل ما يكتب نسخة كاملة.

الاستخدام في الوركفلو:

    # أول ما التشغيلة تبدأ (بعد الشيك أوت، قبل أي روبوت)
    python -m newsroom.commitqueue --capture-baseline

    # آخر التشغيلة بدل بلوك git add/commit/pull/push
    python -m newsroom.commitqueue \
        --message "newsroom: ناشر حدّث الطابور" \
        --paths newsroom/queue.json assets/news-images data/blogger-api-state.json

كود الخروج ١ معناه إن الدفع فشل، عشان الخطوة تبان حمراء بدل ما تكمل كإنها نجحت.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from newsroom import common

DEFAULT_BASELINE = common.ROOT / "_stage" / "queue-baseline.json"


def capture_baseline(path: Path = DEFAULT_BASELINE) -> Path:
    """يحفظ نسخة الطابور اللي التشغيلة بدأت منها (من الكوميت المشيك أوت)."""
    shown = subprocess.run(["git", "show", "HEAD:newsroom/queue.json"],
                           cwd=str(common.ROOT), capture_output=True, text=True, check=False)
    if shown.returncode != 0 or not shown.stdout.strip():
        raise SystemExit("مقدرتش أقرا newsroom/queue.json من HEAD — البصمة ما اتحفظتش")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(shown.stdout, encoding="utf-8")
    print(f"[commitqueue] بصمة الطابور قبل التشغيل: {path}", flush=True)
    return path


def load_baseline(path: Path) -> tuple[dict[str, str], dict[str, str], str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"بصمة الطابور مش قاموس: {path}")
    items, top = common.queue_fingerprints(data)
    return items, top, str(data.get("updated_at") or "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="دفع آمن للطابور")
    parser.add_argument("--message", help="رسالة الكوميت")
    parser.add_argument("--paths", nargs="+", help="الملفات اللي تتكتب في الريبو")
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE),
                        help="ملف بصمة الطابور قبل التشغيل")
    parser.add_argument("--capture-baseline", action="store_true",
                        help="احفظ بصمة الطابور من HEAD واخرج")
    args = parser.parse_args(argv)

    baseline_path = Path(args.baseline)
    if args.capture_baseline:
        capture_baseline(baseline_path)
        return 0
    if not args.message or not args.paths:
        parser.error("لازم --message و--paths")

    kwargs: dict[str, object] = {}
    if "newsroom/queue.json" in args.paths:
        if not baseline_path.is_file():
            capture_baseline(baseline_path)
        items, top, stamp = load_baseline(baseline_path)
        try:
            current = json.loads(common.QUEUE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            current = {}
        kwargs = {"baseline_items": items, "baseline_top": top, "baseline_stamp": stamp,
                  "ours_stamp": str(current.get("updated_at") or "")}

    try:
        pushed = common.commit_paths(args.paths, args.message, **kwargs)
    except common.Fatal as exc:
        print(f"::error::{exc}", flush=True)
        return 1
    print(f"[commitqueue] {'دفع' if pushed else 'مفيش تغيير يتدفع'}: {args.message}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
