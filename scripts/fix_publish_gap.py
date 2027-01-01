"""إصلاح فرض الفاصل بين البوستات (طلب Main، ١ يناير ٢٠٢٧).

الحادثة: 0026 و0002 نزلوا بفارق ٣٨ ثانية رغم إن الفاصل المفروض ساعة، لأن الفاصل
كان بيتحسب من الطابور بس، وتشغيل ناشر تاني بدأ قبل ما الأول يسجّل وقته.

الإصلاح:
  ١) الفاصل بيتحسب كمان من آخر بوست على المدونة الحية (المرجع الحقيقي).
  ٢) الوركفلو بيجيب origin/main قبل ما يختار الشغلانة، فما يقراش طابور قديم.
  ٣) بند واحد لكل تشغيل (كان موجود في coordinator.publisher_items وبنثبته بفحص).

الرقم نفسه ما اتغيرش: ساعة من policy.min_hours_between_posts.
"""
from pathlib import Path


def patch_publisher() -> bool:
    path = Path("newsroom/publisher.py")
    text = path.read_text(encoding="utf-8")
    if "def live_newest_published" in text:
        print("publisher.py مصلوح بالفعل")
        return False

    helper = '''def live_newest_published() -> float:
    """كام ساعة عدت من آخر بوست منشور فعلاً على المدونة؟ (0 = مش معروف)

    المدونة الحية هي المرجع الحقيقي لآخر نشر، مش الطابور: تشغيل ناشر تاني ممكن
    يبدأ قبل ما التشغيل الأول يسجّل وقته في الطابور (حادثة ١ يناير).
    """
    try:
        request = urllib.request.Request(BLOG_FEED, headers={"User-Agent": common.USER_AGENT})
        payload = json.loads(
            urllib.request.urlopen(request, timeout=30).read().decode("utf-8", "replace"))
        entries = (payload.get("feed") or {}).get("entry") or []
    except Exception as exc:  # noqa: BLE001 - الفحص المساعد ما يمنعش النشر
        print(f"[publisher] تعذر قراءة الفيد لفحص الفاصل: {type(exc).__name__}", flush=True)
        return 0.0
    newest = None
    for entry in entries:
        moment = common.parse_ts(((entry.get("published") or {}).get("$t")))
        if moment and (newest is None or moment > newest):
            newest = moment
    if newest is None:
        return 0.0
    return max(0.0, (common.now_utc() - newest).total_seconds() / 3600)


def publish_gap_remaining(queue: dict, item: dict) -> float:'''

    anchor = "def publish_gap_remaining(queue: dict, item: dict) -> float:"
    if text.count(anchor) != 1:
        raise SystemExit("مرساة publish_gap_remaining مش وحيدة")
    text = text.replace(anchor, helper, 1)

    old_call = "    wait_hours = publish_gap_remaining(queue, item)"
    new_call = """    # الفاصل: الطابور + المدونة الحية (الأخيرة هي المرجع لو التشغيلات اتزاحمت)
    gap_hours = float((queue.get("policy") or {}).get("min_hours_between_posts") or 1)
    queue_wait = publish_gap_remaining(queue, item)
    live_age = live_newest_published()
    live_wait = max(0.0, gap_hours - live_age) if live_age else 0.0
    wait_hours = max(queue_wait, live_wait)"""
    if text.count(old_call) != 1:
        raise SystemExit("مرساة wait_hours مش وحيدة")
    text = text.replace(old_call, new_call, 1)
    path.write_text(text, encoding="utf-8")
    print("publisher.py اتصلح")
    return True


def patch_workflow() -> bool:
    path = Path(".github/workflows/newsroom-publisher-slots.yml")
    text = path.read_text(encoding="utf-8")
    if "git reset --hard origin/main || true" in text:
        print("الوركفلو مصلوح بالفعل")
        return False
    marker = "      - name: اختر الشغلانة المستحقة\n        run: |\n"
    extra = ("          # الطابور يتقرأ من main الحقيقي، مش من نسخة شيك أوت ممكن تكون قديمة.\n"
             "          git fetch origin main || true\n"
             "          git reset --hard origin/main || true\n")
    if marker not in text:
        raise SystemExit("مرساة الوركفلو مش موجودة")
    path.write_text(text.replace(marker, marker + extra, 1), encoding="utf-8")
    print("الوركفلو اتصلح")
    return True


if __name__ == "__main__":
    changed = patch_publisher() | patch_workflow()
    print("فيه تغيير" if changed else "مفيش تغيير")
