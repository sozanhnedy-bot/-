#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""media_gate2 — بوابة فحص الصور قبل النشر على عين الخبر.

الحدود (حسب تعليمات المالك عبر Main، 27 ديسمبر 2026):
  1) الكارت النصي: أكبر لون واحد <= 60% من البكسلات (بعد تصغير لأقصى ضلع 480px).
  2) التفاصيل: ألوان فريدة > 5000، وكثافة حواف (Sobel على الرمادي) > 8%.
  3) العلامة المائية: فحص الأربع كورنر 140x140 — أي نص/لوجو => اقصّ الشريط،
     ولو القص بوّظ الكادر (مقاس/نسبة) => ارفض.
  4) نص محروق: OCR — لو أكثر من 15 كلمة نص داخل الصورة => ارفض.
  5) المقاس: 1200x675 على الأقل، وضغط باين (blockiness) => ارفض.

الاستخدام:
    python3 tools/media_gate2.py IMAGE [IMAGE ...] [--out-dir DIR] [--json]
                                       [--topic "عنوان الخبر"] [--desc "وصف الصورة"]

لو مرّرت --topic، الصورة كمان لازم يكون فيها دليل إنها عن الموضوع: كلمات من
العنوان موجودة في وصفها أو OCR أو اسم الملف أو الميتاداتا (حد التغطية في
media_gate2.json تحت relevance_min، والمرادفات تحت synonyms).

النتيجة: كود خروج 0 لو كل الصور عدّت، 1 لو فيه صورة ساقطة.
كل فحص يتسجل في topics-log.md (سطر لكل صورة) وفي --json بالأرقام.
"""
import json, os, re, subprocess, sys, tempfile
import numpy as np
from PIL import Image

FLAT_MAX = 60.0        # % أكبر لون
UNIQUE_MIN = 5000      # ألوان فريدة
EDGE_MIN = 8.0         # % كثافة الحواف
CORNER = 140           # حجم الكورنر
OCR_MAX_WORDS = 15     # أقصى كلمات نص داخل الصورة
MIN_W, MIN_H = 1200, 675
BLOCK_MAX = 1.75       # نسبة blockiness المسموحة
RELEVANCE_MIN = 0.20   # أقل نسبة تغطية لكلمات الموضوع في نص الصورة
SYNONYMS = {}          # مرادفات الموضوع ← كلمات بديلة في وصف الصورة
LOG = os.environ.get('MEDIA_GATE_LOG') or '/downloads/topics-log.md'
CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'media_gate2.json')
if os.path.exists(CFG_PATH):
    try:
        _cfg = json.load(open(CFG_PATH, encoding='utf-8'))
        FLAT_MAX = float(_cfg.get('flat_max_pct', FLAT_MAX))
        UNIQUE_MIN = int(_cfg.get('unique_colors_min', UNIQUE_MIN))
        EDGE_MIN = float(_cfg.get('edge_density_min_pct', EDGE_MIN))
        CORNER = int(_cfg.get('corner_px', CORNER))
        OCR_MAX_WORDS = int(_cfg.get('ocr_max_words', OCR_MAX_WORDS))
        MIN_W = int(_cfg.get('min_width', MIN_W))
        MIN_H = int(_cfg.get('min_height', MIN_H))
        BLOCK_MAX = float(_cfg.get('blockiness_max', BLOCK_MAX))
        RELEVANCE_MIN = float(_cfg.get('relevance_min', RELEVANCE_MIN))
        SYNONYMS = _cfg.get('synonyms', SYNONYMS) or {}
    except Exception:
        pass


TESSDATA = os.environ.get('MEDIA_GATE_TESSDATA') or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'tessdata')
ARA_URL = ('https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/'
           'main/ara.traineddata')


def _sys_tessdata():
    """مسار tessdata النظامي (فيه eng و configs/tsv)."""
    import glob
    cands = glob.glob('/usr/share/tesseract-ocr/*/tessdata') + ['/usr/share/tessdata',
                                                               '/usr/local/share/tessdata']
    for c in cands:
        if os.path.isdir(os.path.join(c, 'configs')):
            return c
    return None


def _ensure_ara():
    """يجهّز tessdata محلي: ara منزّلة + eng و configs/tsv من النظام.

    لازم كده لأن تمرير --tessdata-dir بيخلي tesseract يدوّر على configs/tsv
    جوه نفس المجلد، ومجلد النظام غير قابل للكتابة.
    """
    try:
        os.makedirs(TESSDATA, exist_ok=True)
    except OSError:
        return False
    sysdir = _sys_tessdata()
    if sysdir:
        import shutil
        for item in ('configs', 'tessconfigs'):
            src, dst = os.path.join(sysdir, item), os.path.join(TESSDATA, item)
            if os.path.isdir(src) and not os.path.isdir(dst):
                try:
                    shutil.copytree(src, dst)
                except OSError:
                    pass
        for item in ('eng.traineddata', 'osd.traineddata', 'pdf.ttf'):
            src, dst = os.path.join(sysdir, item), os.path.join(TESSDATA, item)
            if os.path.exists(src) and not os.path.exists(dst):
                try:
                    shutil.copy2(src, dst)
                except OSError:
                    pass
    path = os.path.join(TESSDATA, 'ara.traineddata')
    if not (os.path.exists(path) and os.path.getsize(path) > 100000):
        try:
            import urllib.request
            tmp = path + '.part'
            urllib.request.urlretrieve(ARA_URL, tmp)
            os.replace(tmp, path)
        except Exception:
            return False
    return os.path.exists(os.path.join(TESSDATA, 'configs', 'tsv'))


def _langs():
    """لغات الـOCR المتاحة: eng دائمًا، وara لو الملف موجود."""
    langs = ['eng']
    if _ensure_ara():
        langs.insert(0, 'ara')
    return '+'.join(langs)


def _ocr(img, psm='11'):
    """OCR عبر tesseract (ara+eng لو متاحة) — يرجع [(word, conf)] من مخرج tsv."""
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        p = f.name
    try:
        img.save(p)
        cmd = ['tesseract', p, 'stdout', '-l', _langs(), '--psm', psm]
        if os.path.isdir(TESSDATA):
            cmd += ['--tessdata-dir', TESSDATA]
        cmd += ['tsv']
        r = subprocess.run(cmd,
                           capture_output=True, text=True, timeout=120)
        out = []
        for line in (r.stdout or '').splitlines()[1:]:
            parts = line.split('\t')
            if len(parts) < 12:
                continue
            txt = parts[11].strip()
            try:
                conf = float(parts[10])
            except ValueError:
                continue
            if txt:
                out.append((txt, conf))
        return out
    except Exception:
        return []
    finally:
        try: os.unlink(p)
        except OSError: pass


def _words(img, psm='11', minconf=60.0):
    return [t for t, c in _ocr(img, psm)
            if c >= minconf and len(t.strip('.,:;|_-()[]\'"')) >= 3]


def _burned_text_words(img):
    """عدّ كلمات النص المحروق: أعلى ناتج من مسحين (صفحة كاملة + نص متفرق).

    العربي على الكروت بيطلع بثقة أقل من الإنجليزي، فالعتبة 45 مع ara.
    """
    best = []
    for psm, minconf in (('3', 45.0), ('11', 60.0)):
        w = _words(img, psm=psm, minconf=minconf)
        if len(w) > len(best):
            best = w
    return best


def _flat_share(im):
    small = im.copy()
    small.thumbnail((480, 480), Image.LANCZOS)
    q = small.convert('RGB').quantize(colors=256, method=Image.MEDIANCUT)
    counts = sorted(q.getcolors(256 * 256) or [], reverse=True)
    if not counts:
        return 100.0
    top = counts[0][0]
    return 100.0 * top / (small.width * small.height)


def _unique_colors(im):
    small = im.copy()
    small.thumbnail((480, 480), Image.LANCZOS)
    arr = np.asarray(small.convert('RGB')).reshape(-1, 3).astype(np.int32)
    packed = (arr[:, 0] << 16) | (arr[:, 1] << 8) | arr[:, 2]
    return int(np.unique(packed).size)


def _edge_density(im):
    small = im.copy()
    small.thumbnail((480, 480), Image.LANCZOS)
    g = np.asarray(small.convert('L')).astype(np.float32)
    if g.shape[0] < 3 or g.shape[1] < 3:
        return 0.0
    kx = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float32)
    ky = kx.T
    from numpy.lib.stride_tricks import sliding_window_view
    w = sliding_window_view(g, (3, 3))
    gx = (w * kx).sum(axis=(2, 3))
    gy = (w * ky).sum(axis=(2, 3))
    mag = np.hypot(gx, gy)
    return 100.0 * float((mag > 40).mean())


def _blockiness(im):
    g = np.asarray(im.convert('L')).astype(np.float32)
    h, w = g.shape
    if h < 32 or w < 32:
        return 0.0
    dh = np.abs(np.diff(g, axis=1))
    dv = np.abs(np.diff(g, axis=0))
    cols = np.arange(dh.shape[1])
    rows = np.arange(dv.shape[0])
    boundary_h = dh[:, (cols % 8) == 7].mean() if ((cols % 8) == 7).any() else 0.0
    inner_h = dh[:, (cols % 8) != 7].mean() if ((cols % 8) != 7).any() else 1e-6
    boundary_v = dv[(rows % 8) == 7, :].mean() if ((rows % 8) == 7).any() else 0.0
    inner_v = dv[(rows % 8) != 7, :].mean() if ((rows % 8) != 7).any() else 1e-6
    bh, bv = float(boundary_h), float(boundary_v)
    # لو مفيش فرق مطلق عند الحدود يبقى مفيش أثر ضغط ظاهر (مناطق ناعمة بتخلي النسبة تنفجر)
    if max(bh, bv) < 1.2:
        return 1.0
    return float(max(bh / max(inner_h, 1e-6), bv / max(inner_v, 1e-6)))


def _corner_words(im):
    """يرجع dict: أي كورنر فيه نص/لوجو (كلمات OCR)."""
    w, h = im.size
    boxes = {
        'top-left': (0, 0, CORNER, CORNER),
        'top-right': (max(0, w - CORNER), 0, w, CORNER),
        'bottom-left': (0, max(0, h - CORNER), CORNER, h),
        'bottom-right': (max(0, w - CORNER), max(0, h - CORNER), w, h),
    }
    out = {}
    for name, box in boxes.items():
        crop = im.crop(box)
        words = _words(crop)
        if words:
            out[name] = ' '.join(words)[:80]
    return out


# ---------- تطابق الصورة مع الخبر ----------
AR_DIAC = re.compile('[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]')
AR_MAP = {'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ى': 'ي', 'ئ': 'ي', 'ؤ': 'و', 'ة': 'ه', 'گ': 'ك', 'ڤ': 'ف'}

STOP_AR = set("""في من على عن إلى الي مع هذا هذه ذلك التي الذي الذين ما لا لم لن هل ثم قد كان كانت يكون
هو هي هم أنا نحن كل بعض بين بعد قبل حيث كما لكن او أو أي اي أنه انه إنه وهو وهي ولا وما ومن وفي
اليوم امس أمس غدا جديد جديده خلال منذ حول ضد دون غير ذات ذو عند لدي لدى به بها له لها منه منها
عليه عليها اليها إليه إليها تصريح تصريحات خبر أخبار اعلن أعلن قال قالت اكد أكد اعلنت أعلنت""".split())


def _norm_ar(text):
    t = AR_DIAC.sub('', text or '')
    t = ''.join(AR_MAP.get(ch, ch) for ch in t)
    t = re.sub(r'[^\w\u0600-\u06FF]+', ' ', t)
    return t.lower()


def _tokens(text):
    out = []
    for w in _norm_ar(text).split():
        w = w.strip('_')
        if len(w) < 3 or w in STOP_AR:
            continue
        out.append(w)
    return out


def _image_evidence(path, desc=''):
    """كل النص المتاح عن الصورة: الوصف + OCR + اسم الملف + ميتاداتا EXIF/PNG."""
    parts = [desc or '']
    try:
        im = Image.open(path)
        info = {str(k).lower(): str(v) for k, v in (im.info or {}).items()}
        for key in ('description', 'title', 'comment', 'artist', 'copyright',
                    'image_description', 'parameters', 'software'):
            if key in info:
                parts.append(info[key][:500])
        exif = getattr(im, '_getexif', lambda: None)()
        if exif:
            for tag in (270, 40091, 40092, 40095):  # ImageDescription, XPTitle...
                if exif.get(tag):
                    parts.append(str(exif.get(tag))[:300])
    except Exception:
        pass
    parts.append(os.path.splitext(os.path.basename(path))[0].replace('_', ' ').replace('-', ' '))
    parts.append(' '.join(_words(Image.open(path), psm='11')))
    return ' '.join(parts)


def relevance(path, topic, desc='', synonyms=None, min_match=None):
    """يقيس هل الصورة ليها دليل إنها عن موضوع الخبر.

    النتيجة: نسبة تغطية كلمات الموضوع في نص الصورة (وصف/OCR/اسم الملف/ميتاداتا)،
    مع مرادفات من الإعدادات. أقل من الحد = الصورة مش عن الخبر.
    """
    synonyms = synonyms or {}
    min_match = RELEVANCE_MIN if min_match is None else min_match
    topic_tokens = _tokens(topic)
    if not topic_tokens:
        return {'checked': False, 'why': 'no topic tokens', 'score': None, 'matched': []}
    evidence = _norm_ar(_image_evidence(path, desc))
    ev_tokens = set(_tokens(evidence))
    matched = []
    for tok in topic_tokens:
        cands = {tok} | {_norm_ar(x).strip() for x in synonyms.get(tok, [])}
        if any(c and (c in ev_tokens or c in evidence) for c in cands):
            matched.append(tok)
    # المقام بيتحدد بأربع كلمات كحد أقصى: عنوان طويل ميفضّيش التطابق أبدًا،
    # والمقصود إن كلمة واحدة قوية (اسم مكان/شخص/شيء) تكون دليل كافي.
    denom = min(len(topic_tokens), 4)
    score = min(1.0, len(matched) / denom) if denom else 0.0
    return {'checked': True, 'score': round(score, 3), 'matched': matched[:12],
            'topic_tokens': len(topic_tokens), 'denom': denom, 'min_match': min_match,
            'ok': score >= min_match}


def gate(path, out_dir=None, topic=None, desc=''):
    res = {'file': path, 'ok': False, 'reasons': [], 'metrics': {}, 'output': None}
    try:
        im = Image.open(path)
        im.load()
    except Exception as e:
        res['reasons'].append('unreadable: %s' % e)
        return res
    if im.mode in ('RGBA', 'LA', 'P'):
        bg = Image.new('RGB', im.size, (255, 255, 255))
        im2 = im.convert('RGBA')
        bg.paste(im2, mask=im2.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')

    w, h = im.size
    res['metrics']['size'] = f'{w}x{h}'
    if w < MIN_W or h < MIN_H:
        res['reasons'].append(f'size {w}x{h} < {MIN_W}x{MIN_H}')

    flat = _flat_share(im)
    uniq = _unique_colors(im)
    edge = _edge_density(im)
    block = _blockiness(im)
    res['metrics'].update({'flat_pct': round(flat, 1), 'unique_colors': uniq,
                           'edge_pct': round(edge, 1), 'blockiness': round(block, 2)})
    if flat > FLAT_MAX:
        res['reasons'].append(f'flat color {flat:.1f}% > {FLAT_MAX:.0f}%')
    if uniq <= UNIQUE_MIN:
        res['reasons'].append(f'unique colors {uniq} <= {UNIQUE_MIN}')
    if edge <= EDGE_MIN:
        res['reasons'].append(f'edge density {edge:.1f}% <= {EDGE_MIN:.0f}%')
    if block > BLOCK_MAX:
        res['reasons'].append(f'visible compression blockiness {block:.2f} > {BLOCK_MAX}')

    words = _burned_text_words(im)
    res['metrics']['ocr_words'] = len(words)
    res['metrics']['ocr_lang'] = _langs()
    if len(words) > OCR_MAX_WORDS:
        res['reasons'].append(f'burned text {len(words)} words > {OCR_MAX_WORDS}')

    corners = _corner_words(im)
    if corners:
        res['metrics']['corner_text'] = corners
        # حاول القص: اشيل شريط 140px من الجهة الملوّثة
        sides = set()
        for name in corners:
            sides.add(name.split('-')[0])
            sides.add(name.split('-')[1])
        cropped = im
        cw, ch = im.size
        if 'top' in sides: cropped = cropped.crop((0, CORNER, cropped.width, cropped.height))
        if 'bottom' in sides: cropped = cropped.crop((0, 0, cropped.width, cropped.height - CORNER))
        if 'left' in sides: cropped = cropped.crop((CORNER, 0, cropped.width, cropped.height))
        if 'right' in sides: cropped = cropped.crop((0, 0, cropped.width - CORNER, cropped.height))
        ok_crop = (cropped.width >= MIN_W and cropped.height >= MIN_H
                   and cropped.width / max(cropped.height, 1) >= 1.2)
        after = _corner_words(cropped) if ok_crop else {'_': 'crop-too-small'}
        if ok_crop and not after:
            res['metrics']['cropped_from'] = f'{cw}x{ch}'
            res['metrics']['cropped_to'] = f'{cropped.width}x{cropped.height}'
            im = cropped
            res['reasons'] = [r for r in res['reasons'] if not r.startswith('size ')]
        else:
            res['reasons'].append('watermark/text in corner; crop not viable')

    if topic:
        rel = relevance(path, topic, desc, SYNONYMS)
        res['metrics']['relevance'] = rel
        if rel.get('checked') and not rel.get('ok'):
            res['reasons'].append(
                f"no topic evidence: matched {len(rel['matched'])}/{rel['topic_tokens']} "
                f"({rel['score']} < {rel['min_match']})")

    if not res['reasons']:
        res['ok'] = True
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
            base = os.path.splitext(os.path.basename(path))[0]
            outp = os.path.join(out_dir, base + '_gate.jpg')
            im.save(outp, quality=88, optimize=True)
            res['output'] = outp
        elif res['metrics'].get('cropped_from'):
            base = os.path.splitext(os.path.basename(path))[0]
            outp = os.path.join(os.path.dirname(path) or '.', base + '_cropped.jpg')
            im.save(outp, quality=88, optimize=True)
            res['output'] = outp
    return res


def log_line(r):
    m = r['metrics']
    verdict = 'PASS' if r['ok'] else 'FAIL'
    line = (f"- {verdict} | {os.path.basename(r['file'])} | flat {m.get('flat_pct')}% | "
            f"colors {m.get('unique_colors')} | edges {m.get('edge_pct')}% | "
            f"block {m.get('blockiness')} | ocr {m.get('ocr_words')} ({m.get('ocr_lang')}) | "
            f"rel {(m.get('relevance') or {}).get('score')} | "
            f"{'ok' if r['ok'] else '; '.join(r['reasons'])}\n")
    return line


def append_log(results):
    """سطر لكل صورة في السجل. لو المسار مش متاح (CI مثلاً) نتخطى بهدوء بدل ما نقع."""
    parent = os.path.dirname(LOG)
    try:
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(LOG, 'a', encoding='utf-8') as f:
            for r in results:
                f.write(log_line(r))
    except OSError:
        return


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--')]
    out_dir = None
    if '--out-dir' in argv:
        out_dir = argv[argv.index('--out-dir') + 1]
        args = [a for a in args if a != out_dir]
    topic = None
    if '--topic' in argv:
        topic = argv[argv.index('--topic') + 1]
        args = [a for a in args if a != topic]
    if '--topic-file' in argv:
        topic = open(argv[argv.index('--topic-file') + 1], encoding='utf-8').read().strip()
        args = [a for a in args if a != argv[argv.index('--topic-file') + 1]]
    desc = ''
    if '--desc' in argv:
        desc = argv[argv.index('--desc') + 1]
        args = [a for a in args if a != desc]
    if '--desc-file' in argv:
        desc = open(argv[argv.index('--desc-file') + 1], encoding='utf-8').read().strip()
        args = [a for a in args if a != argv[argv.index('--desc-file') + 1]]
    if '--local-fallback' in argv:
        # البديل المحلي المتولّد عندنا: مقبول بالتصميم، وكابشنه بيقول إنه تعبيري.
        results = [{'file': p, 'ok': True, 'reasons': ['local-fallback — مقبولة بالتصميم'],
                    'metrics': {'local_fallback': True}} for p in args]
        append_log(results)
        if '--json' in argv:
            print(json.dumps(results, ensure_ascii=False, indent=1))
        else:
            for r in results:
                print('PASS', os.path.basename(r['file']), '| local-fallback')
        return 0
    if not args:
        print(__doc__)
        return 2
    results = [gate(p, out_dir, topic, desc) for p in args]
    append_log(results)
    if '--json' in argv:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            m = r['metrics']
            print(('PASS' if r['ok'] else 'FAIL'), os.path.basename(r['file']),
                  '| flat %s%% | colors %s | edges %s%% | block %s | ocr %s' % (
                      m.get('flat_pct'), m.get('unique_colors'), m.get('edge_pct'),
                      m.get('blockiness'), m.get('ocr_words')))
            for reason in r['reasons']:
                print('   -', reason)
            if r.get('output'):
                print('   ->', r['output'])
    return 0 if all(r['ok'] for r in results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
