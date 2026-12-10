# عطب `setdefault` في `fix_text_layer` — قياس السرعة والهوية (2026-12-09 → 10)

**الفرع:** `perf/fontstate-cache` · **الأساس:** `1c3a991` (main بعد PR #74) · **العطب:** بنية `FontState` تُبنى في كل نداء.

## الخلاصة

| القياس | قبل | بعد | العامل |
|---|---|---|---|
| `python -m pdf_gold invoice render` — `standard-clear.xml` (وسيط ٥) | 6.881 ث | **0.756 ث** | 9.10× (−89.0%) |
| `python -m pdf_gold invoice render` — `standard-multipage-60.xml` (وسيط ٥) | 38.350 ث | **1.585 ث** | 24.20× (−95.9%) |
| `python build.py guide-v2.html` — 17 صفحة (وسيط ٥) | 157.210 ث | **4.730 ث** | 33.24× (−97.0%) |
| بناءات `FontState` في `process()` واحد — `standard-clear` | 1,709 | 3 | — |
| بناءات `FontState` في `process()` واحد — الدليل | 39,205 | 13 | — |

**الهوية:** كل تدفّقات المحتوى وكل `/ToUnicode` وكل `/W` متطابقة قبل/بعد على الثلاثة (A = B لكل مستند).

## السبب عند جذره

```python
def st_of(F):
    return states.setdefault(F.objgen, FontState(F))
```

حجّة `setdefault` الافتراضية تُقيَّم **قبل** البحث عن المفتاح (تقييم وسائط النداء في Python يسبق تنفيذ الدالة)،
فكل نداء يبني `FontState` كاملًا — `TTFont(lazy=True)` ثم فكّ `glyf` كاملًا — ثم يُطرح كل شيء عدا الأول.
على فاتورة صفحة واحدة: **1,709 بناءً لثلاثة خطوط** (الموجز ذكر 1,715 على صندوق Linux؛ الفرق عدد `Tf` في
الملف نفسه)، وعلى الدليل: **39,205 بناءً لثلاثة عشر خطًّا**.

## الإصلاح

الكاش صار **مصنعًا واحدًا** في الوحدة، لا سطرًا مكررًا في كل مستدعٍ:

```python
class FontStates:                    # scripts/fix_text_layer.py
    def __call__(self, F):
        st = self._by_objgen.get(F.objgen)
        if st is None:
            st = FontState(F)        # CMapError كما كان: يُرفع في أول نداء، ولا يُخزَّن له شيء
            self._by_objgen[F.objgen] = st
        return st
```

`process()` يستعمله، و`scripts/test_invoice_gates.py` (قارئ الصفحة) يستعمل **نفسه** بدل نسخته اليدوية —
وإلا بقي الكاش مملوكًا في مكانين وينحدر أحدهما بصمت. (نسختان تاريخيتان في `experiments/f2d/` لم تُمسّا:
مسابر مؤرشفة، وتغييرها يغيّر ما قاسته.) والبصمة `sha256:e48691ea…` لهذا الملف هي المقيسة في كل جدول أدناه.

## ما قيس على ماذا

- **الجهاز:** MacBook Pro M4 · 24GB · macOS 27.2.1.
- **المحرّك:** Chrome for Testing **157.0.8103.78** (`CHROME_PATH`، المثبَّت في `chrome_pin.py`).
- **المفسّر:** `.venv` · Python 3.12.12 (بيئة CI نفسها).
- **المدخلات:** ثلاثة ملفات Chrome خام وُلّدت مرة واحدة بـ`make_raws.py` من مسار المنتج نفسه، وبقيت كما هي
  بين طَرَفَي القياس. الخام مستثنى من git (`*.raw.pdf`)؛ بصماته في جدول الهوية.
- **تعريف البصمة (`abfix.py`):** `sha256` فوق: تدفّقات محتوى كل صفحة بترتيب الصفحات، ثم لكل خط في الصفحة
  `/ToUnicode` ثم `/W` **لكل ابن** (لا للأول وحده) — والنتيجة أول 16 حرفًا ست عشريًا، تعريف الموجز نفسه.
  **والترتيب مفروض باسم الخط**: ترتيب قاموس `pikepdf` ليس ترتيب الملف (قيس: فتحتان تعطيان `/F5,/F7,/F4`
  ثم `/F4,/F5,/F7`)، فكانت البصمة تتحرك بين فتحتين للبايتات نفسها؛ أُصلحت الأداة قبل نشر أي رقم، والتحقق:
  `--hash-only` يحسب البصمة مرتين ويطبع `stable`، ويفشل إن اختلفتا.
- **ليست هي `scripts/layer_sha.py`:** ذاك هو تجزئة طبقة المنتج (محتوى + `ToUnicode`) التي يشترك فيها
  `test_fix_text_layer_parity` وختم الفاتورة، وإضافة `/W` إليه تُحرّك ثوابتهما المختومة. هذه أداة قياس
  لتعريف الموجز وحده. وحدّها المعلن: لا تشمل `/CIDToGIDMap` ولا مصفوفة العلامات التي يكتبها `finish()`،
  **ولا حارس في المستودع يقرأهما** (الفحصان المذكوران يرثان حدّ `layer_sha` نفسه). ولأن السكوت عن نقطة
  عمياء ليس تغطية، قيست الاثنتان مباشرةً في `abdeep.py`: متساويتان على الثلاثة — 6 و18 و246 بنية
  (`measure/abdeep.json`) — أداةَ قياسٍ لا حارسًا، وإضافة حارس لهما بند متابعة لأنه لا يمسّ ثوابت
  `layer_sha` بل يحتاج فحصًا ثالثًا.
- **أرقام الموجز** (`907258804547adb6` · `d625cccf98e1c767` · `a3d066232ff69739`) من صندوق Linux ونسخة
  `abfix.py` غير موجودة في هذه الشجرة؛ لا تُقارن بأرقامنا، والدليل هنا **تساوي A وB على الملف نفسه**.

## الهوية — A/B على نفس الملف الخام

| المستند | `sha256` الخام (16) | A (قبل) | B (بعد) | متساويان؟ | قيمة الصندوق |
|---|---|---|---|---|---|
| `standard-clear` | `bbcd423281d88325` | `ac88659a36574d57` | `ac88659a36574d57` | نعم | `907258804547adb6` |
| `standard-multipage-60` | `d39d11291983f31a` | `b96a61eb01d95eb1` | `b96a61eb01d95eb1` | نعم | `d625cccf98e1c767` |
| `guide-v2-ar` (17 صفحة) | `8488a31665b36822` | `e7a8ecb329a3b265` | `e7a8ecb329a3b265` | نعم | `a3d066232ff69739` |

عمود الصندوق للتسجيل لا للمطابقة: مدخلاته (خام Linux و`abfix.py` الصندوق) غير موجودة هنا.

الأمر (للملف الواحد):

```bash
.venv/bin/python reports/speed-2026-12-09/abfix.py \
  --module-dir DIR --label NAME --out OUT.pdf RAW.pdf
```

«قبل» = نسخة الوحدة من `1c3a991` (`sha256:0120500d…`)، «بعد» = `scripts/` على هذا الفرع.
مخرجات الجولتين محفوظة في `measure/ab-*.json` (ستة ملفات: ثلاثة مستندات × جانبان)، وفيها `raw_sha256`
و`raw_layer` و`out_layer` و`out_sha256`؛ وتساوي `out_layer` بين ملفَّي كل مستند هو الشرط الآلي.
`process` يُستدعى هنا بـ`strict_widths=True` — نفس وسيط المنتج في `pdf_gold/invoice/render.py` و`build.py`.
**بايتات الملف النهائي تختلف، والفارق كله في سلسلتَي `/ID`** (16 بايت لكل سلسلة، تُكتب ست عشرية في الذيل):
`cmp` على الأزواج المحفوظة يعدّ **64** (`clear`) و**58** (`multipage-60`) و**54** (`guide`) بايتًا مختلفًا،
كلها داخل آخر 66 بايتًا، والحجم وعدد الكائنات (213 للأول) متساويان. والعدد يتغيّر لأن المعرّف يُولَّد لكل
حفظ — تشغيلان للوحدة نفسها بفاصل ثانيتين يعطيان بصمة ملف مختلفة — فلا يُقرأ كرقم ثابت. لذلك البصمة على
مكوّنات طبقة النص لا على الملف كله.

## الزمن — وسيط ٥ تشغيلات

```bash
.venv/bin/python reports/speed-2026-12-09/bench_invoice.py --runs 5 --label "<اسم>" \
  [--root <شجرة-الأساس>] -- .venv/bin/python -m pdf_gold invoice render <ملف>.xml -o {out}
```

| المستند | قبل (ث) | بعد (ث) | العامل |
|---|---|---|---|
| `standard-clear` | 6.881 | 0.756 | 9.10× |
| `standard-multipage-60` | 38.350 | 1.585 | 24.20× |
| `guide-v2-ar` | 157.210 | 4.730 | 33.24× |

كل JSON يسجّل `provenance`: «قبل» عند `head 1c3a991 · dirty false` في worktree مستقل، و«بعد» عند
`head 5bd5bfa · dirty true` لأن القياس جرى **قبل** الالتزام الذي يحمل الكود؛ والكود المقيس نفسه موثَّق
ببصمته `sha256:e48691ea…` في `measure/count-*.json`، وهي بصمة الملف التي في الالتزام.

الخام الكامل في `measure/*.json` (كل تشغيلة بزمنها). وقياس «قبل» للدليل أُعيد في worktree ثابت بعد أن
تلوّثت أول محاولة (التعديل وقع أثناء التشغيل: قرأ الأول الوحدة القديمة والباقي الجديدة) — حُذفت وأُعيدت،
والمحاولة الملغاة مسجّلة هنا لأنها دليل أن القياس يفسد إن تحرّك الكود تحته.

## عدّ البناءات — تشغيل واحد لكل صف

```bash
.venv/bin/python reports/speed-2026-12-09/count_fontstate.py --module-dir DIR \
  --label NAME --json measure/count-*.json RAW.pdf OUT.pdf
```

| المستند | بناءات قبل | بناءات بعد | زمن `process()` قبل | بعد |
|---|---|---|---|---|
| `standard-clear` | 1,709 | 3 | 6.192 ث | 0.047 ث |
| `guide-v2-ar` | 39,205 | 13 | 148.149 ث | 1.317 ث |

(أرقام هذا الجدول تشغيل واحد لا وسيط؛ الزمن هنا لبيان حجم العمل المطروح لا للحكم.)

## قائمة `setdefault` في المجلدات الأربعة

المسح بـAST على المجلدات الأربعة (كل نداء `setdefault` قيمته الثانية نداء `Call`)، لا بـ`grep` وحده: النصّي
يفوّت ما مفتاحه tuple فيه فاصلة — `pdf_gold/invoice/copy_limits.py:217` غاب عن `grep -E` وظهر في AST.

**عند `1c3a991`: عشرة مواضع**، منها اثنان يبنيان كائنًا ثقيلًا: `scripts/fix_text_layer.py:1152`
(`FontState(F)`) و`scripts/test_invoice_gates.py:1063` (`_FontState(F)`) — وكلاهما مُصلَح.
**وعلى `0d8a0ae`: ثمانية**، ليس فيها باني كائن خط:

| الموقع (على 0d8a0ae) | القيمة | الحكم |
|---|---|---|
| `conformance/runner.py:236` · `conformance/selftest.py:275` · `pdf_gold/invoice/copy_limits.py:217` | `set()` | حرفية فارغة |
| `scripts/neutrality_summary.py:75` | `dict({...})` | حرفية أربعة مفاتيح |
| `scripts/invoice_build_tree.py:75` | `os.path.join` | حساب مسار |
| `scripts/invoice_copy_table.py:135` و`:145` | `entry.get` | قراءة قاموس |
| `scripts/pdfium_fields/build_field_pdf.py:102` | `chr(code)` + `order.index` | أداة لمرة واحدة |

وموضع آخر مختلف الشكل خارج هذا العدّ: `scripts/fix_text_layer.py:288`
`self.map.setdefault(cid, self.base(cid) or s)` — قيمة منطقية لا نداء، وكتابة داخل خريطة CMap داخل
`FontState.__init__` نفسها، ليست كاش كائنات ثانٍ.

## الحارس

`scripts/test_fontstate_once.py` يبني ملفًا صغيرًا في الذاكرة (خطّان، `Tf` مكرر قبل كل عرض كما يكتب Chrome)
ويستبدل `FontState` بمصنع يعدّ البناء لكل كائن خط، **بلا أي قياس زمني**. وموصول بـCI في وظيفة `build-invoice`.

```text
module under test: .../scripts/fix_text_layer.py
PASS the fixture carries 6 Tf operators for 2 fonts
PASS the fixture exercised two font objects
PASS every font is built EXACTLY once in one process() call
PASS a /ToUnicode the parser cannot read still stops process() by name

0 failure(s)
```

وعلى الطفرة (الوحدة من `1c3a991`):

```text
module under test: /tmp/font-mutant/fix_text_layer.py
PASS the fixture carries 6 Tf operators for 2 fonts
PASS the fixture exercised two font objects
FAIL every font is built EXACTLY once in one process() call - constructions per font {(5, 0): 12, (6, 0): 12} — a `setdefault(key, FontState(F))` default builds one per call to `st_of` (four passes over the stream, 3 Tf each = 12 here) and keeps only the first
PASS a /ToUnicode the parser cannot read still stops process() by name

1 failure(s)
exit=1
```

الفحص الرابع يحرس النصف الآخر من الشرط: خريطة يرفضها المحلّل ما زالت توقف البناء بـ`CMapError` — ويمرّ على
الوحدتين معًا، فالرفض لم يتغيّر.

## ما لم يُثبت

- **أرقام الصندوق لا تُستنسخ هنا:** خام Linux و`abfix.py` الصندوق غير موجودين في الشجرة؛ المثبت هو تساوي A وB.
- **`/CIDToGIDMap` ومصفوفة العلامات خارج بصمة A/B** — ولا حارس في المستودع لهما؛ قيستا في `abdeep.py`
  (متساويتان على الثلاثة) لكن الأداة ليست حارسًا، وإضافة فحص ثالث لهما بند متابعة.
- **محتوى داخل `/XObject` Form لا تدخله البصمة**: البصمة تقرأ تدفّقات محتوى الصفحة و`/Font` مواردها (بعد
  الوراثة)، لا تدفّقات النماذج. لا نموذج Form في هذه الثلاثة، والحدّ معلن.
- **`/DW` خارج البصمة** (تعريف الموجز: `W`)، والكاتب لا يغيّره.
- **سخونة Chrome غير معزولة في `build.py`**: لا `--user-data-dir` هناك، فزمن الدليل المطلق قد يتأثر
  بالملف الشخصي؛ الأمر نفسه على الجانبين، والمقارنة نسبية لا مطلقة.
- **قيم `ab-*.json` المطلقة مرتبطة بهذه الملفات الخام؛** تساوي A = B يُعاد على أي خام، أما الأرقام نفسها فلا.
- **Chrome الدافئ بين الطلبات خارج النطاق** (0.65 → 0.2 ث في الموجز): مسار طباعة مختلف وثبات مخرجه غير مُثبت.
- **زمن الـCI ليس هذا الزمن:** أرقام macOS لا تُترجم إلى runner؛ حارس CI هو العدّاد.
- **حتمية الخام:** إعادة توليده بـ`make_raws.py` لا تعِد بالبايت نفسه (Chrome يكتب معرّفات/طوابع)؛ البصمات
  تسمّي ملفات هذه الجولة، والمقارنة على ملف محفوظ لا على بناءين.
- **`make_raws.py` تعيد صياغة قرار الترقيم الذي في `render.build`** لأن `render` لا يكشف الخام؛ إن تغيّر شرط
  الترقيم في المنتج انحرف مدخل القياس بصمت. الإصلاح الدائم: `render.raw_print()` يستدعيه الاثنان (بند متابعة).
