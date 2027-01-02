"""ناشر: ينشر المقال على البلوجر بالصورة والليبل، ويسجّل رابط البوست في الطابور.

الصورة لازم تكون متاحة على رابط الموقع قبل النشر، لأن البلوجر يسحبها من هناك.
لو الموقع لسه ما نشرش الملف، الحالة تتسجّل blocked بسبب عربي وتُعاد المحاولة بعد نصف ساعة.
"""
from __future__ import annotations

import difflib
import html as html_lib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from . import common, radar, source_policy

# فحص التكرار قبل النشر: المدونة الحية نفسها هي المرجع، مش الطابور.
BLOG_FEED = "https://ain-alkhabar-news.blogspot.com/feeds/posts/default?alt=json&max-results=25"
DUP_CHECK_POSTS = 25
SIMILAR_TITLE = 0.9

BLOGGER_STATE = common.ROOT / "data" / "blogger-api-state.json"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_ROOT = "https://www.googleapis.com/blogger/v3"
# ١٨٠ ثانية مش ٦٠٠ (قرار ٢ يناير): خطوة نشر تقدر تاكل ١٠ دقايق من خانة ٣٠ دقيقة
# وتفشل في الآخر = تصادم مع الجولة اللي بعدها. بناء Pages بيخلص عادة في دقيقتين،
# والانتظار بيطلب بناء عند ٦٠ ثانية، فـ١٨٠ سقف معقول قبل ما البند يستنى الدور تاني.
IMAGE_WAIT_SECONDS = int(os.environ.get("NEWSROOM_IMAGE_WAIT_SECONDS") or 180)
IMAGE_POLL_SECONDS = 20
PAGES_WAIT_SECONDS = int(os.environ.get("NEWSROOM_IMAGE_URL_WAIT_SECONDS") or 300)
PUBLISH_VERIFY_SECONDS = int(os.environ.get("NEWSROOM_PUBLISH_VERIFY_SECONDS") or 180)
PUBLISH_VERIFY_POLL_SECONDS = 15
# اسم الصورة المتولّدة جوه فيه رقم الطلب اللي اتولدت له؛ ده اللي بيربط الصورة بالخبر.
IMAGE_NAME_RE = re.compile(r"^assets/news-images/gen-nr-(?P<rid>\d{8}-\d{4})\.(?:jpe?g|png|webp)$")
# قرار ١ يناير: ممنوع النشر من غير غلاف. البند يرجع للرسّام مرتين على الأكثر.
COVER_ROUNDS_MAX = int(os.environ.get("NEWSROOM_COVER_ROUNDS_MAX") or 2)


def credentials() -> dict:
    return {
        "client_id": (os.environ.get("BLOGGER_CLIENT_ID") or "").strip(),
        "client_secret": (os.environ.get("BLOGGER_CLIENT_SECRET") or "").strip(),
        "refresh_token": (os.environ.get("BLOGGER_REFRESH_TOKEN") or "").strip(),
        "blog_id": (os.environ.get("BLOGGER_BLOG_ID") or "").strip(),
    }


def access_token(creds: dict) -> str:
    body = urllib.parse.urlencode({
        "client_id": creds["client_id"],
        "client_secret": creds["client_secret"],
        "refresh_token": creds["refresh_token"],
        "grant_type": "refresh_token",
    }).encode()
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": common.USER_AGENT,
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    token = str(payload.get("access_token") or "")
    if not token:
        raise common.RobotError("جوجل ما رجّعتش توكن وصول، فالنشر ما تمّش.")
    return token


GATE_SCRIPTS = ("media_gate2.py", "validate_media.py")
# البوابة المشتركة هي scripts/media_gate2.py — نفس اللي بوت الأخبار بينادي عليها.
# عقدها: [البوابة, "--json"] + (--local-fallback | --image-url <الرابط المنشور>)،
# ومفيش مسار ملف positional خالص. النداء بالشكل القديم كان بيقع دايمًا على البوابة
# المحلية من غير ما حد ياخد باله (تقرير Main، 29 ديسمبر).
SHARED_GATE = common.ROOT / "scripts" / "media_gate2.py"


def gate_script():
    """بوابة الميديا في الريبو: المشتركة أولًا، وبعدها نسخ scripts."""
    if SHARED_GATE.is_file():
        return SHARED_GATE
    for name in GATE_SCRIPTS:
        path = common.ROOT / "scripts" / name
        if path.is_file():
            return path
    return None


def verdict_ok(verdict: dict) -> bool | None:
    """نتيجة البوابة: ok أو passed أو valid. None يعني شكل نتيجة مش معروف (يتعامل كرفض)."""
    for key in ("ok", "passed", "valid", "accepted"):
        if key in verdict:
            return bool(verdict[key])
    return None


def _last_json(stdout: str) -> object | None:
    """آخر JSON في المخرجات: البوابة المحلية بتطبع كائن، والمشتركة بتطبع مصفوفة."""
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        pass
    for opener, closer in (("[", "]"), ("{", "}")):
        left = text.find(opener)
        right = text.rfind(closer)
        if left != -1 and right > left:
            try:
                return json.loads(text[left:right + 1])
            except ValueError:
                continue
    return None


def gate_extra_args(image: dict | None) -> list[str]:
    """البديل المحلي المتولّد بياخد علم صريح للبوابة بدل ما يتقبل بالصدفة."""
    rights = str((image or {}).get("rights") or "")
    return ["--local-fallback"] if rights == common.RIGHTS_LOCAL_FALLBACK else []


def media_gate_args(image: dict | None, image_url: str,
                    normalize_out: str | None = None) -> list[str]:
    """وسائط البوابة المشتركة: صورة مولّدة بعلمها، وصورة حقيقية برابطها المنشور.

    البوابة ما بتقبلش مسار ملف positional، فالصورة الحقيقية لازم تكون مرفوعة على
    الموقع الأول وبعدين تتفحص بالرابط. ومسارهنا للتطبيع بيتبعت بعلامة = في نفس
    الوسيط عشان النداء يفضل من غير أي وسيط positional.
    """
    rights = str((image or {}).get("rights") or "")
    if rights in common.RIGHTS_OURS:
        return ["--local-fallback"]
    args = ["--image-url", str(image_url)]
    if normalize_out:
        args.append(f"--normalize-out={normalize_out}")
    return args


def run_shared_gate(image_url: str, image: dict | None = None,
                    normalize_out: str | None = None) -> dict | None:
    """البوابة المشتركة (scripts/media_gate2.py) على رابط الصورة المنشور أو البديل المحلي.

    بترجع None لو البوابة وقعت أو مخرجاتها مش مفهومة، عشان النشر يقع على البوابة المحلية.
    """
    if not SHARED_GATE.is_file():
        print("[publisher] البوابة المشتركة مش في الريبو: هرجع للمحلية", flush=True)
        return None
    try:
        completed = subprocess.run([sys.executable, str(SHARED_GATE), "--json"]
                                   + media_gate_args(image, image_url, normalize_out),
                                   cwd=str(common.ROOT), capture_output=True, text=True, timeout=240)
    except Exception as exc:  # noqa: BLE001
        print(f"[publisher] البوابة المشتركة ما اشتغلتش ({type(exc).__name__}): هرجع للمحلية",
              flush=True)
        return None
    payload = _last_json(completed.stdout)
    if isinstance(payload, list):
        payload = payload[0] if payload else None
    if not isinstance(payload, dict) or "ok" not in payload:
        print("[publisher] البوابة المشتركة رجّعت مخرجات مش مفهومة: هرجع للمحلية", flush=True)
        return None
    reasons = payload.get("reasons") or []
    reason = payload.get("reason")
    text = reason if reason else "؛ ".join(str(r) for r in reasons)
    return {"ok": bool(payload.get("ok")),
            "reason_ar": str(text or "")[:400],
            "checks": payload.get("checks") or payload.get("metrics"),
            "normalized": bool(payload.get("normalized")),
            "script": f"scripts/{SHARED_GATE.name}"}


def run_local_gate(script, image_url: str, image: dict | None = None) -> dict:
    """البوابة المحلية (scripts/) على رابط الصورة على دومين Pages، بنفس عقدها القديم."""
    try:
        completed = subprocess.run(
            [sys.executable, str(script), "--image-url", image_url, "--json"]
            + gate_extra_args(image),
            cwd=str(common.ROOT), capture_output=True, text=True, timeout=180)
    except Exception as exc:  # noqa: BLE001
        raise common.Blocked(f"بوابة الميديا ما اشتغلتش ({type(exc).__name__})، والنشر بيستنى.")
    verdict = _last_json(completed.stdout)
    if not isinstance(verdict, dict):
        raise common.Blocked("بوابة الميديا ما رجّعتش نتيجة مفهومة، والنشر بيستنى.")
    ok = verdict_ok(verdict)
    if ok is None:
        raise common.Blocked(f"بوابة الميديا رجّعت نتيجة بشكل مش معروف ({script.name})، "
                             "والنشر بيستنى لحد ما تتظبط.")
    return {"ok": ok,
            "reason_ar": verdict.get("reason"),
            "checks": verdict.get("checks"),
            "script": f"{script.parent.name}/{script.name}"}


def pages_url(relative: str, image: dict | None = None) -> str:
    """رابط الصورة على دومين Pages بتاع الموقع؛ raw.githubusercontent ممنوع في أي مكان."""
    stored = str((image or {}).get("url") or "").strip()
    if stored.startswith(common.SITE_URL):
        return stored
    return common.SITE_URL + relative.lstrip("/")


def media_gate(queue: dict, item: dict) -> None:
    """بوابة الميديا قبل النشر: المشتركة tools/media_gate2.py، والمحلية بديل لو وقعت.

    الفحص على الصورة نفسها؛ ورابط Pages بنستناه لأنه المصدر اللي البلوجر بيسحب منه.
    أي رفض يرجع الشغلانة للرسّام يعيد التوليد، وبعد محاولتين تتوقف blocked بسبب عربي.
    """
    image = item.get("image") or {}
    relative = str(image.get("path") or "").strip()
    if not relative:
        # مفيش غلاف: البند بينشر نص (٣٠ ديسمبر). مفيش صورة يعني مفيش بوابة ميديا.
        print("[publisher] مفيش غلاف: النشر من غير صورة", flush=True)
        return
    script = gate_script()
    if script is None:
        raise common.Blocked("بوابة الميديا مش موجودة في الريبو (لا tools/media_gate2.py ولا "
                             + " أو ".join(f"scripts/{name}" for name in GATE_SCRIPTS)
                             + ")، والنشر بيستنى ترجع.")
    # رابط raw ممنوع هنا: جيت‌هَب بيبعت عليه CSP default-src 'none' فالبلوجر بيحوّل الصورة
    # لكارت أسود. الفحص كله على دومين Pages بتاع الموقع.
    image_url = pages_url(relative, image)
    # نسخة الصورة ممكن تتبدل على نفس المسار (إعادة توليد)، والـCDN بيخزّن نسخة قديمة دقايق،
    # فالفحص بيطلب نسخة جديدة بوسم وقت عشان ما يقراش البايتات القديمة.
    stamp = str(int(time.time()))
    check_url = f"{image_url}?v={stamp}"
    # الصورة بتتكتب في الريبو قبل الفحص بلحظات، والصفحة بتتبني بعدها بدقايق؛ نستنى الأول
    # بدل ما البوابة ترفضها وهي أصلاً مش موجودة.
    deadline = time.time() + PAGES_WAIT_SECONDS
    while time.time() < deadline and not common.http_head_ok(check_url):
        print(f"[publisher] الصورة لسه ما ظهرتش على دومين Pages: {relative}", flush=True)
        time.sleep(15)
        stamp = str(int(time.time()))
        check_url = f"{image_url}?v={stamp}"
    if not common.http_head_ok(check_url):
        raise common.Blocked(f"الصورة {relative} لسه ما ظهرتش على {image_url} بعد "
                             f"{PAGES_WAIT_SECONDS // 60} دقايق، والنشر بيستنى.")

    verdict = None
    fallback_from = None
    # مسار الحفظ هو ملف الصورة نفسه في الريبو: البوابة بتكتب النسخة المطبّعة مكان
    # الخام، وخطوة الدفع بترفع assets/news-images فالتصحيح بيوصل للموقع.
    normalize_out = str(common.ROOT / relative) if script == SHARED_GATE else None
    if script == SHARED_GATE:
        verdict = run_shared_gate(check_url, image, normalize_out)
        if verdict is None:
            fallback_from = f"scripts/{SHARED_GATE.name}"
            local = None
            for name in GATE_SCRIPTS:
                candidate = common.ROOT / "scripts" / name
                if candidate.is_file() and candidate != SHARED_GATE:
                    local = candidate
                    break
            if local is None:
                raise common.Blocked("البوابة المشتركة وقعت ومفيش بوابة محلية بديلة، "
                                     "والنشر بيستنى.")
            print(f"[publisher] رجعت للبوابة المحلية {local.name}", flush=True)
            verdict = run_local_gate(local, check_url, image)
    else:
        verdict = run_local_gate(script, check_url, image)

    gate_record = {"ok": verdict["ok"],
                   "reason_ar": verdict.get("reason_ar"),
                   "checks": verdict.get("checks"),
                   "checked_at": common.iso(),
                   "url": image_url,
                   "script": verdict.get("script")}
    if fallback_from:
        gate_record["fallback_from"] = fallback_from
    item.setdefault("image", {})["gate"] = gate_record
    if verdict.get("normalized"):
        print(f"[publisher] الصورة كانت خام، البوابة قصّتها وختمتها وحفظتها: {relative}",
              flush=True)
        gate_record["normalized"] = True
        item["image"]["normalized_at"] = common.iso()
        try:
            item["image"]["bytes"] = (common.ROOT / relative).stat().st_size
        except OSError:
            pass
    if verdict["ok"]:
        return
    reason = str(verdict.get("reason_ar") or "بوابة الميديا رفضت الصورة بدون سبب مكتوب.")
    tried = int((item.get("attempts") or {}).get(common.STAGE_ILLUSTRATOR, 0))
    if tried >= 2:
        raise common.Blocked(f"الصورة اترفضت من بوابة الميديا مرتين: {reason} محتاجة مراجعة بشرية.")
    raise common.Rejection(f"بوابة الميديا رفضت الصورة: {reason}",
                           target_stage=common.STAGE_ILLUSTRATOR)


def wait_for_image(url: str) -> None:
    """يستنى الصورة تطلع على الموقع، ويطلب بناء الموقع لو لسه ما اتبناش."""
    if not str(url or "").strip():
        # مفيش صورة أصلًا: مفيش حاجة نستناها. (0045، ٢ يناير: ٦٠١ ثانية انتظار على لا شيء)
        print("[publisher] مفيش رابط صورة، فمفيش انتظار", flush=True)
        return
    deadline = time.time() + IMAGE_WAIT_SECONDS
    asked_deploy = False
    waited = 0
    while time.time() < deadline:
        if common.http_head_ok(url):
            return
        print(f"[publisher] الصورة لسه مش متاحة: {url}", flush=True)
        waited += IMAGE_POLL_SECONDS
        if not asked_deploy and waited >= 60:
            asked_deploy = common.trigger_pages_deploy()
            waited = 0
        time.sleep(IMAGE_POLL_SECONDS)
    raise common.Blocked(f"صورة المقال مش متاحة على {url} بعد {IMAGE_WAIT_SECONDS // 60} دقائق، "
                         "والنشر بيستنى الصورة تطلع على الموقع.")


def caption_footer(caption: str, credit: str) -> str:
    """سطر الكابشن تحت الصورة.

    الرسّام بيسجّل نفس النص في caption وcredit لصور المصدر وكومنس، فالسطر
    كان بيتكتب مرتين («الصورة: عكاظ · الصورة: عكاظ») وده كان بيبان للقارئ
    وكمان بيدخل في og:description. النص المتكرر يتكتب مرة واحدة.
    """
    caption = (caption or "").strip()
    credit = (credit or "").strip()
    if not caption:
        return credit
    if not credit or credit == caption:
        return caption
    if credit in caption or caption in credit:
        return caption if len(caption) >= len(credit) else credit
    return f"{caption} · {credit}"


def build_content(article: dict, image: dict) -> str:
    caption = str(image.get("caption") or "")
    credit = str(image.get("credit") or "")
    alt = html_lib.escape(str(image.get("alt") or article.get("title") or "").strip())[:200]
    source = html_lib.escape(str(image.get("url") or ""))
    footer = html_lib.escape(caption_footer(caption, credit))
    return (f'<figure dir="rtl" style="margin:0 0 1.2em">'
            f'<img src="{source}" alt="{alt}" style="width:100%;height:auto;border-radius:10px" />'
            f'<figcaption dir="rtl" style="font-size:.85em;color:#555">{footer}</figcaption>'
            f'</figure>' + common.normalize_direction(str(article.get("html") or "")))


def cover_omitted(image: dict | None) -> bool:
    """الكارت مش بينشر كغلاف: البديل المحلي (كارت عنوان مصمم) مرفوض كصورة مقال.

    الكارت بيفضل غلاف المسودة والبديل داخل التطبيق، لكن البوست الحقيقي بينشر من غير
    صورة غلاف بدل ما يطلع للناس بصورة اتقال عليها لأ (٣٠ ديسمبر).
    """
    return str((image or {}).get("rights") or "").strip().lower() == common.RIGHTS_LOCAL_FALLBACK


def content_without_cover(article: dict) -> str:
    """نفس محتوى المقال من غير بلوك الصورة."""
    return common.normalize_direction(str(article.get("html") or ""))


def illustrator_gave_up(image: dict | None) -> bool:
    """الرسّام خلّص وقال «مفيش صورة حقيقية ولا مطابقة كومنز».

    العلامة: حقوق none/فاضية + سبب مكتوب بإن مفيش صورة. غير كده (ما اشتغلش، أو
    كارت عنوان، أو صورة بحقوق) البوابة بتفضل شغالة زي ما هي.
    """
    image = image or {}
    rights = str(image.get("rights") or "").strip().lower()
    if rights not in ("", "none"):
        return False
    reason = str(image.get("reason") or "")
    return "مفيش صورة حقيقية" in reason or "مطابقة كومنز" in reason


def mark_cover_backfill(item: dict) -> None:
    """بوست نزل بلا غلاف: يتسجّل في طابور الباك-فيل عشان الرسّام يغطيه بعد النشر.

    ٢ يناير: الإصلاح خلّى الغلاف الناقص ما يوقفش النشر، فبقى لازم مسار تاني يرجع
    للبوست بعد ما ينشر ويحط له غلاف — بدل ما يفضل بلا صورة على الموقع.
    """
    publication = item.get("publication") or {}
    post_id = str(publication.get("id") or "").strip()
    if not post_id:
        return
    item["cover_backfill"] = {
        "status": "pending",
        "post_id": post_id,
        "post_url": str(publication.get("url") or ""),
        "queued_at": common.iso(),
        "attempts": 0,
    }


def cover_gate(queue: dict, item: dict, image: dict | None, has_cover: bool) -> None:
    """ممنوع النشر من غير غلاف (قرار ٢ يناير ٢٠٢٧، بعد 0009).

    0009 اتنشر بكارت عنوان من غير غلاف لأن الرسّام قال «مفيش صورة حقيقية ولا مطابقة
    كومنز»، والمسار القديم كان بيعتبر الكلام ده سبب كافي للنشر بلا صورة. القرار
    الجديد: البند يوقف ويستنى صورة. الرسّام بياخد دورتين، ولو خلّص وقال مفيش صورة
    البند بيتوقف فورًا بسبب مكتوب بدل ما يفضل يلف في دورات على الفاضي.
    """
    rounds = int(item.get("cover_rounds") or 0)
    gave_up = illustrator_gave_up(image)
    if not gave_up and rounds < COVER_ROUNDS_MAX:
        item["cover_rounds"] = rounds + 1
        common.save_queue(queue)
        raise common.Rejection(
            "مفيش صورة غلاف حقيقية: البند رجع للرسّام يجيب صورة كومونز "
            f"(دورة {rounds + 1} من {COVER_ROUNDS_MAX}).",
            target_stage=common.STAGE_ILLUSTRATOR)
    item["state"] = common.STATE_BLOCKED
    if gave_up:
        item["last_error_ar"] = ("الرسّام قال مفيش صورة حقيقية ولا مطابقة كومنز، والنشر من "
                                 "غير غلاف ممنوع — البند واقف لحد ما تتوفر صورة غلاف.")
        event = "الرسّام قال مفيش صورة، والبند وقف: ممنوع النشر من غير غلاف."
        run_reason = "الرسّام قال مفيش صورة متاحة، والبند وقف — محتاج صورة من حد."
    else:
        item["last_error_ar"] = ("مفيش صورة غلاف بعد دورتين من الرسّام — "
                                 "النشر من غير غلاف ممنوع، ومحتاج صورة من حد.")
        event = f"استنى 30 دقيقة: مفيش صورة غلاف بعد {COVER_ROUNDS_MAX} دورات من الرسّام."
        run_reason = ("الغلاف كارت عنوان مصمم، ومفيش صورة حقيقية بعد دورتين."
                      if has_cover else
                      "مفيش صورة غلاف بعد دورتين من الرسّام، والبند وقف.")
    item["next_attempt_at"] = common.iso(common.now_utc() + timedelta(minutes=30))
    common.record_event(item, "publisher", common.STATE_BLOCKED, event)
    common.log_run(queue, "publisher", "cover_missing", run_reason, item["request_id"])
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"],
                      f"newsroom: {item['request_id']} وقف بسبب غلاف ناقص")
    print(json.dumps({"request_id": item["request_id"], "waiting_cover": True},
                     ensure_ascii=False), flush=True)


def record_state(entry: dict) -> None:
    state = {"schema_version": 1, "published": []}
    if BLOGGER_STATE.is_file():
        try:
            loaded = json.loads(BLOGGER_STATE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                state = loaded
                state.setdefault("published", [])
        except ValueError:
            pass
    state["published"].append(entry)
    BLOGGER_STATE.parent.mkdir(parents=True, exist_ok=True)
    BLOGGER_STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_image_binding(queue: dict, item: dict) -> None:
    """الصورة لازم تكون بتاعة الطلب ده بالتحديد، مش طلب تاني ولا مستخدمة في مكان تاني.

    اسم الصورة المتولّدة فيه رقم الطلب؛ لو فيه رقم تاني، أو نفس الملف مربوط بطلب تاني
    في الطابور، الشغلانة ترجع للرسّام يولّد صورة للخبر ده. ده اللي يمنع تبديل الصور
    بين الأخبار بدل ما التبديل يوصل للقارئ.
    """
    image = item.get("image") or {}
    relative = str(image.get("path") or "").strip()
    request_id = str(item.get("request_id") or "").strip()
    if not relative.startswith("assets/news-images/"):
        raise common.Blocked(f"مسار الصورة {relative} مش جوه مجلد صور الموقع، والنشر مستني مراجعة.")
    match = IMAGE_NAME_RE.match(relative)
    if match:
        rid_in_name = match.group("rid").lower()
        expected = request_id.lower()
        if expected.startswith("nr-"):
            expected = expected[3:]
        if rid_in_name != expected:
            raise common.Rejection(
                f"الصورة {relative} متولدة للطلب NR-{rid_in_name.upper()} مش للطلب {request_id}، "
                "فرجع للرسّام.", target_stage=common.STAGE_ILLUSTRATOR)
    for other in queue.get("items") or []:
        if other is item or str(other.get("request_id") or "") == request_id:
            continue
        other_path = str((other.get("image") or {}).get("path") or "").strip()
        if other_path and other_path == relative:
            raise common.Rejection(
                f"الصورة {relative} مربوطة كمان بالطلب {other.get('request_id')}، "
                "فمينفعش تتنشر في خبرين. رجع للرسّام.", target_stage=common.STAGE_ILLUSTRATOR)


IMAGE_MIN_BYTES = 5000
NEWS_IMAGE_RE = re.compile(r"assets/news-images/([^\"'?#\s<>]+)")


def probe_image(url: str) -> tuple[bool, str]:
    """الصورة نفسها هي الدليل: نطلبها ونتأكد إن اللي رجع ملف صورة فعلي."""
    if not str(url or "").strip():
        return False, "مفيش رابط صورة"
    try:
        payload, ctype = common.http_get_image(url)
    except Exception as exc:  # noqa: BLE001 - أي فشل طلب معناه الصورة مش متاحة
        return False, f"طلب الصورة فشل ({type(exc).__name__})"
    ctype = str(ctype or "").lower()
    if not ctype.startswith("image/"):
        return False, f"الرابط رجّع «{ctype or 'نوع غير معروف'}» مش صورة"
    if len(payload) < IMAGE_MIN_BYTES:
        return False, f"الملف صغير بشكل غير معقول ({len(payload)} بايت)"
    return True, f"{ctype} · {len(payload)} بايت"


def verify_published_image(post_url: str, image_url: str) -> None:
    """بعد النشر: رابط الصورة هو الحكم، وقراءة صفحة البوست إشارة مساعدة بس.

    ٢ يناير ٢٠٢٧ (0048): الناشر قرا صفحة البوست من الـrunner وخد HTTPError،
    فسجّل البند blocked بحجة «الصفحة مش بتعرض صورة الخبر» — والصورة كانت شغالة
    (200 · 225,559 بايت) والبوست بيعرضها بالكابشن. قراءة صفحة بلوجر مش موثوقة،
    فما ينفعش تكون هي اللي بتحجب بند اتنشر فعلًا.
    """
    deadline = time.time() + PUBLISH_VERIFY_SECONDS
    detail = "الصورة لسه مش متاحة"
    while True:
        ok, detail = probe_image(image_url)
        if ok:
            break
        if time.time() >= deadline:
            raise common.Blocked(
                f"صورة المقال مش متاحة على {image_url} — {detail}. "
                "النشر بيستنى الصورة تطلع على الموقع قبل ما يتحسب منشور.")
        print(f"[publisher] الصورة لسه مش متاحة: {detail}", flush=True)
        time.sleep(PUBLISH_VERIFY_POLL_SECONDS)

    name = image_url.rsplit("/", 1)[-1]
    try:
        page = common.http_get(post_url, timeout=30).decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 - القراءة المساعدة ما بتحجبش
        print(f"[publisher] صفحة البوست ما اتقرتش ({type(exc).__name__}) — "
              f"الصورة متحققة من رابطها: {detail}", flush=True)
        return
    if image_url and (image_url in page or (name and name in page)):
        print(f"[publisher] البوست بيعرض الصورة، والصورة متحققة: {detail}", flush=True)
        return
    # الصفحة اتقرت فعلًا وفيها صورة تانية من صور الموقع: ده دليل حقيقي على غلاف غلط.
    others = [found for found in NEWS_IMAGE_RE.findall(page) if name and name not in found]
    if others:
        raise common.Blocked(
            f"البوست اتنشر ({post_url}) بيعرض صورة تانية ({others[0]}) مش صورة الخبر "
            f"({image_url}). محتاج مراجعة قبل ما يتحسب منشور.")
    print(f"[publisher] تحذير: الصورة متحققة من رابطها ({detail}) بس مش لاقيها "
          "في نص صفحة البوست — إشارة مساعدة، مش حجب.", flush=True)


def recent_posts(creds: dict, token: str, limit: int = 100) -> list[dict]:
    """آخر بوستات المدونة الحيّة من البلوجر نفسه (مش من الطابور)."""
    url = (f"{API_ROOT}/blogs/{urllib.parse.quote(creds['blog_id'])}/posts"
           f"?maxResults={limit}&fetchBodies=false&status=live"
           "&fields=items(id,url,title,published,labels)")
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "User-Agent": common.USER_AGENT,
    })
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    items = payload.get("items") or []
    return [post for post in items if isinstance(post, dict)]


def normalize_source_url(url: object) -> str:
    """رابط مصدر للمقارنة: من غير بروتوكول وwww وquery وfragment وشرطة أخيرة."""
    text = str(url or "").strip().lower()
    if not text:
        return ""
    text = re.sub(r"^https?://", "", text)
    text = re.sub(r"^www\.", "", text)
    text = text.split("#")[0].split("?")[0]
    return text.rstrip("/")


def published_source_urls() -> set[str]:
    """روابط المصادر اللي نشرناها قبل كده من data/blogger-api-state.json."""
    try:
        state = json.loads(BLOGGER_STATE.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - الفحص مساعد، وفشله ما يمنعش النشر
        print(f"[publisher] قراءة سجل النشر فشلت ({type(exc).__name__}) — هنشر عادي", flush=True)
        return set()
    if not isinstance(state, dict):
        return set()
    urls: set[str] = set()
    for entry in state.get("published") or []:
        if not isinstance(entry, dict):
            continue
        for raw in [entry.get("primary_url")] + list(entry.get("source_urls") or []):
            normalized = normalize_source_url(raw)
            if normalized:
                urls.add(normalized)
    return urls


def item_source_urls(item: dict) -> list[str]:
    """روابط المصادر في البند: الأساسي وكل مصدر في القائمة."""
    topic = item.get("topic") or {}
    raw = [topic.get("primary_url")]
    raw += [source.get("url") for source in (topic.get("sources") or [])
            if isinstance(source, dict)]
    urls: list[str] = []
    for url in raw:
        normalized = normalize_source_url(url)
        if normalized and normalized not in urls:
            urls.append(normalized)
    return urls


def duplicate_source(item: dict, published: set[str]) -> str | None:
    """أول رابط مصدر في البند اتنشر قبل كده (نفس المادة من نفس الوكالة)."""
    if not published:
        return None
    for url in item_source_urls(item):
        if url in published:
            return url
    return None


def live_blog_titles(limit: int = DUP_CHECK_POSTS) -> list[tuple[str, str]]:
    """آخر عناوين المدونة الحية (عنوان، رابط). فشل القراءة بيرجّع فاضي — الفحص بيفشل مفتوح."""
    try:
        request = urllib.request.Request(BLOG_FEED, headers={"User-Agent": common.USER_AGENT})
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - الفحص مساعد، وفشله ما يمنعش النشر
        print(f"[publisher] قراءة فيد المدونة فشلت ({type(exc).__name__}) — هنشر عادي", flush=True)
        return []
    posts: list[tuple[str, str]] = []
    for entry in ((payload.get("feed") or {}).get("entry") or [])[:limit]:
        if not isinstance(entry, dict):
            continue
        title = str((entry.get("title") or {}).get("$t") or "").strip()
        url = ""
        for link in entry.get("link") or []:
            if isinstance(link, dict) and link.get("rel") == "alternate":
                url = str(link.get("href") or "")
        if title:
            posts.append((title, url))
    return posts


def near_duplicate_on_blog(title: str,
                           posts: list[tuple[str, str]]) -> tuple[str, str, float] | None:
    """نفس القصة بصياغة تانية على المدونة: (العنوان، الرابط، نسبة التشابه).

    المقارنة بعد normalize_ar (همزات وحركات وعلامات ترقيم)، وبعدها تشابه حروف —
    لأن اللي بيحصل بين سلسلتين هو نفس العنوان بكلمة متكتبة غير («أميركي»/«امريكي»)
    أو فاصلة اتحركت، وده لازم يتوقف برضه.
    """
    wanted = common.normalize_ar(title)
    if not wanted:
        return None
    best: tuple[str, str, float] | None = None
    for post_title, url in posts:
        normalized = common.normalize_ar(post_title)
        if not normalized:
            continue
        if normalized == wanted:
            return (post_title, url, 1.0)
        ratio = difflib.SequenceMatcher(None, wanted, normalized).ratio()
        if ratio >= SIMILAR_TITLE and (best is None or ratio > best[2]):
            best = (post_title, url, ratio)
    return best


def find_existing_post(creds: dict, token: str, title: str, item: dict | None = None) -> dict | None:
    """البوست ممكن يكون اتنشر فعلًا قبل ما دفعة الطابور تفشل، فالطابور يفضل فاكره معلّق.

    بنقرأ المدونة نفسها: لو نفس العنوان موجود، الناشر يسجّله منشور بدل ما ينشره تاني.
    """
    wanted = common.normalize_ar(title)
    if not wanted:
        return None
    started = time.time()
    try:
        posts = recent_posts(creds, token)
    except Exception as exc:  # noqa: BLE001 - فشل القراءة ما يمنعش النشر
        print(f"[publisher] قراءة بوستات المدونة فشلت ({type(exc).__name__}) — هنشر عادي",
              flush=True)
        if item is not None:
            item["blog_check"] = {"checked_at": common.iso(), "ok": False,
                                  "error": type(exc).__name__,
                                  "seconds": round(time.time() - started, 2)}
        return None
    elapsed = round(time.time() - started, 2)
    found = None
    for post in posts:
        if common.normalize_ar(post.get("title") or "") == wanted:
            found = post
            break
    # بنسجّل نتيجة القراءة في الطلب نفسه، عشان تبان من غير ما حد يفتح لوج الـrun.
    if item is not None:
        item["blog_check"] = {"checked_at": common.iso(), "ok": True,
                              "posts_read": len(posts), "seconds": elapsed,
                              "matched": bool(found),
                              "matched_url": (found or {}).get("url")}
    print(f"[publisher] قراءة المدونة: {len(posts)} بوست في {elapsed}ث — "
          + ("لقيت البوست المطابق" if found else "مفيش عنوان مطابق، هننشر"), flush=True)
    return found


def mark_already_published(queue: dict, item: dict, article: dict, image: dict,
                           post: dict) -> str:
    """تسجيل بوست موجود بالفعل كـdone من غير نشر تاني."""
    post_url = str(post.get("url") or "")
    # البوست اللي بنلقاه منشور بالفعل بنتحقق من صورته من رابطها هنا كمان. قبل كده كان
    # بيتسجّل image_verified: false دايمًا، فسجل 0048 فضل يقول «الصورة مش متحققة» وهي
    # متحققة وشغالة — وسجل بيكدب بيخلّي أي مراجعة بعدين تشك فيه (٢ يناير ٢٠٢٧).
    image_url = str(image.get("url") or "")
    image_ok, image_detail = (False, "مفيش رابط صورة")
    if image_url:
        image_ok, image_detail = probe_image(image_url)
    item["publication"] = {
        "id": post.get("id"),
        "url": post_url,
        "labels": [label for label in (post.get("labels") or article.get("labels") or [])],
        "published_at": post.get("published") or common.iso(),
        "image_url": image_url,
        "image_verified": bool(image_ok),
        "image_check": image_detail,
        "found_on_blog": True,
    }
    common.note_publish_age(item)
    item["state"] = common.STATE_DONE
    item["stage"] = common.STAGE_DONE
    item["next_attempt_at"] = None
    item["last_error_ar"] = None
    common.record_event(item, "publisher", common.STATE_DONE,
                        f"البوست كان منشور على المدونة بالفعل: {post_url} — اتسجّل done بدون نشر تاني.")
    common.log_run(queue, "publisher", "done",
                   f"{item['request_id']} كان منشور بالفعل على المدونة، اتسجّل done.",
                   item["request_id"])
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"],
                      f"newsroom: {item['request_id']} كان منشور بالفعل — تسجيل done")
    print(json.dumps({"request_id": item["request_id"], "url": post_url,
                      "already_published": True}, ensure_ascii=False), flush=True)
    return post_url


def live_newest_published() -> float:
    """كام ساعة عدت من آخر بوست منشور فعلاً على المدونة؟ (0 = مش معروف)

    المدونة الحية هي المرجع الحقيقي لآخر نشر، مش الطابور: تشغيل ناشر تاني ممكن
    يبدأ قبل ما التشغيل الأول يسجل وقته في الطابور (حادثة ١ يناير).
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


def publish_gap_remaining(queue: dict, item: dict) -> float:
    """كام ساعة لسه فاضلة قبل ما البند ده يحق له ينشر؟ (صفر = ينشر دلوقتي)

    الحادثة (٣١ ديسمبر): 0012 و0020 نزلوا على البلوجر بفارق دقيقتين ونص، والحد
    المفروض ساعة بين البوست والتاني. السبب إن المنسّق كان بيسأل «فاضل وقت؟» مرة
    واحدة لكل جولة ويرجّع كل البنود المستحقة، فالفحص ما اتعملش تاني بين بند وبند.
    الفحص هنا هو آخر خط دفاع: البند التاني يستنى دوره بدل ما ينزل ورا الأول.
    """
    hours = float((queue.get("policy") or {}).get("min_hours_between_posts") or 1)
    newest = None
    for entry in queue.get("items", []):
        if entry.get("request_id") == item.get("request_id"):
            continue
        moment = common.parse_ts((entry.get("publication") or {}).get("published_at"))
        if moment and (newest is None or moment > newest):
            newest = moment
    if newest is None:
        return 0.0
    age = (common.now_utc() - newest).total_seconds() / 3600
    return max(0.0, hours - age)


ROUNDUP_MIN_SEGMENTS = 3


def title_is_roundup(title: str) -> bool:
    """عنوان فيه أكتر من خبر: التقسيم على الفاصلة و«و» يطلّع ٣ مقاطع أو أكتر.

    قرار المالك ١ يناير: خبر واحد في البوست. بوست 0025 نزل بثلاث أخبار في عنوان
    واحد، فالبوابة دي بترفض العنوان قبل النشر وترجّعه للكاتب.
    """
    text = str(title or "").strip()
    if not text:
        return False
    if len(re.findall(r"\sو\S", text)) >= 3:
        return True
    parts = [part.strip() for part in re.split(r"[،,]\s*", text)]
    parts = [part for part in parts if len(part.split()) >= 2]
    parts = [part for part in parts
             if not part.startswith(("حسب", "بحسب", "وفق", "طبقا", "نقلا", "نقلاً"))]
    return len(parts) >= ROUNDUP_MIN_SEGMENTS


ROUNDUP_CUES = (
    "في شأن منفصل", "في شأن قضائي", "وفي شأن", "على صعيد منفصل", "على صعيد آخر",
    "في سياق منفصل", "في السياق ذاته", "وفي سياق متصل", "في تطور منفصل",
    "وفي تطور منفصل", "على الصعيد العسكري", "على الصعيد القضائي", "على صعيد الدول",
    "من جهتها", "من جهته", "في غضون ذلك", "وفي الأثناء", "بالتزامن مع ذلك",
    "في الوقت نفسه، أعلن", "وعلى صعيد متصل",
)

# علامات الانتقال بتتحسب بالمرات في النص، مش بعدد الصيغ اللي لقتها: عبارة واحدة
# زي «وفي شأن منفصل» كانت بتتحسب علامتين (لأنها بتحتوي «وفي شأن» كمان)، فخبر
# بعلامة واحدة كان بيتحسب دمج. الأطول بياخد الأولوية عشان مايتحسبش مرتين.
ROUNDUP_CUE_PATTERN = re.compile(
    "|".join(re.escape(cue) for cue in sorted(ROUNDUP_CUES, key=len, reverse=True)))

MIN_PUBLISH_SOURCES = 2
MIN_SOURCE_WORDS_EACH = 60


def body_is_roundup(article: dict) -> bool:
    """المتن فيه أكتر من خبر؟ (٢ يناير ٢٠٢٧)

    بوستين مدمجين نزلوا في ليلة واحدة: 0046 (انفجار مانهاتن + قضية داسي +
    استعدادات كوبا) و0001 (صفارات إسرائيل + إيران + الإمارات + العراق + الأردن
    + سوريا). البوابة القديمة كانت بتحكم على العنوان بس، فعنوان عام زي
    «تصعيد إقليمي واسع» عدّى. الفحص هنا على المتن: علامات انتقال لموضوع تاني،
    وعدد البلدان اللي النص بيتكلم عنها كأطراف في الحدث.

    تعديل ٢ يناير بعد ما ضرب خبر سليم: أي حكم على عدد البلدان اتشال. عدد البلدان
    مش دليل على دمج — خبر واحد زي «كوبا ونيكاراغوا تعتمدان على الصين» بيسمّي
    أميركا وبريطانيا كأطراف، فيطلع ٥ بلدان وهو خبر واحد. القاعدة بقت بسيطة:
    **علامتين انتقال = مدمج، وغير كده يعدّي.**
    """
    text = re.sub(r"<[^>]+>", " ", str((article or {}).get("html") or ""))
    text = re.sub(r"\s+", " ", text)
    if not text.strip():
        return False
    cues = len(ROUNDUP_CUE_PATTERN.findall(text))
    # علامتين انتقال = الخبر بيتكلم عن أكتر من حكاية. أي حكم على عدد البلدان اتشال
    # (قرار ٢ يناير): خبر واحد سليم بيسمّي ٥ بلدان كأطراف، فالقاعدة كانت بترمي أخبار
    # مفردة، وعلامة انتقال واحدة مش كفاية تحكم بالدمج.
    return cues >= 2


# استثناء المصدر الواحد (قرار المالك ٢ يناير ٢٠٢٧): بند بمصدر واحد حقيقي **ينشر**،
# بشرط إن المصدر مسمّى في متن المقال («وفقاً لـ…»). الشرط إن الاسم نفسه يكون في
# المتن — مش إشارة غامضة — عشان القارئ يعرف الخبر جاي منين، والاستثناء يتسجل بالاسم.
def readable_sources(payload: dict) -> list[dict]:
    return [source for source in (payload.get("sources") or [])
            if len(str(source.get("text") or "").split()) >= MIN_SOURCE_WORDS_EACH]


# تطبيع للمقارنة بين اسم المصدر والنص: العربية بتغيّر شكل الاسم حسب موقعه
# («وفقاً لـ» + «اليوم السابع» بتتكتب «لليوم السابع» لأن لام الجر بتدغم في لام
# التعريف)، فالمقارنة الحرفية بتفشل على خبر منسوب صح. التطبيع: تشكيل وتطويل
# برّه، ألف/همزة/ياء/تاء مربوطة على شكل واحد، و«ال» التعريف من أول الكلمة.
_TASHKEEL = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u06D6-\u06ED\u0640]")
ATTRIBUTION_CUES = ("وفق", "نقلا", "بحسب")


def source_match_key(text: str) -> str:
    plain = _TASHKEEL.sub("", str(text or ""))
    plain = (plain.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
             .replace("ؤ", "ء").replace("ئ", "ء")
             .replace("ى", "ي").replace("ة", "ه"))
    words = []
    for word in common.normalize_ar(plain).split():
        if word.startswith("ال") and len(word) > 3:
            word = word[2:]
        words.append(word)
    return " ".join(words)


def single_source_named(payload: dict, article_text: str) -> str:
    """اسم المصدر لو البند معاه مصدر مقروء واحد بس واسمه مذكور في المتن."""
    sources = readable_sources(payload)
    if len(sources) != 1:
        return ""
    name = str(sources[0].get("name") or "").strip()
    key = source_match_key(name)
    if not key:
        return ""
    haystack = source_match_key(article_text)
    if key in haystack:
        return name
    # متسامح: إشارة نسبة (وفق/نقلاً عن/بحسب) والاسم في نفس الجملة، عشان البند
    # المنسوب مصدره يبان، مش نتصاد على صياغة.
    first = key.split()[0]
    for sentence in re.split(r"[.؟!\n،؛:]", str(article_text or "")):
        sentence_key = source_match_key(sentence)
        if first and first in sentence_key and any(cue in sentence_key for cue in ATTRIBUTION_CUES):
            return name
    return ""


def sources_payload(item: dict) -> dict | None:
    request_id = str(item.get("request_id") or "").strip()
    path = common.SOURCES_DIR / (request_id + ".json")
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def note_single_source_publish(queue: dict, item: dict, article_text: str) -> None:
    """تسجيل النشر بمصدر واحد: الاسم وعدد الكلمات المحفوظة، والشرط اللي عدّى."""
    if str(item.get("written_by") or "") == "agent":
        return
    payload = sources_payload(item)
    if not payload:
        return
    name = single_source_named(payload, article_text)
    if not name:
        return
    words = len(str(readable_sources(payload)[0].get("text") or "").split())
    common.log_run(queue, "publisher", "single_source_publish",
                   f"نشر بمصدر واحد: {name} ({words} كلمة محفوظة) واسمه مذكور في المتن "
                   "— استثناء مسجّل (قرار ٢ يناير).", item["request_id"])
    common.save_queue(queue)


def thin_sourcing(item: dict, article_text: str = "") -> str:
    """مصادر رقيقة = ممنوع ينشر (قرار المالك ٢ يناير).

    بوست 0001 نزل بمصدرين: سي إن إن ٢٦ كلمة، والقدس العربي ما اتفتحش. القاعدة:
    أي بند مالوش مصدرين مقروءين بنص محفوظ معتبر ما ينشرش. بند الوكيل مستثنى
    لأنه عمل فحصه القبلي بنفسه وسجّل مصادره في المقال.

    تعديل ٢ يناير بعد الأرقام: ٤ بنود وكيل نشروا بـ**صفر ملف مصادر** — شغل بلا أثر
    للمراجعة. الاستثناء بقى بشرط وجود ملف مصادر، ومصدر واحد مقروء على الأقل.
    اللي ما يستوفيش الشرط بيتوقف **للمراجعة** مش بيترفض: مصدر قصير لكن حقيقي
    (بيان رسمي قصير مثلًا) ينفع يمشي بعد ما حد يبص.
    """
    request_id = str(item.get("request_id") or "").strip()
    agent_written = str(item.get("written_by") or "") == "agent"
    path = common.SOURCES_DIR / (request_id + ".json")
    if not path.is_file():
        if agent_written:
            return ("بند وكيل من غير ملف نصوص مصادر (" + request_id + "): مفيش أثر "
                    "للمراجعة — متوقف للمراجعة، مش مرفوض (قرار ٢ يناير).")
        return "مفيش ملف نصوص مصادر للبند (" + request_id + ")، والنشر مستني مراجعة."
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return "ملف نصوص المصادر مش مقروء، والنشر مستني مراجعة."
    readable = 0
    for source in payload.get("sources") or []:
        words = len(str(source.get("text") or "").split())
        if words >= MIN_SOURCE_WORDS_EACH:
            readable += 1
    if agent_written:
        if readable:
            # فيه مصدر مقروء واحد على الأقل: الاستثناء شغال (والتسجيل في note_agent_sourcing).
            return ""
        # كل المصادر أقل من الحد: بلوك للمراجعة مش رفض — مصدر قصير لكن حقيقي
        # (بيان رسمي قصير مثلًا) ينفع يمشي بعد ما حد يبص عليه.
        return ("بند وكيل وكل مصادره أقل من " + str(MIN_SOURCE_WORDS_EACH) + " كلمة "
                "(0 مصدر مقروء من " + str(len(payload.get("sources") or [])) + ") — "
                "متوقف للمراجعة، مش مرفوض: مصدر قصير حقيقي ينفع يمشي بعد ما حد يبص.")
    if readable == 1 and single_source_named(payload, article_text):
        # مصدر واحد حقيقي ومسمّى في المتن: ينشر (والتسجيل في note_single_source_publish).
        return ""
    if readable < MIN_PUBLISH_SOURCES:
        return ("مصادر رقيقة: " + str(readable) + " مصدر بنص معتبر (الحد "
                + str(MIN_PUBLISH_SOURCES) + " مصادر، كل واحد " + str(MIN_SOURCE_WORDS_EACH)
                + " كلمة على الأقل)، والنشر مستني مراجعة.")
    return ""


def agent_source_counts(item: dict) -> tuple[int, int, int]:
    """(عدد المصادر في الملف، عدد المصادر المقروءة، مجموع الكلمات) لبند الوكيل."""
    request_id = str(item.get("request_id") or "").strip()
    path = common.SOURCES_DIR / (request_id + ".json")
    if not path.is_file():
        return 0, 0, 0
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return 0, 0, 0
    sources = payload.get("sources") or []
    readable = sum(1 for source in sources
                   if len(str(source.get("text") or "").split()) >= MIN_SOURCE_WORDS_EACH)
    words = sum(len(str(source.get("text") or "").split()) for source in sources)
    return len(sources), readable, words


def note_agent_sourcing(queue: dict, item: dict) -> None:
    """بند الوكيل مستثنى من بوابة المصادر الرقيقة — وكل استثناء بيتسجل بعدده.

    القرار (٢ يناير ٢٠٢٧): الاستثناء سايبه شغال، بس محتاجين نشوف بالأرقام إذا كان
    بيحمي شغل حقيقي ولا بيفتح باب. السطر ده هو اللي بيخلي الأرقام تبان من غير ما
    حد يفتح لوج تشغيل. مش رفض — تسجيل.
    """
    total, readable, words = agent_source_counts(item)
    if not total:
        # مفيش ملف مصادر خالص: البند بيتوقف في thin_sourcing، فمفيش استثناء يتسجل.
        return
    if readable >= MIN_PUBLISH_SOURCES:
        return
    reason = (f"بند وكيل اتخطّى بوابة المصادر الرقيقة وهو قاري {readable} مصدر مقروء من "
              f"{total} ({words} كلمة محفوظة، والحد {MIN_PUBLISH_SOURCES} مصادر × "
              f"{MIN_SOURCE_WORDS_EACH} كلمة) — الاستثناء مقصود ومسجّل، مش رفض.")
    common.log_run(queue, "publisher", "agent_thin_sources", reason, item["request_id"])
    common.save_queue(queue)


def sourcing_policy_gate(queue: dict, item: dict, article: dict) -> bool:
    """خبر ضربة/نووي/اغتيال/مقتل: مصدرين مسموحين من أصلين، وواحد منهم وكالة.

    القرار (٢ يناير ٢٠٢٧، بعد 0011): آر تي + سكاي ٢٩ كلمة مش مصدرين لخبر بالحجم ده.
    البند بيتوقف للمراجعة بسبب مكتوب — مش بيترفض ومش بيترمي — لأن المصدر الناقص
    بيتحل بحد يجيبه، مش بإعادة كتابة.
    """
    topic = item.get("topic") or {}
    sources = topic.get("sources") or article.get("sources") or []
    # عدد كلمات كل مصدر محفوظ لازم يعدّي للسياسة: «مصدر أول-درجة» بقى شرطه نص
    # مقروء مش اسم في قايمة (قرار ٢ يناير ٢٠٢٧).
    payload = sources_payload(item) or {}
    words_by_url = {str(one.get("url") or ""): len(str(one.get("text") or "").split())
                    for one in (payload.get("sources") or [])}
    enriched = [{**one, "words": words_by_url.get(str(one.get("url") or ""), 0)}
                for one in sources]
    # المتن من الـhtml مش من text: سطر «المصدر: …» بيتضاف للـhtml بعد ما text بيتحسب،
    # فالنسبة بالاسم كانت بتضيع والسياسة ترفض خبر منسوب صح (0028، ٢ يناير ٢٠٢٧).
    body = (common.strip_tags(str(article.get("html") or ""))
            or str(article.get("text") or ""))
    verdict = source_policy.evaluate(
        enriched,
        title=str(article.get("title") or topic.get("title") or ""),
        body=body)
    if not verdict["needed"] or verdict["ok"]:
        return False
    common.block_item(queue, item, "publisher", verdict["reason_ar"])
    # مصدر ناقص مش هيتصلح لوحده: إعادة المحاولة بعد ٦ ساعات مش نصف ساعة، عشان
    # البند ما يفضلش يلفّ على نفس النقص كل جولة.
    item["next_attempt_at"] = common.iso(common.now_utc() + timedelta(hours=6))
    common.log_run(queue, "publisher", "sourcing_policy", verdict["reason_ar"], item["request_id"])
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"],
                      f"newsroom: {item['request_id']} وقف — مصادر مش مطابقة للسياسة")
    print(json.dumps({"request_id": item["request_id"], "sourcing_policy": "blocked"},
                     ensure_ascii=False), flush=True)
    return True


def handler(queue: dict, item: dict | None) -> None:
    if item is None:
        raise common.Fatal("الناشر محتاج كود شغلانة: --request-id.")
    article = item.get("article") or {}
    image = item.get("image") or {}
    has_cover = bool(str(image.get("path") or "").strip())
    if not article.get("title"):
        raise common.Rejection("الناشر وصله طلب بدون مقال، فرجع للمحرر.",
                               target_stage=common.STAGE_EDITOR)
    bare_title = radar.not_a_headline(str(article.get("title") or ""))
    if bare_title:
        # قرار ٢ يناير ٢٠٢٧: عنوان مش جملة خبرية (اسم دولة/موضوع) ماينشرش. الرادار بقى
        # يرمي الترند ده من الأول، وده حزام تاني لو بند زي ده دخل الطابور قبل الإصلاح
        # (0014 «الإمارات العربية المتحدة»).
        raise common.Rejection(
            f"العنوان مش جملة خبرية ({bare_title}): «{str(article.get('title') or '')[:60]}»، "
            "فرجع للكاتب يكتب عنوان الخبر نفسه.", target_stage=common.STAGE_WRITER)
    if title_is_roundup(article.get("title")):
        raise common.Rejection(
            "العنوان فيه أكتر من خبر (دمج أخبار). البند رجع للكاتب يكتب خبر واحد بعنوان مطابق.",
            target_stage=common.STAGE_WRITER)
    if body_is_roundup(article):
        raise common.Rejection(
            "المتن فيه أكتر من خبر (أكتر من موضوع أو بلد في نفس البوست). "
            "البند رجع للكاتب يكتب خبر واحد على نفس الحدث.",
            target_stage=common.STAGE_WRITER)
    if str(item.get("written_by") or "") == "agent":
        note_agent_sourcing(queue, item)
    article_text = common.strip_tags(str(article.get("html") or article.get("text") or ""))
    thin = thin_sourcing(item, article_text)
    if thin:
        if str(item.get("written_by") or "") == "agent":
            # بند الوكيل بيتوقف للمراجعة، مش يترفض: مصدر قصير حقيقي (بيان رسمي) أو
            # ملف مصادر ناقص بيتحل بمراجعة بشرية، مش بإعادة كتابة.
            common.block_item(queue, item, "publisher", thin)
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"],
                              f"newsroom: {item['request_id']} وقف للمراجعة — مصادر ناقصة")
            return
        raise common.Rejection(thin, target_stage=common.STAGE_WRITER)
    if sourcing_policy_gate(queue, item, article):
        return
    # السطر ده بعد كل البوابات (قرار ٢ يناير ٢٠٢٧): قبل كده كان بيتسجل قبل
    # sourcing_policy_gate، فـ0028 اتسجل «نشر بمصدر واحد» مرتين وهو في الحقيقة
    # متبلوك على بوابة الضربات. سطر بيقول «نشر» وهو ما نشرش أسوأ من مفيش سطر.
    note_single_source_publish(queue, item, article_text)
    if has_cover:
        check_image_binding(queue, item)

    creds = credentials()
    missing = [name for name, value in (
        ("BLOGGER_CLIENT_ID", creds["client_id"]),
        ("BLOGGER_CLIENT_SECRET", creds["client_secret"]),
        ("BLOGGER_REFRESH_TOKEN", creds["refresh_token"]),
        ("BLOGGER_BLOG_ID", creds["blog_id"]),
    ) if not value]
    if missing:
        raise common.Blocked("مفاتيح البلوجر مش متسجّلة في أسرار الريبو: " + ", ".join(missing))

    common.begin(item, "publisher")
    common.save_queue(queue)

    # الفاصل: الطابور + المدونة الحية (الأخيرة هي المرجع لو التشغيلات اتزاحمت)
    gap_hours = float((queue.get("policy") or {}).get("min_hours_between_posts") or 1)
    queue_wait = publish_gap_remaining(queue, item)
    live_age = live_newest_published()
    live_wait = max(0.0, gap_hours - live_age) if live_age else 0.0
    wait_hours = max(queue_wait, live_wait)
    if wait_hours > 0:
        minutes = max(1, int(round(wait_hours * 60)))
        if (item.get("publication") or {}).get("url"):
            # البند اتنشر خلاص: مينفعش يتحوّل blocked بسبب الفاصل. (حصل مع 0024)
            item["state"] = common.STATE_DONE
            item["stage"] = common.STAGE_DONE
            item["next_attempt_at"] = None
            item["last_error_ar"] = None
            common.save_queue(queue)
            print(json.dumps({"request_id": item["request_id"], "already_published": True},
                             ensure_ascii=False), flush=True)
            return
        item["state"] = common.STATE_BLOCKED
        # قرار ١ يناير: كل بند متعطل بيكتب سببه — اللوحة ما تقرأش «بدون سبب مكتوب».
        item["last_error_ar"] = f"مستني الفاصل بين البوستات ({minutes} دقيقة)"
        item["next_attempt_at"] = common.iso(common.now_utc() + timedelta(minutes=minutes))
        common.record_event(
            item, "publisher", common.STATE_BLOCKED,
            f"استنى {minutes} دقيقة: آخر نشر لسه ما كملش الحد الأدنى بين البوستات.")
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"],
                          f"newsroom: {item['request_id']} بيستنى دوره بين البوستات")
        print(json.dumps({"request_id": item["request_id"], "waiting_minutes": minutes},
                         ensure_ascii=False), flush=True)
        return

    card = cover_omitted(image) or not has_cover
    if card:
        cover_gate(queue, item, image, has_cover)
    wait_for_image(str(image.get("url") or ""))
    media_gate(queue, item)
    common.save_queue(queue)
    token = access_token(creds)
    # قبل النشر: المدونة نفسها هي الحكم. دفعة الطابور ممكن تفشل بعد نشر ناجح،
    # فالطابور يفضل فاكس الشغلانة معلّقة — هنا بنسجّلها done بدل ما ننشر نسخة تانية.
    existing = find_existing_post(creds, token, str(article.get("title") or ""), item)
    if existing:
        mark_already_published(queue, item, article, image, existing)
        return
    # فحص المصدر نفسه: نفس مادة الوكالة اتنشرت قبل كده، حتى لو العنوان اتغيّر تمامًا.
    # ده اللي بيمسك نفس الخبر من وكالة تانية بعنوان مالوش كلمة مشتركة مع الأول.
    repeated = duplicate_source(item, published_source_urls())
    if repeated:
        reason = (f"مصدر الخبر اتنشر قبل كده: {repeated} — البند اترمى قبل النشر "
                  "بدل ما ينشر نفس المادة مرتين.")
        common.drop_item(queue, item, "publisher", reason)
        common.save_queue(queue)
        common.log_run(queue, "publisher", "duplicate_source", reason, item["request_id"])
        common.git_commit(["newsroom/queue.json"],
                          f"newsroom: رمي {item['request_id']} لتكرار المصدر")
        print(json.dumps({"request_id": item["request_id"], "dropped": True,
                          "reason": reason}, ensure_ascii=False), flush=True)
        return
    # فحص التكرار قبل بناء طلب النشر: المدونة الحية ممكن يكون فيها نفس القصة بصياغة
    # تانية، من سلسلة تانية. من غير الفحص ده الكاتب يعدّي والناشر ينشرها جنب أختها.
    near = near_duplicate_on_blog(str(article.get("title") or ""), live_blog_titles())
    if near:
        post_title, post_url, ratio = near
        if ratio >= 1.0 and post_url:
            mark_already_published(queue, item, article, image,
                                   {"url": post_url, "title": post_title})
            return
        reason = (f"القصة قريبة من بوست منشور على المدونة: «{post_title}» — "
                  f"{post_url or 'بلا رابط'} — تشابه {ratio:.2f} — فالبند اترمى قبل النشر "
                  "بدل ما ينشر نسخة تانية.")
        common.drop_item(queue, item, "publisher", reason)
        common.save_queue(queue)
        common.log_run(queue, "publisher", "duplicate_blog", reason, item["request_id"])
        common.git_commit(["newsroom/queue.json"],
                          f"newsroom: رمي {item['request_id']} لتكرار على المدونة")
        print(json.dumps({"request_id": item["request_id"], "dropped": True,
                          "reason": reason}, ensure_ascii=False), flush=True)
        return
    payload = {
        "title": article["title"],
        "content": content_without_cover(article) if card else build_content(article, image),
        "labels": [label for label in (article.get("labels") or []) if str(label).strip()],
    }
    url = f"{API_ROOT}/blogs/{urllib.parse.quote(creds['blog_id'])}/posts/?isDraft=false"
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": common.USER_AGENT,
    })
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            created = json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:400].decode("utf-8", "replace")
        raise common.RobotError(f"البلوجر رفض النشر: HTTP {exc.code}. {detail}")

    post_url = str(created.get("url") or "")
    if not post_url:
        raise common.RobotError("البلوجر قبل الطلب لكن ما رجّعش رابط بوست، فالنشر مش مؤكد.")

    published_at = created.get("published") or datetime.now(timezone.utc).isoformat(timespec="seconds")
    item["publication"] = {
        "id": created.get("id"),
        "url": post_url,
        "labels": payload["labels"],
        "published_at": published_at,
        "image_url": "" if card else str(image.get("url") or ""),
        "image_verified": bool(card),
    }
    if card:
        item["publication"]["cover_omitted"] = "title_card"
    if not has_cover:
        mark_cover_backfill(item)
        common.log_run(queue, "publisher", "cover_backfill_queued",
                       f"البوست نزل بلا غلاف — {item['request_id']} دخل طابور الباك-فيل.",
                       item["request_id"])
    common.note_publish_age(item)
    common.save_queue(queue)
    if not card:
        try:
            verify_published_image(post_url, item["publication"]["image_url"])
        except common.RobotError as exc:
            common.record_event(item, "publisher", common.STATE_BLOCKED, str(exc))
            common.save_queue(queue)
            raise
        item["publication"]["image_verified"] = True
    item["state"] = common.STATE_DONE
    item["stage"] = common.STAGE_DONE
    item["next_attempt_at"] = None
    item["last_error_ar"] = None
    # النشر خلّص والرابط اتكتب في نفس الخطوة: الـclaim بيتشال هنا كمان، وإلا الحارس
    # يفتكر البند معلّق وينشره تاني.
    common.release_claim(item)
    item["handoff_at"] = None
    common.record_event(item, "publisher", common.STATE_DONE, f"اتنشر على البلوجر: {post_url}")
    common.log_run(queue, "publisher", "done", f"نشر {item['request_id']} على البلوجر.", item["request_id"])
    common.save_queue(queue)

    record_state({
        "id": created.get("id"),
        "url": post_url,
        "title": article["title"],
        "labels": payload["labels"],
        "primary_url": (item.get("topic") or {}).get("primary_url"),
        "source_urls": item_source_urls(item),
        "published_at": published_at,
        "prepared_at": article.get("prepared_at"),
        "image_path": image.get("path"),
        "image_url": item["publication"]["image_url"],
        "image_verified": item["publication"]["image_verified"],
        "cover_omitted": "title_card" if card else None,
    })
    # سجل المواضيع المشترك: بعد النشر بس، وبنفس الشكل المتفق عليه مع وكيل إكس.
    topic = item.get("topic") or {}
    trend = topic.get("trend") or {}
    common.append_topic_log({
        "date": str(published_at)[:10],
        "platform": "blog",
        "topic": common.topic_key(trend.get("title") or article["title"]),
        "title": article["title"],
        "link": post_url,
    })
    common.git_commit(["newsroom/queue.json", "data/blogger-api-state.json"],
                      f"newsroom: نشر {item['request_id']}")
    print(json.dumps({"request_id": item["request_id"], "url": post_url}, ensure_ascii=False), flush=True)


def main() -> int:
    return common.robot_main("publisher", handler)


if __name__ == "__main__":
    sys.exit(main())
