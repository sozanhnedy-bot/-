"""كاتب: يكتب المقال العربي من نصوص المصادر التي جلبها الرادار.

شرط النشر: مصدران على الأقل مذكوران بالاسم مع رابطهما، وفقرة أصلية واحدة لقراءة
غرفة الأخبار لا تضيف رقمًا ولا واقعة جديدة. لو خرج النص ناقصًا يُرفض هنا ويُسجَّل السبب.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree

from . import common, editor, source_policy, spelling

# أقسام الموقع الخمسة، بالمفرد زي ما هي على المدونة: سياسة · عالم · اقتصاد · رياضة · عرب.
# أي صيغة تانية («العالم»، «العالم العربي»، …) بتعمل ليبل جديد مقطوع عن قسمه.
LABELS = ["سياسة", "عالم", "اقتصاد", "رياضة", "عرب"]
DEFAULT_LABEL = "عالم"
# الليبل بيتحدد من محتوى الخبر، مش من كلمة عابرة في العنوان.
# الحادثة (٢٨ ديسمبر): «مطار دمشق بديل محتمل لرفيق الحريري» اتسجل «اقتصاد» لأن العنوان فيه «مطار»،
# والتصنيف الغلط بيضر تنقّل الموقع وجودة المحتوى.
CATEGORY_LABELS = {
    "politics": "سياسة", "political": "سياسة", "سياسة": "سياسة",
    "arab": "عرب", "arabic": "عرب", "middleeast": "عرب", "عرب": "عرب",
    "world": "عالم", "international": "عالم", "عالم": "عالم",
    "economy": "اقتصاد", "business": "اقتصاد", "اقتصاد": "اقتصاد",
    "sport": "رياضة", "sports": "رياضة", "رياضة": "رياضة",
}
# كلمات سياسية/عسكرية: وجودها في العنوان بيمنع ليبل اقتصاد أو رياضة.
POLITICAL_WORDS = ("مطار", "مطارات", "حدود", "معبر", "قوات", "جيش", "حكومة", "وزير",
                   "سفير", "سفارة", "اشتباك", "اشتباكات", "تصعيد", "قصف", "غارة",
                   "احتجاج", "احتجاجات", "مظاهرة", "مظاهرات", "انتخابات", "الخارجية",
                   "انقلاب", "معارضة", "اعتقال", "سجون", "برلمان")
NON_POLITICAL_LABELS = ("اقتصاد", "رياضة")


def category_label(topic: dict | None) -> str | None:
    """الليبل اللي قسم الطلب بيحدده (arab → عرب …)."""
    key = str((topic or {}).get("category") or "").strip().lower()
    return CATEGORY_LABELS.get(key)


def title_is_political(title: str) -> bool:
    norm = common.normalize_ar(title)
    return any(common.normalize_ar(word) in norm for word in POLITICAL_WORDS)


def label_conflict(title: str, label: str) -> bool:
    """ليبل اقتصادي/رياضي على عنوان سياسي أو عسكري = تصنيف غلط."""
    return str(label) in NON_POLITICAL_LABELS and title_is_political(title)
# الأرضية ٢٥٠ لكل البنود (قرار نهائي ٣٠ ديسمبر): الكاتب بيطلع ١٢٠–٣٣٠ كلمة ومش
# مستقر، والأرضية اللي فوق طاقته بتقفل كل بند. القيمة اللي بنحميها مش الطول —
# المصادر ومنع التكرار والأرقام المتحققة — وكلها لسه شغالة.
# قرار ٢ يناير ٢٠٢٧: رقم واحد لكل الطريق، وقيمته في common.ARTICLE_MIN_WORDS.
# الكاتب والمحرر والبوابة كلهم بيقروا منه. قبل كده كل واحد كان بياخد رقم مختلف،
# فالمقال كان بيتكتب مرتين (0008 نموذج).
# قرار ٢ يناير ٢٠٢٧ (الحصة): الفحص بيتنادى على المقالات القصيرة بس. كان ٤٠٠،
# فكل مقال ٣٦٠–٤٠٠ كان بيحرق نداء على فحص مش محتاجه. الأرضية ٣٣٠، فالفجوة
# الحقيقية اللي تستاهل فحص هي تحت ٣٦٠.
DENSITY_CHECK_UNDER = 360
MIN_WORDS = common.ARTICLE_MIN_WORDS
MAX_WORDS = 1000
# الخبر الرفيع حدّه ٤٠٠ كلمة: قرار ٣٠ ديسمبر. البند اللي مصادره أقل من ٣ بيتضخّم بكلام
# مكرر عشان يوصل ٤٥٠ (NR-20261230-0015: ٢٧٤ → أقسام مكررة → ٤٤١ كلمة)، والكلام
# المكرر أسوأ من مقال أقصر. الأخبار اللي عليها ٣ مصادر أو أكتر تفضل على ٤٥٠.
THIN_SOURCES_FLOOR = MIN_WORDS   # اسم قديم، والرقم من common.ARTICLE_MIN_WORDS
THIN_SOURCES_COUNT = 3


THIN_MATERIAL_WORDS = 900   # مادة أقل من كده = خبر رفيع
THIN_MATERIAL_FLOOR = MIN_WORDS   # الخبر الرفيع ليه نفس الأرضية، مفيش أرضية تانية


def min_article_words(topic: dict | None = None) -> int:
    """الحد الأدنى لطول المقال من الثابت المشترك، لكل بند مهما كانت المادة.

    كان فيه أرضيتين: ٢٥٠ للمادة الغزيرة و٢٠٠ للرفيعة. النتيجة إن البند يعدّي الكاتب
    والمحرر ويقع بعدين على البوابة الحقيقية ٤٥٠ — يعني يتكتب مرتين. الرقم بقى واحد،
    والوسيط `topic` سايبناه عشان النداءات القديمة ما تتغيرش.
    """
    return MIN_WORDS
# سقف نسبة المادة: المقال مايقلّش عن ٢٥٪ من كلمة مادة المصادر. المقاس على مقالات
# ٢٩ ديسمبر: ٣٤٣–٥١٩ كلمة من ٥٧٧–٣٢٨٨ كلمة مادة، يعني ١٤–٦٤٪. النسبة دي بتمنع
# إن مادة ٢٥٠٠ كلمة تطلع منها ٣٥٦ كلمة وتنشر كخبر رقيق.
MIN_MATERIAL_RATIO = 0.25
# سقف المطلوب من النسبة: من غير سقف، مادة ٢٢٨٧ كلمة كانت بتطلب ٥٧١ كلمة، والرقم
# بيكبر مع طول المصدر — وده مقلوب (٣٠ ديسمبر: NR-20261230-0002). الحد المطلوب
# = min(٥٥٠، max(٤٥٠، ٢٥٪ من المادة)): النسبة تمنع الرقة، ومابتفرضش طول متزايد.
MAX_MATERIAL_WORDS = 550
# أقل مادة خام (كلمات نصوص المصادر بعد الجلب) تسمح بالكتابة. رقم واحد في مكان
# واحد (قرار ٢ يناير ٢٠٢٧): العتبة دي بتقرا من أرضية المقال نفسها، مش رقم مكتوب بإيده.
# كانت ٤٥٠ ثابتة، فبعد ما الأرضية نزلت ٣٣٠ فضلت هي على ٤٥٠ ورمت بند مادته ٢٣٤ كلمة
# (0023) على حد مش موجود في أي مكان تاني. المقاس الأصلي على آخر ١٦ بند: أقل بند كان
# ٥٧٧ كلمة، فالعتبة دي مايمسّش أي بند حقيقي.
# أرضية مادة المصادر (قرار ٢ يناير ٢٠٢٧): رقم تاني غير أرضية المقال، ومكانه هنا
# لوحده. كانت ٤٥٠ مكتوبة بإيد، وبعدين اتوحّدت على أرضية المقال (٣٣٠) — وده كان غلط:
# بند بمصدر واحد حقيقي ٢٥٠ كلمة مادة كان بيترمى وهو ينفع يتكتب. ٢٢٠ هي الأرضية.
MIN_SOURCE_WORDS = 220
# مصدر واحد مقروء (البند متسجّل single_source من الرادار): الحد ١٥٠٠ حرف بدل ٤٥٠ كلمة،
# لأن ١٣ دومين محجوب و٨ من ١٢ ترند مش في خلاصاتنا — قاعدة المصدرين كانت هتسكت المدونة.
SINGLE_SOURCE_MIN_CHARS = 1500
# قرار ٣١ ديسمبر: مصدر رسمي واحد (جهة حكومية، نادي، شركة، بيان) + تفاصيل قابلة
# للتحقق (رقم/تاريخ/اسم) كفاية للكتابة، والحد بيقل لأنه مصدر أول مش منقول.
OFFICIAL_SOURCE_HOSTS = (
    "gov.eg", ".gov", "alahlyegypt.com", "zamalek.sc", "eafa.com.eg", "fifa.com",
    "cafonline.com", "presidency.eg", "cabinet.gov.eg", "youm7.com/portal",
    "nrea.gov.eg", "suezcanal.gov.eg", "cbe.org.eg", "egx.com.eg",
)
OFFICIAL_SOURCE_MIN_CHARS = 800
# حارس الحشو: الحشو مش بيجيب معلومة جديدة، بيعيد نفس الجملة بصياغة قريبة أو بيلف
# حوالين العنوان. المقاس على آخر ١٢ مقال منشور: نسبة الخماسيات المكررة ٠–٢٪،
# وصفر جمل بتعيد العنوان — فالحدود دي مابتلمسش أي مقال حقيقي.
# أسماء الشهور العربية: علامة إن الجملة فيها تاريخ، فالأرقام فيها تفضل عربي (٣٠ ديسمبر).
AR_MONTHS = (
    "يناير", "فبراير", "مارس", "أبريل", "ابريل", "مايو", "يونيو", "يونيه", "يوليو",
    "يوليه", "أغسطس", "اغسطس", "سبتمبر", "أكتوبر", "اكتوبر", "نوفمبر", "ديسمبر",
    "كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول",
    "تشرين الأول", "تشرين الثاني", "كانون الأول",
)
MAX_REPEAT_RATIO = 0.10
MAX_HEADLINE_ECHO = 0.25
# سقف جولات التصحيح الذاتي للتشابه جوه محاولة الكاتب الواحدة. الهدف إن الشغلانة
# تنزل من أول محاولة، مش بعد ما المحرر يرفضها تلات مرات ويرجّعها.
MAX_SIMILARITY_REPAIRS = 3
# أقل عدد حقائق تسمح بالكتابة من ورقة الحقائق؛ أقل من كده نرجع لنصوص المصادر.
# ١٢ حقيقة حد أدنى للورقة: الورقة الرقيقة (٩–١٠ حقائق زي بنود ٣٠ ديسمبر) بتترمي
# بدري ونكتب من نص المصادر مباشرة، بدل ما نكتب منها مقالة قصيرة ونفضل نحاول نطوّلها.
MIN_FACTS = 12
ORIGINAL_HEADING = "قراءة غرفة الأخبار"
# الهيكل الإلزامي: أي مقال من غير الأقسام دي مايخرجش للنشر.
# «قراءة غرفة الأخبار» مش منه (٣٠ ديسمبر): قسم تحليلي بلا معلومة، واتشال من الخطة.
REQUIRED_HEADINGS = ("الحقائق", "الخلفية", "اللي بعده")
DISCLOSURE = (
    "هذا تقرير أعدّته غرفة الأخبار الآلية اعتمادًا على ما نشرته المصادر المذكورة أعلاه، "
    "ولم تُضف إليه معلومة من خارجها. الصياغة عربية، وكل مصدر مذكور بالاسم مع رابطه."
)

SYSTEM = (
    "أنت كاتب أخبار عربي محترف في غرفة أخبار رقمية. تكتب بالعربية الفصحى الحديثة، "
    "بأسلوب خبري مباشر، وتلتزم حرفيًا بالمعلومات الموجودة في نصوص المصادر التي تُعطى لك. "
    "ممنوع اختراع رقم أو اسم أو اقتباس أو تاريخ غير موجود في النصوص. "
    "تجيب بـ JSON فقط دون أي شرح قبله أو بعده."
)

PROMPT = """اكتب تقريرًا خبريًا عربيًا من ورقة الحقائق المرفقة (حقائق الخبر).

قواعد ملزمة:
1. لا تكتب أي رقم أو اسم أو اقتباس أو تاريخ غير موجود في ورقة الحقائق أو نصوص المصادر.
2. المصدر مصدر للحقائق فقط، مش للنص. اكتب كل جملة بصياغتك أنت من الأول.
2أ. ممنوع نسخ جملة من المصدر، وممنوع إعادة صياغة قريبة (نفس الكلمات بنفس الترتيب).
2ب. ممنوع تاخد ٦ كلمات متتالية زي ما هي من نص المصدر. لو لقيت في جملتك ٦ كلمات ورا
   بعض موجودة في المصدر، اكتب الجملة من الأول بتركيب تاني.
2ب-1. ابنِ كل فقرة بترتيب مختلف عن ترتيب المصدر: ابدأ بالنتيجة أو بأهم رقم، مش بنفس
   تسلسل المصدر. وممنوع تنقل تركيب الجملة (نفس البداية ونفس ترتيب الأجزاء) بكلمات مترادفة:
   ده مش إعادة صياغة، ده نفس الجملة بلبس تاني.
2ب-2. لو المصدر فيه قائمة أسماء أو أرقام أو محطات، حوّلها لجمل من تأليفك أو سطر واحد
   مختصر بأسلوبك، مش نسخة من القائمة.
2ب-3. قبل ما تسلّم، راجع كل جملة لوحدها: لو حسّيت إنها ممكن تكون في المصدر بنفس الترتيب،
   أعد كتابتها بتركيب مختلف قبل التسليم.
2ج. أي اقتباس حرفي بين علامتي «» ومعه اسم المصدر في نفس الجملة، وبحد أقصى سطر واحد قصير.
   ولو مش عارف مين صاحب الكلام، ما تحطوش بين علامتي تنصيص خالص — اكتبه كلام غير
   مباشر («وذكر أن…»، «وأشار إلى أن…»). الاقتباس من غير صاحبه بيضيّع الخبر كله.
2د. ممنوع تحط رابط (http أو www) جوه علامتي «» أو في وسط النص؛ الروابط مكانها سطر المصدر بس.
2هـ. التواريخ والأيام تفضل عربي زي المصدر («الإثنين الثامن من ديسمبر»)، وممنوع تخلط
   كلام عربي برقم لاتيني في نفس التركيب («الثامن و20»). الأرقام العادية زي ما هي في
   ورقة الحقائق.
3. الهيكل إلزامي بهذا الترتيب:
   - مقدمة: ٣ إلى ٤ جمل من غير عنوان، تقول إيه اللي حصل ومين ومتى.
   - <h2 dir="rtl">الحقائق</h2> ثم ٥ إلى ٧ فقرات فيها الأرقام والأسماء والتفاصيل.
   - <h2 dir="rtl">الخلفية</h2> ثم ١ إلى ٢ فقرة عن السياق اللي جاي منه الخبر.
   - <h2 dir="rtl">اللي بعده</h2> ثم ١ إلى ٢ فقرة عن المتوقع والمواعيد الجاية المذكورة في المصادر.
3ب. عدد الفقرات فوق مربوط بالطول المطلوب في البند ٤: المقال اللي بيطلع أقل من الحد
   ناقص فقرات، مش ناقص كلام. قبل ما تسلّم، عُدّ كلماتك؛ لو أقل من الحد، وسّع قسم
   «الحقائق» بفقرات زيادة من ورقة الحقائق والمتن (تفصيلة في كل فقرة) لحد ما توصل.
   ممنوع تعوّض النقص بجملة عامة أو إعادة صياغة فقرة سابقة.
3أ. كل فقرة لازم تحمل رقم أو اسم أو تاريخ أو حدث من ورقة الحقائق. ممنوع فقرة تحليل
   عام أو توقّع أو «الأسواق تترقب». لو مش عندك معلومة جديدة للفقرة، متكتبهاش — المقال
   الأقصر بمعلومة أنضف من الأطول بكلام.
4. الطول ٣٥٠ كلمة على الأقل (الحد الأقصى ٩٠٠). لو المصادر مش فيها حقائق كافية توصل
   للطول ده، متحاولش تحشي كلام: أعد JSON فيه {{"insufficient": true, "reason": "سبب
   مختصر"}} وبس، وساعتها المشرف هيوقف الشغلانة بدل ما ينشر مقال ضعيف.
5. لا تذكر أنك ذكاء اصطناعي، ولا تكتب ملاحظات للقارئ.
6. اختر label واحدًا فقط من هذه القائمة: {labels}. اختاره من محتوى الخبر مش من
   كلمة عابرة: خبر سياسي أو عسكري (مطار، حدود، قوات، حكومة، اشتباك، تصعيد،
   سفير، وزير خارجية…) مينفعش ياخد «اقتصاد» أو «رياضة» حتى لو فيه كلمة زي
   «مطار» أو رقم مالي. السياسي/العسكري = سياسة أو عرب أو عالم.
7. لو الطول كافي، أعد JSON بالمفاتيح التالية حصرًا:
   title (نص)، labels (قائمة بعنصر واحد من القائمة أعلاه)، html (فقرات HTML بصيغة
   <p dir="rtl"> و<h2 dir="rtl">)، text (نفس النص بدون وسوم)، sources (قائمة كائنات
   فيها name و url لكل مصدر استخدمته)، keywords_en (٣ إلى ٥ كلمات إنجليزي للموضوع:
   الشخص والمكان والحدث — «Saudi Arabia»، «Riyadh»، «Houthi missile» — مش ترجمة
   حرفية للعنوان ومش كلمة عامة زي «news»).

{editor_note}
{sources}
"""

# الكاتب بيستهدف نطاق فوق الحد، مش الحد نفسه: لما البرومبت بيطلب الحد بالظبط
# الردود بتيجي تحته (٣٠ ديسمبر: NR-20261230-0001 طلع ٣٥٧ ثم ٤١١ كلمة مقابل حد
# ٤٥٠ وعنده ١٤١٧ كلمة مادة). النطاق ٥١٧–٦٥٢ بيدّي هامش ١٥٪–٤٥٪ فوق الحد.
# النطاق المطلوب في البرومبت: ٤٥٠–٦٠٠ (قرار ٢ يناير ٢٠٢٧). السقف ٦٠٠ مش ١.٤٥×٤٥٠
# = ٦٥٢: الفرق مش كبير، والرقم المدوّر أسهل في المراجعة والقبول.
MIN_TARGET_WORDS = MIN_WORDS
MAX_TARGET_WORDS = 600
# الحدود بتتكتب في البرومبت من الثوابت نفسها: كان النص بيقول ٣٥٠ والكود
# بيرفض تحت ٣٠٠، فالكاتب كان بيستهدف رقم والمحرر بيحاسب برقم تاني.
PROMPT = (PROMPT.replace(
    "الطول ٣٥٠ كلمة على الأقل (الحد الأقصى ٩٠٠)",
    f"الطول بين {MIN_TARGET_WORDS} و{MAX_TARGET_WORDS} كلمة "
    f"(مايقلّش عن {MIN_WORDS} ومايزيدش عن {MAX_WORDS})"))

# المرحلة الأولى: تفكيك المصادر لحقائق جافة. المرحلة التانية بتكتب من الحقائق دي بس،
# فمفيش نص مصدر قدام الكاتب وقت الكتابة ينقله (وده اللي كان بيرجّع تشابه ٢٣٪ و٤١٪).
FACTS_PROMPT = """استخرج من نصوص المصادر دي «ورقة حقائق» جافة عن الخبر.

قواعد:
1. استخرج من ١٥ إلى ٢٥ حقيقة. الورقة القصيرة مش مفيدة: الكاتب بيكتب منها ومن غير
   حقائق كفاية المقال بيطلع قصير. كل حقيقة في سطر قائم بذاته (١٠ إلى ٢٥ كلمة)، من
   غير مقدمة ولا تعليق ولا صياغة صحفية، ومن غير نقل تركيب جملة المصدر.
   وكل حقيقة لازم تشيل تفصيلة إضافية: رقم، أو سياق (امتى/فين/ليه)، أو سبب — مش
   عنوان زي «ارتفاع الأسعار» وبس.
2. الأرقام تُكتب بصيغتها في المصدر بالظبط (زي 47.85 جنيه)، ومن غير تقريب.
3. كل اسم شخص أو جهة أو مكان ورد في المصادر يتسجل كحقيقة لوحده.
4. الاقتباسات الحرفية (لو لزمت) في قائمة منفصلة ومعها صاحبها واسم المصدر، وبحد أقصى
   سطر واحد قصير لكل اقتباس.
5. ممنوع تضيف حقيقة مش موجودة في النصوص، وممنوع تخمّن رقمًا ناقص.
6. غطّي كل المصادر. لو النصوص مفيهاش حقائق كافية لخبر كامل، أعد
   {{"insufficient": true, "reason": "سبب مختصر"}} وبس.
7. أعد JSON بالمفاتيح دي حصرًا: facts (قائمة نصوص)، quotes (قائمة كائنات فيها text
   و source)، names (قائمة نصوص)، numbers (قائمة نصوص).

المصادر:
{sources}
"""

REPAIR_PROMPT = """الجمل دي من مقالنا قريبة أوي من صياغة المصدر، ولازم تتكتب من جديد.

{flagged}

أعد كتابة المقال كله بنفس العنوان ونفس الأقسام الخمسة بالترتيب، وبس غيّر الجمل دي
بتركيب مختلف تمامًا: ابدأ من كلمة مختلفة، غيّر ترتيب أجزاء الجملة، استخدم فعل وبناء
مختلفين. ممنوع تحافظ على ٥ كلمات متتالية من الجملة القديمة أو من صياغة المصدر.
حافظ على نفس الحقائق والأرقام والأسماء زي ما هي بالظبط، وممنوع تضيف رقم أو اسم جديد.

أعد JSON بالمفاتيح: title، labels، html، text، sources — زي المرة الأولى بالظبط.

المقال الحالي:
{html}
"""

def host_of(url: str) -> str:
    return urllib.parse.urlparse(str(url or "")).netloc.lower()


# الموديل بيرجّع أحيانًا المقال كنص/markdown بدل JSON، والشغلانة كانت بتقف بسبب كده.
# المسار: JSON صالح، وإلا إعادة الطلب بصيغة أضيق، وإلا استخراج الحقول من النص.
JSON_ONLY_NOTE = (
    "\n\nأعد الإرسال الآن: كائن JSON واحد صالح فقط، يبدأ بـ { وينتهي بـ }، وبس. "
    "ممنوع أي كلمة قبله أو بعده، وممنوع علامات ```، وممنوع فاصلة زايدة قبل } أو ]، "
    "واستخدم «» بدل علامات التنصيص المزدوجة جوّا النصوص."
)
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")
BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.+)$")
URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"'»]+", re.I)
TAG_LINE_RE = re.compile(r"^<(p|h2|h3|h4|div|ul|ol|li|figure|figcaption|blockquote)\b", re.I)


def facts_from_text(text: str) -> dict | None:
    """ورقة حقائق من رد نصي: كل سطر نقطة = حقيقة."""
    facts = []
    for line in str(text or "").splitlines():
        match = BULLET_RE.match(line.strip())
        if match:
            fact = " ".join(match.group(1).split())
            if len(fact) >= 8:
                facts.append(fact)
    if len(facts) < MIN_FACTS:
        return None
    return {"facts": facts, "salvaged": True}


def payload_from_text(text: str) -> dict | None:
    """يستخرج حقول المقال من رد نصي/markdown بدل ما الشغلانة ترمى بسبب فاصلة."""
    raw = str(text or "").strip()
    if not raw:
        return None
    raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw).strip()
    title = ""
    blocks: list[str] = []
    paragraph: list[str] = []

    def flush() -> None:
        nonlocal paragraph
        joined = " ".join(part.strip() for part in paragraph if part.strip())
        if joined:
            blocks.append(f'<p dir="rtl">{joined}</p>')
        paragraph = []

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        if TAG_LINE_RE.match(stripped):
            flush()
            blocks.append(stripped)
            continue
        heading = HEADING_RE.match(stripped)
        if heading:
            flush()
            label = " ".join(heading.group(2).strip().strip("*_#").split())
            if not title and len(heading.group(1)) == 1:
                title = label
            else:
                blocks.append(f'<h2 dir="rtl">{label}</h2>')
            continue
        if stripped.startswith("|") or re.match(r"^-{3,}$", stripped):
            continue
        paragraph.append(stripped)
    flush()

    if len([block for block in blocks if block.startswith("<p")]) < 2:
        return None
    if not title:
        # عنوان مش موجود: أول جملة من أول فقرة بتصلح كعنوان خبري.
        first = common.strip_tags(blocks[0])
        title = re.split(r"[.؟!]", first)[0].strip()[:150]
    urls = []
    for url in URL_IN_TEXT_RE.findall(raw):
        if url not in urls:
            urls.append(url)
    return {"title": title, "html": "\n".join(blocks), "text": common.strip_tags("\n".join(blocks)),
            "labels": [], "sources": [{"name": "", "url": url} for url in urls],
            "salvaged": True}


EXTEND_PROMPT = """المقال اللي تحت قصير: {have} كلمة والمطلوب {required} كلمة.

وسّعه في محاولة واحدة، بالقواعد دي:
1. ممنوع أي معلومة جديدة من برّه المادة المرفقة. كل إضافة لازم تكون من حقائق موجودة فيها.
2. ممنوع الحشو والتكرار وإعادة الصياغة: كل فقرة جديدة بمعلومة جديدة — خلفية، سياق،
   تفاصيل من المصادر، أو ما يعنيه الخبر في الأيام الجاية.
2أ. كل فقرة لازم تحمل رقم أو اسم أو تاريخ أو حدث من المادة. ممنوع فقرة تحليل عام أو
   توقّع. لو مش عندك معلومة جديدة، متكتبهاش.
3. حافظ على العنوان زي ما هو، وعلى أي اقتباس موجود بعلاماته واسم صاحبه.
4. الهيكل زي ما هو: مقدمة، ثم <h2 dir="rtl">الحقائق</h2>، ثم
   <h2 dir="rtl">الخلفية</h2>، ثم <h2 dir="rtl">اللي بعده</h2>.
5. أعد JSON بالمفاتيح: title, labels, html, text, sources, keywords_en.

المقال الحالي:
{current}

المادة (حقائق المصادر):
{material}
"""


def extend_article_once(client, model: str, article: dict | None, material: str, required: int,
                        queue: dict, item: dict, *, topic: dict | None = None,
                        min_headings=None) -> dict | None:
    """محاولة تمديد واحدة صريحة قبل ما البند يرجع للكاتب (قرار ٢ يناير ٢٠٢٧).

    الحادثة: الكاتب بيطلع ٣٢٠–٤٠٦ كلمة، والأرضية ٤٥٠، فالبند كان بيتقفل على أول قياس.
    القرار: محاولة تمديد واحدة من **نفس مادة المصادر** (مش كلام من برّه)، وبعدها لو
    لسه أقصر يتقفل. المحاولة بتتسجل على البند فما تتكررش مع كل إعادة.
    """
    if item.get("extension_tried"):
        return None
    current = str((article or {}).get("html") or "").strip()
    have = int((article or {}).get("word_count") or 0) or common.word_count(
        common.strip_tags(current))
    if not current:
        return None
    # التمديد لما المقال يطلع أقل من أرضية المقال فعلاً (قرار ٢ يناير ٢٠٢٧): كان
    # بيشتغل على أي مطلب أعلى من الأرضية، فبند ٣٤٠ كلمة عدّى الأرضية وكان برضه
    # بيحرق نداء تمديد — ٦ محاولات تمديد في ١٠٦ دقيقة، كل واحدة نداء كامل.
    if have >= common.ARTICLE_MIN_WORDS:
        return None
    item["extension_tried"] = True
    prompt = EXTEND_PROMPT.format(have=have, required=required, current=current,
                                  material=str(material or "")[:DEEP_SOURCE_CHARS])
    common.log_run(queue, "writer", "extend_try",
                   f"محاولة تمديد واحدة: {have} كلمة والمطلوب {required}.", item["request_id"])
    common.save_queue(queue)
    try:
        payload = call_model_json(client, model, prompt, temperature=0.4, max_tokens=6000,
                                  queue=queue, item=item, label="التمديد")
    except Exception as exc:  # noqa: BLE001 - فشل التمديد مش فشل الشغلانة
        print(f"[writer] التمديد ما نفعش ({type(exc).__name__}) — البند يرجع زي ما هو", flush=True)
        return None
    if isinstance(payload, dict) and payload.get("insufficient"):
        return None
    try:
        extended = validate(payload, topic, min_headings)
    except common.RobotError:
        # قرار ٢ يناير ٢٠٢٧: التمديد ممكن يصلّح أقسام ناقصة أو عنوان، فمش بنرمي الناتج
        # لمجرد إن الفحص رفضه. بنرجّع النص الأطول والمسار الرئيسي يتحقق منه تاني.
        html = str((payload or {}).get("html") or "") if isinstance(payload, dict) else ""
        words = common.word_count(common.strip_tags(html))
        if html and words > have:
            common.log_run(queue, "writer", "extend_recheck",
                           f"التمديد طلّع {words} كلمة (كان {have}) — إعادة تحقق بدل رفض.",
                           item["request_id"])
            common.save_queue(queue)
            return {"html": html, "text": common.strip_tags(html), "word_count": words,
                    "title": str((article or {}).get("title") or "")}
        return None
    if extended["word_count"] >= required:
        common.log_run(queue, "writer", "extended",
                       f"التمديد وصل {extended['word_count']} كلمة (كان {have}).",
                       item["request_id"])
        common.save_queue(queue)
        return extended
    common.log_run(queue, "writer", "extend_short",
                   f"التمديد وصل {extended['word_count']} كلمة ولسه أقل من {required}.",
                   item["request_id"])
    common.save_queue(queue)
    return None


def ensure_floor(payload: dict | None, article: dict | None, required: int, *,
                 client, model: str, material: str, queue: dict, item: dict,
                 topic: dict | None = None, min_headings=None,
                 error: Exception | None = None) -> tuple[dict | None, Exception | None]:
    """القاعدة المكتوبة (قرار ٢ يناير ٢٠٢٧): أي مقال تحت الأرضية يعدّي على التمديد قبل
    أي رفض تاني.

    الأقسام الناقصة والعناوين مش سبب لرمي مقال قصير — التمديد ممكن يصلّحهم كمان.
    قبل كده كان أي رفض غير «أقل من الحد» بيطلع `raise` فورًا، والتمديد عمره ما اتندى
    في الحالة دي (ده اللي خلّى بنود كتير تتقفل على الطول الليلة).

    بيرجّع (المقال، الخطأ): لو التمديد نجح بيرجّع مقال متحقق منه وخطأ None.
    """
    payload = payload or {}
    words = int((article or {}).get("word_count") or common.word_count(
        common.strip_tags(str(payload.get("html") or "")) or str(payload.get("text") or "")))
    if article is not None and words >= required:
        return article, error
    seed = article or {"html": str(payload.get("html") or ""), "word_count": words}
    extended = extend_article_once(client, model, seed, material, required, queue, item,
                                   topic=topic, min_headings=min_headings)
    if extended is None:
        return article, error
    merged = dict(payload)
    merged["html"] = extended.get("html") or merged.get("html")
    merged["text"] = extended.get("text") or merged.get("text")
    try:
        return validate(merged, topic, min_headings), None
    except common.RobotError as exc:
        return None, exc


def call_model_json(client, model: str, prompt: str, *, temperature: float, max_tokens: int,
                    queue: dict | None = None, item: dict | None = None, label: str = "",
                    facts: bool = False) -> dict:
    """نداء الموديل مع مسار إنقاذ: JSON صالح، وإلا إعادة بصيغة أضيق، وإلا استخراج من النص."""
    request_id = str((item or {}).get("request_id") or "") or None

    def note(status: str, message: str) -> None:
        if queue is not None:
            common.log_run(queue, "writer", status, message, request_id)

    raw = common.ai_text(client, model, SYSTEM, prompt, temperature=temperature,
                         max_tokens=max_tokens, json_object=True, queue=queue,
                         request_id=request_id, label=label or "الرد")
    try:
        return common.json_from_model(raw)
    except common.RobotError as exc:
        error = exc
        print(f"[writer] {label or 'ردّ'} مش JSON صالح ({exc}) — إعادة بصيغة أضيق", flush=True)
        note("json_retry", f"{label or 'ردّ الموديل'} مش JSON صالح، إعادة الطلب بصيغة JSON أضيق.")
    # الإعادة برضه بوضع JSON (قرار ٢ يناير ٢٠٢٧): كان بيتبعت من غير response_format،
    # فإعادة الطلب اللي المفروض تنقذ الموقف كانت بترجع نص عادي وترجع لنفس المشكلة.
    raw2 = common.ai_text(client, model, SYSTEM, prompt + JSON_ONLY_NOTE,
                          temperature=temperature, max_tokens=max_tokens, json_object=True,
                          queue=queue, request_id=request_id, label=(label or "الرد") + " (إعادة)")
    try:
        return common.json_from_model(raw2)
    except common.RobotError:
        pass
    for candidate in (raw2, raw):
        salvaged = facts_from_text(candidate) if facts else payload_from_text(candidate)
        if salvaged:
            print(f"[writer] {label or 'الرد'} مش JSON — استخرجت الحقول من النص العادي", flush=True)
            note("json_salvaged", f"{label or 'ردّ الموديل'} مش JSON بعد محاولتين، فاستخرجنا الحقول "
                                   "من النص العادي بدل رمي الشغلانة.")
            return salvaged
    raise error


def blocked_hosts() -> set[str]:
    """الدومينات المحجوبة من data/news_sources.json (قرار مسجّل بتاريخه)."""
    try:
        data = json.loads((common.ROOT / "data" / "news_sources.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - القائمة مساعدة
        return set()
    return {str((entry or {}).get("domain") or "").strip().lower()
            for entry in (data.get("blocked_domains") or []) if (entry or {}).get("domain")}


DEEP_SOURCE_CHARS = 9000    # سقف أعمق لما مادة المصدر تقل (قرار ٣١ ديسمبر)


def fetch_source_text(source: dict) -> tuple[str, dict]:
    url = str(source.get("url") or "")
    # دومين محجوب بقرار (403 من عنوان داتا سنتر): مش بنضيّع ٥٠ ثانية على محاولتين
    # فاشلتين، وبنمشي على الملخص اللي الرادار عنده. القياس: ٣٠ ديسمبر، ١٣ دومين.
    host = host_of(url)
    if host in blocked_hosts():
        summary = str(source.get("summary") or "").strip()
        print(f"[writer] {host} محجوب بقرار — بنكتب من الملخص", flush=True)
        return summary[:5000], {"url": url, "plain": 0, "browser": None,
                                "final": min(len(summary), 5000), "blocked": True}
    try:
        payload = common.http_get(url, timeout=25)
        markup = payload.decode("utf-8", "replace")
        text = common.article_text(markup, 5000)
    except Exception as exc:  # noqa: BLE001 - الفشل هنا ليس فشلًا: نكمل بملخص الخلاصة
        print(f"[writer] تعذّر جلب {url}: {type(exc).__name__}", flush=True)
        text = ""
    plain_len = len(text)
    browser_len = None
    if len(text) < common.THIN_SOURCE_CHARS:
        # أغلب الحجب بوت أو جافاسكريبت: محاولة تانية من متصفح حقيقي قبل ما نحكم.
        print(f"[writer] نص {url} رجع {len(text)} حرف — محاولة تانية من متصفح", flush=True)
        rendered = common.fetch_rendered(url)
        browser_len = len(rendered)
        print(f"[writer] المتصفح رجّع {browser_len} حرف من {url}", flush=True)
        if len(rendered) > len(text):
            text = rendered
    if len(text) < common.THIN_SOURCE_CHARS:
        # قرار ٣١ ديسمبر: مادة أقل من الحد → محاولة أعمق من نفس المصدر (مش مصدر
        # تاني): متن مستخرج من HTML المتصفح بسقف أعلى، قبل ما نلجأ للملخص.
        markup = common.fetch_rendered_html(url)
        deeper = common.article_text(markup, DEEP_SOURCE_CHARS) if markup else ""
        print(f"[writer] محاولة أعمق من نفس المصدر رجّعت {len(deeper)} حرف من {url}", flush=True)
        if len(deeper) > len(text):
            text = deeper
    summary = str(source.get("summary") or "").strip()
    if len(text) < common.THIN_SOURCE_CHARS and summary:
        # الملخص بيكمّل السياق بس؛ مش بديل عن قراءة المصدر وبيتسجل في سجل المصادر.
        text = (summary + "\n" + text).strip()
    return text[:5000], {"url": url, "plain": plain_len, "browser": browser_len,
                         "final": min(len(text), 5000)}


# مصدر نصه أقل من كده مش مصدر (قرار ٢ يناير ٢٠٢٧): صفحة محجوبة أو ملخص سطرين.
# كان بيتحسب مصدر وياخد مكان في العد، فالبند يبان «مصدرين» وهو مصدر واحد ونص.
SOURCE_MIN_USABLE_CHARS = 100


def drop_banned_sources(queue: dict, item: dict, sources: list[dict]) -> list[dict]:
    """يشيل أي مصدر من قايمة الممنوع قبل ما البند يتبني (قرار ٢ يناير ٢٠٢٧).

    الحادثة: ٧ بنود منشورة اتبنت على RT عربية، وتلاتة منهم RT كانت أغلب المادة
    (0027 و0043 و0004). القايمة كانت بتتفرض في بوابة النشر بعد ما المقال يتكتب —
    وده متأخر: المقال بيكون مبني عليها خلاص. الفرض هنا حتمي وقبل الكتابة.
    """
    banned = source_policy.BANNED_PRIMARY
    kept, dropped = [], []
    for source in sources or []:
        host = host_of(str((source or {}).get("url") or ""))
        key = source_policy.domain_key(host) or host
        hit = key if key in banned else next(
            (domain for domain in banned if domain and domain in host), "")
        if hit:
            dropped.append((str(source.get("name") or host), hit))
        else:
            kept.append(source)
    if not dropped:
        return list(sources or [])
    topic = dict(item.get("topic") or {})
    topic["sources"] = kept
    item["topic"] = topic
    listed = "، ".join(f"{name} ({domain})" for name, domain in dropped)
    common.log_run(queue, "writer", "banned_source_dropped",
                   f"مصادر من قايمة الممنوع اتشالت قبل بناء البند: {listed}. "
                   f"فضل {len(kept)} مصدر مسموح.", item["request_id"])
    common.save_queue(queue)
    print(f"[writer] مصادر ممنوعة اتشالت: {listed}", flush=True)
    return kept


def record_sources(queue: dict, item: dict, sources: list[dict]) -> None:
    """يسجّل دومينات المصادر وأطوال نصوصها على البند (قرار ٢ يناير ٢٠٢٧).

    من غير السجل ده، أي فحص لاحق لمصادر بند منشور لازم يفتح البوستات بإيده.
    """
    record = [{"name": str(source.get("name") or ""),
               "domain": source_policy.domain_key(host_of(str(source.get("url") or ""))),
               "words": len(str(source.get("text") or "").split())}
              for source in sources or []]
    item["sources_record"] = record
    common.save_queue(queue)


def build_sources_block(sources: list[dict], request_id: str = "") -> tuple[str, list[str]]:
    blocks = []
    record = []
    infos: list[dict] = []
    for index, source in enumerate(sources, start=1):
        body, info = fetch_source_text(source)
        infos.append(info)
        if not body:
            continue
        if len(body) < SOURCE_MIN_USABLE_CHARS:
            continue
        blocks.append(f"[المصدر {index}] الاسم: {source['name']}\nالرابط: {source['url']}\nالنص:\n{body}")
        record.append({"name": source["name"], "url": source["url"], "text": body})
    if request_id and record:
        # نصوص المصادر تُحفظ عشان المحرر يقدر يقيس التشابه بعد الكتابة، ويبقى فيه سجل
        # لما قرأه الكاتب بالظبط. الملف بيتدفع مع الطابور.
        common.SOURCES_DIR.mkdir(parents=True, exist_ok=True)
        path = common.SOURCES_DIR / f"{request_id}.json"
        path.write_text(json.dumps({"request_id": request_id, "fetched_at": common.iso(),
                                    "sources": record}, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    fetched = {host_of(s["url"]) for s in sources}
    read = {host_of(s["url"]) for s in record}
    thin = [host_of(s["url"]) for s in record if len(s.get("text") or "") < common.THIN_SOURCE_CHARS]
    # اللي اترمي عشان نصه أقل من ١٠٠ حرف بيتسجل برضه: مش «مصدر» في العد.
    thin += [host for host in fetched - read if host not in thin]
    return "\n\n".join(blocks), thin, infos


def clean_html(markup: str) -> str:
    text = str(markup or "").strip()
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", text)
    text = re.sub(r"(?i)<p(?!\s)", '<p dir="rtl"', text)
    text = re.sub(r"(?i)<h2(?!\s)", '<h2 dir="rtl"', text)
    if not re.search(r"(?i)<p", text):
        paragraphs = [chunk.strip() for chunk in re.split(r"\n{2,}", text) if chunk.strip()]
        text = "\n".join(f'<p dir="rtl">{chunk}</p>' for chunk in paragraphs)
    return common.normalize_direction(text)


def repeat_ratio(text: str, size: int = 5) -> float:
    """نسبة الخماسيات المكررة: الحشو بيعيد نفس الكلام بصياغة قريبة."""
    tokens = [re.sub(r"[^\w\u0600-\u06FF]", "", common.normalize_ar(token))
              for token in str(text or "").split()]
    tokens = [token for token in tokens if token]
    if len(tokens) < size * 4:
        return 0.0
    grams = [" ".join(tokens[index:index + size]) for index in range(len(tokens) - size + 1)]
    return 1 - len(set(grams)) / len(grams)


def headline_echo(text: str, title: str) -> float:
    """نسبة الجمل اللي محتواها كله من كلمات العنوان: لفة حوالين العنوان مش خبر."""
    title_words = {re.sub(r"[^\w\u0600-\u06FF]", "", common.normalize_ar(word))
                   for word in str(title or "").split()}
    title_words.discard("")
    if not title_words:
        return 0.0
    sentences = [chunk for chunk in re.split(r"[.!؟\n]+", str(text or ""))
                 if len(chunk.split()) > 4]
    if not sentences:
        return 0.0
    echoed = 0
    for sentence in sentences:
        words = {re.sub(r"[^\w\u0600-\u06FF]", "", common.normalize_ar(word))
                 for word in sentence.split()}
        words.discard("")
        if words and len(words & title_words) / len(words) >= 0.6:
            echoed += 1
    return echoed / len(sentences)


def required_article_words(material_words: int, topic: dict | None = None) -> int:
    """الحد المطلوب للمقال: ٤٥٠ كلمة دايمًا، مهما كانت المادة.

    القرار (٣٠ ديسمبر): كان ٢٥٪ من المادة بسقف ٥٥٠، والبند NR-20261230-0009 مادته
    ٢٢٩٣ كلمة خام طلب ٥٥٠ والكاتب جاب ٥١٢ — يعني كل ما المادة تتحسن البند يصعب.
    الطول بقى ثابت، والمادة بتتحاكم لوحدها في check_material_ratio.

    الاستثناء (قرار ٣٠ ديسمبر): الخبر اللي مصادره أقل من ٣ حدّه ٤٠٠، لأن ضغط بند
    مصادره مصدرين على ٤٥٠ بيخرّجه حشو مكرر ترفضه بوابة التكرار.
    """
    return min_article_words(topic)


def check_material_ratio(words: int, material_words: int) -> None:
    """المادة الرقيقة تترفض لرقتها، مش تتحول لطول أعلى مطلوب.

    النسبة ٢٥٪ بقت فحص على مادة المصادر نفسها، مش مضاعف يرفع المطلوب: مادة أقل من
    ٤٥٠ كلمة خام معناها مفيش خبر يتكتب. طول المقال نفسه بيتقاس على الحد الثابت
    ٤٥٠ في validate().
    """
    if material_words and material_words < MIN_SOURCE_WORDS:
        raise common.RobotError(
            f"مادة المصادر {material_words} كلمة خام وأقل من {MIN_SOURCE_WORDS} — "
            "المصادر رقيقة، فالبند اترمى بدل ما يتطلب طول مش موجود.",
            target_stage=common.STAGE_WRITER)


def check_padding(title: str, text: str) -> None:
    """الحشو: الطول مايتحققش بإعادة الصياغة.

    المقاس على آخر ١٦ مقال منشور من الغرفة: نسبة الخماسيات المكررة ٠–٢٪، ونسبة الجمل
    اللي بتعيد العنوان ٠–٦٪. فالحدود ١٠٪ و٢٥٪ مابتلمسش أي مقال حقيقي، وبتوقف اللي
    بيوصل للطول بتكرار نفس الكلام أو بلفة حوالين العنوان.
    """
    repeat = repeat_ratio(text)
    if repeat > MAX_REPEAT_RATIO:
        raise common.RobotError(
            f"المقال فيه تكرار: {repeat:.0%} من جمله مكررة (الحد {MAX_REPEAT_RATIO:.0%}) — "
            "ده حشو للوصول للطول، والمادة مش كافية لخبر حقيقي.",
            target_stage=common.STAGE_WRITER)
    echo = headline_echo(text, title)
    if echo > MAX_HEADLINE_ECHO:
        raise common.RobotError(
            f"المقال بيلف حوالين العنوان: {echo:.0%} من جمله مافهاش معلومة جديدة "
            f"(الحد {MAX_HEADLINE_ECHO:.0%}) — المادة مش كافية لخبر حقيقي.",
            target_stage=common.STAGE_WRITER)


KEYWORDS_EN_MAX = 5
EN_KEYWORD_RE = re.compile(r"^[A-Za-z][A-Za-z \-'.]{1,40}$")


def english_keywords(payload: dict) -> list[str]:
    """كلمات إنجليزي للموضوع، بيسأل بيها الرسّام في كومنز بدل عنوان عربي.

    الحادثة (٣٠ ديسمبر): الرسّام كان بيدوّر بكلمة «newsroom» لما العنوان عربي بحت،
    فجاب مكتب أخبار تلفزيون إسرائيلي لخبر عن الدفاع المدني السعودي — صورة حقيقية
    حديثة لموضوع غلط. مفيش كلمة عامة بديلة: قائمة فاضية = الخبر بينشر من غير غلاف.
    """
    raw = payload.get("keywords_en")
    if isinstance(raw, str):
        raw = re.split(r"[,،;؛\n]", raw)
    if not isinstance(raw, (list, tuple)):
        return []
    words: list[str] = []
    for entry in raw:
        text = " ".join(str(entry or "").split())
        if not EN_KEYWORD_RE.match(text):
            continue
        if text.lower() in {word.lower() for word in words}:
            continue
        words.append(text)
        if len(words) >= KEYWORDS_EN_MAX:
            break
    return words


SECTIONS_REPEAT_PROMPT = """اقرا أقسام المقال دي، وحدد الأزواج اللي فيها نفس الجملة أو نفس الرقم في نفس السياق.

التكرار الحقيقي واحد من اتنين بس:
- نفس الجملة أو شبه نفس الجملة: ٦ كلمات متتالية أو أكتر متطابقة بين قسمين.
- نفس الرقم أو نفس الاسم بيتكرر بنفس المعنى والسياق في قسمين.

مش تكرار (قرار ٣١ ديسمبر): القسمين بيتكلموا عن نفس الخبر أو نفس الموضوع، لكن كل واحد
بيضيف معلومة أو تفصيلة مختلفة. «الحقائق» بتحكي اللي حصل و«الخلفية» بتحكي السياق
و«اللي بعده» بتحكي المتوقع — ده مش تكرار. لو مش متأكد، اعتبره مش تكرار.

الأقسام:
{sections}

أعد JSON بالمفاتيح دي حصرًا: repeats (قائمة كائنات، كل واحد فيه a رقم القسم الأول،
b رقم القسم الثاني، why سبب مختصر في ٥ كلمات). لو مفيش تكرار: {{"repeats": []}}."""


TITLE_BODY_PROMPT = """اقرا عنوان المقال ده والمتن بتاعه، وقول لي هل العنوان بيغطي كل حاجة في المتن.

القرار على العنوان مش على عدد المواضيع (قرار ٢ يناير ٢٠٢٧): لو العنوان بيسّمى كل حاجة في
المتن صريح، المقال سليم حتى لو فيه مكانين أو تلاتة. «رصد صواريخ إيرانية قرب قبرص واعتراض
أخرى سعودياً» عنوان بيغطي خبرين في مكانين، وده سليم — القارئ مش هيتفاجئ بحاجة.

المشكلة بس لما العنوان يقول حاجة والمتن فيه حاجة تانية مش مذكورة فيه.

العنوان: {title}

المتن:
{sections}

أعد JSON بالمفاتيح دي حصرًا: covered (true لو العنوان بيغطي المتن، false لو لأ)،
stories (قائمة قصيرة بأخبار المتن كل واحد في ٦ كلمات)، missing (الأخبار اللي العنوان
مش بيسمّيها)، suggested_title (عنوان بيغطي المتن كله، أو فاضي لو covered)،
why (سبب مختصر في ٨ كلمات)."""


def title_body_mismatch(client, model: str, html: str, title: str, queue: dict,
                        item: dict) -> dict | None:
    """العنوان بيغطي المتن؟ فحص مساعد: بيسجّل ومش بيرمي البند (قرار ٢ يناير ٢٠٢٧).

    السبب: بوابة الدمج اللفظية (ROUNDUP_CUES) طلعت صفر علامات على 0028 اللي فيه خبرين
    حقيقيين، ولو زوّدنا العلامات الشائعة («وفي السياق»، «وعلى صعيد») كانت هتفلاج ٧ من ٧٤
    بوست منشور سليم. القرار الحكم على العنوان مش على عدد المواضيع، والفحص بيسجّل بس.
    """
    sections = article_sections(html)
    if not sections:
        return None
    listing = "\n\n".join(
        f"[{index}] {section['heading'] or 'المقدمة'}: {section['text']}"
        for index, section in enumerate(sections, start=1))
    try:
        reply = call_model_json(client, model,
                                TITLE_BODY_PROMPT.format(title=title, sections=listing),
                                temperature=0.1, max_tokens=700, queue=queue, item=item,
                                label="العنوان والمتن")
    except Exception as exc:  # noqa: BLE001 - الفحص مساعد: فشله ما يمنعش النشر
        print(f"[writer] فحص العنوان والمتن ما اشتغلش ({type(exc).__name__})", flush=True)
        return None
    if not isinstance(reply, dict) or reply.get("covered") is not False:
        return None
    stories = [str(one).strip()[:80] for one in (reply.get("stories") or []) if str(one).strip()][:4]
    missing = [str(one).strip()[:80] for one in (reply.get("missing") or []) if str(one).strip()][:3]
    return {"stories": stories, "missing": missing,
            "suggested_title": str(reply.get("suggested_title") or "").strip()[:140],
            "why": str(reply.get("why") or "").strip()[:120]}


def article_sections(html: str) -> list[dict]:
    """أقسام المقال: كل قسم بعنوانه ونصه، من غير وسوم."""
    parts = [part for part in re.split(r"(?=<h2)", str(html or "")) if part.strip()]
    sections = []
    for part in parts:
        heading = ""
        found = re.search(r"(?is)<h2[^>]*>(.*?)</h2>", part)
        if found:
            # مش common.strip_tags: بترجّع فاضي لنص من غير وسوم، فالعنوان كان بيضيع.
            heading = " ".join(re.sub(r"(?s)<[^>]+>", " ", found.group(1)).split())
        body = common.strip_tags(part).strip()
        if body:
            sections.append({"heading": heading, "text": body})
    return sections


def ensure_section_headings(html: str) -> str:
    """قسم من غير عنوان بياخد عنوانه من القائمة (قرار ٣١ ديسمبر).

    غياب عنوان مش سبب لرمي بند: أول مجموعة فقرات من غير عنوان بتاخد أول عنوان ناقص،
    فالمقال ينشر بهيكل مفهوم بدل ما يروح في داهية.
    """
    text = str(html or "")
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in text]
    if not missing or "<p" not in text:
        return text
    first_h2 = text.find("<h2")
    head = text if first_h2 == -1 else text[:first_h2]
    if "<p" not in head:
        return text
    return f'<h2 dir="rtl">{missing[0]}</h2>\n' + text


SIX_WORD_OVERLAP = 6


def shares_six_words(first: str, second: str) -> bool:
    """فيه ٦ كلمات متتالية متطابقة بين النصين؟ التكرار الحرفي بس (قرار ٣١ ديسمبر)."""
    def tokens(value: str) -> list[str]:
        clean = re.sub(r"[^\w\s\u0600-\u06FF]", " ", common.normalize_ar(str(value or "")))
        return clean.split()

    left = tokens(first)
    right = tokens(second)
    if len(left) < SIX_WORD_OVERLAP or len(right) < SIX_WORD_OVERLAP:
        return False
    grams = {tuple(left[index:index + SIX_WORD_OVERLAP])
             for index in range(len(left) - SIX_WORD_OVERLAP + 1)}
    return any(tuple(right[index:index + SIX_WORD_OVERLAP]) in grams
               for index in range(len(right) - SIX_WORD_OVERLAP + 1))


DENSITY_PROMPT = """المقال ده قصير ({words} كلمة)، فكل فقرة فيه لازم تحمل معلومة.

اقرأ الفقرات تحت، وحدّد اللي **مفيهاش معلومة جديدة**: كلام عام، تمهيد، إعادة صياغة
للفقرة اللي قبلها، أو سطر بلا اسم ولا رقم ولا تفصيل.

رجّع JSON: {{"empty": [{{"n": رقم الفقرة, "why": "سبب مختصر"}}]}}
ولو كل فقرة فيها معلومة، رجّع {{"empty": []}}.

الفقرات:
{sections}
"""


def thin_paragraphs(client, model: str, html: str, queue: dict, item: dict,
                    words: int) -> list[dict]:
    """فقرات بلا معلومة في مقال قصير — نداء واحد.

    قرار ٢ يناير ٢٠٢٧: نزّلنا الأرضية لـ٣٣٠، والشرط اللي بيحمي الجودة إن المقال القصير
    يبقى **كثيف مش مخفف**. الطول لوحده مش مقياس: ٣٣٠ كلمة كل فقرة فيها معلومة أحسن من
    ٤٥٠ فيها فقرتين حشو، و«المحتوى ضعيف القيمة» هو اللي بيرفضه أدسنس مش عدد الكلمات.
    """
    if words >= DENSITY_CHECK_UNDER:
        return []
    paragraphs = [block for block in re.findall(r"(?s)<p[^>]*>(.*?)</p>", html)
                  if common.strip_tags(block).strip()]
    if len(paragraphs) < 2:
        return []
    listing = "\n\n".join(f"[{index}] {common.strip_tags(text).strip()[:600]}"
                           for index, text in enumerate(paragraphs, start=1))
    try:
        reply = call_model_json(client, model,
                                DENSITY_PROMPT.format(words=words, sections=listing),
                                temperature=0.1, max_tokens=500, queue=queue, item=item,
                                label="كثافة الفقرات")
    except Exception as exc:  # noqa: BLE001 - الفحص مساعد: فشله ما يمنعش النشر
        print(f"[writer] فحص الكثافة ما اشتغلش ({type(exc).__name__})", flush=True)
        return []
    empty = []
    for entry in (reply or {}).get("empty") or []:
        if not isinstance(entry, dict):
            continue
        try:
            number = int(entry.get("n"))
        except (TypeError, ValueError):
            continue
        if 1 <= number <= len(paragraphs):
            empty.append({"n": number, "why": str(entry.get("why") or "").strip()[:120]})
    return empty


def repeated_sections(client, model: str, html: str, queue: dict,
                      item: dict) -> list[dict]:
    """أزواج أقسام بتقول نفس الكلام — نداء واحد لكل مقال.

    القياس (٣٠ ديسمبر) على ٣ مقالات حقيقية: المقاييس اللفظية مش بتفرّق. مقال فيه تكرار
    حقيقي سجّل containment ٠٫٣٥، ومقال سليم سجّل ٠٫٣٨ — فالقاعدة اللفظية بترفض السليم
    وتسيب السيئ. التكرار هنا معنوي (نفس الخبر بصياغة تانية)، فالحكم لموديل شايف الأقسام
    كلها مرة واحدة.
    """
    sections = article_sections(html)
    if len(sections) < 2:
        return []
    listing = "\n\n".join(
        f"[{index}] {section['heading'] or 'المقدمة'}: {section['text']}"
        for index, section in enumerate(sections, start=1))
    try:
        reply = call_model_json(client, model, SECTIONS_REPEAT_PROMPT.format(sections=listing),
                                temperature=0.1, max_tokens=600, queue=queue, item=item,
                                label="تكرار الأقسام")
    except Exception as exc:  # noqa: BLE001 - الفحص مساعد: فشله ما يمنعش النشر
        print(f"[writer] فحص تكرار الأقسام ما اشتغلش ({type(exc).__name__})", flush=True)
        return []
    repeats = []
    for entry in (reply or {}).get("repeats") or []:
        if not isinstance(entry, dict):
            continue
        try:
            first = int(entry.get("a"))
            second = int(entry.get("b"))
        except (TypeError, ValueError):
            continue
        if not (1 <= first <= len(sections) and 1 <= second <= len(sections)):
            continue
        if first == second:
            continue
        if not shares_six_words(sections[first - 1]["text"], sections[second - 1]["text"]):
            # الموديل شاف تشابه موضوع؛ البوابة بتمسك الحرفي بس.
            continue
        repeats.append({"a": first, "b": second,
                        "why": str(entry.get("why") or "").strip()[:120],
                        "a_heading": sections[first - 1]["heading"] or "المقدمة",
                        "b_heading": sections[second - 1]["heading"] or "المقدمة"})
    return repeats


# مصادر إضافية مسموحة: وكالات وصحف كبيرة، بنسأل عليها قبل ما نرمي بند «مصادر غير كافية».
# الحادثة (٣٠ ديسمبر): ٥ من ١٥ بند اترموا نقص مصادر، والتحويل واقف على ٢٧٪.
EXTRA_SOURCE_HOSTS = (
    "youm7.com", "almasryalyoum.com", "shorouknews.com", "ahram.org.eg", "elwatannews.com",
    "masrawy.com", "aljazeera.net", "bbc.com", "skynewsarabia.com", "alarabiya.net",
    "aawsat.com", "france24.com", "dw.com", "reuters.com", "apnews.com", "cnn.com",
    "alarab.com", "alkhaleej.ae", "alittihad.ae", "okaz.com.sa", "aleqtisadiah.com",
    "alriyadh.com", "sabq.org", "arabic.rt.com", "alghad.com", "addustour.com",
)
EXTRA_SOURCE_MIN_CHARS = 400


def find_extra_source(topic: dict, item: dict) -> dict | None:
    """مصدر تالت للخبر من قائمة مواقع مسموحة، قبل ما البند يترمي نقص مصادر.

    بنسأل جوجل نيوز بعنوان الموضوع، وبناخد أول نتيجة من موقع مسموح ومش محجوب ومش
    موجود أصلاً في مصادر البند، وبنشترط نص حقيقي (مش عنوان). ملقاش = يترمي زي الأول.
    """
    title = str(topic.get("title") or "").strip()
    if not title:
        return None
    existing = {host_of(source.get("url") or "") for source in topic.get("sources") or []}
    query = urllib.parse.quote(title)
    feed = (f"https://news.google.com/rss/search?q={query}"
            "&hl=ar&gl=EG&ceid=EG:ar")
    try:
        raw = common.http_get(feed, timeout=20)
    except Exception as exc:  # noqa: BLE001 - البحث مساعد، وفشله ما يمنعش الرمي
        print(f"[writer] بحث المصدر الإضافي فشل ({type(exc).__name__})", flush=True)
        return None
    try:
        root = xml.etree.ElementTree.fromstring(raw)
    except xml.etree.ElementTree.ParseError:
        return None
    blocked = blocked_hosts()
    for entry in root.iter("item"):
        link = (entry.findtext("link") or "").strip()
        name = (entry.findtext("source") or "").strip() or "مصدر"
        if not link:
            continue
        try:
            _, final_url = common.http_get_final(link, timeout=20)
        except Exception:  # noqa: BLE001 - رابط واقع = نجرب اللي بعده
            continue
        host = host_of(final_url)
        if not host or host in existing or host in blocked:
            continue
        if not any(host.endswith(allowed) for allowed in EXTRA_SOURCE_HOSTS):
            continue
        text, meta = fetch_source_text({"url": final_url, "name": name})
        if len(text or "") < EXTRA_SOURCE_MIN_CHARS:
            continue
        found = {"name": str(meta.get("name") or name), "url": final_url,
                 "summary": text[:400], "extra": True}
        print(f"[writer] مصدر إضافي: {found['name']} ({host})", flush=True)
        return found
    return None


def validate(payload: dict, topic: dict, min_headings: int | None = None) -> dict:
    title = " ".join(str(payload.get("title") or "").split())
    if not 15 <= len(title) <= 160:
        raise common.RobotError("عنوان المقال ناقص أو طويل بشكل غير صالح، فالمقال اترفض قبل النشر.",
                                target_stage=common.STAGE_WRITER)
    html = clean_html(payload.get("html") or "")
    text = str(payload.get("text") or "").strip() or common.strip_tags(html)
    html = split_long_paragraphs(html)
    if html.count("<p") < 4:
        raise common.RobotError("المقال أقل من أربع فقرات، فالمقال اترفض قبل النشر.",
                                target_stage=common.STAGE_WRITER)
    # الأعداد المخلوطة بتتوحّد قبل الفحص (7 → سبعة) بدل ما البند يتحرق على شكل كتابة.
    html = editor.join_number_words(html)
    text = editor.join_number_words(text)
    split = editor.split_numbers(common.strip_tags(html))
    if split:
        # الرسالة لازم تقول الشكل الصح، مش القاعدة بس: الكاتب بيتعلم من المثال.
        example = split[0]
        fixed = editor.join_number_words(example) or "2007"
        raise common.RobotError(
            "عدد مخلوط: «" + example + "» — اكتب العدد بصيغة واحدة، إما كله أرقام "
            "أو كله حروف، مثال: «" + example + "» تُكتب «" + fixed + "». "
            "اللي فاضل: «" + "»، «".join(split[:3]) + "».",
            target_stage=common.STAGE_WRITER)
    words = common.word_count(re.sub(r"(?s)<[^>]+>", " ", html))
    floor = min_article_words(topic)
    if words < floor:
        raise common.RobotError(f"المقال {words} كلمة وأقل من الحد {floor}، فرجع للكاتب.",
                                target_stage=common.STAGE_WRITER)
    if words > MAX_WORDS:
        raise common.RobotError(f"المقال {words} كلمة وأطول من الحد {MAX_WORDS}، فرجع للكاتب.",
                                target_stage=common.STAGE_WRITER)
    missing_headings = [heading for heading in REQUIRED_HEADINGS if heading not in html]
    # المقال المبني على أقسام بيسمح بقسمين مش مسنودين بحقائق يتشالوا (مش يتمطّوا)؛
    # المقال اللي بيتكتب مرة واحدة لازم يطلع بالهيكل كامل.
    # قرار ٣١ ديسمبر: المقال المبني على أقسام مايترميش عشان عنوان ناقص — العنوان
    # بيتولّد من القسم نفسه (ensure_section_headings)، والبند اللي فيه قسم واحد
    # بيكمل وينشر. اللي بيترمي هو النص اللي مافيهوش أي قسم خالص.
    allowed_missing = 0 if min_headings is None else max(0, len(REQUIRED_HEADINGS) - 1)
    if len(missing_headings) > allowed_missing:
        raise common.RobotError(
            "المقال مافيهوش الأقسام الإلزامية: " + "، ".join(f"«{h}»" for h in missing_headings)
            + " — الهيكل لازم يكون: " + " · ".join(REQUIRED_HEADINGS) + ".",
            target_stage=common.STAGE_WRITER)

    supplied = {str(source["url"]): source["name"] for source in topic.get("sources", [])}
    by_host = {host_of(url): (name, url) for url, name in supplied.items()}
    by_name = {common.normalize_ar(name): (name, url) for url, name in supplied.items()}
    named = []
    for source in payload.get("sources") or []:
        if not isinstance(source, dict):
            continue
        url = str(source.get("url") or "").strip()
        name = str(source.get("name") or "").strip()
        if url in supplied:
            named.append({"name": supplied[url], "url": url})
            continue
        host = host_of(url)
        if host and host in by_host:
            matched_name, matched_url = by_host[host]
            named.append({"name": matched_name, "url": matched_url})
            continue
        key = common.normalize_ar(name)
        if key and key in by_name:
            matched_name, matched_url = by_name[key]
            named.append({"name": matched_name, "url": matched_url})
    seen_urls = set()
    unique = []
    for source in named:
        if source["url"] in seen_urls:
            continue
        seen_urls.add(source["url"])
        unique.append(source)
    named = unique
    if len(named) < 2:
        raise common.RobotError("المقال ما استندش لمصدرين معروفين مع روابطهما، فرجع للكاتب.",
                                target_stage=common.STAGE_WRITER)
    # قائمة المصادر بتتضاف في آخر المقال بأسمائها وروابطها، فمش لازم كل اسم يتكرر في المتن؛
    # والرفض هنا كان بيضيّع أخبار كويسة لمجرد إن اسم مصدر جه في السطر الأخير بس.
    html_norm = common.normalize_ar(html)
    missing = [source["name"] for source in named
               if common.normalize_ar(source["name"]) not in html_norm]
    if missing:
        print(f"[writer] مصادر مش مذكورة في المتن: {'، '.join(missing)}", flush=True)

    labels = [label for label in (payload.get("labels") or []) if label in LABELS]
    from_category = category_label(topic)
    if not labels:
        labels = [from_category or DEFAULT_LABEL]
    if label_conflict(title, labels[0]):
        # الليبل جه من كلمة في العنوان. نصلّحه من قسم الطلب قبل ما نرفض المقال كله.
        if from_category and not label_conflict(title, from_category):
            print(f"[writer] الليبل «{labels[0]}» مش مناسب لعنوان سياسي/عسكري، "
                  f"اتصحّح لـ«{from_category}» من قسم الطلب.", flush=True)
            labels = [from_category]
        else:
            raise common.RobotError(
                f"الليبل «{labels[0]}» على عنوان سياسي/عسكري مش صح: «{title[:60]}». "
                "اختار الليبل من محتوى الخبر (سياسة أو عرب أو عالم).",
                target_stage=common.STAGE_WRITER)

    return {
        "title": title,
        "html": html,
        "text": text,
        "labels": labels[:2],
        "sources": named,
        "keywords_en": english_keywords(payload),
        "word_count": words,
        "prepared_at": common.iso(),
    }


def allowed_number_values(fact_sheet: dict, request_id: str) -> set[int]:
    """الأرقام المسموحة في المقال: اللي في ورقة الحقائق واللي في نصوص المصادر."""
    from . import editor  # استيراد متأخر: المحرر بيستورد الكاتب

    blob = " ".join(str(number) for number in (fact_sheet or {}).get("numbers") or [])
    blob += " " + " ".join(str(record.get("text") or "")
                           for record in editor.load_source_texts(str(request_id)))
    values: set[int] = set()
    for raw in editor.numbers_of(blob):
        try:
            values.add(int(float(raw)))
        except ValueError:
            continue
    values |= set(editor.written_numbers(blob))
    return values


def use_digits(html: str, allowed: set[int]) -> str:
    """يستبدل الأعداد المكتوبة بالحروف بأرقام لاتينية.

    الحادثة (٢٩ ديسمبر): الكاتب كتب «ثمانية عشر» في NR-20261228-0008، والمصادر فيها 18،
    فالمحرر رفض المقال. القاعدة: أرقام إنجليزي مش حروف، والأرقام تتنقل من ورقة الحقائق.
    """
    from . import editor  # استيراد متأخر: المحرر بيستورد الكاتب

    text = str(html or "")
    if not text:
        return text
    replacements: list[tuple[str, str]] = []
    for sentence in editor.all_sentences(text):
        # جملة فيها اسم شهر = تاريخ، والأرقام فيها تفضل عربي. من غير الحارس ده،
        # «الثامن والعشرين من ديسمبر» بتتحول «الثامن و28 من ديسمبر» (٣٠ ديسمبر).
        date_sentence = any(month in sentence for month in AR_MONTHS)
        for value, phrase in editor.written_numbers(sentence).items():
            if value < editor.AR_MIN_CHECKED:
                continue
            if allowed and value not in allowed:
                continue
            if date_sentence and (1 <= value <= 31 or 1900 <= value <= 2100):
                continue
            phrase = phrase.strip(".,،؛:!?»«\u06d4")
            if phrase:
                replacements.append((phrase, str(value)))
        # الأعداد المسبوقة بواو العطف («وستة أشخاص») مش بتتلقّط في written_numbers،
        # فبنتعامل معاها هنا مع الحفاظ على الواو.
        for token in sentence.split():
            if not token.startswith("و") or len(token) < 3:
                continue
            for value in editor.written_numbers(token[1:]):
                if value < editor.AR_MIN_CHECKED:
                    continue
                if allowed and value not in allowed:
                    continue
                replacements.append((token, "و" + str(value)))
    for phrase, digits in sorted(replacements, key=lambda pair: len(pair[0]), reverse=True):
        pattern = r"(?<![\w\u0600-\u06FF])" + re.escape(phrase) + r"(?![\w\u0600-\u06FF])"
        text = re.sub(pattern, digits, text, count=1)
    return text


def _block_hash(text: str) -> str:
    """بصمة نص المصادر: بنعرف بيها لو الكاش لسه صالح."""
    import hashlib

    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:16]


def build_fact_sheet(client, model: str, sources_block: str, queue: dict | None = None,
                     item: dict | None = None) -> dict:
    """يفكّك المصادر لحقائق جافة. لو فشل أو الحقائق قليلة نرجع {} ونكتب من المصادر مباشرة."""
    prompt = FACTS_PROMPT.format(sources=sources_block)
    try:
        payload = call_model_json(client, model, prompt, temperature=0.2, max_tokens=3000,
                                  queue=queue, item=item, label="ورقة الحقائق", facts=True)
    except Exception as exc:  # noqa: BLE001 - فشل التفكيك مش سبب لإيقاف الشغلانة
        print(f"[writer] تعذّر استخراج ورقة الحقائق: {type(exc).__name__}", flush=True)
        return {}
    if not isinstance(payload, dict) or payload.get("insufficient"):
        return {}
    facts = [str(fact).strip() for fact in (payload.get("facts") or []) if str(fact).strip()]
    if len(facts) < MIN_FACTS:
        print(f"[writer] ورقة الحقائق فيها {len(facts)} حقيقة بس، هنكتب من المصادر مباشرة", flush=True)
        return {}
    payload["facts"] = facts
    return payload


def writing_sources(fact_sheet: dict, sources: list[dict], body: str = "") -> str:
    """اللي بيتحط قدام الكاتب: ورقة الحقائق (المرساة) + متن المصادر (التفاصيل والصياغة).

    القرار (٣٠ ديسمبر): الكاتب كان بياخد ورقة الحقائق بس (١٤–٢١ حقيقة) وبيقف عند
    ٣٣٠ كلمة مهما كانت المادة ١٢٠٠+ كلمة. فالمتن بيرجع قدامه للتفاصيل والسياق،
    والحقائق تفضل المرساة: الأرقام من ورقة الحقائق، والاقتباس لازم حرفي ومنسوب.
    """
    lines = ["ورقة الحقائق (المرساة: كل رقم أو اسم تكتبه لازم يكون منها أو من المتن):"]
    lines += [f"- {fact}" for fact in fact_sheet.get("facts") or []]
    quotes = [q for q in (fact_sheet.get("quotes") or []) if isinstance(q, dict) and q.get("text")]
    if quotes:
        lines.append("")
        lines.append("اقتباسات مسموحة (حرفية، ومعاها صاحبها في نفس الجملة):")
        for quote in quotes:
            text = " ".join(str(quote.get("text") or "").split())[:140]
            source = str(quote.get("source") or "").strip()
            lines.append(f"- «{text}» — {source}" if source else f"- «{text}»")
    numbers = [str(number).strip() for number in (fact_sheet.get("numbers") or []) if str(number).strip()]
    if numbers:
        lines.append("")
        lines.append("أرقام وردت في المصادر: " + "، ".join(numbers))
    lines.append("")
    lines.append("المصادر (أسماء وروابط للإسناد في آخر المقال بس، مش للنقل):")
    lines += [f"- {source['name']}: {source['url']}" for source in sources]
    if body:
        lines.append("")
        lines.append("متن المصادر (للتفاصيل والسياق والترتيب — مش للنقل):")
        lines.append("- اكتب من المتن بجملة من تأليفك. ممنوع نسخ ٥ كلمات متتالية من المتن.")
        lines.append("- الاقتباس الحرفي مسموح بس بين «» ومعه صاحبه في نفس الجملة.")
        lines.append("- أي رقم تكتبه لازم يكون موجود في المتن أو في ورقة الحقائق زي ما هو.")
        lines.append("")
        lines.append(body)
    return "\n".join(lines)


def enforce_originality(article: dict, item: dict, queue: dict | None, client, model: str,
                        topic: dict, allowed: set[int] | None = None) -> dict:
    """يقلّل التشابه مع المصادر جوه محاولة الكاتب نفسها، قبل ما المحرر يشوف المقال.

    الرفض بعد ٣ محاولات كان بيعمل حلقة مقفولة: المحرر بيرفض، الكاتب بيعيد الصياغة على
    نفس المحتوى، والتشابه بيفضل فوق الحد. هنا بنقيس بنفس حارس المحرر وبنعيد كتابة الجمل
    اللي فوق الحد فورًا.
    """
    from . import editor  # استيراد متأخر: المحرر بيستورد الكاتب

    sources = editor.load_source_texts(str(item.get("request_id")))
    if not sources:
        return article
    for round_no in range(1, MAX_SIMILARITY_REPAIRS + 1):
        violations = editor.similarity_violations(article["html"], sources, limit=6)
        if not violations:
            return article
        detail = "، ".join(f"{v['source']} {v['share']:.0%}" for v in violations[:3])
        print(f"[writer] تشابه في {len(violations)} جملة (جولة تصحيح {round_no}) — {detail}", flush=True)
        if queue is not None:
            common.log_run(queue, "writer", "similarity_repair",
                           f"جولة تصحيح {round_no}: {len(violations)} جملة قريبة من المصدر — {detail}",
                           str(item.get("request_id")))
        flagged = "\n".join(
            f"- «{v['sentence'][:140]}» (قريبة من {v['source']}، تشابه {v['share']:.0%})"
            for v in violations)
        prompt = REPAIR_PROMPT.replace("{flagged}", flagged).replace("{html}", article["html"])
        try:
            payload = call_model_json(client, model, prompt, temperature=0.5, max_tokens=6000,
                                      queue=queue, item=item, label="إعادة الكتابة")
        except Exception as exc:  # noqa: BLE001 - لو التصحيح فشل، بنكمّل باللي معانا
            print(f"[writer] تعذّر تصحيح التشابه: {type(exc).__name__}", flush=True)
            break
        if not payload.get("title"):
            payload["title"] = article["title"]
        if not payload.get("labels"):
            payload["labels"] = article["labels"]
        if not payload.get("sources"):
            payload["sources"] = article["sources"]
        if isinstance(payload.get("html"), str):
            payload["html"] = use_digits(str(payload["html"]), allowed or set())
            payload["text"] = common.strip_tags(payload["html"])
        try:
            candidate = validate(payload, topic)
        except common.RobotError as exc:
            print(f"[writer] إعادة الكتابة كسرت الهيكل: {exc}", flush=True)
            break
        candidate["similarity_repairs"] = round_no
        probe = {"request_id": item.get("request_id"), "article": candidate, "topic": topic}
        try:
            # إعادة الكتابة ممكن تجيب رقم مش في المصدر أو اقتباس من غير صاحبه،
            # فبنتحقق منهم هنا بدل ما المحرر يرفض بعد كده ونخسر محاولة.
            editor.check_numbers(probe)
            editor.check_quotes(probe)
        except common.Rejection as exc:
            print(f"[writer] إعادة الكتابة خرقت شرط تاني: {exc}", flush=True)
            break
        article = candidate
    remaining = editor.similarity_violations(article["html"], sources, limit=1)
    if remaining:
        worst = remaining[0]
        raise common.RobotError(
            f"الكاتب لسه قريب من صياغة «{worst['source']}» (تشابه {worst['share']:.0%}) بعد "
            f"{MAX_SIMILARITY_REPAIRS} جولات تصحيح: «{worst['sentence'][:80]}». "
            "المقال مش هينشر كده؛ محتاج زاوية مختلفة مش إعادة صياغة.",
            target_stage=common.STAGE_WRITER)
    return article


# ---- الكتابة على أقسام ----
# الموديل بيقفل على ~٣٥٠–٤٠٠ كلمة لما يكتب المقال مرة واحدة، مهما كانت ورقة الحقائق
# غنية (٣٠ ديسمبر: ٩ ثم ١٥ ثم ١٩ حقيقة، والناتج ٣٣٥–٤١١ كلمة في كل مرة). فبنكتب كل
# قسم بنداء لوحده على حقائق الورقة، والمجموع بيطلع خبر حقيقي مش مقال ممدود.
# ١٥٠ مش ١٢٠: الأقسام بقت أربعة بعد دمج المقدمة في الحقائق، فالمجموع المطلوب
# يفضل حوالی ٦٠٠ زي ما كان (٤ × ١٥٠).
SECTION_TARGET_WORDS = 220
SECTION_MIN_WORDS = 120     # أقل من كده القسم بيتشال (قرار ٣١ ديسمبر)
# أقل عدد أقسام لازم تفضل في المقال المبني على أقسام: ٣ من ٥ (+ المقدمة).
SECTION_MIN_HEADINGS = 3
SECTION_PLAN = (
    # ٣٠ ديسمبر: المقدمة والحقائق كانوا قسمين بيكتبوا نفس الحاجة — إما فحص التكرار
    # يرفض المقال (0015: المقدمة×الخلفية ثم المقدمة×الحقائق)، أو البريف يتقيّد لدرجة
    # إن المقدمة تترمي insufficient. والقياس: متوسط طول المقال نزل من ٣٨٣ (٣٤ محاولة
    # قبل) لـ٢٨٩ (١٢ محاولة بعد)، p<0.0001. الحل: قسم واحد يفتح الخبر ويحكي التفاصيل.
    ("الحقائق", "المقدمة والحقائق: افتح الخبر بأهم ما فيه (مين وإيه) في جملتين، وبعدها "
               "الأرقام والأسماء والتفاصيل اللي في ورقة الحقائق — في نفس القسم، من غير تكرار."),
    ("الخلفية", "الخلفية: السياق اللي جاي منه الخبر حسب الورقة."),
    ("اللي بعده", "اللي بعده: المتوقع والمواعيد الجاية المذكورة في الورقة بس."),
)
# «قراءة غرفة الأخبار» اتشالت (٣٠ ديسمبر): قسم بيدعو الكاتب يلخّص ملخصه، والناتج جمل
# زي «تعكس استمرارية العمل انتظام الدورة الاقتصادية» — كلام مفيهوش معلومة. خمس أقسام
# كل واحد بيحمل حاجة أحسن من ستة آخرهم فاضي.

def required_sections(fact_sheet: dict) -> int:
    """عدد الأقسام اللي المادة بتسندها فعلاً (قرار ٣١ ديسمبر).

    أربع أقسام ثابتة على ورقة حقائق فيها ٦ حقائق = البند يرجع «الأقسام الإلزامية» كل
    مرة، لأن الكاتب بيلاقي ٣ أقسام مش مسنودة فيشيلهم. العدد بيتكيَّف مع المادة:
    أقل من ٦ حقائق → قسمين، ٦ إلى ٩ → ٣، ١٠ وأكتر → ٤.
    """
    facts = [str(fact).strip() for fact in (fact_sheet.get("facts") or []) if str(fact).strip()]
    if len(facts) >= 10:
        return len(SECTION_PLAN)
    if len(facts) >= 6:
        return 3
    return 2


SECTION_PROMPT = """تكتب قسمًا واحدًا من تقرير خبري عربي.

القسم المطلوب: {brief}
الطول المطلوب: {target} كلمة (مايقلّش عن {low}). القسم القصير بيرجع للكاتب ومايتنشرش،
فاكتب {target} كلمة فعلاً — من ٣ إلى ٤ فقرات، وكل فقرة ٦٠ كلمة على الأقل، وكل فقرة
بمعلومة من الورقة. القياس (٢ يناير): طلب «فقرتين أو تلاتة» طلّع ٨٥ كلمة في القسم
والمقال كله ٢٥٣ كلمة؛ عدد الفقرات هو اللي بيحدد الطول، مش الرقم في الطلب.
قواعد ملزمة:
- من ورقة الحقائق اللي تحت بس. ممنوع رقم أو اسم أو اقتباس أو تاريخ مش موجود فيها.
- ممنوع تكرار فكرة أو جملة، وممنوع إعادة صياغة العنوان.
- خد حقائق جديدة ما اتقالتش في الأقسام اللي قبل كده؛ لو مفيش حقائق جديدة كفاية للقسم ده،
  ارجّع {{"insufficient": true, "reason": "سبب مختصر"}} بدل ما تعيد اللي اتقال.
- لو الحقائق المتاحة مش كفاية للقسم ده، ارجّع {{"insufficient": true, "reason": "سبب مختصر"}}
  بدل ما تتمطّ.
- اكتب فقرات HTML بصيغة <p dir="rtl">…</p> بدون أي عنوان جوه الرد.
- صياغتك أنت: ممنوع نسخ ٦ كلمات متتالية من أي نص مصدر.

ورقة الحقائق:
{facts}
{avoid}
أعد JSON بالمفاتيح: html (فقرات القسم)، text (نفس النص بدون وسوم)."""

TITLE_PROMPT = """اكتب عنوان تقرير خبري عربي من ورقة الحقائق دي، واختار الليبل.

قواعد:
- العنوان من ٢٥ إلى ٩٠ حرفًا، خبري مباشر، ومينفعش يكون نسخة من عنوان مصدر.
- الليبل واحد بس من: {labels}.

ورقة الحقائق:
{facts}

أعد JSON بالمفاتيح: title (نص)، labels (قائمة بعنصر واحد)، keywords_en (٣ إلى ٥ كلمات
إنجليزي للموضوع: الشخص والمكان والحدث، مش كلمة عامة زي «news»)."""


def write_section(client, model: str, facts_block: str, brief: str, queue: dict,
                  item: dict, written: list[str] | None = None) -> str | None:
    """قسم واحد. None معناها إن القسم مش مسنود بحقائق كفاية أو طلع حشو.

    قرار ٣١ ديسمبر: كل قسم بياخد حقائق ما اتقالتش في الأقسام اللي قبله. من غير كده
    الكاتب بيكتب نفس المعلومة بصياغتين، وبوابة التكرار بترفض المقال — ١١ رفض في
    ٧ بنود في ساعة.
    """
    avoid = ""
    if written:
        avoid = ("\nأقسام اتكتبت قبل كده في نفس المقال — ممنوع تعيد أي معلومة أو رقم "
                 "فيها، وكل قسم ياخد حقائق جديدة:\n"
                 + "\n".join(f"- {text[:400]}" for text in written[-3:]) + "\n")
    prompt = SECTION_PROMPT.format(brief=brief, target=SECTION_TARGET_WORDS,
                                   low=SECTION_TARGET_WORDS - 20, facts=facts_block,
                                   avoid=avoid)
    try:
        reply = call_model_json(client, model, prompt, temperature=0.45, max_tokens=2000,
                                queue=queue, item=item, label="قسم")
    except Exception as exc:  # noqa: BLE001 - فشل قسم = البند يترفض برسالة واضحة
        print(f"[writer] تعذّر كتابة قسم ({type(exc).__name__})", flush=True)
        return None
    if not isinstance(reply, dict) or reply.get("insufficient"):
        return None
    section_words = common.word_count(common.strip_tags(str(reply.get("html") or "")))
    if section_words < SECTION_MIN_WORDS:
        # قسم قصير (٦٠ كلمة) بيخلّي المقال ١٢٠ كلمة، والموقع مش بينشر كده (قرار
        # ٣١ ديسمبر). القسم القصير بيتشال زي القسم غير المسنود، والمجموع هو اللي بيحكم.
        print(f"[writer] قسم «{brief[:20]}» رجع {section_words} كلمة — اتشال", flush=True)
        return None
    html = reply.get("html")
    if not isinstance(html, str) or not html.strip():
        return None
    try:
        check_padding("", common.strip_tags(html))
    except common.RobotError as exc:
        print(f"[writer] قسم فيه حشو: {exc}", flush=True)
        return None
    return html.strip()


def write_title(client, model: str, facts_block: str, topic: dict, queue: dict,
                item: dict) -> tuple[str, list[str], list[str]]:
    """عنوان وليبل من الورقة. لو فشل، نرجع لعنوان الموضوع نفسه."""
    fallback = " ".join(str((topic.get("sources") or [{}])[0].get("summary")
                            or topic.get("title") or "").split())
    if len(fallback) < 15:
        fallback = " ".join(str(topic.get("title") or fallback).split())
    labels = [DEFAULT_LABEL]
    try:
        reply = call_model_json(client, model,
                                TITLE_PROMPT.format(labels="، ".join(LABELS), facts=facts_block),
                                temperature=0.3, max_tokens=400, queue=queue, item=item,
                                label="العنوان")
    except Exception:  # noqa: BLE001 - العنوان مساعد
        reply = None
    title = str((reply or {}).get("title") or "").strip() or fallback
    keywords = english_keywords(reply or {})
    chosen = [label for label in ((reply or {}).get("labels") or []) if label in LABELS]
    if chosen:
        labels = chosen[:1]
    else:
        from_category = category_label(topic)
        if from_category:
            labels = [from_category]
    return title[:160], labels, keywords


def ensure_paragraphs(html: str) -> str:
    """يلفّ نص القسم في فقرات <p> لو الموديل رجّع نص خام.

    الحادثة (٣٠ ديسمبر): البند NR-20261230-0010 اتكتب على ٦ أقسام، وبعدها validate()
    رفضته بـ«أقل من أربع فقرات» لأن الأقسام رجعت نص خام من غير <p> — البرومبت بيطلب
    <p dir="rtl"> والموديل مابيلتزمش. ده تنسيق، مش محتوى: القاعدة (٤ فقرات) تفضل
    زي ما هي، والنص اللي بيتحاسب عليها بقى فيه فقرات فعلًا.
    """
    text = str(html or "")
    if not text.strip():
        return text
    if "<p" in text.lower():
        return text
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    if len(blocks) < 2:
        blocks = [line.strip() for line in text.splitlines() if line.strip()]
    if not blocks:
        return text
    return "\n".join(f'<p dir="rtl">{block}</p>' for block in blocks)


PARAGRAPH_RE = re.compile(r"(?s)<p([^>]*)>(.*?)</p>")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!؟…])\s+")


def split_long_paragraphs(html: str, minimum: int = 4) -> str:
    """يقسّم أطول فقرة عند حدود الجمل لحد ما المقال يوصل الحد الأدنى من الفقرات.

    الحادثة (٣٠ ديسمبر): البند 0014 رجع بـ«أقل من أربع فقرات» وهو مقال كامل، فاتقفل
    بعد ٣ محاولات. القاعدة (٤ فقرات) تفضل زي ما هي، بس التنسيق بيتصلّح بدل ما يرمي
    المحتوى: بناخد أطول فقرة ونقسمها عند حد جملة، فمفيش كلمة بتتغير ومفيش محتوى بيتزود.
    """
    text = str(html or "")
    if not text.strip():
        return text
    blocks = [(m.group(1), m.group(2).strip()) for m in PARAGRAPH_RE.finditer(text)]
    if not blocks or len(blocks) >= minimum:
        return text
    while len(blocks) < minimum:
        best = max(range(len(blocks)), key=lambda i: len(blocks[i][1]))
        attributes, body = blocks[best]
        sentences = [part.strip() for part in SENTENCE_SPLIT_RE.split(body) if part.strip()]
        if len(sentences) < 2:
            # مفيش فقرة فيها أكتر من جملة: مفيش تقسيم ممكن من غير ما نخترع محتوى.
            break
        cut = len(sentences) // 2
        first = " ".join(sentences[:cut])
        second = " ".join(sentences[cut:])
        blocks[best:best + 1] = [(attributes, first), (attributes, second)]
    head = text[:PARAGRAPH_RE.search(text).start()] if PARAGRAPH_RE.search(text) else ""
    body = "\n".join(f"<p{attributes}>{content}</p>" for attributes, content in blocks)
    tail_match = list(PARAGRAPH_RE.finditer(text))
    tail = text[tail_match[-1].end():] if tail_match else ""
    return head + body + tail


def write_in_sections(client, model: str, fact_sheet: dict, topic: dict, queue: dict,
                      item: dict, body: str = "") -> dict | None:
    """المقال كله على أقسام. None معناها إن قسم فشل → البند يترفض، مش يتمطّ.

    القرار النهائي (٣٠ ديسمبر): ورقة الحقائق + المتن كامل قدام كل قسم. توزيع الحقائق
    على الأقسام اتجرّب وطلع 122 كلمة (أسوأ من 332)، فاتشال.
    """
    facts_block = writing_sources(fact_sheet, topic.get("sources") or [], body)
    parts = []
    dropped = []
    written: list[str] = []
    for heading, brief in SECTION_PLAN:
        body_html = write_section(client, model, facts_block, brief, queue, item,
                                  written=written)
        if body_html is None:
            # القسم اللي مش مسنود بحقائق بيتشال، مش يتمطّ — والمجموع هو اللي بيحكم.
            dropped.append(heading or "المقدمة")
            continue
        body_html = ensure_paragraphs(body_html)
        written.append(common.strip_tags(body_html)[:600])
        parts.append(f'<h2 dir="rtl">{heading}</h2>\n{body_html}' if heading else body_html)
    if dropped:
        common.log_run(queue, "writer", "sections_partial",
                       "أقسام اتشالت لنقص الحقائق أو الحشو: " + "، ".join(dropped),
                       item["request_id"])
        common.save_queue(queue)
    if not parts:
        return None
    html = ensure_section_headings("\n".join(parts))
    title, labels, keywords = write_title(client, model, facts_block, topic, queue, item)
    return {
        "title": title,
        "labels": labels,
        "keywords_en": keywords,
        "html": html,
        "text": common.strip_tags(html),
        "sources": [{"name": source["name"], "url": source["url"]}
                    for source in (topic.get("sources") or [])[:3]],
        "sections": True,
    }


# ---- منع تكرار اللي منشور على المدونة ----
# المدونة بقى فيها سلسلة نشر واحدة (الغرفة)، بس نفس القصة بتوصل من ترندات مختلفة.
# الفحص هنا قبل الكتابة، على عناوين فيد المدونة الحية، مش على طابورنا — الطابور
# مابيعرفش حاجة عن البوستات اللي نزلت من مسار تاني.
BLOG_FEED = "https://ain-alkhabar-news.blogspot.com/feeds/posts/default?alt=json&max-results=25"
DUPLICATE_SHARED_TOKENS = 3
DUPLICATE_CONTAINMENT = 0.5
TITLE_STOP_WORDS = {
    "في", "من", "على", "إلى", "عن", "مع", "بعد", "قبل", "بين", "أن", "إن", "التي",
    "الذي", "هذه", "هذا", "كما", "حتى", "قد", "ما", "لا", "لم", "هو", "هي", "وقال",
    "قال", "ضد", "أمام", "خلال", "حول", "عند", "كل", "بعض",
}


def title_token(word: str) -> str:
    """جذر خفيف: شيل و/ف في الأول و«ال» التعريف، عشان «والحوثيون» = «الحوثيون» = «حوثيون»."""
    stem = str(word or "").strip()
    if len(stem) > 3 and stem[0] in "وف":
        stem = stem[1:]
    if len(stem) > 3 and stem.startswith("ال"):
        stem = stem[2:]
    return stem


def title_tokens(text: str) -> set[str]:
    """كلمات العنوان المعتبرة: من غير حروف الجر والكلمات الوظيفية."""
    words = re.split(r"\s+", common.normalize_ar(str(text or "")))
    stems = {title_token(word) for word in words}
    return {stem for stem in stems if len(stem) >= 3 and stem not in TITLE_STOP_WORDS}


def blog_recent_titles(limit: int = 25) -> list[tuple[str, str]]:
    """آخر عناوين المدونة الحية (عنوان، رابط). فشل القراءة مش سبب لرمي الخبر."""
    try:
        payload = common.http_get(BLOG_FEED, timeout=20)
        data = json.loads(payload.decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - الفحص مساعد
        print(f"[writer] تعذّر قراءة فيد المدونة ({type(exc).__name__})", flush=True)
        return []
    entries = []
    for entry in ((data.get("feed") or {}).get("entry") or [])[:limit]:
        if not isinstance(entry, dict):
            continue
        title = str((entry.get("title") or {}).get("$t") or "").strip()
        url = ""
        for link in entry.get("link") or []:
            if isinstance(link, dict) and link.get("rel") == "alternate":
                url = str(link.get("href") or "")
        if title:
            entries.append((title, url))
    return entries


def duplicate_on_blog(title: str, entries: list[tuple[str, str]]) -> tuple[str, str] | None:
    """نفس القصة المنشورة: ٣ كلمات مشتركة على الأقل و٥٠٪ احتواء في العنوان الأقصر."""
    tokens = title_tokens(title)
    if len(tokens) < DUPLICATE_SHARED_TOKENS:
        return None
    for blog_title, url in entries:
        other = title_tokens(blog_title)
        if not other:
            continue
        shared = tokens & other
        if (len(shared) >= DUPLICATE_SHARED_TOKENS
                and len(shared) / min(len(tokens), len(other)) >= DUPLICATE_CONTAINMENT):
            return blog_title, url
    return None


QUOTE_PATTERN = re.compile(r"«([^»]{1,400})»")


def _speech_quote(text: str) -> bool:
    """اقتباس كلام فعلاً، مش اسم برنامج ولا رابط ولا تسمية رسمية."""
    lowered = str(text or "").lower()
    if "http" in lowered or "www." in lowered or lowered.count("/") >= 2:
        return False
    if not re.search(r"[\u0600-\u06FF]", lowered) and len(common.normalize_ar(text).split()) <= 3:
        return False
    if len(common.normalize_ar(text).split()) <= 2:
        return False
    return not editor.looks_like_name(text)


def quote_source_name(quote: str, sources: list[dict]) -> str:
    """اسم المصدر اللي نصه فيه الاقتباس ده (أو سلسلة فاضية لو مش موجود في أي مصدر)."""
    needle = common.normalize_ar(quote)[:60]
    if len(needle) < 12:
        return ""
    for source in sources:
        name = str(source.get("name") or "").strip()
        if name and needle in common.normalize_ar(source.get("text")):
            return name
    return ""


def repair_quotes(article: dict, item: dict) -> tuple[int, int]:
    """اقتباس من غير اسم مصدره: يتسمى من نص المصدر، وإلا يتحوّل كلام غير مباشر.

    الحادثة (٢ يناير ٢٠٢٧): بندين (NR-20270102-0002 و0003) اتقفلوا على بوابة «quotes»
    في ساعتين، الاتنين «اقتباس بدون اسم مصدره». البوابة عملت شغلها صح، بس الخبر ضاع
    بعد محاولتين. القرار: الإصلاح في الكاتب — الاقتباس يتكتب ومعاه اسم مصدره من نص
    المصدر، ولو مش معروف مين صاحبه يتحوّل كلام غير مباشر. ضياع الخبر أسوأ من صياغة
    غير مباشرة. البوابة نفسها ما اتلمستش.
    """
    html = str(article.get("html") or "")
    if "«" not in html:
        return 0, 0
    sources = editor.load_source_texts(str(item.get("request_id") or ""))
    names = [str(source.get("name") or "").strip() for source in sources]
    names += [str(source.get("name") or "").strip() for source in (article.get("sources") or [])]
    names = [name for name in names if name]
    normalized_names = [common.normalize_ar(name) for name in names]
    named = 0
    indirect = 0
    parts = re.split(r"(?i)</p>", html)
    for index, part in enumerate(parts):
        plain = common.strip_tags(part)
        if "«" not in plain:
            continue
        plain_norm = common.normalize_ar(plain)
        # الباراجراف بيسمّي مصدره خلاص: مفيش حاجة نعملها
        if any(name and name in plain_norm for name in normalized_names):
            continue
        speech = [match.group(1).strip() for match in QUOTE_PATTERN.finditer(plain)
                  if _speech_quote(match.group(1))]
        if not speech:
            continue
        matched = ""
        for text in speech:
            matched = quote_source_name(text, sources)
            if matched:
                break
        if matched:
            parts[index] = part + f"، حسب {matched}."
            named += 1
        else:
            for text in speech:
                part = part.replace(f"«{text}»", text)
            parts[index] = part
            indirect += 1
    if named or indirect:
        article["html"] = "</p>".join(parts)
        article["text"] = common.strip_tags(article["html"])
    return named, indirect


def handler(queue: dict, item: dict | None) -> None:
    if item is None:
        raise common.Fatal("الكاتب محتاج كود شغلانة: --request-id.")
    topic = item.get("topic") or {}
    sources = drop_banned_sources(queue, item, topic.get("sources") or [])
    if not sources:
        raise common.Rejection("الطلب وصل الكاتب بدون مصادر، فرجع للرادار.",
                               target_stage="radar")
    # مصدر واحد بقى كافي (قرار ٢ يناير ٢٠٢٧): الرمي كان بيحصل لأن العد كان بيحسب
    # صفحات راجعة فاضية على إنها مصادر، والبند اللي فضل بمصدر واحد حقيقي كان يترمي.
    if len(sources) == 1:
        common.log_run(queue, "writer", "single_real_source",
                       "البند وصل بمصدر واحد — بيتكتب منه ويتسجل single_real_source، "
                       "مش يترمي.", item["request_id"])
    common.begin(item, "writer")
    common.save_queue(queue)

    block, thin, infos = build_sources_block(sources, item["request_id"])
    record_sources(queue, item, editor.load_source_texts(str(item["request_id"])))
    # (ب) سجل القراءة بيتحفظ مع كل محاولة، مش بس لما الكاتب ينجح: من غيره بنفقد
    # دليل «الكاتب قرأ إيه بالظبط» لأي بند اترفض (٣٠ ديسمبر: 0013 و0014 و0015).
    source_path = f"newsroom/sources/{item['request_id']}.json"
    if (common.SOURCES_DIR / f"{item['request_id']}.json").is_file():
        common.git_commit([source_path],
                          f"newsroom: نصوص مصادر {item['request_id']} (سجل القراءة)")
    for host in thin:
        count = common.note_thin_source(queue, host)
        print(f"[writer] {host} رجّع نص فاضي ({count}/{common.THIN_HOST_LIMIT})", flush=True)
    tried = [i for i in infos if i.get("browser") is not None]
    if tried:
        detail = "، ".join(f"{host_of(i['url'])}: جلب {i['plain']} حرف ← متصفح {i['browser']} حرف"
                          f" (النهاية {i['final']})" for i in tried)
        common.log_run(queue, "writer", "thin_sources",
                       f"مصادر رجعت نص فاضي فجرّبنا المتصفح — {detail}", item["request_id"])
        print(f"[writer] محاولة المتصفح: {detail}", flush=True)
    if thin or tried:
        common.save_queue(queue)
    # المصدر اللي نصه أقل من SOURCE_MIN_USABLE_CHARS اتشال من البلوك، فلازم يتشال من
    # العد كمان (قرار ٢ يناير ٢٠٢٧): كان بيتحسب «مقروء»، فسطر الرفض يقول «اتلقى ٢
    # مصدر مقروء» وهو واحد، وبوابة المصدر الرسمي الواحد تتقفل بمصدر فاضي على دومين تاني.
    dropped = [info for info in infos
               if (info.get("final") or 0) < SOURCE_MIN_USABLE_CHARS]
    if dropped:
        hosts = sorted({host_of(str(info.get("url") or "")) for info in dropped})
        common.log_run(queue, "writer", "sources_dropped",
                       f"شيلنا {len(dropped)} مصدر نصه أقل من {SOURCE_MIN_USABLE_CHARS} حرف "
                       f"({('، '.join(hosts) or 'مفيش')}) — مش مصادر ومش محسوبة مقروءة.",
                       item["request_id"])
        common.save_queue(queue)
    source_words = len(block.split())
    # الأرضية بتعرف مادة الخبر: أقل من ٩٠٠ كلمة مادة = خبر رفيع، وأرضيته ٢٠٠
    # مش ٢٥٠ (قرار ٣١ ديسمبر).
    topic = {**topic, "source_words": source_words}
    single_source = bool((item.get("topic") or {}).get("single_source"))
    readable = [info for info in infos
                if (info.get("final") or 0) >= SOURCE_MIN_USABLE_CHARS]
    readable_hosts = sorted({host_of(str(info.get("url") or "")) for info in readable})
    official_single = (
        len(readable_hosts) == 1
        and any(marker in readable_hosts[0] for marker in OFFICIAL_SOURCE_HOSTS)
        and len(block) >= OFFICIAL_SOURCE_MIN_CHARS
        and bool(re.search(r"\d", block))
    )
    if official_single:
        # مصدر رسمي واحد + تفاصيل قابلة للتحقق: مقبول، ومسجّل باسمه في اللوج.
        common.log_run(queue, "writer", "single_official_source",
                       f"مصدر رسمي واحد ({readable_hosts[0]}) بـ{len(block)} حرف وفيه "
                       f"أرقام/تواريخ قابلة للتحقق — البند بيتكتب ويتسجل single_official_source.",
                       item["request_id"])
        common.save_queue(queue)
    elif single_source and len(block) >= SINGLE_SOURCE_MIN_CHARS:
        common.log_run(queue, "writer", "single_source",
                       f"مصدر واحد مقروء ({len(block)} حرف) والترند من "
                       f"{(item.get('topic') or {}).get('source_outlets')} منافذ — "
                       "البند بيتكتب ويتسجل single_source.", item["request_id"])
        common.save_queue(queue)
    elif str(item.get("written_by") or "") == "agent":
        # بند كتبه الوكيل: الفحص القبلي بتاعه (قراءة المصادر وحساب كلماتها) اتعمل
        # قبل الكتابة، والنص متفق عليه. بوابة الحد الأدنى للمادة الخام بتحكم على ملف المصادر اللي
        # جمعه الرادار، مش على اللي الوكيل قرياه، فمينفعش ترمي شغل مكتوب.
        common.log_run(queue, "writer", "agent_written_skip_source_gate",
                       f"البند مكتوب بيد الوكيل ({source_words} كلمة في ملف المصادر) — "
                       "بوابة الحد الأدنى للمادة الخام مش بتتطبق على نص الوكيل.",
                       item["request_id"])
        common.save_queue(queue)
    elif source_words < MIN_SOURCE_WORDS:
        reason = (f"مصادر ناقصة (مادة خام): نصوص المصادر {source_words} كلمة وأقل من الحد "
                  f"{MIN_SOURCE_WORDS} بعد محاولة المتصفح — الخبر اترمى قبل ما نحرق محاولات "
                  "على حشو، ومفيش كتابة من ملخص.")
        # تفصيل سبب الرفض: كام مصدر اتلقى، وكام منهم مستقل، وإيه اللي ناقص.
        detail = (f"اتلقى {len(readable)} مصدر مقروء، منهم {len(readable_hosts)} مستقل "
                  f"({('، '.join(readable_hosts) or 'مفيش')})")
        if len(readable_hosts) < 2:
            detail += "؛ ناقص: مصدر تاني مستقل (أو مصدر رسمي واحد بتفاصيل قابلة للتحقق)"
        else:
            detail += f"؛ ناقص: مادة كافية (المطلوب {MIN_SOURCE_WORDS} كلمة خام)"
        reason += f" ({detail})"
        if single_source:
            reason += (f" [single_source: مصدر واحد مقروء بـ{len(block)} حرف، "
                       f"والحد {SINGLE_SOURCE_MIN_CHARS} حرف]")
        common.drop_item(queue, item, "writer", reason)
        common.save_queue(queue)
        common.log_run(queue, "writer", "dropped", reason, item["request_id"])
        common.git_commit(["newsroom/queue.json"],
                          f"newsroom: رمي {item['request_id']} لنقص المصادر")
        print(json.dumps({"request_id": item["request_id"], "dropped": True,
                          "reason": reason}, ensure_ascii=False), flush=True)
        return

    client, model = common.ai_client()
    # ملاحظة المحرر على المحاولة السابقة بتتكتب للكاتب صريحة، عشان مايكررهاش
    note = str(item.get("last_error_ar") or "").strip()
    editor_note = (f"ملاحظة المحرر على المحاولة السابقة (لازم تتجنبها في الكتابة الجديدة): {note[:400]}"
                   if note else "")
    if note and "أقل من الحد" in note:
        # ممنوع توجيه بيقول «اكتب أطول»: ده بيخرّج حشو. المطلوب مادة أكتر أو رمي الخبر.
        editor_note = (
            f"المحاولة السابقة رجعت أقصر من الحد المطلوب ({note[:200]}). "
            "ممنوع تطويل الكلام أو الحشو أو التكرار: استخرج من المصادر حقائق أكتر لو فيه، "
            "ولو المادة مش كافية ارجّع JSON فيه "
            '{{"insufficient": true, "reason": "سبب مختصر"}} بدل مقال أطول.')
    if note and ("تشابه" in note or "جملة قريبة" in note):
        # إعادة الصياغة على نفس المحتوى بتفشل تاني. المطلوب زاوية مختلفة + ممنوع نسخ القوائم.
        editor_note += (
            "\nقواعد إضافية لهذه المحاولة (رفض سابق بسبب التشابه):\n"
            "- غيّر الزاوية: اكتب الخبر من زاوية تهم القارئ المصري (خدمية أو سياقية أو ما تعنيه التفاصيل له)،\n"
            "  مش نفس المحتوى بصياغة تانية.\n"
            "- ممنوع نسخ قائمة أسماء أو فريق عمل أو أماكن زي ما هي: اذكر اسمين أو تلاتة بالحد الأقصى\n"
            "  جوه جملة من تأليفك، وسيب الباقي.")
    # كاش ورقة الحقائق (قرار ١ يناير): كانت بتتعاد كل محاولة من الأول = نداء موديل
    # مهدور لكل إعادة. بنخزنها مع البند ونعيد استخدامها لو المصادر هي هي.
    cached = item.get("fact_sheet") or {}
    if (cached.get("block_hash") == _block_hash(block)
            and (cached.get("sheet") or {}).get("facts")):
        fact_sheet = cached.get("sheet") or {}
        common.log_run(queue, "writer", "fact_sheet_cached",
                       f"ورقة الحقائق من الكاش ({len(fact_sheet.get('facts') or [])} حقيقة) — "
                       "مفيش نداء موديل جديد.", item["request_id"])
    else:
        fact_sheet = build_fact_sheet(client, model, block, queue, item)
        if fact_sheet:
            item["fact_sheet"] = {"block_hash": _block_hash(block), "sheet": fact_sheet}
            common.save_queue(queue)
    if fact_sheet:
        # الكتابة من الحقائق بس: نص المصدر مابيعديش للكاتب في مرحلة الكتابة، فمفيش
        # جملة يتنقلها. لو التفكيك فشل نرجع للنص الخام زي الأول.
        writing_block = writing_sources(fact_sheet, sources, block)
        common.log_run(queue, "writer", "fact_sheet",
                       f"ورقة حقائق فيها {len(fact_sheet['facts'])} حقيقة — الكتابة من الحقائق "
                       "مش من نص المصدر", item["request_id"])
        common.save_queue(queue)
    else:
        writing_block = block
    payload = None
    # المحاولة الأولى نداء واحد (رخيص)، ولو رجعت قصيرة المحاولة اللي بعدها بتبني
    # المقال على أقسام: ٦ نداءات، كل واحد على حقائق الورقة. كده البند اللي بيفشل
    # بيدفع التكلفة، والبند اللي بينجح من أول مرة مايدفعهاش.
    previous_attempts = int((item.get("attempts") or {}).get("writer", 0) or 0)
    # الوضع المقسم (٤ نداءات) بقى للمحاولة التالتة بدل التانية: أول إعادة كانت بتحوّل
    # البند من نداء واحد لـ٤ نداءات وبتاكل الحصة (قرار ١ يناير).
    if fact_sheet and previous_attempts >= 2:
        payload = write_in_sections(client, model, fact_sheet, topic, queue, item, block)
        if payload is not None:
            common.log_run(queue, "writer", "sections",
                           f"المقال اتكتب على {len(SECTION_PLAN)} أقسام، كل قسم على حقائق "
                           "ورقة الحقائق.", item["request_id"])
            common.save_queue(queue)
    if payload is None:
        prompt = PROMPT.format(original_heading=ORIGINAL_HEADING,
                               first_source=sources[0]["name"],
                               labels="، ".join(LABELS),
                               editor_note=editor_note,
                               sources=writing_block)
        payload = call_model_json(client, model, prompt, temperature=0.45, max_tokens=6000,
                                  queue=queue, item=item, label="المقال")
    if isinstance(payload, dict) and payload.get("salvaged"):
        # الرد النصي غالبًا مش فيه روابط: المقال اتبنى من ورقة حقائق المصادر دي، فإسنادها صحيح.
        if not payload.get("sources"):
            payload["sources"] = [{"name": source["name"], "url": source["url"]} for source in sources]
        if not payload.get("labels"):
            payload["labels"] = []
    if isinstance(payload, dict) and payload.get("insufficient") and fact_sheet:
        # ورقة الحقائق ممكن تكون هي القصيرة، مش المصادر. الحادثة (٢٩ ديسمبر): NR-20261228-0008
        # اترمت «مصادر غير كافية» لأن ورقة الحقائق مكنتش كافية للطول، والمصادر نفسها كانت
        # كافية (المقال القديم ٤٠٣ كلمة). قبل أي رمي بنعيد الكتابة من نص المصادر الكامل.
        print("[writer] ورقة الحقائق مش كافية — إعادة الكتابة من نص المصادر الكامل", flush=True)
        common.log_run(queue, "writer", "fact_sheet_thin",
                       "ورقة الحقائق مكنتش كافية للكتابة، أعدنا الطلب على نص المصادر الكامل "
                       "قبل ما نرمي الخبر.", item["request_id"])
        common.save_queue(queue)
        payload = call_model_json(client, model,
                                  PROMPT.format(original_heading=ORIGINAL_HEADING,
                                                first_source=sources[0]["name"],
                                                labels="، ".join(LABELS),
                                                editor_note=editor_note,
                                                sources=block),
                                  temperature=0.45, max_tokens=6000,
                                  queue=queue, item=item, label="المقال من المصادر")
    if isinstance(payload, dict) and payload.get("insufficient"):
        # قبل الرمي: مصدر تالت من قائمة مسموحة. لو لقيناه نعيد الطلب مرة واحدة بيه،
        # ولو ملقيناه يترمي زي الأول (٣٠ ديسمبر: التحويل ٢٧٪ والهدف ٤٥–٥٠٪).
        extra = find_extra_source(topic, item)
        if extra:
            sources = list(sources) + [extra]
            topic = {**topic, "sources": list(topic.get("sources") or []) + [extra]}
            item["topic"] = topic
            # الدالة بترجّع ٣ قيم؛ فكّها لقيمتين كان بيرمي ValueError وقت
            # مسار «مصدر إضافي قبل الرمي» — يعني المحاولة اللي المفروض تنقذ البند
            # كانت بتوقع الشغلانة بدل ما تعيد الطلب.
            block, _thin, _infos = build_sources_block(sources, str(item.get("request_id") or ""))
            common.log_run(queue, "writer", "extra_source",
                           f"مصدر إضافي قبل الرمي: {extra['name']} — {extra['url']}",
                           item["request_id"])
            common.save_queue(queue)
            payload = call_model_json(client, model,
                                      PROMPT.format(original_heading=ORIGINAL_HEADING,
                                                    first_source=sources[0]["name"],
                                                    labels="، ".join(LABELS),
                                                    editor_note=editor_note,
                                                    sources=block),
                                      temperature=0.45, max_tokens=6000,
                                      queue=queue, item=item, label="المقال بمصدر إضافي")
    if isinstance(payload, dict) and payload.get("insufficient"):
        reason = (f"مصادر غير كافية للكتابة: {str(payload.get('reason') or '')[:200]} — "
                  "الخبر اترمى، ومفيش كتابة من ملخص.")
        common.drop_item(queue, item, "writer", reason)
        common.save_queue(queue)
        common.log_run(queue, "writer", "dropped", reason, item["request_id"])
        common.git_commit(["newsroom/queue.json"],
                          f"newsroom: رمي {item['request_id']} لنقص المصادر")
        print(json.dumps({"request_id": item["request_id"], "dropped": True,
                          "reason": reason}, ensure_ascii=False), flush=True)
        return
    if isinstance(payload, dict) and isinstance(payload.get("html"), str):
        fixed_html, fixes = spelling.fix_text(str(payload["html"]),
                                              [{"text": block}])
        if fixes:
            payload["html"] = fixed_html
            payload["text"] = common.strip_tags(fixed_html)
            common.log_run(queue, "writer", "spelling_fix",
                           "تصحيح إملائي تلقائي: " + "، ".join(f"«{a}» ← «{b}»" for a, b in fixes[:6]),
                           item["request_id"])
            common.save_queue(queue)
    allowed = allowed_number_values(fact_sheet, item["request_id"])
    if isinstance(payload, dict) and isinstance(payload.get("html"), str):
        fixed = use_digits(str(payload["html"]), allowed)
        if fixed != payload["html"]:
            payload["html"] = fixed
            payload["text"] = common.strip_tags(fixed)
            common.log_run(queue, "writer", "digits",
                           "أعداد مكتوبة بالحروف اتحولت لأرقام لاتينية قبل التحقق.", item["request_id"])
            common.save_queue(queue)
    required = required_article_words(source_words, topic)
    article = None
    short_error = None
    min_headings = required_sections(fact_sheet) if isinstance(payload, dict) and payload.get("sections") else None
    # قرار ٢ يناير ٢٠٢٧ (القاعدة المكتوبة): أي مقال تحت الأرضية يعدّي على التمديد قبل
    # أي رفض تاني. الأقسام الناقصة والعناوين مش سبب لرمي مقال قصير — التمديد ممكن
    # يصلّحهم كمان. قبل كده كان أي رفض غير «أقل من الحد» بيطلع `raise` فورًا،
    # والتمديد عمره ما اتندى في الحالة دي.
    try:
        article = validate(payload, topic, min_headings)
    except common.RobotError as exc:
        article, short_error = None, exc
    article, short_error = ensure_floor(payload, article, required, client=client, model=model,
                                        material=writing_block, queue=queue, item=item,
                                        topic=topic, min_headings=min_headings, error=short_error)
    if article is None or article["word_count"] < required:
        before = article["word_count"] if article else common.word_count(
            common.strip_tags(str(payload.get("html") or "")) or str(payload.get("text") or ""))
        # رقم القصير بيتسجل على البند عشان apply_failure تفرّق بين بند ناقص شوية
        # (٣٠٠–الأرضية) وبند قصير فعلاً: الأول يتعلّم short ويفضل في الطابور.
        item["short_words"] = int(before or 0)
        item["short_floor"] = int(required or 0)
        common.log_run(queue, "writer", "too_short",
                       f"المقال {before} كلمة والمطلوب {required} — رجع للكاتب بعد محاولة التمديد.",
                       item["request_id"])
        common.save_queue(queue)
        raise short_error or common.RobotError(
            f"المقال {before} كلمة وأقل من الحد {required}، فرجع للكاتب.",
            target_stage=common.STAGE_WRITER)
    if not single_source:
        check_material_ratio(article["word_count"], source_words)
    # المقال اللي بيكرر نفسه: قسمين بيقولوا نفس الخبر بصياغة تانية. الفحص بموديل شايف
    # الأقسام كلها مرة واحدة، لأن المقاييس اللفظية بتسيب التكرار الحقيقي (٠٫٣٥) وترفض
    # المقال السليم (٠٫٣٨) — قياس ٣٠ ديسمبر على 0005 مقابل 0002.
    repeats = repeated_sections(client, model, article["html"], queue, item)
    if repeats:
        detail = "، ".join(f"«{entry['a_heading']}» و«{entry['b_heading']}»"
                           + (f" ({entry['why']})" if entry["why"] else "")
                           for entry in repeats[:3])
        reason = (f"أقسام بتقول نفس الحكاية مرتين: {detail} — البند رجع للكاتب يكتب كل "
                  "قسم بمعلومة جديدة مش بإعادة صياغة.")
        common.log_run(queue, "writer", "repeated_sections", reason, item["request_id"])
        common.save_queue(queue)
        raise common.Rejection(reason, target_stage=common.STAGE_WRITER)
    empty_paragraphs = thin_paragraphs(client, model, article["html"], queue, item,
                                       article["word_count"])
    if empty_paragraphs:
        detail = "، ".join(f"فقرة {entry['n']}" + (f" ({entry['why']})" if entry["why"] else "")
                           for entry in empty_paragraphs[:4])
        reason = ("مقال قصير وفيه فقرات بلا معلومة: " + detail
                  + " — البند رجع للكاتب يشيل الحشو أو يجيب معلومة من المصادر.")
        common.log_run(queue, "writer", "thin_paragraphs", reason, item["request_id"])
        common.save_queue(queue)
        raise common.Rejection(reason, target_stage=common.STAGE_WRITER)
    check_padding(article["title"], article["text"])
    article = enforce_originality(article, item, queue, client, model, topic, allowed)
    named, indirect = repair_quotes(article, item)
    if named or indirect:
        common.log_run(queue, "writer", "quotes_repaired",
                       f"اقتباسات من غير اسم مصدر: {named} اتسمى من نص المصدر، "
                       f"و{indirect} اتحوّل كلام غير مباشر قبل المحرر.", item["request_id"])
        common.save_queue(queue)

    # العنوان بيغطي المتن؟ الفحص مساعد وبيسجّل بس — البند بينشر حتى لو لقى خبر تاني
    # مش مذكور في العنوان، والمحرر بيشوف الملاحظة ويصلّح العنوان لو حب (قرار ٢ يناير ٢٠٢٧).
    mismatch = title_body_mismatch(client, model, article["html"], article["title"],
                                   queue, item)
    if mismatch:
        stories = " · ".join(mismatch["stories"]) or "أخبار متعددة"
        note = (f"العنوان «{article['title']}» مش بيغطي كل المتن: {stories}"
                + (f" — مش مذكور في العنوان: {' · '.join(mismatch['missing'])}"
                   if mismatch["missing"] else "")
                + (f" — عنوان مقترح: «{mismatch['suggested_title']}»"
                   if mismatch["suggested_title"] else "")
                + " — البند نشر زي ما هو، دي ملاحظة للمحرر.")
        item["title_body_note"] = mismatch
        common.log_run(queue, "writer", "title_body_mismatch", note, item["request_id"])
        common.save_queue(queue)

    src_line = ""
    if article["sources"]:
        src_line = ('\n<p dir="rtl" class="src-line"><small>المصدر: '
                    + " · ".join(f'<a href="{s["url"]}" rel="nofollow noopener">{s["name"]}</a>'
                                 for s in article["sources"])
                    + "</small></p>")
    article["html"] = article["html"] + src_line
    # الأرضية اللي قبلنا بيها المقال. المحرر بيستخدمها بدل ما يعيد حسابها، لأن
    # topic.source_words بيتغيّر بعد الكتابة فالمحرر كان بيرفض مقال الكاتب قبله
    # (٢ يناير ٢٠٢٧: 0008 — الكاتب قبل ٢٠٥ كلمة والمحرر طلب ٢٥٠ فلفّ ٤ مرات).
    article["words_floor"] = int(required)
    item["article"] = article
    common.advance(item, "writer", common.STAGE_ILLUSTRATOR,
                   f"الكاتب سلّم مقال «{article['title']}» ({article['word_count']} كلمة، "
                   f"{len(article['sources'])} مصادر).")
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json", f"newsroom/sources/{item['request_id']}.json"],
                      f"newsroom: كاتب كتب {item['request_id']}")
    print(json.dumps({"request_id": item["request_id"], "title": article["title"],
                      "words": article["word_count"]}, ensure_ascii=False), flush=True)


def drop_if_duplicate(queue: dict, item: dict) -> bool:
    """يرمي البند لو نفس القصة منشورة على المدونة. True معناها اترمى.

    الفحص هنا (مش جوه handler) عشان مايتنفذش في التستات اللي بتنادي handler
    مباشرة، ومايعملش طلب شبكة في كل تشغيل تجريبي.
    """
    topic = item.get("topic") or {}
    duplicate = duplicate_on_blog(str(topic.get("title") or ""), blog_recent_titles())
    if not duplicate:
        return False
    reason = (f"القصة منشورة على المدونة بالفعل: «{duplicate[0]}» — "
              f"{duplicate[1] or 'بلا رابط'} — فالبند اترمى قبل الكتابة بدل ما ننشر "
              "قصة مكررة.")
    common.drop_item(queue, item, "writer", reason)
    common.save_queue(queue)
    common.log_run(queue, "writer", "duplicate_blog", reason, item["request_id"])
    common.git_commit(["newsroom/queue.json"],
                      f"newsroom: رمي {item['request_id']} لتكرار على المدونة")
    print(json.dumps({"request_id": item["request_id"], "dropped": True,
                      "reason": reason}, ensure_ascii=False), flush=True)
    return True


def main() -> int:
    def run(queue: dict, item: dict | None) -> None:
        if item is not None and drop_if_duplicate(queue, item):
            return
        handler(queue, item)

    return common.robot_main("writer", run)


if __name__ == "__main__":
    sys.exit(main())
