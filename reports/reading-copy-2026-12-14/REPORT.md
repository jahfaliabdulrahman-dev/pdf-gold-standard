# نسخة القراءة — EPUB 3.3 + إتاحة 1.1، الجولة الثانية (إغلاق P1×3 و P2×4 وتوحيد المهارة)

- **التاريخ:** 2026-12-14 · **الفرع:** `feat/reading-copy-epub` · **الأساس:** `origin/main = 3de7e7a`.
- **PR:** [#79](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/pull/79) — **مسودة، لا دمج** حتى يستمع المالك للملفات النهائية.
- **التزام الكود النهائي:** `7b19f0e` (20 التزامًا بعد `3de7e7a`) · **merge build SHA:** `e4bd48c` · **CI:** تشغيل `49277353822` — **success 13/13** (`release` skipped).
- **ملفات الاستماع النهائية (من مخرجات CI):** `guide-reading-copy-e4bd48c.epub` · `report-reading-copy-e4bd48c.epub` · `report-print-reading-copy-e4bd48c.epub` — منسوخة إلى مجلد الحزم الخارجي `pdf-gold-standard-reports/reading-copy-2026-12-14/` (الملفات نفسها غير مدخلة المستودع).
- **لم يُعدَّل** `build.py` ولا `postprocess.py` ولا `guide-v2.html` ولا `report-v1.html` ولا CSS ولا مخرجات PDF. `git diff --name-only 3de7e7a...7b19f0e` لا يمسّ أيًّا منها.

## 1. الخلاصة التنفيذية

| الشرط | النتيجة | الدليل |
| :-- | :-- | :-- |
| المصدر والربط | بناء من `render_markup.rendered_markup(spec, SOURCE_HTML)` + ربط `rendered_sha256` + عدد الصفحات + `TOC` + `/ModDate` + بصمة PDF | `scripts/reading_copy.py`؛ أي انحراف ⇒ `ReadingCopyError` |
| فحص صفحات XHTML الفعلية (51 صفحة) | **0** `<bdi dir="ltr">` متجاورة · **0** `<h1>` قبل `.eyebrow`/`.div-badge` · **0** `<i></i>` فارغة · **0** `· التالي` · **0** قوائم `<ul>` أحادية متتالية · ص17 `epub:type="backmatter"` | التفريغ الفعلي لمخرجات CI في `final-e4bd48c-pages/` و`check-*.json` |
| نقاء النص | **PASS ×3** — الدليل 17 شاهدًا، التقريران 14 شاهدًا؛ 0 محرّم و0 كلمة مصدر ناقصة/زائدة | `scripts/check_reading_purity.py` (§6.4) |
| ثبات PDF والبكسل | **SAME 17/17 × 3** على `7b19f0e` | `reports/reading-copy-2026-12-14/SAME.txt` |
| الفاحص المستقل | **14/14 PASS × 3، 0 SKIP** | `check_reading_copy.py --epubcheck … --ace …` |
| EPUBCheck 5.4.0 | **0 fatals / 0 errors / 0 warnings / 0 usage × 3** (`-u`؛ صفر `OPF-088`) | سطر `Messages:` الحرفي: `0 fatals / 0 errors / 0 warnings / 0 infos / 0 usages` |
| Ace by DAISY 1.4.6 | **pass · 20/20 assertion × 3 = 60/60** (`-E` + قراءة `report.json`) | `earl:outcome = pass` لكل assertion |
| الطفرات السلبية | **55/55 ضابطًا سلبيًا** · 1/1 معايرة · 2/2 خارجي (مفصولة بصدق) | §6.5 |
| كاشف القراءة | **الدليل 0/2/0/14/6/0/0 · التقريران 0/0/3/0/0/0/0** | `audit-*.json` من CI |
| توحيد المهارة | `skill/arabic-rtl-epub/` مضاف: 8 مراجع بتطابق 1:1 مع الفهرس، 0 مسارات شخصية، موحّد على `backmatter` و`cover → No Role` و`<bdi>` المجمّع | §4 |
| الفحص الخارجي المعزول | 3 مقاعد مستقلة (Standards · Spec · Structure) على `3de7e7a...7b19f0e` + 51 صفحة XHTML: **APPROVE — صفر P0 / صفر P1 / صفر P2** | `REVIEW.md`؛ بوابة `python3 scripts/check_review_report.py reports/reading-copy-2026-12-14/REVIEW.md` **PASSED** |
| CI النهائي على التزام الكود | تشغيل `49277353822` — **13/13 SUCCESS** (`reading-copy` داخله) | §1 و§6.8 |

> **قاعدة الوسم:** كل رقم أعلاه `مُثبت` بأمر محلي أو بمخرجات CI؛ ما لم يُشغَّل (استماع المالك) `مجهول` ومعلن في §9.

## 2. إغلاق `P1` الثلاثة (الشواهد قبل/بعد)

### 2.1 `P1-1` — عزل العبارة اللاتينية المتصلة في `<bdi>` واحد
- **الموضع:** `scripts/reading_copy.py` (`LATIN_TOKEN` / `LATIN_RUN` / `isolate_latin` / `inline`).
- **التنفيذ:** `LATIN_RUN` يلتقط العبارة كاملة (كلمات + مسافات + `· → — –` + أقواس ملتصقة + `#id` + `/ . : + -` + رموز مختلطة مثل `3b`) ويُغلّفها في `<bdi dir="ltr" lang="en" xml:lang="en">` واحد. `inline()` يُبقي `<svg>` الزخرفي مستبعدًا لكن يحوّل الفاصل بين نصّين إلى `→` نصية (كتلة `back-foot` في ص17).
- **الشاهد بعد الإصلاح (من صفحات CI):** تقرير ص16 `<bdi …>IBM Plex Sans Arabic</bdi>` و`<bdi …>Chrome Headless</bdi>`؛ ص17 `<bdi …>HTML → Chrome → PyMuPDF</bdi>`؛ دليل ص14 `pdf.js #22695` و`poppler #1889` و`ghostscript #710184` و`UserVoice #51965133` كل واحدة وحدة واحدة؛ تقرير ص13 `<bdi …>3b</bdi>`.
- **الحارس والطفرة:** `scripts/reading_structure_guards.py` يرفض `</bdi> <bdi` المتجاورة؛ `mut-split-ltr-bdi` يفشل بالاسم `adjacent <bdi`.

### 2.2 `P1-2` — تسلسل القراءة: لا انتزاع `<h1>` ولا مقارنة غير مرتّبة
- **الموضع:** `scripts/reading_copy.py` (بناء الصفحة بترتيب المصدر دون `insert(0, pop(...))`) و`compare_page` في `scripts/check_reading_copy.py`.
- **الشاهد بعد الإصلاح:** الصفحات الثماني (`guide` 1/3/4/8/11، `report` 1/4/7) تحفظ `.eyebrow`/`.div-badge` قبل `<h1>`، و**0** صفحة من 51 تقلب الترتيب. `check_headings` يتحقق من بدء التدرّج بـ`h1` دون اشتراط كونه أول عقدة DOM.
- **المقارنة:** `compare_page` يقارن **التسلسل** عند تساوي المجموعات ويرمي `reading order differs at token …`؛ `mut-swapped-order` يفشل بهذه الرسالة.

### 2.3 `P1-3` — البنية الدلالية والوسوم الفارغة والغلاف الخلفي
1. **الوسوم الفارغة:** 0 `<i></i>` أو أي وسم inline فارغ في 51 صفحة؛ `inline()` لا يُخرج عنصرًا بلا نص؛ الحارس في `reading_structure_guards.py`؛ `mut-empty-inline-tag` يفشل بـ`empty inline`.
2. **النقطة اليتيمة:** 0 `· التالي`/`· السابق`/`· الفهرس`/`· الغلاف`؛ `inline()` يُسقط `·` البادئة مع الأيقونة المستبعدة؛ الحارس `dangling separator`؛ `mut-orphan-separator` يفشل.
3. **جدول المقاسات:** دليل ص6 `<dl class="ts-table">` بأربع أزواج `<dt>/<dd>` (النموذج/المواصفة) بدل سطر مدمج.
4. **تجميع القوائم:** التقرير ص3 `<ul class="toc">` واحدة بـ7 صفوف؛ الدليل 8 صفوف؛ ص16 `<ul class="refs">` واحدة بـ4 صفوف في الثلاثة؛ مالك واحد للتجميع (`render_children`) وعناوين الصفوف تُبنى من `spec.REF_URLS` ورقم الصفحة المطبوع؛ الحارس يرفض قائمة `<ul>/<ol>` متجاورة؛ `mut-split-lists` يفشل.
5. **الغلاف الخلفي:** ص17 في الثلاثة `<section epub:type="backmatter">` بلا `role` (SSV 1.1؛ `backcover` ليس مصطلحًا في SSV 1.1 ويثير `USAGE(OPF-088)`). الفاحص يطلب `backmatter` ويرفض `cover`/`backcover`؛ `mut-backmatter-as-cover` و`mut-backmatter-as-backcover` يفشلان. EPUBCheck مع `-u`: **0 usages** ×3.
6. **إصلاحات المقاعد (المقفلة في `7b19f0e`):** `glyphbox.ghost` محفوظ بأقواس `<span class="glyphbox">(…)</span>` مع سهم العملية `←` (حارس + `mut-glyphbox-undelimited`)؛ صفوف المراجع روابط حيّة كاملة تغلّف العنوان والوصف (`<a href=…>` من `spec.REF_URLS` بالترتيب؛ حارس تسلسل الروابط + `mut-dropped-ref-link`/`mut-swapped-ref-url`)؛ صفوف TOC روابط داخلية لصفحتها المطبوعة (`page-NN.xhtml#page-N`؛ `mut-toc-unlinked`)؛ الحقول عناصر `<input>`/`<textarea aria-label>` مربوطة بعناوينها (`mut-dropped-field`/`mut-swapped-field-label`).

## 3. إغلاق `P2` الأربعة

| البند | التنفيذ والإثبات |
| :-- | :-- |
| **P2-1** طفرات الفاحص | `mut-forged-identifier` و`mut-forged-modified` و`mut-forged-source-sha` و`mut-forged-rendered-sha` (مع `require=` لرسالة السبب الصحيحة فلا تحجب `dc:identifier` عيبَ hash) و`mut-no-allow-skip` (`REFUSED`) و`audit-sibling-split`. العدّاد يفصل: **55/55 سلبية · 1/1 معايرة · 2/2 خارجي** |
| **P2-2** التوثيق | أُعيدت كتابة `REPORT.md` كاملًا (لا سطر «يُقرأ بعد التشغيل») والمخرج الحرفي للنقاء في §6.4؛ `REVIEW.md:3` يذكر `git rev-list --count 3de7e7a..7b19f0e` = **20** (وHEAD بعد التزام المستندات 21)؛ أداة البوابة داخل المستودع: `python3 scripts/check_review_report.py reports/reading-copy-2026-12-14/REVIEW.md` وموصولة بـCI |
| **P2-3** قصر استثناء النقاء | `check_reading_purity.py`: الشاهد `» إلى الحافظة «` مقبول فقط في صفحة التقرير 5 مع وجود الزوجين الصحيحين `«الأتمتة»` و`«األتمتة»`، ومرفوض في أي صفحة أخرى أو في `nav_spec`؛ `purity-witness-scope` يفشل على ص6 بالاسم |
| **P2-4** الأرقام أحادية الخانة | `_tokens_for_compare_list` يُدخل كل رقم مفرد (`0-9` و`٠-٩`) وتُفصل «و» الملتصقة باللاتيني؛ `mut-dropped-single-digit` (حذف `٠` من ص13 بالتقرير) يفشل بـ`words missing` |

## 4. توحيد المهارة داخل المستودع `skill/arabic-rtl-epub/`

- المجلد مضاف في الفرع بجوار `skill/arabic-rtl-pdf/`: `SKILL.md` + **8** ملفات `references/*.md`، وفهرس `SKILL.md` يذكر الأسماء الثمانية نفسها بتطابق 1:1.
- **صفر مسارات شخصية:** `grep -rnE '/Users/|~/\.hermes|/home/' skill/arabic-rtl-epub/` ⇒ لا نتائج.
- **القواعد الموحّدة المثبتة:** `epub:type="backmatter"` للغلاف الخلفي (مع توثيق أن `backcover` ليس في SSV 1.1 ويثير `USAGE(OPF-088)`)؛ الغلاف الأمامي `<section epub:type="cover">` بلا `role="doc-cover"` (`cover → No Role`) و`doc-cover` لـ`<img>` فقط؛ عزل كل عبارة لاتينية متصلة في `<bdi dir="ltr" lang="en" xml:lang="en">` واحد؛ `eyebrow` قبل `<h1>`؛ القوائم المجمّعة؛ حذف الوسوم الفارغة؛ إلزام `code-review-elite` بصفر P0/P1/P2؛ `pageBreakMarkers` لا `printPageNumbers`؛ EPUBCheck `-u` بـ0 usage؛ Ace `-E` + قراءة `report.json`.
- **مدمج فيها:** خلاصة `@Voice`/Apple Books (إسقاط النصوص المدوّرة، فصل/دمج الفقرات عند فجوة 14.0 وحدة نص، عكس سلاسل `<bdi>` المفردة) ومصفوفة الطفرات السلبية (43 اسمًا في `SKILL.md` و`references/validation-tools-and-review.md`).

## 5. المصادر الرسمية — البنود المطبَّقة

| المصدر | البند | ما نُفّذ وقيس |
| :-- | :-- | :-- |
| Unicode UAX #9 و W3C Inline Bidi Markup | «العنصر يحتوي العبارة المعاكسة الاتجاه كاملة ولا شيء غيرها» | `<bdi dir="ltr" lang="en" xml:lang="en">` واحد لكل عبارة متصلة (مسافات/رموز/`#id`/`3b`/أقواس)؛ 0 `<bdi>` متجاورة |
| W3C WCAG 2.1 SC 1.3.1 و1.3.2 | العلاقات والمتتالية المعنوية | القوائم المجمّعة (`ul`/`ol`/`dl`)، وعدم انتزاع `h1` قبل `eyebrow`، ومقارنة تسلسل النص |
| W3C EPUB 3.3 SSV 1.1 | `backmatter` للغلاف الخلفي؛ `backcover` غير موجود | ص17 `<section epub:type="backmatter">` بلا دور؛ `USAGE(OPF-088)` = 0 |
| EPUB Accessibility 1.1 / Techniques 1.1 | `pageBreakMarkers` لا `printPageNumbers`؛ `pageBreakSource` بلا بادئة `a11y:` | OPF يعلن `pageBreakMarkers` فقط و`<meta property="pageBreakSource">`؛ الفاحص يرفض `printPageNumbers` (`mut-feature-printpagenumbers`) |
| Ace by DAISY CLI | `-E, --exiterror2` مع قراءة `report.json` | `check_reading_copy.py` و`test_reading_copy.py` يستدعيان `-E` ويقرآن `earl:outcome` وكل assertion |
| EPUBCheck 5.4.0 | `-u / --usage` يكشف `OPF-088` | الفاحص يستدعي `-u` ويشترط 0 usage في `Messages:` |

## 6. القياسات — الأوامر والمخرجات الحرفية

### 6.1 ربط المصدر والـPDF
```
reading_copy: guide  pages=17 rendered=51b2fa636e94
reading_copy: report pages=17 rendered=ac4449889723
reading_copy: print  pages=17 rendered=5a3decda7e0c
```
`rendered_sha256` يُقارن بـ`manifest.json` المضمّن في PDF، و`dcterms:modified` من `/ModDate` أو XMP، و`urn:uuid` من sha256 الـPDF.

### 6.2 ثبات الـPDF (SAME على `7b19f0e`)
```
$ .venv/bin/python scripts/render_sha.py --same build/guide-v2-ar.pdf ci/guide/guide-v2-ar.pdf
SAME · 17 vs 17 page(s) at 150 dpi · pages 
$ .venv/bin/python scripts/render_sha.py --same build/report.pdf ci/report/report.pdf
SAME · 17 vs 17 page(s) at 150 dpi · pages 
$ .venv/bin/python scripts/render_sha.py --same build/report-print.pdf ci/report-print/report-print.pdf
SAME · 17 vs 17 page(s) at 150 dpi · pages 
```
السجل الحرفي: `reports/reading-copy-2026-12-14/SAME.txt` (قياس 2026-12-14T11:56:47Z).

### 6.3 الفاحص المستقل — 14/14 ×3 بلا SKIP
```
python3 scripts/check_reading_copy.py <epub> --source-pdf <pdf> --spec <spec> \
  --epubcheck epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6"
```
- `check-guide.json` و`check-report.json` و`check-report-print.json` (من CI): **14 صفًا، 14 `ok`، 0 `skipped`** لكل ملف.
- `epubcheck-official` detail: `"0 fatals / 0 errors / 0 warnings / 0 usage"`؛ سطر EPUBCheck الخام مع `-u`: `Messages: 0 fatals / 0 errors / 0 warnings / 0 infos / 0 usages`.
- `ace-by-daisy` detail: `"20/20 assertions pass"` ×3 (= 60/60 إجمالًا).
- حرّاس XHTML البنيوية في `scripts/reading_structure_guards.py` (فصلت لتُبقي `check_reading_copy.py` عند 924 سطرًا تحت حدّ 1000، ولا تستورد المولّد).

### 6.4 نقاء النص — المخرج الحرفي
```
$ .venv/bin/python scripts/check_reading_purity.py <guide.epub> --spec nav_spec
PASS reading-copy-purity — 17 pages, 17 witnesses, 0 forbidden, 0 missing/extra source words
$ .venv/bin/python scripts/check_reading_purity.py <report.epub> --spec report_spec
PASS reading-copy-purity — 17 pages, 14 witnesses, 0 forbidden, 0 missing/extra source words
$ .venv/bin/python scripts/check_reading_purity.py <report-print.epub> --spec report_print_spec
PASS reading-copy-purity — 17 pages, 14 witnesses, 0 forbidden, 0 missing/extra source words
```

### 6.5 الطفرات السلبية — 55/55
```
READING_COPY_PDF=build/guide-v2-ar.pdf READING_COPY_REPORT_PDF=build/report.pdf \
EPUBCHECK_JAR=/tmp/epubcheck-5.4.0/epubcheck.jar ACE_CMD="npx --yes @daisy/ace@1.4.6" \
.venv/bin/python scripts/test_reading_copy.py
→ 55/55 negative controls · 1/1 calibration fixture · 2/2 external tools
```
- **سلبي (55):** الحرّاس الـ14 والربط والعلاقات والتدقيق السبعي والأساس والنقاء؛ كل طفرة تفشل بالاسم وبرسالة السبب (`require=`). تشمل الجديدة: `mut-split-ltr-bdi`, `mut-swapped-order`, `mut-empty-inline-tag`, `mut-orphan-separator`, `mut-split-lists`, `mut-backmatter-as-cover`, `mut-backmatter-as-backcover`, `mut-feature-printpagenumbers`, `mut-dropped-field`, `mut-swapped-field-label`, `mut-glyphbox-undelimited`, `mut-dropped-ref-link`, `mut-swapped-ref-url`, `mut-toc-unlinked`, `mut-dropped-single-digit`، وأربع طفرات ربط مزوّر، و`mut-no-allow-skip`.
- **معايرة (1):** `calibration-reference` (`reference_total=3`) — ليس طفرة سلبية ولا يُعدّ منها.
- **خارجي (2):** `epubcheck-official` (`0/0/0/0 usage`) و`ace-by-daisy` (`pass`) — يُشغَّلان في CI ويُطبع `SKIP` عند غيابهما ولا يُعدّان PASS.

### 6.6 التدقيق (CI) — الفئات السبع
| الفئة | guide | report | report-print |
| :-- | --: | --: | --: |
| `lone-punctuation` | 0 | 0 | 0 |
| `orphan-fragment` | 2 | 0 | 0 |
| `rotated-text-drop-risk` | 0 | 3 | 3 |
| `late-heading` | 14 | 0 | 0 |
| `sibling-split-risk` | 6 | 0 | 0 |
| `weird-char` | 0 | 0 | 0 |
| `missing-source-text` | 0 | 0 | 0 |

### 6.7 صفحة بصفحة — قبول §5 على الملفات الفعلية
- فُحصت **51 صفحة XHTML** (17 × 3) من مخرجات CI المفرّغة في `reading-copy-2026-12-14/final-e4bd48c-pages/`.
- `grep -rEo '</bdi>[[:space:]]+<bdi'` ⇒ 0؛ الوسوم الفارغة ⇒ 0؛ `· التالي` ⇒ 0؛ قوائم أحادية متتالية ⇒ 0 (حارس الفاحص).
- ص17: `<section epub:type="backmatter">` ×3؛ ص1: `<section epub:type="cover">` بلا `role`.
- روابط TOC: 8 (دليل) و7 (تقرير وتقرير الطباعة) روابط داخلية صحيحة؛ روابط المراجع: 4 في كل كتاب بتسلسل `spec.REF_URLS`؛ الحقول: 3 عناصر `<input>`/`<textarea>` مع 3 عناوين مربوطة لكل كتاب.

### 6.8 CI النهائي
- تشغيل `49277353822` على `7b19f0e` (merge `e4bd48c`) — **13/13 SUCCESS** + `release` skipped:
  `changes`, `build-report-print`, `build-reports`, `build-guide`, `build-invoice`, `checker-bare`, `build-conformance`, `build-checker-tests`, `build-checker-measure`, `reading-copy`, `checker-linux`, `build-screen-reader`, `build`.

## 7. الفحص الخارجي المعزول (`code-review-elite`)

- **الهدف:** `git diff 3de7e7a...7b19f0e` (20 التزامًا) + 51 صفحة XHTML الفعلية من أرشيف CI.
- **المقاعد:** ثلاث جلسات مستقلة تمامًا وبسياق مستقل (Standards · Spec · Structure)، للقراءة فقط، راجعت الشيفرة **والصفحات المفرّغة صفحةً بصفحة**.
- **النتيجة:** `APPROVE` بالإجماع — **صفر P0 / صفر P1 / صفر P2**. الملاحظات `P3` مسجلة في `REVIEW.md` تحت `Declined to judge` وغير حاجزة.
- **بوابة التقرير:** `python3 scripts/check_review_report.py reports/reading-copy-2026-12-14/REVIEW.md` ⇒ **PASSED** (والأداة نفسها في `scripts/` ومربوطة بـCI).

## 8. الاختلافات والملاحظات المقيسة

| البند | ما قيس | التفسير |
| :-- | :-- | :-- |
| «Ace 60/60 × 3» | 20 assertion لكل ملف ×3 = 60/60 | الرقم الكلي مطابق؛ التوزيع 20 لكل مستند |
| «EPUBCheck 0/0/0» | `0 fatals / 0 errors / 0 warnings / 0 usages` (مع `-u`) | الفاحص يسجّل `0 usage` ويشترطها؛ الفحص الخام يطبع `0 usages` |
| `backcover` في SSV 1.1 | غير موجود؛ الموجود `backmatter` | استُخدم `backmatter`؛ EPUBCheck `-u` ⇒ 0 usage |
| `pageBreakMarkers` | مثبت في OPF ×3 | `printPageNumbers` مرفوض بالحارس والطفرة |

## 9. ما لم يُثبت

1. **استماع المالك** للملفات النهائية في `@Voice`/Apple Books — `مجهول`؛ لا أستطيع سماع الصوت.
2. **دقة محاكي `@Voice`** — الفرق +54 في التقرير على صفحات الجداول/الأكواد حدّ معايرة معلن، لم يُدَّعَ إغلاقه.
3. **`orphan-fragment=2`** في الدليل و**`late-heading=14`** (تعريف O2) — قرار المالك يغلقهما؛ الخط الأساس محفوظ.
4. **إعدادات حماية الفرع** في GitHub — لم تُفحص.
5. **التزام المستندات** (هذا التقرير + `REVIEW.md` + `SAME.txt` + `check-*.json`) — لا يغيّر الكود؛ تشغيل CI الخاص به يُقرأ بعد الدفع في سجل الـPR.
6. **`REPORT.md` مقابل `git rev-list`**: عدد التزامات نطاق المراجعة `3de7e7a..7b19f0e` = **20** (كود)؛ وعلى HEAD التسليم تُضاف التزامات مستندات فقط (`git rev-list --count 3de7e7a..HEAD` = 20 + عدد التزامات المستندات، بلا تغيير كود).

## 10. أوامر إعادة الإنتاج

```bash
# 1) بناء الـPDF (بلا تغيير في هذه الجولة)
CHROME_PATH="$CHROME_PATH" .venv/bin/python build.py guide-v2.html build/guide-v2-ar.pdf
PDF_SPEC=report_spec .venv/bin/python build.py report-v1.html build/report.pdf
PDF_SPEC=report_print_spec .venv/bin/python build.py report-v1.html build/report-print.pdf
.venv/bin/python scripts/render_sha.py --same build/guide-v2-ar.pdf ci/guide/guide-v2-ar.pdf
.venv/bin/python scripts/render_sha.py --same build/report.pdf ci/report/report.pdf
.venv/bin/python scripts/render_sha.py --same build/report-print.pdf ci/report-print/report-print.pdf

# 2) EPUB من المصدر المصيّر، مربوطة بالـPDF
.venv/bin/python scripts/reading_copy.py build/guide-v2-ar.pdf build/guide.epub --spec nav_spec
PDF_SPEC=report_spec .venv/bin/python scripts/reading_copy.py build/report.pdf build/report.epub --spec report_spec
PDF_SPEC=report_print_spec .venv/bin/python scripts/reading_copy.py build/report-print.pdf build/report-print.epub --spec report_print_spec

# 3) النقاء + الفاحص (14/14 بلا SKIP)
.venv/bin/python scripts/check_reading_purity.py build/guide.epub --spec nav_spec
.venv/bin/python scripts/check_reading_copy.py build/guide.epub --source-pdf build/guide-v2-ar.pdf --spec nav_spec \
  --epubcheck /tmp/epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6"

# 4) الطفرات (55/55 + معايرة + خارجي)
READING_COPY_PDF=build/guide-v2-ar.pdf READING_COPY_REPORT_PDF=build/report.pdf \
EPUBCHECK_JAR=/tmp/epubcheck-5.4.0/epubcheck.jar ACE_CMD="npx --yes @daisy/ace@1.4.6" \
.venv/bin/python scripts/test_reading_copy.py

# 5) بوابة مراجعة التقرير
python3 scripts/check_review_report.py reports/reading-copy-2026-12-14/REVIEW.md
```

---

**{المدخلات}** مصدر `guide-v2.html`/`report-v1.html` المصيّر + ثلاثة PDFs مبنية + `manifest.json` المضمّن → **{الإثبات}** ربط `rendered_sha256` ×3 · SAME 17/17×3 على `7b19f0e` · 51 صفحة XHTML مفحوصة (0 `bdi` متجاورة، 0 `h1` منزوع، 0 وسم فارغ، 0 `·` يتيمة، 0 قوائم أحادية، `backmatter` ص17) · 14/14×3 بلا SKIP · EPUBCheck `0/0/0/0 usages`×3 · Ace `20/20×3=60/60` · نقاء 17/14/14 شاهدًا بلا محرّم · 55/55 ضابطًا سلبيًا + 1/1 معايرة + 2/2 خارجي · تدقيق 0/2/0/14/6/0/0 و0/0/3/0/0/0/0 · `skill/arabic-rtl-epub/` 8/8 بلا مسارات شخصية · CI `49277353822` 13/13 SUCCESS · 3 مقاعد معزولة `APPROVE` صفر P0/P1/P2 → **{الحالة النهائية}** PR #79 مسودة للمراجعة والاستماع؛ لا دمج.

**ما لم يُثبت:** استماع المالك في `@Voice`/Apple Books، ودقة محاكي `@Voice` (+54 في التقرير)، وقرار «المختلط» وتعريف `late-heading=14`، وإعدادات حماية الفرع، وتشغيل CI الخاص بالتزام المستندات — شروط إغلاقها أعلاه. **المراجعة المعزولة على `3de7e7a...7b19f0e` أُغلقت: صفر P0/P1/P2 و`APPROVE`، وبوابة `check_review_report.py` PASSED.**
