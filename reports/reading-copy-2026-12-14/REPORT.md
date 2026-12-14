# نسخة القراءة — اللمسة البصرية النهائية (إزاحة `<dd>` + دمج صفوف البطاقات)

- **التاريخ:** 2026-12-14 · **الفرع:** `feat/reading-copy-epub` · **الأساس:** `origin/main = 3de7e7a`.
- **PR:** [#79](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/pull/79) — **مسودة، لا دمج** حتى يعاين المالك النسخة النهائية.
- **التزام الكود النهائي:** `85af65d` (25 التزامًا بعد `3de7e7a`) · **merge build SHA:** `a023d4d` · **CI:** تشغيل `49299223234` — **success 13/13** (`release` skipped).
- **ملفات الاستماع النهائية (من مخرجات CI):** `guide-reading-copy-a023d4d.epub` · `report-reading-copy-a023d4d.epub` · `report-print-reading-copy-a023d4d.epub` — منسوخة إلى مجلد الحزم الخارجي `pdf-gold-standard-reports/reading-copy-2026-12-14/` (الملفات نفسها غير مدخلة المستودع)، وصفحاتها المفرّغة في `final-a023d4d-pages/`.
- **لم يُعدَّل** `build.py` ولا `postprocess.py` ولا `guide-v2.html` ولا `report-v1.html` ولا CSS ولا مخرجات PDF. `git diff --name-only 3de7e7a...85af65d` لا يمسّ أيًّا منها.

## 1. الخلاصة التنفيذية

| الشرط | النتيجة | الدليل |
| :-- | :-- | :-- |
| **`V1` إزاحة `<dd>`** | `dl, dt, dd { margin: 0; padding: 0; }` في CSS؛ جدول الميزان التايبوغرافي (الدليل ص6) `<ul class="ts-table">` بأربع `<li><b>النموذج:</b> المواصفة</li>`؛ **0** `<dl>/<dt>/<dd>` في 51 صفحة | `reading_copy.py`؛ `final-a023d4d-pages/` |
| **`V2` دمج البطاقات** | **15** بطاقة قياس ← `<ul class="metrics">` (الدليل ص5/ص12 = 6، التقريران ص5/ص10/ص13 = 9 لكل منهما) · **6** بطاقات ألوان (الدليل ص6) ← `<ul class="swatches">` · **3** ملخصات فهرس (الدليل ص3) ← `<ul class="toc-summary">`؛ **0** `<p class="big|cap|cnm|chex|ts-lbl|ts-val">` · **0** `.sw-row`/`.sw` | صفحات CI الفعلية 51؛ الأمثلة الأربعة الحرفية في الموجز مطابقة |
| **فحص XHTML الفعلي** | 51 صفحة (17×3) صفحةً بصفحة: كل `<ul>` عناصرها `<li>` فقط · كل `<bdi>` واحد لكل عبارة (عدد `<bdi>` لم يتغير في الصفحات المعدَّلة: تقرير ص5/10/13 = 5/4/11، دليل ص6 = 6) · الصفحات مطابقة بايتًا لبناء `cef5513` | `final-a023d4d-pages/`؛ تدقيق المقاعد |
| **الحرّاس والطفرات** | `visual_problems` يرفض `p.big`/`p.cap` و`<dl class="ts-table">`، ويشترط تصفير `dl/dt/dd` في `reading.css`؛ طفرتان جديدتان بالسبب `mut-isolated-big` و`mut-dd-margin-reset`؛ المجموع **57/57 سلبية PASS** · 1/1 معايرة · 2/2 خارجي | `reading_structure_guards.py`؛ `test_reading_copy.py` |
| **نقاء النص** | **PASS ×3** — 17/14/14 شاهدًا، 0 محرّم، 0 كلمة ناقصة/زائدة؛ `:` المضافة للفصل البصري لا تغيّر الكلمات | `check_reading_purity.py` |
| **البوابات الرسمية** | **14/14 × 3، 0 SKIP** · EPUBCheck 5.4.0 `-u`: **0 fatals / 0 errors / 0 warnings / 0 usage × 3** · Ace 1.4.6 `-E`: **20/20 × 3 = 60/60** | `check-*.json` من أرتيفاكت CI |
| **ثبات PDF والبكسل** | **SAME 17/17 × 3** على `85af65d` | `reports/reading-copy-2026-12-14/SAME.txt` (2026-12-14T13:57:07Z) |
| **تحديث المهارة** | `SKILL.md` خطوة 10 تذكر `0 usage` + `-u` و`-E`؛ `references/xhtml-and-semantics.md` §6 يوثّق مزلق `<dd>` في Android WebView/@Voice وقاعدة دمج البطاقات في سطر `<li>` واحد | `skill/arabic-rtl-epub/` |
| **الفحص الخارجي المعزول** | 3 مقاعد مستقلة (Standards · Spec · Structure) على `3de7e7a...85af65d` + 51 صفحة XHTML: **APPROVE — صفر P0 / صفر P1 / صفر P2** | `REVIEW.md`؛ بوابة `check_review_report.py` **PASSED** |
| **CI** | تشغيل `49299223234` على `85af65d` — **13/13 SUCCESS** (`reading-copy` داخله) | §7 |

> **قاعدة الوسم:** كل رقم أعلاه `مُثبت` بأمر محلي أو بمخرجات CI؛ ما لم يُشغَّل (معاينة المالك البصرية) `مجهول` ومعلن في §8.

## 2. `V1` — إزاحة `<dd>` في جدول الميزان التايبوغرافي

- **الجذر:** `<dd>` داخل `<dl class="ts-table">` يأخذ هامش المتصفح الافتراضي (`margin-inline-start: 40px` في Android WebView) لعدم تصفيره في `reading.css`، فتظهر فجوة إزاحة في بداية سطور «الميزان التايبوغرافي المزدوج» (الدليل ص6).
- **الإصلاح في `scripts/reading_copy.py`:**
  - CSS: `dl, dt, dd { margin: 0; padding: 0; }` — وقاية دائمة لأي `<dd>` مستقبلي.
  - `render_ts_row` يخرج `<li><b>{النموذج}:</b> {المواصفة}</li>` داخل `<ul class="ts-table">` واحدة (بدل `<dl>/<dt>/<dd>`).
- **الشاهد بعد الإصلاح:** `guide/EPUB/text/page-06.xhtml` يحوي `<ul class="ts-table">` بأربع عناصر، منها حرفيًا `<li><b>عنوان نسخي بروح المخطوط:</b> خط أميري عريض · ٢١ نقطة</li>`؛ لا يوجد `<dl>`/`<dt>`/`<dd>` في أي من الصفحات الـ51.

## 3. `V2` — دمج صفوف البطاقات الزوجية

| المجموعة | العدد | الصفحات | الناتج |
| :-- | --: | :-- | :-- |
| بطاقات القياس (`.big` + `.cap`) | 15 | الدليل ص5 (3) وص12 (3)؛ التقرير ص5/ص10/ص13 (3 لكل)؛ `report-print` مرآة التقرير | `<ul class="metrics">` · `<li><b>{big}</b> {cap}</li>` |
| بطاقات الألوان (`.cnm` + `.chex`) | 6 | الدليل ص6 | `<ul class="swatches">` · `<li><b>{الاسم}:</b> <bdi dir="ltr" lang="en" xml:lang="en">#HEX</bdi></li>` |
| ملخصات الفهرس (`.ts-lbl` + `.ts-val`) | 3 | الدليل ص3 | `<ul class="toc-summary">` · `<li><b>{العنوان}:</b> {القيمة}</li>` |

- **أمثلة حرفية من صفحات CI:** `<li><b>٠</b> مخالفة <bdi dir="ltr" lang="en" xml:lang="en">3b</bdi> على هذا البناء</li>` (تقرير ص13) · `<li><b>٨١٪</b> كلمات <bdi dir="ltr" lang="en" xml:lang="en">Preview</bdi> بترتيبها قبل الإصلاح</li>` · `<li><b>حبر داكن:</b> <bdi dir="ltr" lang="en" xml:lang="en">#161E1B</bdi></li>` (دليل ص6) · `<li><b>الأرشفة والإتاحة:</b> صفر مخالفة معيارية</li>` (دليل ص3).
- **CSS:** `.ts-table, .metrics, .swatches, .toc-summary` ضمن القوائم النظيفة (`list-style: none; padding-inline-start: 0;`) مع `line-height: 1.7`، بلا `letter-spacing` ولا خلفيات صلبة.
- **المالك الواحد:** `render_clean_list` (تغليف `<ul>/<li>`) و`render_pairs` (صفوف label/value مع `sep` و`strict`) في `scripts/reading_copy.py` (994 سطرًا، تحت حد الـ1000)؛ حُذف عضو `toc-summary` الميت من `WRAPPERS`.

## 4. الحرّاس والطفرات

- `scripts/reading_structure_guards.py` → `visual_problems(pages, files)` (موصولة في `check_text` تحت `text-integrity`):
  - يرفض أي `<p class="big">` أو `<p class="cap">` (مقياس يتيم) — `isolated metric <p class="big">`.
  - يرفض أي `<dl class="ts-table">` — `type-scale table is still a <dl>`.
  - يشترط في `EPUB/styles/reading.css` قاعدة `dl, dt, dd` تحوي `margin: 0;` و`padding: 0;` — `missing dl/dt/dd margin:0 padding:0 reset`.
- `scripts/test_reading_copy.py`: طفرتان جديدتان مؤكِّدتان للسبب: `mut-isolated-big` (حقن `<p class="big">٣</p>` في ص5) و`mut-dd-margin-reset` (تغيير هامش dd إلى `0 0 0 40px`)؛ حُدِّثت `mut-dropped-single-digit` لتستهدف `<li><b>٠</b> مخالفة` بعد الدمج (حذف `٠` يفشل بـ`words missing`).
- **العدّاد:** **57/57 سلبية PASS** · 1/1 معايرة (`calibration-reference`) · 2/2 خارجي (`epubcheck-official`، `ace-by-daisy`).

## 5. تحديث مهارة المستودع

- `skill/arabic-rtl-epub/SKILL.md` — الخطوة 10: `EPUBCheck 5.4.0 (0 fatal · 0 error · 0 warning · 0 usage, run with -u)` و`Ace 1.4.6 (-E + report.json, 0 failed assertions)`.
- `skill/arabic-rtl-epub/references/xhtml-and-semantics.md` — قسم 6 جديد: مزلق `Android WebView` / `@Voice` في `<dd>` (`dl, dt, dd { margin: 0; padding: 0; }` + `<ul class="ts-table">`)، وقاعدة دمج بطاقات القياس القصيرة وأزواج الاسم/القيمة في `<li>` واحد مع القوائم النظيفة والحفاظ على `<bdi>`.

## 6. جولة المراجعة — إغلاق الـP2 الوحيد

- على الكود `b0be97e` (merge `cef5513`): Standards وSpec أعادا **APPROVE** بصفر P0/P1/P2؛ Structure أعاد **REQUEST CHANGES** بـ**P2 واحد**: `scripts/reading_copy.py` صار 1004 أسطر بعد إضافة الدمج (كان 955)، فتجاوز حدّ الـ1000 سطر.
- **الإصلاح البنيوي في `85af65d`:** دمج `render_pair_list`/`render_metrics_group` في `render_pairs` + `render_clean_list` (مالك واحد لشكل الصف والقائمة) وحذف `toc-summary` الميت من `WRAPPERS` ⇒ **994 سطرًا** (<1000)؛ الصفحات الـ51 مطابقة بايتًا لـ`cef5513`؛ الطفرات 57/57.
- **إعادة الفحص على `85af65d` + `final-a023d4d-pages`:** المقاعد الثلاثة **APPROVE** بالإجماع — **صفر P0 / صفر P1 / صفر P2**؛ الملاحظات P3 في `REVIEW.md` تحت `Declined to judge`.
- **بوابة التقرير:** `python3 scripts/check_review_report.py reports/reading-copy-2026-12-14/REVIEW.md` ⇒ **PASSED**.

## 7. القياسات — الأوامر والمخرجات الحرفية

### 7.1 ثبات الـPDF على `85af65d`
```
$ .venv/bin/python scripts/render_sha.py --same build/guide-v2-ar.pdf ci/guide/guide-v2-ar.pdf
SAME · 17 vs 17 page(s) at 150 dpi · pages 
$ .venv/bin/python scripts/render_sha.py --same build/report.pdf ci/report/report.pdf
SAME · 17 vs 17 page(s) at 150 dpi · pages 
$ .venv/bin/python scripts/render_sha.py --same build/report-print.pdf ci/report-print/report-print.pdf
SAME · 17 vs 17 page(s) at 150 dpi · pages 
```
السجل الحرفي: `reports/reading-copy-2026-12-14/SAME.txt` (2026-12-14T13:57:07Z).

### 7.2 الفاحص المستقل — 14/14 ×3 بلا SKIP
- `check-guide.json` و`check-report.json` و`check-report-print.json` (من أرتيفاكت CI `49299223234`): **14 صفًا، 14 `ok`، 0 `skipped`** لكل ملف.
- `epubcheck-official`: `0 fatals / 0 errors / 0 warnings / 0 usage` ×3 (سطر EPUBCheck الخام مع `-u`: `Messages: 0 fatals / 0 errors / 0 warnings / 0 infos / 0 usages`).
- `ace-by-daisy`: `20/20 assertions pass` ×3 (= 60/60).
- `text-integrity`: `17 pages match the source` ×3.

### 7.3 نقاء النص — المخرج الحرفي
```
PASS reading-copy-purity — 17 pages, 17 witnesses, 0 forbidden, 0 missing/extra source words   (guide)
PASS reading-copy-purity — 17 pages, 14 witnesses, 0 forbidden, 0 missing/extra source words   (report)
PASS reading-copy-purity — 17 pages, 14 witnesses, 0 forbidden, 0 missing/extra source words   (report-print)
```

### 7.4 الطفرات السلبية — 57/57
```
READING_COPY_PDF=build/guide-v2-ar.pdf READING_COPY_REPORT_PDF=build/report.pdf \
EPUBCHECK_JAR=/tmp/epubcheck-5.4.0/epubcheck.jar ACE_CMD="npx --yes @daisy/ace@1.4.6" \
.venv/bin/python scripts/test_reading_copy.py
→ 57/57 negative controls · 1/1 calibration fixture · 2/2 external tools
```
- **سلبي (57):** الحرّاس الـ14 والربط والعلاقات والتدقيق والأساس والنقاء؛ كل طفرة تفشل بالاسم وبرسالة السبب (`require=`)، ومنها `mut-isolated-big` و`mut-dd-margin-reset` و`mut-dropped-single-digit`.
- **معايرة (1):** `calibration-reference` (`reference_total=3`) — ليس طفرة سلبية ولا يُعدّ منها.
- **خارجي (2):** `epubcheck-official` (`0/0/0/0 usage`) و`ace-by-daisy` (`pass`) — يُشغَّلان في CI ويُطبع `SKIP` عند غيابهما ولا يُعدّان PASS.

### 7.5 التدقيق (CI) — الفئات السبع
| الفئة | guide | report | report-print |
| :-- | --: | --: | --: |
| `lone-punctuation` | 0 | 0 | 0 |
| `orphan-fragment` | 2 | 0 | 0 |
| `rotated-text-drop-risk` | 0 | 3 | 3 |
| `late-heading` | 14 | 0 | 0 |
| `sibling-split-risk` | 6 | 0 | 0 |
| `weird-char` | 0 | 0 | 0 |
| `missing-source-text` | 0 | 0 | 0 |

### 7.6 صفحة بصفحة — قبول الموجز على الملفات الفعلية
- فُحصت **51 صفحة XHTML** (17 × 3) من `reading-copy-2026-12-14/final-a023d4d-pages/` صفحةً بصفحة.
- الصفحات المعدَّلة فقط: `guide` 3/5/6/12؛ `report` و`report-print` 5/10/13؛ وباقي الصفحات (40) و`nav.xhtml` و`reading.css` مطابقة بايتًا لـ`cef5513`؛ الصفحات الـ51 كلها مطابقة بايتًا لبناء `85af65d` المحلي (فرق `package.opf` فقط في `dc:identifier`/`dcterms:modified` المشتقين من بصمة PDF).
- `guide` ص3: `<ul class="toc-summary">` بـ3 عناصر؛ ص5 وص12: `<ul class="metrics">` بـ3 عناصر لكلٍّ؛ ص6: `<ul class="swatches">` بـ6 عناصر + `<ul class="ts-table">` بـ4 عناصر.
- `report` و`report-print` ص5/ص10/ص13: `<ul class="metrics">` بـ3 عناصر لكل صفحة (9 لكل تقرير).
- 0 `<dl>/<dt>/<dd>` · 0 `<p class="big|cap|cnm|chex|ts-lbl|ts-val">` · 0 `.sw-row`/`.sw` في 51 صفحة.

### 7.7 CI النهائي
- تشغيل `49299223234` على `85af65d` (merge `a023d4d`) — **13/13 SUCCESS** + `release` skipped:
  `changes`, `build-report-print`, `build-reports`, `build-guide`, `build-invoice`, `checker-bare`, `build-conformance`, `build-checker-tests`, `build-checker-measure`, `reading-copy`, `checker-linux`, `build-screen-reader`, `build`.

## 8. ما لم يُثبت

1. **معاينة المالك البصرية** للملفات النهائية في `@Voice`/Apple WebView — `مجهول`؛ الفحص هنا بنيوي (XHTML/CSS) ولم يُشاهد العرض على الجهاز.
2. **إعادة اشتقاق ربط `dc:identifier`/`dcterms:modified`** من PDF الخاصة بـCI داخل جلسة المراجعة — المقاعد أثبتت تطابق الصفحات والـCSS والـOPF مع إعادة بناء محلية (فرق الحقلين المشتقين من بصمة PDF فقط)؛ القيم النهائية مثبتة بسجلات CI.
3. **الالتزام المستندات** (هذا التقرير + `REVIEW.md` + `SAME.txt` + نسخ `check-*.json`/`audit-*.json`) — لا يغيّر الكود؛ تشغيل CI الخاص به يُقرأ بعد الدفع في سجل الـPR.
4. **`orphan-fragment=2`** في الدليل و**`late-heading=14`** — قرار المالك يغلقهما؛ الخط الأساس محفوظ كما في الجولة السابقة.
5. **إعدادات حماية الفرع** في GitHub — لم تُفحص.
6. **`REPORT.md` مقابل `git rev-list`:** عدد التزامات نطاق المراجعة `3de7e7a..85af65d` = **25** (منها 3 التزامات مستندات جولة سابقة والتزام إصلاح الـP2)؛ وعلى HEAD التسليم تُضاف التزامات مستندات فقط.

## 9. أوامر إعادة الإنتاج

```bash
# 1) EPUB من المصدر المصيّر، مربوطة بالـPDF
.venv/bin/python scripts/reading_copy.py build/guide-v2-ar.pdf build/guide.epub --spec nav_spec
PDF_SPEC=report_spec .venv/bin/python scripts/reading_copy.py build/report.pdf build/report.epub --spec report_spec
PDF_SPEC=report_print_spec .venv/bin/python scripts/reading_copy.py build/report-print.pdf build/report-print.epub --spec report_print_spec

# 2) النقاء + الفاحص (14/14 بلا SKIP)
.venv/bin/python scripts/check_reading_purity.py build/guide.epub --spec nav_spec
.venv/bin/python scripts/check_reading_copy.py build/guide.epub --source-pdf build/guide-v2-ar.pdf --spec nav_spec \
  --epubcheck /tmp/epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6"

# 3) الطفرات (57/57 + معايرة + خارجي)
READING_COPY_PDF=build/guide-v2-ar.pdf READING_COPY_REPORT_PDF=build/report.pdf \
EPUBCHECK_JAR=/tmp/epubcheck-5.4.0/epubcheck.jar ACE_CMD="npx --yes @daisy/ace@1.4.6" \
.venv/bin/python scripts/test_reading_copy.py

# 4) ثبات PDF وبوابة مراجعة التقرير
.venv/bin/python scripts/render_sha.py --same build/guide-v2-ar.pdf ci/guide/guide-v2-ar.pdf
python3 scripts/check_review_report.py reports/reading-copy-2026-12-14/REVIEW.md
```

---

**{المدخلات}** مصدر `guide-v2.html`/`report-v1.html` المصيّر + ثلاثة PDFs مبنية + `manifest.json` المضمّن → **{الإثبات}** 51 صفحة XHTML مفحوصة (0 `<dl>/<dd>`، 0 `<p class="big|cap|cnm|chex|ts-lbl|ts-val">`، 15 بطاقة قياس و6 ألوان و3 ملخصات و4 صفوف ميزان في قوائم سطرية نظيفة، `<bdi>` سليم) · SAME 17/17×3 على `85af65d` · 14/14×3 بلا SKIP · EPUBCheck `0/0/0/0 usages`×3 · Ace `20/20×3=60/60` · نقاء 17/14/14 شاهدًا · 57/57 ضابطًا سلبيًا + 1/1 معايرة + 2/2 خارجي · CI `49299223234` 13/13 SUCCESS · 3 مقاعد معزولة `APPROVE` صفر P0/P1/P2 على `85af65d` + `final-a023d4d-pages` → **{الحالة النهائية}** PR #79 مسودة للمعاينة النهائية؛ لا دمج.

**ما لم يُثبت:** معاينة المالك البصرية في `@Voice`/Apple Books، وإعادة اشتقاق بصمة PDF داخل جلسة المراجعة، وقرار «المختلط»/`late-heading=14`، وإعدادات حماية الفرع، وتشغيل CI الخاص بالتزام المستندات — شروط إغلاقها أعلاه. **المراجعة المعزولة على `3de7e7a...85af65d` أُغلقت: صفر P0/P1/P2 و`APPROVE`، وبوابة `check_review_report.py` PASSED.**
