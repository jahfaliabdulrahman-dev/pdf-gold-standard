# عطب `setdefault` في `fix_text_layer` — قياس السرعة والهوية (2026-12-09 → 10)

**الفرع:** `perf/fontstate-cache` · **الأساس:** `1c3a991` (main بعد PR #74) · **العطب:** سطر واحد في `scripts/fix_text_layer.py`.

## الخلاصة

| القياس (وسيط ٥ تشغيلات) | قبل | بعد | العامل |
|---|---|---|---|
| `python -m pdf_gold invoice render` — `standard-clear.xml` | 6.780 ث | 0.800 ث | 8.47× (−88.2%) |
| `python -m pdf_gold invoice render` — `standard-multipage-60.xml` | 38.557 ث | 1.660 ث | 23.23× (−95.7%) |
| `python build.py guide-v2.html` — 17 صفحة | 164.745 ث | 4.903 ث | 33.60× (−97.0%) |
| بناءات `FontState` في `process()` واحد — `standard-clear` | 1,709 | 3 | — |
| بناءات `FontState` في `process()` واحد — الدليل | 39,205 | 13 | — |
| زمن `process()` وحده — `standard-clear` | 6.467 ث | 0.047 ث | 137× |

**الهوية:** كل تدفّقات المحتوى وكل `/ToUnicode` وكل `/W` متطابقة قبل/بعد على الثلاثة (A = B لكل مستند).

## السبب عند جذره

```python
def st_of(F):
    return states.setdefault(F.objgen, FontState(F))
```

حجّة `setdefault` الافتراضية تُقيَّم **قبل** البحث عن المفتاح (تقييم وسائط النداء في Python يسبق تنفيذ الدالة)،
فكل نداء يبني `FontState` كاملًا — `TTFont(lazy=True)` ثم فكّ `glyf` كاملًا — ثم يُطرح كل شيء عدا الأول.
على فاتورة صفحة واحدة: **1,709 بناءً لثلاثة خطوط** (الموجز ذكر 1,715 على صندوق Linux؛ الفرق عدد `Tf` في
الملف نفسه)، وعلى الدليل: **39,205 بناءً لثلاثة عشر خطًّا**. الإصلاح get-then-insert:

```python
st = states.get(F.objgen)
if st is None:
    st = FontState(F)
    states[F.objgen] = st
return st
```

`CMapError` ما زال يُرفع في أول نداء لخطٍّ خريطته تالفة، ولا يُخزَّن له شيء — سلوك القديم نفسه. والناتج
لم يتغيّر بحرف (أدناه).

## ما قيس على ماذا

- **الجهاز:** MacBook Pro M4 · 24GB · macOS 27.2.1.
- **المحرّك:** Chrome for Testing **157.0.8103.78** (`CHROME_PATH`، المثبَّت في `chrome_pin.py`).
- **المفسّر:** `.venv` · Python 3.12.12 (بيئة CI نفسها).
- **المدخلات:** ثلاثة ملفات Chrome خام وُلّدت مرة واحدة بـ`reports/speed-2026-12-09/make_raws.py` من مسار
  المنتج نفسه (`pdf_gold.invoice.render._print` و`build.print_pdf`)، وبقيت كما هي بين طَرَفَي القياس.
  الملفات الخام مستثناة من git (`.gitignore: *.raw.pdf`)؛ بصماتها في جدول الهوية، وتُعاد بـ`make_raws.py`.
- **تعريف البصمة (`abfix.py`):** `sha256` متسلسل فوق: تدفّقات محتوى كل صفحة بترتيب الصفحات، ثم لكل خط في
  الصفحة اسمه و`/ToUnicode` و`/W` للابن — والنتيجة **أول 16 حرفًا ست عشريًا**، نفس تعريف الموجز.
  **ترتيب الخطوط مفروض** (اسم الخط) لأن ترتيب قاموس `pikepdf` ليس ترتيب الملف: قيس على الملف الواحد نفسه
  أن فتحتين تعطيان `/F5,/F7,/F4` ثم `/F4,/F5,/F7`، فكانت بصمة الأداة تتحرك بين فتحتين للبايتات نفسها —
  أُصلحت الأداة قبل نشر أي رقم، والتحقق: `--hash-only` يحسب البصمة مرتين ويطبع `stable`.
- **الأرقام في الموجز** (`907258804547adb6` · `d625cccf98e1c767` · `a3d066232ff69739`) من صندوق Linux
  وبنسخة `abfix.py` غير موجودة في هذه الشجرة؛ لا تُقارن بأرقامنا. الدليل هنا **تساوي A وB على الملف
  نفسه**، والانحراف بين المنصّتين يُلغي نفسه لأن المدخل واحد.

## الهوية — A/B على نفس الملف الخام

| المستند | `sha256` الخام (16) | A (قبل) | B (بعد) | متساويان؟ |
|---|---|---|---|---|
| `standard-clear` | `bbcd423281d88325` | `9ba23cde17fe49d7` | `9ba23cde17fe49d7` | نعم |
| `standard-multipage-60` | `d39d11291983f31a` | `ecf89d59da14333d` | `ecf89d59da14333d` | نعم |
| `guide-v2-ar` (17 صفحة) | `8488a31665b36822` | `b69fac13f14fc271` | `b69fac13f14fc271` | نعم |

الأمر (للملف الواحد):

```bash
.venv/bin/python reports/speed-2026-12-09/abfix.py \
  --module-dir <نسخة-الوحدة> --label <اسم> --out OUT.pdf RAW.pdf
```

«قبل» = نسخة الوحدة من `1c3a991` (worktree مستقل، بصمتها `0120500d…`)، «بعد» = `scripts/` على هذا الفرع.
**بايتات الملف النهائي تختلف بين الجانبين، والفارق الوحيد المقيس هو `/ID`**: الحجم 70,915 بايت في الاثنين،
وعدد الكائنات 213 في الاثنين، و`/ID` مختلف (pikepdf يكتبه جديدًا لكل حفظ). لذلك البصمة على مكوّنات طبقة
النص لا على الملف كله — وهذا هو البند المطلوب.

## الزمن — وسيط ٥ تشغيلات

```bash
.venv/bin/python reports/speed-2026-12-09/bench_invoice.py --runs 5 --label "<اسم>" \
  -- .venv/bin/python -m pdf_gold invoice render <ملف>.xml -o {out}
```

| المستند | قبل (ث) | بعد (ث) | العامل |
|---|---|---|---|
| `standard-clear` | 6.780 | 0.800 | 8.47× |
| `standard-multipage-60` | 38.557 | 1.660 | 23.23× |
| `guide-v2-ar` | 164.745 | 4.903 | 33.60× |

الخام الكامل في `reports/speed-2026-12-09/measure/*.json` (كل تشغيلة بزمنها).

قياس «قبل» للدليل جرى في worktree على `1c3a991` بعد أن تلوّثت أول محاولة: التعديل وقع أثناء تشغيل القياس،
فقرأ التشغيل الأول الوحدة القديمة والباقي الجديدة؛ حُذف ذلك الملف وأُعيد القياس في شجرة ثابتة. المحاولة
الملغاة مسجّلة هنا لأنها هي نفسها دليل: القياس يفسد إن تحرّك الكود تحته.

## الحارس

`scripts/test_fontstate_once.py` يبني ملفًا صغيرًا في الذاكرة (خطّان، `Tf` مكرر قبل كل عرض كما يكتب Chrome)
ويستبدل `FontState` بمصنع يعدّ البناء لكل كائن خط. ينجح إذا بُني كل خط **مرة واحدة** في نداء `process()`،
**ولا يقيس زمنًا** (الزمن في CI متذبذب، والعداد لا يكذب). وموصول بـCI في وظيفة `build-invoice`، ويراه
`test_ci_wiring` لأنه في `scripts/` واسمه في الـworkflow.

على الوحدة المُصلحة:

```text
module under test: .../scripts/fix_text_layer.py
PASS the fixture carries 6 Tf operators for 2 fonts
PASS the fixture exercised two font objects
PASS every font is built EXACTLY once in one process() call

0 failure(s)
```

وعلى الطفرة (الوحدة من `1c3a991`، أي `setdefault` كما كان):

```text
module under test: .../font-a-before/fix_text_layer.py
PASS the fixture carries 6 Tf operators for 2 fonts
PASS the fixture exercised two font objects
FAIL every font is built EXACTLY once in one process() call - constructions per font {(5, 0): 12, (6, 0): 12} — a `setdefault(key, FontState(F))` default builds one per call to `st_of` (four passes over the stream, 3 Tf each = 12 here) and keeps only the first

1 failure(s)
```

## ما لم يُثبت

- **أرقام الصندوق لا تُستنسخ هنا:** قيم A/B الثلاث في الموجز من ملفات خام بُنيت على Linux x86-64 وبنسخة
  `abfix.py` غير موجودة في المستودع. ما أُثبت هنا هو ما يعنيه البند: نفس المدخل ⇒ نفس طبقة النص.
- **Chrome الدافئ بين الطلبات خارج النطاق** (0.65 → 0.2 ث في الموجز): مسار طباعة مختلف وثبات مخرجه غير مُثبت.
- **زمن الـCI ليس هذا الزمن:** أرقام macOS المحلية لا تُترجم إلى runner؛ الحارس الوحيد في CI هو العدّاد.
- **حتمية الخام:** إعادة توليد الخام بـ`make_raws.py` لا تعِد بالبايت نفسه (Chrome يكتب معرّفات/طوابع)؛ لذلك
  البصمات أعلاه تسمّي ملفات هذه الجولة، والمقارنة تجري على ملف محفوظ لا على بناءين.
- **`/W` داخل قواميس مباشرة غير مُقاس:** البصمة تقرأ `/W` كلابن لكل خط في موارد الصفحة؛ خطّ لا يظهر في
  `/Font` لا يدخل البصمة (لا وجود له في هذه المستندات الثلاثة).
