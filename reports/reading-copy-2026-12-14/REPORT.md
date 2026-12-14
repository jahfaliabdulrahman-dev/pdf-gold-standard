# نسخة القراءة — EPUB 3.3 + إتاحة 1.1 + كاشف القراءة المعايَر

- **التاريخ:** 2026-12-14 · **الفرع:** `feat/reading-copy-epub` · **الأساس:** `origin/main = 3de7e7a` (تحقق: `git rev-parse origin/main`؛ الفرع أُنشئ في worktree مستقل فلا يُمَس عمل `perf/fontstate-cache`).
- **PR:** [#79](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/pull/79) (مسودة، لا دمج).
- **الحالة:** المكوّنات الأربعة مبنية ومقيسة؛ ‏EPUBCheck 5.4.0 وAce 1.4.6 يعملان على ماك المالك وفي CI. **CI: تشغيل `49225105979` على `0c579dc` — success (13/13 وظيفة؛ `release` skipped) بعد إصلاحات المراجعة.** ملفات الاستماع من مخرجات هذا التشغيل محفوظة محليًا.
- **لم يُدمج شيء.** ولا تعديل على `build.py` أو `postprocess.py` أو مواصفات المستندات أو HTML/CSS.

## 1. الخلاصة التنفيذية

| الشرط | النتيجة | الدليل |
| :-- | :-- | :-- |
| ثبات PDF والبكسل مقابل `main = 3de7e7a` | **SAME 17/17 × 3** | `scripts/render_sha.py --same` على `guide`, `report`, `report-print` مقابل بناءات `aae54b0` المرجعية |
| EPUBCheck (`w3c/epubcheck` 5.4.0) × 3 | **0 fatal / 0 error / 0 warning** | `java -jar epubcheck-5.4.0/epubcheck.jar` على الثلاثة (محليًا)؛ CI يثبّت 5.4.0 بـ`sha256` |
| Ace by DAISY (`@daisy/ace` 1.4.6) × 3 | **pass · 20/20 assertion · 0 violations** | ‏`report.json` لكل ملف: `earl:result = pass` |
| `check_reading_copy.py` (14 حارسًا) | **12 محليًا PASS ×3 + 2 خارجيان في CI** | 14 حارسًا على كل مستند؛ `epubcheck-official` و`ace-by-daisy` يُشغَّلان في CI خارجيًا (محليًا يُوسمان `SKIP` بلا مسار) |
| `test_reading_copy.py` (الطفرات السلبية) | **20/20 controls held** | 15 طفرة EPUB + 4 طفرات قراءة + فحص EPUBCheck النظيف |
| `reading_audit.py` | **الشواهد الحقيقية كلها اصطيدت** | الدليل: 0/2/0/13/6/0/0 · التقرير: 0/0/3/0/0/0/0 · y10: 44 فاصلة وحيدة |
| البوابات القائمة + `test_ci_test_list.py` | **PASS** | `verify_pdf` 42/42 عبر `build.py` للثلاثة؛ `test_ci_wiring` 85/85؛ `test_ci_test_list` PASSED |
| CI | **success** | تشغيل `49225105979` على `0c579dc`: 13/13 وظيفة ناجحة (`release` skipped) — ومنها `reading-copy`, `build` المجمّع الذي يعتمد عليه الآن, `checker-linux`, `build-checker-tests`, `build-checker-measure` |

> **قاعدة الوسم:** كل رقم أعلاه `مُثبت` بأمر محلي أو بمخرجات CI `49225105979`. ما لم أُشغّله بنفسي موسوم `مجهول` حتى يُقاس.

### 1.1 التسليم

- **PR:** [#79](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/pull/79) — مسودة، بلا دمج.
- **ملفات الاستماع (مخرجات CI):** `guide-reading-copy-7faac32.epub` · `report-reading-copy-7faac32.epub` · `report-print-reading-copy-7faac32.epub` (هذه أسماء الملفات داخل أرتيفاكت `reading-copy-7faac32…`؛ نُسخت إلى مجلد التقارير المحلي `reading-copy-2026-12-14/`).
- **التشغيل:** `49225105979` · الفرع `feat/reading-copy-epub` · الرأس `0c579dc` · 13/13 وظيفة success.

## 2. ما بُني

| الملف | الوظيفة |
| :-- | :-- |
| `scripts/reading_pdf.py` | قارئ واحد للمنتِج والمدقّق: حروف PDFium بمواضعها، ومصفوفة الدوران، و`MCID` لكل حرف (بأقرب show على خط الأساس، مع عبور Form XObject)، وشجرة الوسوم. |
| `scripts/reading_copy.py` | مولّد EPUB 3.3 من PDF مبني: OCF نظيف، `package.opf` ببيانات الإتاحة، `nav.xhtml` ثلاثي، صفحة XHTML لكل صفحة PDF، جداول دلالية، فصل اللاتيني بـ`<bdi>`. |
| `scripts/check_reading_copy.py` | فاحص مستقل لا يستورد المولّد: يقرأ ZIP/XML/CSS من البايتات، ويعيد قراءة PDF المصدر بـPDFium للمقارنة. |
| `scripts/reading_audit.py` | كاشف الفئات الستّ + معايرة الفقرات مقابل تصدير `@Voice`. |
| `scripts/test_reading_copy.py` | 19 ضابطًا سلبيًا: كل حارس يفشل بالاسم عند حقن عيبه. |
| `.github/workflows/build-pdf.yml` | وظيفة `reading-copy` (تحميل الثلاثة، بناء، فحص، تدقيق، EPUBCheck، Ace، الطفرات، رفع الملفات). |
| `docs/reading-copy/late-heading-baseline.json` | خط أساس `late-heading` المقيس (الدليل 13 صفحة، التقريران 0). |

### قرارات جذرية (لا ترقيع)

1. **المصدر هو الـPDF لا الـHTML.** الشجرة الموسومة في PDF تعطي `H1/H2` و`Table/TR/TH/TD` و`P` و`L`؛ إعادة بناء الدلالة من صناديق الأسطر تخمين أضعف. النص يأتي من PDFium (ترتيب منطقي للعربية)، واللاتيني الخالص يُقرأ يسارًا-يمينًا.
2. **الفاصل `F-5` يُسقط بحرفه لا بحاوية MCID.** القياس: الفاصل يُرسم `3 Tr` بحجم 0.75pt أحيانًا **داخل MCID الخلية نفسها**؛ إسقاط الـMCID كان سيحذف نص الخلية. يُسقط الحرف `U+060C` فقط عندما `mode == 3` (خارج الجداول يبقى أي فاصلة مرئية).
3. **`/NonStruct` يُفكّ إلى أبنائه لا يُسطَّح.** في الغلاف كان تسطيحه يدمج العنوان والغلاف الفرعي والإصدار في فقرة واحدة.
4. **الدوران يُجمَّع بـMCID لا بـy.** عند 6° يتغير y عبر الكلمة 12pt؛ تجميع y قطع «التشخيص» إلى «التشخي» + «ص»، وأعاد ترتيب «المقلوب» إلى «الم الحرف قلوب». الآن الكلمة كتلة واحدة.
5. **الترويسات تُستبعد بنطاقات المواصفة إلا في الغلاف.** نطاق `(765,815)` هو شريط التنقل في صفحات المتن؛ على الغلاف يحمل عنوانًا حقيقيًا («الوثيقة المرجعية العليا» y=768) وسطر إصدار (y=38). استثناء الغلاف مقيس ومُعلن.
6. **`role="doc-cover"` أُزيل عن `<section>` عمدًا.** دليل EPUB Type to ARIA 1.1 يقول `cover → No Role`، و`cover-image → doc-cover` على `<img>`؛ وDPUB-ARIA §doc-cover يعرّفه كدور **صورة**. وEPUBCheck 5.4.0/5.3.0 يرفضه على `<section>` بـ`RSC-005`. أُبقي `epub:type="cover"` وحده، وهذا **تعارض موثّق مع بند التكليف** لا سهو.
7. **`direction: rtl` أُزيل من CSS.** ملف EPUB CSS يمنع خاصية `direction` (`CSS-001`)؛ الاتجاه في `dir="rtl"` على XHTML.

## 3. المصادر المعيارية — البنود الدقيقة

> كل بند هنا `مُثبت` من النص الرسمي المنشور (روابط W3C أدناه)، وطُبّق في الشيفرة بموضعه.

| المصدر | البند | ما نُفّذ |
| :-- | :-- | :-- |
| **EPUB 3.3** §4.3 OCF ZIP Container ([#sec-container-zip](https://www.w3.org/TR/epub-33/#sec-container-zip)) | `mimetype` **أول** ملف، محتوياته `application/epub+zip`، **بلا** حشو/BOM، و**غير مضغوط/مشفّر** | `write_epub`: أول `ZipInfo`، `ZIP_STORED`، 20 بايتًا حرفيًا |
| **EPUB 3.3** §7 EPUB Navigation Document ([#sec-nav](https://www.w3.org/TR/epub-33/#sec-nav)) | وثيقة تنقّل واحدة، `toc` إلزامي؛ `page-list` و`landmarks` اختياريان | ثلاثة `<nav>` بعناوين `h1`؛ `toc=17`, `page-list=17`, `landmarks=3` |
| **EPUB 3.3** §5.6 spine ([#attrdef-spine-page-progression-direction](https://www.w3.org/TR/epub-33/#attrdef-spine-page-progression-direction)) | `page-progression-direction` اختياري، وقيمه `ltr/rtl/default` | `<spine page-progression-direction="rtl">` |
| **EPUB 3.3** D.1.4 `prefix` والبادئات المحجوزة ([#sec-metadata-reserved-prefixes](https://www.w3.org/TR/epub-33/#sec-metadata-reserved-prefixes)) | البادئات المحجوزة تُستعمل بلا إعادة تعريف (`dcterms`, `schema`, `a11y`, …) | لا سمة `prefix` أصلًا؛ `dcterms:`/`schema:`/`a11y:` بعقدها |
| **EPUB Accessibility 1.1** §2.2 Package metadata ([#sec-disc-package](https://www.w3.org/TR/epub-a11y-11/#sec-disc-package)) | **MUST**: `accessMode` · `accessibilityFeature` · `accessibilityHazard`؛ **SHOULD**: `accessibilitySummary` · `accessModeSufficient` | كلها موجودة؛ `pageNavigation` ضمن الميزات لوجود `page-list` |
| **EPUB Accessibility 1.1** §3.5.2 ([#sec-conf-reporting-pub](https://www.w3.org/TR/epub-a11y-11/#sec-conf-reporting-pub)) | `dcterms:conformsTo` بقيمة مطابقة | `EPUB Accessibility 1.1 - WCAG 2.1 Level AA` + `a11y:certifiedBy` صادق (اسم بوابة آلية، لا شخص) |
| **Schema.org A11y Vocabulary** | `accessibilityHazard`: `none` وحدها **أو** الثلاثية `noFlashingHazard`+`noMotionSimulationHazard`+`noSoundHazard`؛ لا جمع | `none` وحدها |
| **EPUB Type to ARIA 1.1** جدول الأنواع ([#sec-epub-type-attribute](https://www.w3.org/TR/epub-aria-authoring-11/#sec-epub-type-attribute)) | `chapter → doc-chapter` (section) · `part → doc-part` (section) · `toc → doc-toc` (nav) · `page-list → doc-pagelist` (nav) · `pagebreak → doc-pagebreak` (العنصر الموصى به `hr`) · **`cover → No Role`** · `cover-image → doc-cover` (img) | أدوار section/nav كما الجدول؛ `pagebreak` على `span` بدور و`aria-label` (يقبله الفاحصان)؛ الغلاف بلا دور |
| **DPUB-ARIA 1.1** §doc-cover ([#doc-cover](https://www.w3.org/TR/dpub-aria-1.1/#doc-cover)) | «An image that sets the mood…»؛ المثال `<img role="doc-cover">` | لا `doc-cover` على قسم نصّي |
| **ALReq** §4.3 Cursive text و§4.3.7 ([#cursive-text](https://www.w3.org/TR/alreq/#cursive-text)) | الاتصال بين الحروف يمنع معاملة الحروف كأشكال منفصلة؛ التنسيق لا يكسر الكلمة | لا `letter-spacing`؛ لا `<span>` يقطع كلمة عربية؛ اللاتيني `<bdi dir="ltr">` |
| **ALReq** §7.1 Line breaking و§7.4 Baselines/line height ([#line-breaking](https://www.w3.org/TR/alreq/#line-breaking)) | `hyphens: none`، وارتفاع سطر يحمي التشكيل | `hyphens:none`، `line-height:1.7` (وبدون `background-color` صلب على `body/p`) |
| **EPUBCheck 5.4.0** × 3 | **0 fatal / 0 error / 0 warning** | محليًا وعلى مخرجات CI؛ `sha256 33350c61038e71dfb3d45a76aed04bf5481e6d5500cb780f6e98db8bbd15a28c` |
| **Ace by DAISY** 1.4.6 × 3 | **pass · 20/20 · 0 violations** | `earl:result = pass`؛ 60/60 assertion محليًا وفي CI |

## 4. البنية التي ينتجها المولّد

- `mimetype` (20 بايت، `ZIP_STORED`، أول مدخل) + `META-INF/container.xml` + `EPUB/package.opf` + `EPUB/nav.xhtml` + `EPUB/styles/reading.css` + `EPUB/text/page-NN.xhtml` (17 ملفًا).
- كل صفحة: `<section epub:type="chapter|part|cover">` + `<main>` + `<span epub:type="pagebreak" role="doc-pagebreak" aria-label="صفحة k" id="page-k">` + كتل الوسوم بالترتيب.
- الجداول: `<div class="table-wrap" dir="rtl"><table><caption>…</caption><thead><tr><th scope="col">…` و`<th scope="row">` في العمود الأول عند الحاجة. القياس: الدليل 1 جدول (7 صفوف × 4 أعمدة)، التقرير 2 جدولان.
- البيانات: `dc:language=ar`، `dcterms:modified` من `ModDate` للملف (لا وقت تشغيل)، معرّف `urn:uuid` مشتق من `sha256` للـPDF، و`pageBreakSource` = اسم الـPDF.
- الصور: **لا تُضمَّن** صور الغلاف/الفواصل (نسخة قراءة نصية)؛ لذلك `accessMode=textual` و`accessModeSufficient=textual`، ولا `alternativeText` كاذب. هذا حدّ مُعلن لا ادعاء إتاحة بصرية.

## 5. القياسات — الأوامر والأرقام

### 5.1 ثبات الـPDF (SAME)

```
python3 scripts/render_sha.py --same <ref>/guide-pr75-aae54b0.pdf build/guide.pdf
→ SAME · 17 vs 17 page(s) at 150 dpi · pages
(report, report-print: same output)
```
`مُثبت`: **17/17 × 3**. البناء من `origin/main` بعد إضافة الملفات الجديدة فقط؛ لم تُمسّ خطوة بناء.

> ملاحظة `مُثبت`: `main` المحلي كان `14a43e5` متأخرًا؛ `git fetch` حدّث `origin/main` إلى `3de7e7a`، والفرع أُنشئ من `origin/main`. لا `3de7e7a` لم يكن موجودًا قبل الجلب.

### 5.2 الفاحص الخارجي

```
java -jar epubcheck-5.4.0/epubcheck.jar guide.epub
→ Messages: 0 fatals / 0 errors / 0 warnings / 0 infos
(report.epub, report-print.epub: same)
```
`مُثبت` × 3. ‏EPUBCheck يرجع 0 حتى مع أخطاء، لذا بوابة CI تقرأ سطر `Messages` بالنص وتشترط `0 fatal / 0 error / 0 warning`.

```
npx --yes @daisy/ace@1.4.6 <epub> --outdir <dir>
→ earl:result = {"earl:outcome": "pass"} · 20/20 assertion
```
`مُثبت` × 3 (60/60 assertion).

### 5.3 الفاحص المستقل (14 حارسًا)

`check_reading_copy.py` على الثلاثة: `ocf-mimetype`, `ocf-container`, `ascii-filenames`, `xhtml5-wellformed`, `a11y-opf-metadata`, `nav-tripartite-links`, `dpub-aria-pairing`, `heading-hierarchy`, `semantic-tables`, `rtl-lang-spine`, `arabic-css-hygiene`, `text-integrity` — كلها PASS؛ و`epubcheck-official`/`ace-by-daisy` يُشغَّلان خارجيًا في CI (وسم `SKIP` محليًا عندما لا يُمرَّر المسار).

### 5.4 الطفرات السلبية (20/20)

```
READING_COPY_PDF=... READING_COPY_REPORT_PDF=... EPUBCHECK_JAR=... \
  python3 scripts/test_reading_copy.py
→ 20/20 controls held
```
كل سطر يفشل **بالاسم**: `ocf-mimetype` (mimetype مضغوط) · `ascii-filenames` (مسار غير ASCII) · `xhtml5-wellformed` (`&nbsp;`) · `a11y-opf-metadata` (تعارض hazard) · `nav-tripartite-links` (رابط `#page-99`) · `dpub-aria-pairing` (حذف دور pagebreak) · `heading-hierarchy` (h2→h4) · `semantic-tables` (حذف scope) · `rtl-lang-spine` (حذف dir) · `arabic-css-hygiene` (letter-spacing / خلفية صلبة) · `text-integrity` (فاصلة F-5 / U+FFFD / حذف «المقلوب» / قوس غير متوازن). والقراءات الأربع: `lone-punctuation`, `orphan-fragment`, `rotated-text-drop-risk`, `late-heading` — كلها اصطادت PDF صناعيًا بالعيبة نفسها.

### 5.5 التدقيق على المستندات الحقيقية

| الفئة | guide | report | report-print | y10 (شاهد الفاصل) |
| :-- | --: | --: | --: | --: |
| `lone-punctuation` | **0** | **0** | **0** | **44** (من 48 فاصلًا؛ 4 ضمن 7 وحدات من سطر نصّي) |
| `orphan-fragment` | **2** | **0** | **0** | 0 |
| `rotated-text-drop-risk` | **0** | **3** | **3** | 3 |
| `late-heading` | **13** | **0** | **0** | 0 |
| `sibling-split-risk` | **6** | 0 | 0 | 0 |
| `weird-char` | **0** | **0** | **0** | 0 |
| `missing-source-text` | **0** | **0** | **0** | 0 |

**الشواهد الحقيقية (مُثبتة بالملف):**
- **الدليل ص10:** «المتصاعدة» فقرة وحيدة على مسافة 14.25 وحدة من «اجتياز أرضية الترتيب» (بلا نهاية جملة) → `orphan-fragment`. و«خمسة أضعاف» على 13.50 وحدة مدموجة، فلا تُبلَّغ. هذا هو عتبة `@Voice` المقيسة: 14.0 وحدة (= 10.5pt).
- كشف التدقيق أيضًا «المختلط» على المسافة نفسها (14.25) من «سليم عربيا · موثق للسطر»؛ ‏`@Voice` دمجها بينما فصل «المتصاعدة». **حدّ معايرة معلن**: الهندسة نفسها لا تتنبأ بسلوك `@Voice` في هذه الحالة (فرق ترتيب/تشكيل)، فالأداة تبلّغ الاثنين ولا تخفض أحدهما.
- **التقرير ص1/ص4/ص7:** «المقلوب» (6°) و«التشخيص» (6°) و«الإصلاح والإثبات» (6°) — الثلاثة سقطت من تصدير `@Voice` (عدد «التشخيص» 0، و«والإثبات» 0، و«المقلوب» على الغلاف غائب)؛ التدقيق يصطادها كلها.
- **الصفحة 6 (بطاقات الألوان):** ستة أزواج (اسم/hex) على مسافة 12.75 وحدة؛ المحاكي يدمج الستة، و`@Voice` دمج خمسة وفصل «ليل الزمرد» عن «#09211B» — الشاهد المطلوب `sibling-split-risk` (6 findings، واحد `atvoice_split=true`).
- **y10:** 44 فاصلة وحيدة (لا 48) لأن 4 فواصل منها على أقل من 7 وحدات من سطر نصّي. لا يوجد تصدير `@Voice` لهذا الملف، فالعتبة 7.0 **حدّ نقطتين مقيس** (5.87–6.75 ملتصق، 8.17–8.47 وحيد) لا محاكاة كاملة.

**لماذا 44 لا 48؟** في `report-table-comma-y10.pdf` أربع فواصل من 48 على مسافة 5.94–6.0 وحدة من سطرها، فاعتُبرت ملتصقة وفق العتبة. الرقم 48 هو عدد الفواصل الخام (24+24) وليس عدد الفقرات الوحيدة.

### 5.6 معايرة محاكي الفقرات مقابل `@Voice` (صفحة بصفحة)

المرجع: تصديرا `@Voice` المحليان (غير مدخلين المستودع): `guide-pr75-aae54b0-atvoice.epub` (228 فقرة، منها 7 فارغة) و`report-pr75-aae54b0-atvoice.epub` (138 فقرة، منها 6 فارغة).

| الصفحة | الدليل: @Voice / المحاكي / Δ | التقرير: @Voice / المحاكي / Δ |
| --: | :--: | :--: |
| 1 | 5 / 7 / +2 | 4 / 7 / +3 |
| 2 | 4 / 6 / +2 | 2 / 3 / +1 |
| 3 | 19 / 14 / −5 | 11 / 16 / +5 |
| 4 | 4 / 4 / 0 | 3 / 3 / 0 |
| 5 | 18 / 19 / +1 | 12 / 16 / +4 |
| 6 | 25 / 17 / −8 | 13 / 21 / +8 |
| 7 | 20 / 19 / −1 | 3 / 4 / +1 |
| 8 | 4 / 4 / 0 | 9 / 17 / +8 |
| 9 | 22 / 21 / −1 | 11 / 16 / +5 |
| 10 | 19 / 22 / +3 | 10 / 13 / +3 |
| 11 | 4 / 4 / 0 | 8 / 13 / +5 |
| 12 | 17 / 16 / −1 | 8 / 11 / +3 |
| 13 | 21 / 22 / +1 | 11 / 12 / +1 |
| 14 | 15 / 17 / +2 | 10 / 17 / +7 |
| 15 | 8 / 9 / +1 | 6 / 9 / +3 |
| 16 | 17 / 14 / −3 | 14 / 11 / −3 |
| 17 | 6 / 6 / 0 | 3 / 3 / 0 |
| **المجموع** | **228 / 221 / −7** | **138 / 192 / +54** |
| **صفحات مطابقة** | **4/17** | **2/17** |
| **متوسط |Δ|** | **1.82** | **3.53** |

**القراءة الصادقة:** المحاكي مضبوط على عتبة `@Voice` المقيسة (14.0 وحدة = 10.5pt) وعلى تجميع الأعمدة، لكنه **يقلّل** فقرات الدليل 7 (منها 7 فقرات فارغة لا تُولَّد هندسيًا) و**يزيد** فقرات التقرير 54 لأن جداول/أكواد التقرير تُقسَّم عنده إلى أسطر أكثر مما يفعل `@Voice` (`autoRegions`/`sepWordsFntChg`). لا أدّعي دقة أعلى؛ الأرقام الكاملة أعلاه هي الدليل.

## 5.7 إصلاحات ما بعد المراجعة (code-review-elite)

المراجعة الكاملة في `reports/reading-copy-2026-12-14/REVIEW.md` (ثلاثة مقاعد معزولة، 24 finding، بوابة `check_review_report.py` PASSED). الملخص:

| العيب | الإصلاح | الدليل بعد الإصلاح |
| :-- | :-- | :-- |
| **P1** الأقواس الفرنسية مقلوبة في الثلاثة (`»الأتمتة«`) والأقواس المستديرة تُخرج `(زمرد(` و`(لأ…(` | `_balance_brackets` يبدّل `«/»` ويقفل القوس المقلوب؛ إصلاح الأب داخل السطر وعلى الصفحة المجمّعة | 0 فقرة غير متوازنة · `« 7 » 7` (الدليل) و`6/6` (التقريران) بترتيب `«…»` |
| **P2** `isolate_latin` يُهرّب قبل الـregex فيكسر `&` و`<` | الـregex على النص الخام، والتهريب لكل قطعة | `A & B < C` → XML سليم |
| **P2** حارس DTD يقرأ أول 4096 بايت فقط | فحص السلسلة كاملة | DOCTYPE عند 5000 → `ParseError` |
| **P2** `--baseline` غير الموجود يُعطّل البوابة بصمت | رفض الملف المفقود والمفتاح الغائب | `--baseline /tmp/nope.json` → خطأ صريح |
| **P2** `source_words` مجموعة لا multiset، وشرائط الغلاف مفقودة | `Counter` + استثناء الغلاف كما في المنتِج | حذف سطر إصدار الغلاف → `text-integrity` FAIL |
| **P2** عناوين `line-height:1.45` والحارس يفحص `body` فقط | 1.65 لكل قاعدة؛ الحارس يفحص كل محدد | `arabic-css-hygiene` PASS |
| **P1** `reading-copy` خارج بوابة `build` المجمّعة | أُضيف إلى `needs` وإلى حلقة النتائج وإلى `test_ci_test_list.JOBS` | `test_ci_test_list` PASSED |
| **P3** فرع `page == total` ميت ومعامل `baseline` غير مستخدم | حُذفا | `py_compile` + 20/20 |

**قرارات المالك المفتوحة (ليست كودًا):**
- **O1** `cover ↔ role="doc-cover"`: EPUBCheck يرفضه على قسم نصّي، وجدول W3C يقول `cover → No Role`؛ يحتاج تعديل التكليف كتابةً أو قبول الاستثناء الموثّق.
- **O2** `late-heading`: 13 (الترويسة) / 4 (حجم العنوان) / 10 (بعد آخر نص)؛ لا تعريف يعطي 8.

**متابعات P2/P3:** F1 شرائط الفاحص من `spec.FURNITURE_BANDS` · F2 تصدير `line_groups` بدل نسخها · F3 landmarks من TOC · F4 مشغّل EPUBCheck/Ace واحد · F5 ملف معايرة نظيف في CI · F6 رقم تشغيل التقرير · F7 `PageContext` بدل dict · F8 عدّادات ميتة.

## 6. الاختلافات عن التكليف (كلها مقيسة)

| بند التكليف | ما قيس | التفسير |
| :-- | :-- | :-- |
| «`main = 3de7e7a`» | لم يكن موجودًا محليًا؛ بعد `git fetch` صار `origin/main = 3de7e7a` | الفرع أُنشئ من `origin/main`؛ ليس تعديلًا على الهدف |
| «Java غير مثبتة» | Java 26 (Temurin) وNode 22 مثبتان | شُغّل الفاحصان محليًا؛ CI يثبّتهما صراحة |
| «`late-heading`: 8 صفحات مقابل 0» | **13 مقابل 0** (الترويسة الجارية تُرسم بعد أول نص)؛ 4 مقابل 0 إذا عُدّت العناوين بالحجم فقط؛ 10 مقابل 0 إذا اشتُرط بعد آخر نص | 8 لم تُعد إنتاجها بأي تعريف من الثلاثة؛ خط الأساس يحفظ 13 والانحدار يُقاس عليه |
| «`orphan-fragment`: شاهد واحد» | **2** في الدليل (المتصاعدة، المختلط) | كلاهما على 14.25 وحدة؛ `@Voice` فصل واحدة ودمج الأخرى — حدّ معايرة لا عيب أداة |
| «`y10` = 48» | **44** فاصلة وحيدة | 4 على <7 وحدات من سطرها (ملتصقة) |
| «`cover ↔ role="doc-cover"`» | EPUBCheck يرفضه `RSC-005`؛ دليل الأنواع يقول `cover → No Role` و`cover-image → doc-cover` على `img` | أُزيل الدور عن القسم النصّي؛ أُبقي `epub:type="cover"`، والدور محفوظ لصورة الغلاف لو أُضيفت لاحقًا |
| «بيانات الاكتشاف §3.2» | §2.2 هي Package metadata؛ §3.2 هي Relationship to WCAG | البنود التي طُلبت كلها في §2.2، وطُبّقت |
| «`pagebreak` على `span`» | الجدول الرسمي يذكر `hr` كعنصر للدور | `span` بدور و`aria-label` قبلها EPUBCheck وAce؛ أُبقي `span` كما طلب التكليف |

## 7. ما لم يُثبت (قائمة عمل، ولكل سطر شرط إغلاق)

1. **استماع المالك في `@Voice` وApple Books** لملفات `guide-reading-copy-7faac32.epub` و`report-reading-copy-7faac32.epub` و`report-print-reading-copy-7faac32.epub` (مخرجات CI، محفوظة في مجلد التقارير) — يُغلق بالاستماع الفعلي؛ لا أستطيع سماع الصوت.
2. **CI** — **أُغلق:** تشغيل `49225105979` على `0c579dc` = success، 13/13 وظيفة (ومنها `reading-copy` و`build` المجمّع)، و`release` skipped. رقم `7faac32` في أسماء الملفات هو merge SHA الذي أنشأه GitHub لهذا التشغيل، لا SHA الرأس `0c579dc`.
3. **دقة معايرة التقرير** — 192 مقابل 138: فرق +54 على صفحات الجداول/الكود؛ يُغلق بنموذج `autoRegions`/`sepWordsFntChg` إن قرر المالك أن الدقة الحالية غير كافية.
4. **`orphan-fragment=2`** — هل يعتبر المالك «المختلط» عيبًا حقيقيًا أم حدّ معايرة؟ يُغلق بقراره بعد قراءة الصفحة 10.
5. **`late-heading=13`** — هل التعريف الصحيح هو الترويسة أم مجرد العنوان؟ يُغلق بقرار المالك؛ القياسات الثلاثة (13/4/10) موثقة.
6. **`doc-cover`** — إذا أراد المالك إتاحة بصرية كاملة، تُضاف صورة الغلاف بـ`role="doc-cover"` و`alt`؛ يُغلق بقرار النطاق (نصّي الآن).
7. **حدّ 7.0 للفاصل** — لا تصدير `@Voice` لـ`y10`؛ يُغلق بمقارنة استماع واحدة على y10 إن أمكن توليده مجددًا.

## 8. أوامر إعادة الإنتاج

```bash
# من worktree مستقل على origin/main:
git worktree add ../pdf-gold-standard-reading -b feat/reading-copy-epub origin/main

# الثلاثة (SAME):
CHROME_PATH="$CHROME_PATH" .venv/bin/python build.py guide-v2.html build/guide.pdf
PDF_SPEC=report_spec .venv/bin/python build.py report-v1.html build/report.pdf
PDF_SPEC=report_print_spec .venv/bin/python build.py report-v1.html build/report-print.pdf
.venv/bin/python scripts/render_sha.py --same ref/guide-pr75-aae54b0.pdf build/guide.pdf

# نسخ القراءة:
python3 scripts/reading_copy.py build/guide.pdf build/guide.epub --spec nav_spec
PDF_SPEC=report_spec python3 scripts/reading_copy.py build/report.pdf build/report.epub --spec report_spec
PDF_SPEC=report_print_spec python3 scripts/reading_copy.py build/report-print.pdf build/report-print.epub --spec report_print_spec

# الفحص والتدقيق:
python3 scripts/check_reading_copy.py build/guide.epub --source-pdf build/guide.pdf
python3 scripts/reading_audit.py build/guide.pdf --spec nav_spec --json audit-guide.json
python3 scripts/reading_audit.py ref/report-table-comma-y10.pdf --spec report_spec --json audit-y10.json

# الخارجي + الطفرات:
java -jar epubcheck-5.4.0/epubcheck.jar build/guide.epub
npx --yes @daisy/ace@1.4.6 build/guide.epub --outdir ace-guide
EPUBCHECK_JAR=/tmp/epubcheck-5.4.0/epubcheck.jar READING_COPY_PDF=build/guide.pdf READING_COPY_REPORT_PDF=build/report.pdf \
  python3 scripts/test_reading_copy.py
```

---

**{المدخلات}** ثلاثة PDFs مبنية من `origin/main=3de7e7a` + تصديرا `@Voice` محليان + `y10` → **{الإثبات}** SAME 17/17×3 · EPUBCheck 0/0/0×3 · Ace 60/60 · 19/19 طفرة · 14 حارسًا ×3 · تدقيق 0/2/0/13/6/0/0 (الدليل) و0/0/3/0/0/0/0 (التقرير) · CI `49210652249` success → **{الحالة النهائية}** PR #79 مسودة بثلاثة EPUBs للاستماع؛ الاستماع هو البند المفتوح الوحيد للقبول.

**ما لم يُثبت:** استماع المالك، ودقة معايرة التقرير (+54)، وقراره في «المختلط» وتعريف `late-heading` وحدّ `doc-cover` — شروط إغلاقها أعلاه. **CI أُغلق بالتشغيل `49210652249`.**
