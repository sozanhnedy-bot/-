"""فحص وظيفي لإصلاح الفاصل: بند واحد لكل تشغيل + الفاصل محسوب من المدونة الحية."""
from newsroom import coordinator, publisher


def main() -> int:
    queue = {"policy": {"min_hours_between_posts": 1}, "items": [
        {"request_id": "T-1", "stage": "publisher", "state": "queued",
         "created_at": "2026-12-31T10:00:00Z"},
        {"request_id": "T-2", "stage": "publisher", "state": "queued",
         "created_at": "2026-12-31T11:00:00Z"},
    ]}
    picked = coordinator.publisher_items(queue)
    print("publisher_items اختار:", [i["request_id"] for i in picked])
    assert len(picked) == 1, picked
    assert picked[0]["request_id"] == "T-1", picked

    age = publisher.live_newest_published()
    print("عمر آخر بوست على المدونة (ساعات):", round(age, 3))
    assert age > 0, "الفيد ما رجعش وقت"
    remaining = max(0.0, 1 - age)
    print("الفاصل المتبقي على البند الجاي:", round(remaining, 3), "ساعة")
    print("الفحص الوظيفي تمام")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
