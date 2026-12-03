# PR-15 stage B — إشارتا خانات النماذج (٣ ديسمبر ٢٠٢٦)

> **قرار المالك (٣ ديسمبر ٢٠٢٦):** الشرط ج بقي **«فشل كما كُتب»** ولا يُعاد تفسيره؛ لا دمج الآن،
> والعمل يكمل على `feat/form-field-signal` والـPR نفسه. التعريف الجديد وقائمة العيّنة
> **كُتبا قبل البناء** في [`owner-decision.md`](owner-decision.md).

**القاعدتان والمستوى وغير المحكوم معلنة في `docs/checker-v0/SPEC.md` وفي docstring
`arabic_pdf_check/form_field_signals.py` قبل أي قياس، ولا تُعدَّل بعده.** الجملتان الحرفيتان
أُقرّتا بقرار المالك بعد التوقف؛ القاعدة والمستوى لم يتغيّرا.

**الوحدتان الجديدتان:** نطاق الإشارة = **المظهر المحفوظ**؛ عين المرحلة ب = رسم المظهر المحفوظ
بلا إعادة توليد (MuPDF وpoppler)، وعرض PDFium الحيّ **معلومة** لا حكم.
PDFium بلا `init_forms` **لا يرسم أي widget** (قيس: صفر بكسل غير أبيض على `second-form-filled`)
فلا يصلح عينًا؛ العين تُسقطه من الحكم لا من التسجيل.

## المنتِجون — القائمة كُتبت **قبل** بناء أي منهم

1. **Firefox (pdf.js):** **بُني** عبر `pdfjs-dist` **6.5.438** (المحرّك الذي يستخدمه عارض Firefox؛
   لم يُقَد عبر واجهة Firefox). الناتج: القيم محفوظة، `NeedAppearances=true`، و**لا `/AP`**.
   المدقق: `form-field-empty-appearance` 2/2 (low). العين: لا مظهر محفوظ (poppler فارغ، MuPDF
   يعيد التوليد)؛ الحي يُظهر النص (معلومة). **اتفاق — نجاح.**
2. **pypdf مع خط عربي في `/DR`:** **بُني وفشل إنتاجًا.** pypdf **7.2.0** يحذّر أن الترميز لا يدعم
   العربية، و`/AP` الناتج **تالف**. المدقق: 2 غير محكوم (`symbolic`/`type0`) بلا إشارة. العين:
   رموز مبتورة/تالفة. **لا يُعدّ نجاحًا**؛ الحالة معلنة للمالك (المدقق لا يدّعي أنها سليمة).
3. **Preview (PDFKit):** **بُني** بـPDFKit/Swift **6.4.2** (محرّك Preview؛ لم يُقَد عبر واجهته).
   `/AP` **مشكَّل** (`code_verdict=shaped`، `join_pairs` 11/17، حروف عربية 19/30).
   المدقق: لا إشارة (غير محكوم `symbolic`/`shaped`). العين: متصل وصحيح في MuPDF وpoppler،
   مطابق للحي. **اتفاق — نجاح.**
4. **نموذج ثانٍ مختلف الشكل (Chrome/PDFium):** **مرجعي** — `second-form-filled.pdf` هو الحالة التي
   أنتجت التعريف؛ ليس عيّنة جديدة بعد القرار.
5. **qpdf `--generate-appearances`:** **لم يُبنَ** — غير مثبت (`command -v qpdf` فارغ).

**الخلاصة:** منتِجان ناجحان مبنيّان (pdf.js + PDFKit) يفيان الحدّ؛ pypdf فشل إنتاجًا وسُجّل بسببه.

## الشروط ج: العيّنة الجديدة — الجدول

| المنتِج | الطريقة | `NeedAppearances` | المدقق | العين (المظهر المحفوظ) | الاتفاق |
|---|---|---|---|---|---|
| Firefox / pdf.js 6.5.438 | تعبئة ثم `saveDocument` | true | 2 فارغ/`low` | لا `/AP`: poppler فارغ، MuPDF يعيد التوليد؛ الحي يعرض النص (معلومة) | **متفق** (فئة فارغ/معلومة) |
| Preview / PDFKit 6.4.2 | تعبئة ثم `write` | false | لا إشارة؛ غير محكوم `symbolic`/`shaped` | متصل وصحيح في MuPDF وpoppler | **متفق** (سليم) |
| pypdf 7.2.0 + `/DR` | تعبئة `auto_regenerate=False` | false | 2 غير محكوم (`symbolic`/`type0`) بلا إشارة | رموز مبتورة/تالفة — **معطوب** | **اختلاف**: المدقق لا يحكم، العين ترى عطبًا؛ **فشل منتِج** (ليس نجاحًا) |
| Chrome/PDFium (مرجعي) | تعبئة PDFium | false | 2 منفصل/`high` | MuPDF تالف، poppler مربعات | فشل C الأول (قبل التعريف) |

**القياس الفاصل:** `new-pdfjs-filled.pdf` و`new-pdfkit-filled.pdf` أُخذا كاملين؛ `new-pypdf-dr-filled.pdf`
يحمل تحذير pypdf نفسه. التفاصيل في [`eye-v2/verdicts.json`](eye-v2/verdicts.json).

## إعادة حكم العين على `fixtures/` العشرة (بالتعريف الجديد)

| الملف | المدقق | العين (MuPDF + poppler) | الحكم |
|---|---|---|---|
| A-chrome | منفصل 4/4 | مكسور 4/4: MuPDF تالف، poppler منفصل/معكوس | **لا تغيير** |
| A-rebuilt | منفصل 4/4 | مكسور 4/4: MuPDF تالف، poppler مربعات | **لا تغيير** |
| A-needtrue | منفصل 4/4 (`medium`) | **غير مرئي**: MuPDF يعيد التوليد متصلًا، poppler فارغ | حكم المدقق قائم (need) |
| Preview | لا إشارة (غير محكوم `symbolic`) | سليم 4/4 (مشكَّل) | **لا تغيير** |
| pypdf-true | استفهام 4/4 (`medium`) | **غير مرئي**: MuPDF يعيد التوليد، poppler فارغ | حكم المدقق قائم (need) |
| pypdf-false | استفهام 4/4 | مكسور 4/4 (`?` في الاثنين) | **لا تغيير** |
| LibreOffice | فارغ 4/4 (`low`) | فارغ (معلومة؛ لا مظهر محفوظ) | **لا تغيير** |
| C-ours-flat / Latin / Empty | لا إشارة | لا خانة عربية | **لا تغيير** |

**لم يتغيّر أي حكم**؛ وثلاثة ملفات (`A-needtrue`، `pypdf-true`، `lo-form`) `NeedAppearances=true`
فلا تُرى مظاهرها المحفوظة بالعين — حكم المدقق من بايتات `/AP` يبقى، والمستوى `medium` كما أُعلن.

## حدّان مقيسان (يُعلنان ولا يُخفَيان)

1. **PDFium بلا `init_forms`:** صفر بكسل غير أبيض على `second-form-filled` — لا يرسم widget أصلًا.
   فالعين استبدلته بـMuPDF وpoppler (كلاهما يرسم `/AP` المحفوظ)، والحيّ عمود معلومة.
2. **`NeedAppearances=true`:** MuPDF يعيد توليد المظهر (متصل) وpoppler لا يرسم شيئًا؛ المظهر المحفوظ
   **غير مرئي للعين**. المدقق يقرأ بايتات `/AP` ويحكم؛ المستوى `medium` كما أُعلن.

## شروط القبول أ–ط

| # | الشرط | النتيجة |
|---|---|---|
| أ | القاعدتان والمستوى وغير المحكوم في docstring وSPEC في أول commit + اختبارات اصطناعية | **مرّ**: 74 فحصًا؛ والحزمة المحلية **19/19** مع `CHROME_PATH` المثبَّت 157 |
| ب | التكافؤ على `pr15/fixtures` العشرة، خانة بخانة مع `pr15_fields --guarded` | **مرّ**: 10/10 مقابل الأداة المجمَّدة عند `04d318b`، `equivalence.json` |
| ج | العيّنة الجديدة: 100% اتفاق؛ خانة تختلف ⇒ توقّف واعرض | **مرّ على الناجحين**: pdf.js (فارغ/معلومة) وPDFKit (سليم) متفقان؛ pypdf+`/DR` **فشل إنتاج** (غير محسوب، معلن) — **يُعرض للمالك**؛ العشرة بلا تغيير |
| د | صفر إشارة على المراقبات وكل خانة غير عربية في الـ155 | **مرّ**: `population.json` 155/155 صفر خانة عربية؛ والخمس AcroForm (`guide/report/report-print/owner-37/tmp-02`) **صفر إشارة نموذج**؛ والمراقبات صفر |
| هـ | الحياد بأداة PR-12 على الـ155 | **مرّ**: `neutrality.json` — 161/161 مطابق (sha+label)، `differences.total=0` (levels 0 · reader positions 0 · stats 0 · missing 0)، الشجرة عند `6a8321c`. والـ155 (المرحلة أ) صفر خانة عربية ⇒ صفر إشارة نموذج (شرط د). |
| و | ثبات mac6 وlinux4 بقياس جديد على `fixtures/` والعيّنة الجديدة | **جزئي**: العشرة + `second-form` + PDFKit + pypdf **ثابتة (SAME)**؛ **pdf.js: `low`/mac6 مقابل `high`/linux4** — الإشارتان نفسهما (`form-field-empty-appearance` + `no-text-layer`)؛ الفرق في مستوى القرّاء على `no-text-layer` (الملف بلا طبقة نص)، لا في إشارة النموذج (منخفضة في الجولتين) — **يُعرض** |
| ز | `checker-linux` في clone نظيف وكل اختبار مسجّل | **مرّ محليًا**: 19/19 بـ`CHROME_PATH` 157؛ الاختبارات مسجّلة في `test_ci_*`؛ CI بعد الدفع |
| ح | صفر نص مالك ومسار جهاز | **مرّ**: `DEVICE-PATH GUARD PASSED — 0` و`OWNER-NAME GUARD PASSED` (763 مسارًا) |
| ط | التقرير المطبوع بصورتيه والجملتان سليمتا الاتجاه | **مرّ**: `report-A-chrome.png` و`report-pypdf-false.png` — الجملتان كاملتان وRTL |

## القيم والنسخ

- **القيم في `values-second.json` وملفات العيّنة اصطناعية** (اسم/جهة/عنوان/رقم ضريبي/جملة وهمية)؛
  لا نصّ مالك فيها.
- **النسخ:** pdf.js `pdfjs-dist 6.5.438` · pypdf `7.2.0` · PDFKit/Swift `6.4.2` · pypdfium2 `5.15.2`
  · MuPDF `1.28.6` · poppler `26.07.0` · Chrome for Testing `157.0.8103.78` (المثبَّت للاختبارات).
- **مراجعة الكود:** `docs/checker-v0/reviews/2026-12-03-pr15b-code-review.md` (ثلاثة مقاعد؛ كل P1
  مغلق أو مصعَّد إلى قرار المالك).

## الأوامر

```bash
# الاصطناعي (القواعد فقط، قبل أي قياس)
env -u PYTHONPATH .venv/bin/python arabic_pdf_check/tests/test_form_fields.py

# التكافؤ على العشرة → equivalence.json
env -u PYTHONPATH .venv/bin/python scripts/pr15b_equivalence.py

# إعادة حكم العين على العشرة بالتعريف الجديد → eye-v2/
env -u PYTHONPATH .venv/bin/python docs/checker-v0/measurements/pr15b/scripts/eye_v2.py

# منتِجو العيّنة الجديدة
# 1) pdf.js: انسخ السكربت إلى مجلد فيه pdfjs-dist 6.5.438 (ليُحلّ الاستيراد من node_modules)
mkdir -p /tmp/pdfjs-prod && cd /tmp/pdfjs-prod && npm install pdfjs-dist@6.5.438
cp "$OLDPWD/docs/checker-v0/measurements/pr15b/scripts/fill_pdfjs.mjs" .
node fill_pdfjs.mjs "$OLDPWD/docs/checker-v0/measurements/pr15b/fixtures/second-form-empty.pdf" \
  "$OLDPWD/docs/checker-v0/measurements/pr15b/fixtures/new-pdfjs-filled.pdf"
# 2) pypdf + /DR
env -u PYTHONPATH .venv/bin/python docs/checker-v0/measurements/pr15b/scripts/build_pypdf_dr.py
# 3) Preview/PDFKit
swift docs/checker-v0/measurements/pr15b/scripts/fill_pdfkit.swift \
  docs/checker-v0/measurements/pr15b/fixtures/second-form-empty.pdf \
  docs/checker-v0/measurements/pr15b/fixtures/new-pdfkit-filled.pdf

# التقرير المطبوع (شرط ط): تقرير المدقق ثم صورته
env -u PYTHONPATH .venv/bin/python -m arabic_pdf_check check \
  docs/checker-v0/measurements/pr15/fixtures/A-chrome-filled.pdf --md /tmp/report-a.md
env -u PYTHONPATH .venv/bin/python scripts/pr14_report_image.py --md /tmp/report-a.md \
  --section "إشارات الملف" --out docs/checker-v0/measurements/pr15b/eye-v2/report-A-chrome.png
```
