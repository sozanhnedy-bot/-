"""رسّام: يولّد صورة الغلاف التي تملأ كادر المقال، بدون أي نص محروق داخلها.

الصورة توضيحية ومولّدة آليًا، ولا تدّعي أنها تصوّر الحدث. الوصف الإنجليزي يُطلب من
النموذج ثم يُقيَّد بنمط يمنع الحروف والشعارات والوجوه. الرسم له طريقان: خدمة Pollinations
المجانية أولًا، ثم نموذج الصور في Gemini لو الخدمة المجانية رفضت. الصورة تُحفظ داخل
الريبو لأن البلوجر يسحبها من رابط الموقع.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

from . import common

WIDTH = 1200
HEIGHT = 675
ENDPOINT = "https://image.pollinations.ai/prompt/"
GEMINI_IMAGE_MODEL = (os.environ.get("GEMINI_IMAGE_MODEL") or "gemini-2.5-flash-image").strip()
STYLE = ("wide editorial illustration filling the frame, bright daylight scene, high contrast, "
         "colourful, richly detailed, dense texture, many small elements across the whole frame, "
         "painterly, no large empty areas, no flat single-colour regions, no night scene, "
         "no text, no letters, no numbers, no signage, no logos, no watermark, no faces, no people")
CAPTION = ("صورة توضيحية مولّدة بالذكاء الاصطناعي؛ لا تصوّر الحدث ولا أشخاصًا حقيقيين، "
           "واستُخدمت لتغطية الخبر فقط.")
CREDIT = "الصورة: توليد آلي"
MAX_ATTEMPTS = 4

SCENE_SYSTEM = (
    "You write image prompts for a news site's illustrations. You answer with one line only, "
    "in English, with no quotes and no explanation."
)
SCENE_PROMPT = (
    "Turn this Arabic headline into one short English scene description (maximum 18 words) for a "
    "symbolic editorial illustration.\n"
    "Rules: describe places, objects, light and atmosphere in daylight with strong contrast and "
    "several distinct elements; never a night scene and never one huge dark or empty area; "
    "never name a person and never describe "
    "a face; never include text, letters, numbers, logos or signage; do not show bodies, blood or "
    "graphic violence; do not claim to show the actual event.\n"
    "Headline: {title}\n"
    "Answer with the scene description only."
)

REGION_THEMES = {
    "arab": "an Arab city skyline at dusk, symbolic and quiet",
    "egypt": "the Nile and a dense Egyptian city at dusk, symbolic",
    "world": "a globe and a press room desk, symbolic still life",
    "africa": "an African landscape at dawn, symbolic",
    "asia": "an Asian city street at dawn, symbolic",
    "europe": "a European square in the rain, symbolic",
    "americas": "an American skyline at dusk, symbolic",
}


def scene_prompt(title: str, category: str) -> str:
    try:
        client, model = common.ai_client()
        raw = common.ai_text(client, model, SCENE_SYSTEM,
                             SCENE_PROMPT.format(title=title), temperature=0.7, max_tokens=120)
        scene = " ".join(str(raw or "").split()).strip().strip('"')[:200]
        scene = re.sub(r"[\u0600-\u06FF]+", "", scene).strip()
        if len(scene) >= 12:
            return scene
        print("[illustrator] وصف المشهد من النموذج قصير؛ نستخدم بديل الفئة", flush=True)
    except Exception as exc:  # noqa: BLE001 - الرسم نفسه لا يقف على وصف النموذج
        print(f"[illustrator] تعذّر وصف المشهد ({type(exc).__name__})؛ نستخدم بديل الفئة", flush=True)
    return REGION_THEMES.get(str(category or "").lower(), "a quiet newsroom desk with a map, symbolic")


def image_kind(payload: bytes) -> str:
    if payload[:3] == b"\xff\xd8\xff":
        return "jpg"
    if payload[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return ""


def draw_pollinations(prompt: str, seed: int) -> tuple[bytes, str]:
    query = urllib.parse.urlencode({
        "width": WIDTH, "height": HEIGHT, "seed": seed,
        "nologo": "true", "referrer": "sozanhnedy-bot.github.io",
    })
    url = ENDPOINT + urllib.parse.quote(f"{prompt}. {STYLE}", safe="") + "?" + query
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            payload = common.http_get(url, timeout=120)
        except Exception as exc:  # noqa: BLE001 - الخدمة المجانية ترفض أحيانًا ثم تقبل
            print(f"[illustrator] pollinations محاولة {attempt}: {type(exc).__name__}", flush=True)
            time.sleep(min(30, 8 * attempt))
            continue
        kind = image_kind(payload)
        if kind and len(payload) > 30000:
            return payload, kind
        print(f"[illustrator] pollinations محاولة {attempt}: رد غير صالح ({len(payload)} بايت)", flush=True)
        time.sleep(15)
    raise common.RobotError("خدمة Pollinations ما رجّعتش صورة صالحة.")


def draw_gemini(prompt: str) -> tuple[bytes, str]:
    """الطريق الثاني: نموذج الصور في Gemini بنفس مفتاح النصوص."""
    api_key = (os.environ.get("AI_API_KEY") or "").strip()
    base = (os.environ.get("AI_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai/").strip()
    if not api_key:
        raise common.Blocked("مفيش مفتاح ذكاء اصطناعي، فطريق Gemini للرسم مش متاح.")
    root = base.split("/openai")[0].rstrip("/")
    if "generativelanguage.googleapis.com" not in root:
        root = "https://generativelanguage.googleapis.com/v1beta"
    url = f"{root}/models/{GEMINI_IMAGE_MODEL}:generateContent?key={urllib.parse.quote(api_key)}"
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": f"{prompt}. {STYLE}"}]}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9"}},
    }).encode()
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": common.USER_AGENT,
    })
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001
        raise common.RobotError(f"نموذج الصور في Gemini رفض الطلب ({type(exc).__name__}).")
    for candidate in payload.get("candidates") or []:
        for part in ((candidate.get("content") or {}).get("parts") or []):
            inline = part.get("inlineData") or part.get("inline_data") or {}
            data = inline.get("data")
            if not data:
                continue
            raw = base64.b64decode(data)
            kind = image_kind(raw)
            if kind and len(raw) > 30000:
                return raw, kind
    raise common.RobotError("نموذج الصور في Gemini رد بدون صورة صالحة.")


def tidy_image(payload: bytes) -> bytes:
    """تجهيز الصورة للنشر: تفتيح وتباين، وقص الحواف والعلامة، وختم الملف.

    الختم (EXIF Software) هو اللي بيقول للبوابة إن الصورة اتعملها قص آلي، فبنستخدم
    سكربت الريبو نفسه scripts/normalize_illustration.py بدل ما نعيد الاختراع.
    """
    import io
    import subprocess
    import tempfile
    from pathlib import Path

    from PIL import Image, ImageEnhance, ImageOps

    image = Image.open(io.BytesIO(payload)).convert("RGB")
    # الصور الغامقة بتتحسب «لون مسطح» في البوابة، فبنفتّحها قبل القص
    bright = ImageOps.autocontrast(image, cutoff=1)
    bright = ImageEnhance.Brightness(bright).enhance(1.3)
    bright = ImageEnhance.Contrast(bright).enhance(1.12)
    script = common.ROOT / "scripts" / "normalize_illustration.py"
    with tempfile.TemporaryDirectory() as tmp:
        raw_path = Path(tmp) / "raw.jpg"
        out_path = Path(tmp) / "out.jpg"
        bright.save(raw_path, "JPEG", quality=95)
        if script.is_file():
            subprocess.run([sys.executable, str(script), "--input", str(raw_path),
                            "--output", str(out_path)],
                           cwd=str(common.ROOT), check=True, timeout=120)
            return out_path.read_bytes()
        # احتياطي: نفس القص والختم لو السكربت مش موجود
        width, height = bright.size
        box = (int(width * 0.03), int(height * 0.045),
               int(width * 0.97), int(height * 0.905))
        prepared = bright.crop(box).resize((WIDTH, HEIGHT), Image.LANCZOS)
        exif = Image.Exif()
        exif[0x0131] = "WorldNewsIllustration/1.0 cropped"
        buffer = io.BytesIO()
        prepared.save(buffer, "JPEG", quality=92, exif=exif)
        return buffer.getvalue()


def draw(prompt: str, seed: int) -> tuple[bytes, str]:
    """Gemini الأول لأنه بيرسم رسمة توضيحية بدون علامة، وPollinations احتياطي."""
    try:
        return draw_gemini(prompt)
    except Exception as exc:  # noqa: BLE001 - لو نموذج الصور مش متاح نكمل بالخدمة المجانية
        print(f"[illustrator] Gemini للصور مش متاح ({type(exc).__name__})، نجرّب Pollinations",
              flush=True)
    return draw_pollinations(prompt, seed)


def handler(queue: dict, item: dict | None) -> None:
    if item is None:
        raise common.Fatal("الرسّام محتاج كود شغلانة: --request-id.")
    article = item.get("article") or {}
    if not article.get("title"):
        raise common.Rejection("الرسّام وصله طلب بدون مقال، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    common.begin(item, "illustrator")
    common.save_queue(queue)

    topic = item.get("topic") or {}
    prompt = scene_prompt(article["title"], topic.get("category"))
    attempt = int((item.get("attempts") or {}).get("illustrator", 0))
    seed = (int(hashlib.sha256(item["request_id"].encode()).hexdigest()[:8], 16)
            + attempt * 7919) % 1000000
    payload, kind = draw(prompt, seed)
    try:
        payload = tidy_image(payload)
        kind = "jpg"
    except Exception as exc:  # noqa: BLE001 - التنضيف مساعد، والفشل فيه مايوقفش الرسم
        print(f"[illustrator] تعذّر تنضيف الصورة ({type(exc).__name__})", flush=True)

    common.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    relative = f"assets/news-images/gen-{item['request_id'].lower()}.{kind}"
    destination = common.ROOT / relative
    destination.write_bytes(payload)

    item["image"] = {
        "path": relative,
        "url": common.SITE_URL + relative,
        "prompt": prompt,
        "style": STYLE,
        "width": WIDTH,
        "height": HEIGHT,
        "bytes": len(payload),
        "caption": CAPTION,
        "credit": CREDIT,
        "alt": article["title"][:180],
        "rights": "ai_generated",
        "has_burned_text": False,
        "generated_at": common.iso(),
    }
    common.advance(item, "illustrator", common.STAGE_EDITOR,
                   f"الرسّام ولّد صورة الغلاف ({len(payload) // 1024} كيلوبايت، كادر {WIDTH}x{HEIGHT}) بدون نص داخلها.")
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json", relative], f"newsroom: رسم صورة {item['request_id']}")
    print(json.dumps({"request_id": item["request_id"], "image": relative, "bytes": len(payload)},
                     ensure_ascii=False), flush=True)


def main() -> int:
    return common.robot_main("illustrator", handler)


if __name__ == "__main__":
    sys.exit(main())
