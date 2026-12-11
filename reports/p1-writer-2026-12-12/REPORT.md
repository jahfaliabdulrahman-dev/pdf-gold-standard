# P-1 — نقل قاعدة L-2 إلى الكاتب (فرع #75)

- **الفرع:** `feat/screen-reader-layers`، نقطة التثبيت `6ac9bd7`.
- **الحكم المطلوب:** مراجعة تنفيذ P-1؛ **لا دمج** — قرار المالك بعد استماعه.
- **المراجع:** Claude، 2026-12-12، «التجربة ناجحة ومقبولة كدليل؛ الخطوة التالية P-1».

## 1. المصادر (قبل أي تنفيذ)

| المصدر | البند | ما يقوله، وأثره في التنفيذ |
| :-- | :-- | :-- |
| ISO 32000-1:2008 (Adobe): https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/PDF32000_2008.pdf | §14.8.2.3.3 «Reverse-Order Show Strings»، ص578 | `/ReversedChars` تعني أن السلاسل داخل الوسم معكوسة؛ «If the sequence encompasses multiple show strings, only the individual characters within each string shall be reversed; the strings themselves shall be in natural reading order.» ⇒ يجوز أن تمتد الكتلة على عدة `Tj`، لكن **ترتيب السلاسل نفسه** شرط. التنفيذ لا يعيد ترتيب أي `Tj`؛ يزيل حدود الوسم فقط. |
| المصدر نفسه | §14.8.2.3 «Page Content Order» / §14.8.2.3.1 «General»، ص576 | ترتيب المحتوى وترتيب الشجرة المنطقية مختلفان؛ الكاتب مسؤول عن الاثنين. القاعدة تعمل داخل MCID واحد ولا تمسّ ParentTree. |
| Skia: `SkPDFDevice.cpp` و`SkClusterator.cpp` | `SkClusterator` يوسم `ReversedChars` عندما `glyphCount >= 2 && clusters[0] != 0 && clusters[glyphCount-1] == 0 && nonIncreasing`؛ و`SkPDFDevice` يكتب `/ReversedChars BMC` | سبب وجود الكتل: Skia يوسم كل تشغيل معكوس؛ السلسلة المختلطة (CS مثل `:` أو `.`) لا تُوسم كوحدة. |
| Blink: `harfbuzz_shaper.cc`، `shape_result.{h,cc}` | خطّاف fallback يشكّل كل نطاق بخط واحد، و`HasFallbackFonts` يقارن كل run بخط الصفحة | سبب الانقسام إلى runs: **run لكل (خط، نطاق)**، لا حدس اتجاه فقط. |
| قرار المراجعة (Claude 2026-12-12) | §1–§3 | يوصي بإعادة تثبيت أساسات Acrobat على الأرقام المحسّنة (19→16 و17→15، الكلمات 2540/1759). **التثبيت نفسه يبقى للمالك (R5)**؛ لا يُنفَّذ في P-1، والمقترح محفوظ في `evidence/proposed/`. |

**الحدّ المعلن (يُثبت في CONTRACT):** Chrome يكتب السلاسل بترتيب الرسم (يسار→يمين) أصلًا، فشرط «السلاسل نفسها بترتيب القراءة» **غير محقق قبل القاعدة وبعدها**؛ القاعدة تغيّر سلوك Acrobat المقاس، لا ترتيب ISO. البديل المطابق حرفيًا (إعادة ترتيب `Tj` مع `Tm` مطلق) لم يُجرَّب.

## 2. التنفيذ

- `scripts/reversed_merge.py` — المحرّك: tokenizer لمجموعة PDF المستخدمة، `analyse()` يطابق `/ReversedChars BMC … EMC` بمكدّس، ويشترط:
  - `MCID` من `BDC` المحيط، والمنطقة كلها على خط أساس واحد (`ys` تُحدَّث عند `Tm` و`Td` و`TD` و`T*`)،
  - بين الكتلتين فقط `SAFE_BETWEEN` = `Tf Tm Td TD T* Tr Tc Tw Tz TL Ts` (لا `Tj`، لا `q/Q`، لا `BMC/BDC/EMC`)،
  - `merge_page()` يحذف `EMC` و`/ReversedChars BMC` فقط، من نهاية التدفّق إلى بدايته.
- `postprocess.merge_reversed_regions()` — يُستدعى **بعد** `feature_pdfua` وقبل `pdf.save`، لأن قياس التجربة جرى على المحتوى النهائي بعد postprocess؛ التطبيق قبله لا يرى نفس البايتات. هذا هو موضع «ما بعد كل تحويلات المحتوى» لا داخل `join_lines`، لأن `join_lines` لا يرى أثر postprocess.
- `scripts/test_reversed_merge.py` — **14 فحصًا**: الحالات السبعة الأصلية، ثم خمسة فحوص مباشرة لـ`can_merge` (MCID مختلف، خط أساس مختلف، `Tj` بين، مشغّل آمن)، رفض `Tm` تالف، و`merge_page`.
- `scripts/test_postprocess_reversed.py` — 4 فحوص: `merge_reversed_regions` يدمج صفحة حقيقية، ويترك `Tj` بين الكتلتين، ويتخطى مصفوفة `/Contents` بالاسم، و`postprocess.apply()` نفسه يدمج (حذف موضع الاستدعاء يفشل الفحص).
- `merge_reversed.py` (التجربة، فرع #77؛ ليس ضمن #75) بقي **ضابطًا خارجيًا**: `--verify` يثبت أن التعديل علامات فقط، و`--report` يجب أن يقول `TOTAL 0 group(s)` على ناتج الكاتب. `--report` وحده **ليس** إثباتًا للإزالة — أي ناتج بلا كتل متجاورة يعطي صفرًا — لذلك الدليل المعتمد هو `--verify`.

## 3. البناء والقياس

**البناء:** أربعة مستندات من المصدر بـChrome 157.0.8103.78، من `6ac9bd7` مع P-1:
`guide-v2-ar.pdf`، `report.pdf`، `report-print.pdf`، والفاتورة `standard-no-crn.pdf`.

| القياس | الدليل | التقرير | الطبعة | الوسم |
| :-- | :-- | :-- | :-- | :-- |
| `/ReversedChars` قبل→بعد | 588→465 | 552→410 | 552→410 | `مُثبت` |
| `merge_reversed --verify` (الأصل→الكاتب) | 123 زوجًا/246 تعديلًا · 0 مختلف | 142/284 · 0 | 142/284 · 0 | `مُثبت` (`evidence/verify-marker-edit.txt`) |
| `merge_reversed --report` على الناتج | 0 groups | 0 groups | 0 groups | `مُثبت` — **نقطة ثبات فقط**، ليست إثبات إزالة |
| PDFium/MuPDF render 150dpi | SAME 17/17 | SAME 17/17 | SAME 17/17 | `مُثبت` |
| كلمات PDFium/MuPDF/poppler/pdfkit/pdfminer | 0 حركة | 0 حركة | 0 حركة | `مُثبت`؛ pdf.js غير مقيس — `مجهول` |
| `verify_pdf` | 42/42 PASS | 42/42 PASS | 42/42 PASS | `مُثبت` |
| veraPDF 3b/ua1 | 0؛ baseline held | 0؛ baseline held | 0؛ baseline held | `مُثبت` |
| `screen_reader` JSON | مطابق للأساس | مطابق | مطابق | `مُثبت`؛ `no-ctrl` أحمر كما في الأساس (pdfjs مفقود) |
| ParentTree | PASS · البايتات الخام مطابقة | مطابق | مطابق | `مُثبت` |
| `test_reversed_merge` / `test_postprocess_reversed` | 14/14 · 4/4 | — | — | `مُثبت` |
| تكافؤ الكود الجديد: `merge_page(الأصل)` يقارن بناتج P1 | 123 · 17/17 مطابق | 142 · 17/17 | 142 · 17/17 | `مُثبت` (`code-equivalence.txt`) |

**Acrobat (قياس، والأساس المثبّت لم يتغيّر):**

| المستند | الكلمات قبل→بعد | `order_moved` قبل→بعد | التشكيل | الوسم |
| :-- | :-- | :-- | :-- | :-- |
| الدليل | 2542→**2540** | 19→**16** (ص2 1→0، ص10 15→13) | 0/11 | `مُثبت` (تفريغان محفوظان) |
| التقرير | 1760→**1759** | 17→**15** (ص16 5→3) | 0/97 | `مُثبت` |
| الطبعة | 1760→**1759** | 17→**15** (ص16 5→3) | 0/98 | `مُثبت` |

- **الترقيم (P3-8):** `acrobat_gate` يستعمل `getPageNthWord` الافتراضي، وهو ينزع الترقيم؛ لذلك `diff_words.py` في فرع #77 يطبع الآن `NON-EMPTY STRIPPED TOKENS IDENTICAL` لا `NON-EMPTY TOKENS IDENTICAL` (الالتزام `0492f37` في فرع #77؛ الملف ليس من فرع #75). بالاستخراج الخام، النقطتان تلتحقان بكلمتهما (`الرقمية:`، `آخر:`، `التفاعلية:`) — تحسّن، لا تطابق ترقيم.
- **تحقق البوابة:** على **الأساس المثبّت** `acrobat_gate` **FAIL بقصد**: التحسّن (`order_moved` انخفض، وصفحات 2/10/16 تحت الأساس بكلمة) يجعله يفشل، كما في التجربة. التفاصيل في `evidence/acrobat-gate-*-pinned.txt`. تمرير الفحص على **الأساس المقترح** مسجّل في `evidence/acrobat-gate-*-proposed-check.txt` لكنه **ليس تثبيتًا**.
- **الأساسات:** المثبّتة بقيت كما هي في `docs/layers/acrobat-baseline*.json`؛ الأرقام المحسّنة **مقترحة** في `evidence/proposed/`، والتفريغات `evidence/acrobat-*-p1-words.txt`. **القرار للمالك (R5)**، لا للمراجع.

**الفاتورة:** المرشّح لم يجد كتلًا قابلة للدمج: `/ReversedChars` 60→60، و`layer_sha` قبل/بعد **متطابق** `5fce361e3e98…` — أي لم يتغيّر `/Contents`، ولا حاجة إلى إعادة ختم. `test_invoice_layer_seal` PASS، والختم يفشل على طفرة الذيل (1bf9aa8b175c).

## 4. ما لم يُثبت

- **الاستماع البشري (R2)** على بناء P-1: لم يُجرَ. المطلوب: الدليل ص2 وص5 وص10؛ التقرير ص1 وص6 وص10 وص14.
- **pdf.js** غير مقيس محليًا (الحزمة غير مثبتة)؛ Falcon/Preview/Acrobat Read Out Loud لم تُستمع.
- **الفاتورة** قيست على `standard-no-crn` فقط؛ بقية corpus الفواتير لم تُبنَ في هذه الجولة.
- **إعادة تثبيت أساس Acrobat:** **لم تُنفَّذ**؛ الأرقام المحسّنة مقترحة في `evidence/proposed/` وتنتظر قرار المالك (R5). البوابة على الأساس المثبّت حمراء بقصد.
- **إعادة بناء من المصدر على CI** لم تُنفَّذ؛ البناءات محلية بـChrome 157، وأساسات المقارنة هي بناءات p27.
- **البديل المطابق حرفيًا لـISO** (إعادة ترتيب `Tj` مع `Tm` مطلق) لم يُجرَّب.
- **آلية Acrobat الداخلية** التي تجعله يقرأ الكتلة المدموجة كوحدة `مجهول`؛ المقيس هو الأثر.
- **فجوة x:** القاعدة تدمج على `dy` فقط؛ كتلتان على خط واحد لكن متباعدتان أفقيًا (عمودان) داخل MCID واحد لم تُقس؛ الخطر `مجهول`، والتغطية الحالية 17+17+17+1 صفحة.
- **التخطيات غير معدودة:** `--report` ليس جردًا للتخطيات — صفحة `BDC`/بلا MCID/غير مغلقة تُقرأ كصفحة بلا كتل، وصفحة مصفوفة `/Contents` قد يعدّها الضابط (يجمعها)، وصفحة `BI` تُجهضه؛ فلا يُستدل بالصفر على عدم وجود تخطٍّ. الأسباب معلنة في R8.

## 5. الملفات والأوامر

- `scripts/reversed_merge.py`، `scripts/test_reversed_merge.py`، `scripts/test_postprocess_reversed.py`، `postprocess.py`، `docs/layers/CONTRACT.md` (R7/R8).
- `reports/p1-writer-2026-12-12/REPORT.md` و`evidence/` (ومنها `proposed/` للأساس المقترح).
- `docs/layers/acrobat-baseline{,-report,-print}.json` — **بقيت مثبّتة كما هي**؛ لا إعادة تثبيت.

```bash
CHROME_PATH=…/Google\ Chrome\ for\ Testing PDF_SPEC=report_spec \
  .venv/bin/python build.py report-v1.html report.pdf
.venv/bin/python scripts/test_reversed_merge.py
.venv/bin/python scripts/test_postprocess_reversed.py
# من فرع #77 (المسار غير موجود في #75):
cd ~/Projects/pdf-gold-standard-l2 && .venv/bin/python experiments/l2-merge/merge_reversed.py --verify \
  ~/.hermes/cache/scratch/sr-feat/report.pdf ~/.hermes/cache/scratch/p1-build/report.pdf
.venv/bin/python scripts/acrobat_gate.py report.pdf --spec report_spec --baseline docs/layers/acrobat-baseline-report.json
.venv/bin/python scripts/render_sha.py --same sr-feat/report.pdf report.pdf
```
