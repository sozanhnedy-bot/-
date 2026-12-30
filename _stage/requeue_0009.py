"""إعادة إدخال NR-20261230-0009 مرة واحدة بقرار بشري (٣٠ ديسمبر)."""
import json
import sys

sys.path.insert(0, ".")
from newsroom import common  # noqa: E402

path = "newsroom/queue.json"
queue = json.load(open(path, encoding="utf-8"))
item = common.get_item(queue, "NR-20261230-0009")
if item is None:
    raise SystemExit("NR-20261230-0009 مش موجود في الطابور")
if item.get("state") != "blocked" or item.get("stage") != "writer":
    print("البند حالته اتغيرت من غيرنا:", item.get("state"), item.get("stage"))
    raise SystemExit(0)
item["state"] = common.STATE_QUEUED
item["stage"] = common.STAGE_WRITER
item["attempts"] = {}
item["next_attempt_at"] = None
item["last_error_ar"] = None
item["article"] = None
item["image"] = None
item["publication"] = None
common.record_event(
    item, "human", common.STATE_QUEUED,
    "إعادة إدخال يدوية بقرار من علاء: الحد المطلوب بقى ٤٥٠ ثابت بدل ٢٥٪ من المادة بسقف ٥٥٠، "
    "والبند ده وقف على ٥١٢ كلمة. محاولة واحدة من الأول؛ لو رجع ناقص تاني يترمى بسبب «المادة رقيقة».")
common.save_queue(queue)
print("requeued 0009:", item["state"], item["stage"], item["attempts"], item["next_attempt_at"])
