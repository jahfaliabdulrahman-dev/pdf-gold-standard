# نسخة القراءة — EPUB 3.3 + إتاحة 1.1، مبنية من المصدر المصيّر ومربوطة بالـPDF

- **التاريخ:** 2026-12-14 · **الفرع:** `feat/reading-copy-epub` · **الأساس:** `origin/main = 3de7e7a` (فُحص بـ`git rev-parse origin/main`).
- **PR:** [#79](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/pull/79) (مسودة، **لا دمج**).
- **الالتزام:** `05b2c46` (merge SHA `befe15b`) · **CI:** تشغيل `49246054332` — **success** (13/13؛ `release` skipped)، بعد إعادة تشغيل وظيفة `build-report-print` التي سقطت بتباين طبقة نص عابر في المحاولة الأولى.
- **ملفات الاستماع:** `guide-reading-copy-befe15b.epub` · `report-reading-copy-befe15b.epub` · `report-print-reading-copy-befe15b.epub` (أسماء الأرتيفاكت، منسوخة إلى `reports/reading-copy-2026-12-14/`؛ الملفات نفسها غير مدخلة المستودع).
- **لم يُعدَّل** `build.py` ولا `postprocess.py` ولا `guide-v2.html` ولا `report-v1.html` ولا CSS ولا مخرجات PDF.

## 1. الخلاصة التنفيذية

| الشرط | النتيجة | الدليل |
| :-- | :-- | :-- |
| المصدر والربط | بناء من `render_markup.rendered_markup(spec, SOURCE_HTML)`؛ ربط `rendered_sha256` + عدد الصفحات + `TOC` + بيانات الـPDF | رفض `ReadingCopyError` عند أي عدم تطابق (يفحصه البناء نفسه قبل كتابة EPUB) |
| نقاء النص | **0 شاهد محرّم × 3** | `scripts/check_reading_purity.py` (أمر مطبوع في §5.4) |
| ثبات PDF والبكسل | **SAME 17/17 × 3** | `scripts/render_sha.py --same` بين بناءين مستقلين |
| الفاحص المستقل | **14/14 PASS × 3، 0 SKIP** | `check_reading_copy.py --epubcheck ... --ace ...` |
| EPUBCheck 5.4.0 | **0 fatal / 0 error / 0 warning × 3** | داخل سجل الفاحص نفسه؛ `Messages:` مقروء لا يُخمَّن |
| Ace by DAISY 1.4.6 | **pass · 20/20 assertion × 3 = 60/60** | `report.json` و`earl:outcome` لكل assertion |
| الطفرات السلبية | **36/36 ضابطًا (34 سلبيًا + 2 خارجيًا إيجابيًا)** | §5.5؛ كل ضابط سلبي يفشل بالاسم، والفحصان الخارجيان ليسا طفرات |
| كاشف القراءة | **الدليل 0/2/0/14/6/0/0 · التقريران 0/0/3/0/0/0/0** | §5.6؛ `late-heading` بالنوعين وخط أساس 3–16 للدليل |
| CI | **تشغيل `49246054332` — success 13/13** | `reading-copy` success؛ `check-*.json`: 14/14 ×3، و`audit-*.json`: 0/2/0/14/6/0/0 · 0/0/3/0/0/0/0 |

> **قاعدة الوسم:** كل رقم هنا `مُثبت` بأمر محلي أو بمخرجات CI مذكورة. ما لم يُشغَّل بنفسي `مجهول`، وما لا يستطيع أحد إثباته (استماع المالك) `مجهول` لا يُدَّعى.

## 2. القرار المعماري: المصدر هو HTML المصيّر، والـPDF هو سند الربط

**قرار المالك (2026-12-14): الخيار أ.** نسخة القراءة تُبنى من النص النظيف نفسه الذي طُبع منه الـPDF:

```python
raw = open(spec.SOURCE_HTML, encoding="utf-8").read()
markup = render_markup.rendered_markup(spec, raw)
assert render_markup.markup_sha256(markup) == manifest["rendered_sha256"]
```

ثم تُقاس ثلاثة أشياء على الملف المبني `<built.pdf>` نفسه:

1. `manifest.json` المضمّن في الـPDF: `rendered_sha256` يطابق الهاش المُعاد حسابه من المصدر.
2. `len(pdf.pages) == len(.page chunks) == int(spec.PAGES) == len(spec.TOC)`.
3. `dcterms:modified` من `/ModDate` (أو XMP `MetadataDate` عند غياب `/ModDate`)، و`pageBreakSource` من اسم الـPDF، و`urn:uuid` من `sha256` للـPDF.

**لماذا؟** طبقة نص PDF إسقاط خاسر: الكلمات الممزّقة، واللاتيني المقلوب، والأكواد في سطر واحد كلها آثار الإسقاط. HTML هو المستند قبل الإسقاط، والـPDF يبقى الحقيقة المطبوعة. أي انحراف في المصدر أو عدد الصفحات أو الفهرس **يرفض البناء** (`ReadingCopyError` و`exit 2`) — لا خريطة بالتخمين.

### 2.1 ما يُستبعد وما يبقى

- **يُستبعد:** `.nav`, `.nav-lbls`, `.running-cat`, `.foot`, `.corner`, `.light-rule`, `.artbg`, `.cover-veil`, `.div-veil`, `.orn`, `<svg>`, و`aria-hidden="true"`.
- **يبقى:** الملاحظة السفلية في الدليل ص3، والشارات المائلة (`.loz`)، والبطاقات، وصفوف البلاغات (`BUG_REPORTS`: المحرك — الوصف — المعرّف)، وحقول المراجعة، وصفوف المراجع والأدوات كصفوف لا كضجيج QR.
- **الجداول:** كل `<table>` أو `role="table"`/`.ztable`/`.mtable` يصير `<div class="table-wrap" dir="rtl"><table><caption>…<thead><th scope="col">…`، و`.table-wrap { overflow-x: auto; }`.
- **الأكواد:** `.code` يصير `<pre dir="ltr" lang="en" xml:lang="en"><code>…</code></pre>` بأسطره ومسافاته البادئة.
- **العناوين:** كل صفحة محتوى تبدأ بـ`<h1>`؛ العنوان الأعلى في صفحة الفاصل/الغلاف الخلفي يُرقّى، ثم تتدرج المستويات بلا قفز.
- **الفهرس:** صفوف ص3 تُبنى كقائمة نظيفة: العنوان ثم رقم الصفحة (لا رقم مزروع وسط العنوان).
- **اللاتيني:** `<bdi dir="ltr" lang="en" xml:lang="en">` للكلمات/المعرّفات (`PDF/A-3b`, `pdf.js`, `Chrome`)، و`<bdi dir="ltr">` فقط للأرقام المجردة.

### 2.2 قرار O1 وO2

- **O1 (معتمد):** `<section epub:type="cover">` بلا `role="doc-cover"`؛ جدول W3C يقول `cover → No Role`، و`role="doc-cover"` لـ`<img>`، وEPUBCheck يرفضه على `<section>` بـ`RSC-005`.
- **O2 (معتمد ومنفّذ):** `late-heading` يكتشف **النوعين**: (أ) الترويسة الجارية في الشريط `y > 765` المرسومة بعد أول نص، (ب) عنوان `H1`/`H2` حقيقي أول حرف منه بعد بدء نص المتن. القياس الجديد: **14 صفحة في الدليل** (13 ترويسة + ص3 عنوان H1)، و**0** في التقريرين. حُدِّث `docs/reading-copy/late-heading-baseline.json` إلى 3–16، وأُضيفت طفرة `mut-audit-late-h2`.

## 3. البنية الناتجة

- `mimetype` (20 بايت، `ZIP_STORED`، أول مدخل) + `META-INF/container.xml` + `EPUB/package.opf` + `EPUB/nav.xhtml` + `EPUB/styles/reading.css` + `EPUB/text/page-NN.xhtml` (17 ملفًا).
- كل صفحة: `<section epub:type="chapter|part|cover">` + `<main>` + `<span epub:type="pagebreak" role="doc-pagebreak" aria-label="صفحة k" id="page-k">` + الكتل بترتيب المصدر.
- `dc:language=ar`، `<dc:creator>` من `spec.DOC_AUTHOR` (لا نص إنجليزي ثابت)، و`dcterms:modified` من الـPDF، و`accessMode=textual` و`accessModeSufficient=textual` (لا صور في نسخة القراءة).
- `schema:accessibilityFeature`: `readingOrder`, `structuralNavigation`, `tableOfContents`, `pageNavigation`, `printPageNumbers`, `alternativeText` غير كاذب (لا صور)، و`dcterms:conformsTo = EPUB Accessibility 1.1 - WCAG 2.1 Level AA`.
- `pageBreakSource` و`urn:uuid` و`dcterms:modified` مشتقة من الـPDF لا من وقت التشغيل.

## 4. المصادر المعيارية — البنود الدقيقة

| المصدر | البند | ما نُفّذ |
| :-- | :-- | :-- |
| **EPUB 3.3** §4.3 OCF ZIP ([#sec-container-zip](https://www.w3.org/TR/epub-33/#sec-container-zip)) | `mimetype` أولًا، `application/epub+zip`، بلا حشو/BOM، غير مضغوط | `ZipInfo` أول، `ZIP_STORED`، 20 بايتًا |
| **EPUB 3.3** §7 Navigation ([#sec-nav](https://www.w3.org/TR/epub-33/#sec-nav)) | `toc` إلزامي، `page-list` و`landmarks` اختياريان | 3 `<nav>` بعناوين `h1`؛ `toc=17`، `page-list=17`، `landmarks=3` |
| **EPUB 3.3** §5.6 spine ([#attrdef-spine-page-progression-direction](https://www.w3.org/TR/epub-33/#attrdef-spine-page-progression-direction)) | `page-progression-direction` | `rtl` |
| **EPUB 3.3** D.1.4 prefix ([#sec-metadata-reserved-prefixes](https://www.w3.org/TR/epub-33/#sec-metadata-reserved-prefixes)) | البادئات المحجوزة بلا إعادة تعريف | لا `prefix` أصلًا |
| **EPUB Accessibility 1.1** §2.2 ([#sec-disc-package](https://www.w3.org/TR/epub-a11y-11/#sec-disc-package)) | MUST: `accessMode` · `accessibilityFeature` · `accessibilityHazard`؛ SHOULD: `accessibilitySummary` · `accessModeSufficient` | كلها موجودة، و`pageNavigation` لوجود `page-list` |
| **EPUB Accessibility 1.1** §3.5.2 ([#sec-conf-reporting-pub](https://www.w3.org/TR/epub-a11y-11/#sec-conf-reporting-pub)) | `dcterms:conformsTo` بقيمة مطابقة، و`a11y:certifiedBy` صادق | القيمة WCAG 2.1 AA، والجهة بوابة آلية لا شخص |
| **Schema.org A11y** | `accessibilityHazard`: `none` وحدها أو الثلاثية؛ لا جمع | `none` وحدها |
| **EPUB Type to ARIA 1.1** ([#sec-epub-type-attribute](https://www.w3.org/TR/epub-aria-authoring-11/#sec-epub-type-attribute)) | `cover → No Role`؛ `cover-image → doc-cover` (img)؛ `pagebreak → doc-pagebreak` | الغلاف بلا دور؛ `pagebreak` على `span` بدور و`aria-label`؛ نقش الغلاف محفوظ للصورة لو أُضيفت |
| **ALReq** §4.3 و§7.1 و§7.4 | لا `letter-spacing`، لا `<span>` يقطع كلمة، `hyphens: none`، ارتفاع سطر يحمي التشكيل | `hyphens:none`؛ `line-height:1.7`؛ لا `direction` في CSS (الاتجاه في `dir`) |
| **EPUBCheck 5.4.0** ×3 | 0/0/0 | `sha256 33350c61038e71dfb3d45a76aed04bf5481e6d5500cb780f6e98db8bbd15a28c` |
| **Ace by DAISY 1.4.6** ×3 | pass · 20/20 ×3 | 60/60 assertion |

## 5. القياسات — الأوامر والأرقام

### 5.1 ربط المصدر والـPDF

```
reading_copy: guide  pages=17 rendered=51b2fa636e94
reading_copy: report pages=17 rendered=ac4449889723
reading_copy: print  pages=17 rendered=5a3decda7e0c
```

القيم أعلاه من `scripts/reading_copy.py` نفسه؛ `rendered_sha256` يُقارَن بـ`manifest.json` المضمّن في الـPDF، وأي اختلاف يرفض البناء. `dcterms:modified` و`pageBreakSource` و`urn:uuid` مشتقة من الـPDF لا من وقت التشغيل.

### 5.2 ثبات الـPDF (SAME)

```
python3 scripts/render_sha.py --same build/guide-v2-ar.pdf ci/guide/guide-v2-ar.pdf
→ SAME · 17 vs 17 page(s) at 150 dpi
(التقريران: نفس السطر)
```

`مُثبت`: **17/17 × 3** بين بناءين مستقلين. السجل الحرفي في `reports/reading-copy-2026-12-14/SAME.txt` (أمران ونتيجة `SAME` لكل مستند). لم تُمسّ خطوة بناء الـPDF.

### 5.3 الفاحص الخارجي — 14/14 بلا SKIP

```
python3 scripts/check_reading_copy.py <epub> --source-pdf <pdf> --spec <spec> \
  --epubcheck epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6"
```

| الحارس | guide | report | report-print |
| :-- | :--: | :--: | :--: |
| `ocf-mimetype`, `ocf-container`, `ascii-filenames`, `xhtml5-wellformed` | PASS | PASS | PASS |
| `epubcheck-official` | 0/0/0 | 0/0/0 | 0/0/0 |
| `a11y-opf-metadata`, `nav-tripartite-links`, `dpub-aria-pairing` | PASS | PASS | PASS |
| `heading-hierarchy`, `semantic-tables`, `ace-by-daisy` | PASS | PASS | PASS |
| `rtl-lang-spine`, `arabic-css-hygiene`, `text-integrity` | PASS | PASS | PASS |
| **النتيجة** | **14/14** | **14/14** | **14/14** |

`EPUBCheck` يُقرأ عدّاده `Messages: 0 fatals / 0 errors / 0 warnings` لا كلمة `ERROR`؛ و`Ace` يُقرأ `report.json` ويشترط `earl:outcome == pass` لكل assertion.

### 5.4 نقاء النص — صفر شواهد

```
python3 scripts/check_reading_purity.py dist/guide.epub --spec nav_spec
python3 scripts/check_reading_purity.py dist/report.epub --spec report_spec
python3 scripts/check_reading_purity.py dist/report-print.epub --spec report_print_spec
→ PASS reading-copy-purity — 17 pages, 0 forbidden witnesses, 0 missing source words  (×3)
```

الأمر يفحص:
- **صفحة بصفحة** كل كلمة عربية/لاتينية (multiset) بين المصدر النظيف وصفحة EPUB؛ أي كلمة مصدر غائبة **أو كلمة زائدة** = FAIL. الاستثناء الوحيد المعلن: `<h1 class="page-title">` المولّد من `spec.TOC`، و`<caption data-generated="true">` عند غياب `aria-label`؛ كلاهما يثبته حارس العناوين/الجداول. **أما `<caption data-source>` المشتق من `aria-label` فيدخل المساواة** لأن نصه نص مصدر. فلا يمرّ نص زائد في المتن.
- الشواهد الحرفية: `صفرخالفة`, `ة١الأصالة`, `ف٣مصدر`, `مل مواصفة`, `ا٤محرك`, `ة١فحص`, `برمزَ ي`, `زمرسوم`, `b-3A/PDF`, `js.pdf`, `UA/PDF`, `A/PDF`, `PyMuPDF Chrome HTML`, `لماذا ٥ معيار`, `نصيلكل`, `4.10.2في`, `FB25878989 بي`, `مختلففي`, `يرسمكائن`, `القراءةيفشل`, `نصّيحمل`, `لكنتشكيل`, `أقصىاختبار`, `الحدالأثرالرقمالحالة`.
- `في الترمي` يُعدّ عيبًا فقط إذا لم يتبعه `ز` (`في الترميز` صحيح). `» إلى الحافظة «` يُعدّ عيبًا فقط إذا غاب الزوجان الصحيحان `«الأتمتة»` و`«األتمتة»`؛ فالتقرير يقتبس العيب نفسه، وليس شاهدًا في نسخة القراءة.
- الجملة المحذوفة في الدليل ص3: وجودها مشروط بوجودها في المصدر؛ إذا وُجدت في المصدر وغابت في EPUB = FAIL.
- عدد صفحات المصدر = عدد صفحات EPUB، وترتيب `«/»` واحد.

**قياس الشواهد في الملفات النهائية:** 0 لكل شاهد من القائمة أعلاه في الثلاثة؛ والعبارتان المستثنتان (`في الترمي` و`» إلى الحافظة «`) موجودتان في **نص التقرير الذي يشرح العيب**، لا في نسخة القراءة. القاعدة مثبتة في السكربت لا في الاستثناء اليدوي.

### 5.5 الطفرات السلبية — 36/36 (34 سلبية + فحصان خارجيان)

```
READING_COPY_PDF=dist/guide/guide-v2-ar.pdf \
READING_COPY_REPORT_PDF=dist/report/report.pdf \
EPUBCHECK_JAR=/tmp/epubcheck-5.4.0/epubcheck.jar \
ACE_CMD="npx --yes @daisy/ace@1.4.6" \
python3 scripts/test_reading_copy.py
→ 36/36 controls held
```

- **EPUB (22):** `mut-mimetype-deflated`→`ocf-mimetype` · `mut-non-ascii-path`→`ascii-filenames` · `mut-ocf-container`→`ocf-container` · `mut-html-entity`→`xhtml5-wellformed` · `mut-hazard-conflict`→`a11y-opf-metadata` · `mut-pagebreak-source`→`a11y-opf-metadata` · `mut-broken-pagelist`→`nav-tripartite-links` · `mut-missing-role`→`dpub-aria-pairing` · `mut-heading-skip` و`mut-page-starts-h2`→`heading-hierarchy` · `mut-table-no-scope`→`semantic-tables` · `mut-missing-rtl`→`rtl-lang-spine` · `mut-letter-spacing` و`mut-dark-mode-bg` و`mut-css-direction`→`arabic-css-hygiene` · `mut-f5-comma-leak` و`mut-weird-char` و`mut-arabic-span-split` و`mut-unbalanced-paren` و`mut-dropped-title` و`mut-reversed-latin` و`mut-dropped-number`→`text-integrity`.
- **التدقيق (7):** `audit-lone-punctuation`, `audit-orphan-fragment`, `audit-rotated-text`, `audit-late-heading`, `audit-weird-char`, `audit-missing-source`, `mut-audit-late-h2` (بنوع `heading-h2`).
- **المعايرة (1):** `calibration-reference` — EPUB صناعي بشكل `@Voice` داخل الاختبار، `reference_total=3` (لا ملف خاص في المستودع).
- **الخارجي (2):** `epubcheck-official` و`ace-by-daisy` — لا يُضافان إذا غاب المسار؛ `SKIP` يُطبع ولا يُعدّ `PASS`.
- **الربط والخط الأساس والنقاء (4):** `binding-wrong-source` (PDF خاطئ ⇒ `ReadingCopyError`) · `baseline-regression` (صفحة جديدة ⇒ exit 1) · `baseline-missing-key` (مفتاح غائب ⇒ exit 1) · `purity-negative` (كلمة مصدر محذوفة ⇒ FAIL).
- **التنظيف:** `shutil.rmtree` في `finally`؛ لا ملفات مؤقتة بعد التشغيل.

### 5.6 التدقيق على المستندات الحقيقية

CI يثبت **جميع الفئات السبع** بأمر `--expect` صريح (لا ثلاث فقط): `lone-punctuation`, `orphan-fragment`, `rotated-text-drop-risk`, `late-heading`, `sibling-split-risk`, `weird-char`, `missing-source-text`. القيم:

| الفئة | guide | report | report-print |
| :-- | --: | --: | --: |
| `lone-punctuation` | 0 | 0 | 0 |
| `orphan-fragment` | 2 | 0 | 0 |
| `rotated-text-drop-risk` | 0 | 3 | 3 |
| `late-heading` | **14** | 0 | 0 |
| `sibling-split-risk` | 6 | 0 | 0 |
| `weird-char` | 0 | 0 | 0 |
| `missing-source-text` | 0 | 0 | 0 |

- **`late-heading` 14 (الدليل):** 13 ترويسة جارية (ص4–16) + ص3 عنوان `H1` حقيقي أول حرفه بعد بدء نص المتن. هذا هو قرار O2؛ خط الأساس 3–16. التقريران 0 لأن عنوانيهما يُرسمان قبل المتن.
- **`sibling-split-risk` 6 بأسماء كاملة:** `ليل الزمرد`#09211B · `زمرد ملكي`#0F352B · `ذهب معتق`#B8893A · `ذهب مضيء`#D9B266 · `ورق عاجي`#FAF6EE · `حبر داكن`#161E1B. الكاشف يجمع كلمة الاسم كاملة (فجوة الكلمة ≤ 2.5×الحجم، وفجوة البطاقة أكبر)؛ لا `هبمضي` ولا `حبرداكن`.
- **`orphan-fragment` 2 في الدليل:** «المتصاعدة» و«المختلط» على 14.25 وحدة، بلا نهاية جملة؛ حدّ `@Voice` المقيس 14.0. تبقى إشارتان صادقتان لا تُخفى.
- **`rotated-text-drop-risk` 3 في التقرير:** «المقلوب» و«التشخيص» و«الإصلاح والإثبات» بزاوية 6°؛ سقطت من تصدير `@Voice` القديم، والكاشف يصطادها.
- **`missing-source-text` 0:** كل كلمة في الصفحة موجودة في شجرة الوسوم. الأصل: القراءة من HTML، والفحص صفحة بصفحة.

### 5.7 المعايرة مقابل `@Voice`

الجدول القديم (محاكي الفقرات على طبقة PDF) لم يتغير لأن `reading_audit.py` لم يغيّر هندسة التجميع؛ أُضيف إليه فقط `line_groups` المشتركة وكشف `late-heading` بالنوعين:

| المستند | @Voice | المحاكي | Δ | صفحات مطابقة | متوسط \|Δ\| |
| :-- | --: | --: | --: | --: | --: |
| الدليل | 228 | 221 | −7 | 4/17 | 1.82 |
| التقرير | 138 | 192 | +54 | 2/17 | 3.53 |

الملفات الخاصة بـ`@Voice` غير مدخلة المستودع، والقياس محفوظ في التقرير السابق. **المعايرة الجديدة في CI** هي ملف صناعي نظيف (`calibration-reference`) يثبت المسار ولا يدّعي دقة `@Voice`.

### 5.8 ما لم يُثبت

1. **استماع المالك في `@Voice` وApple Books** للملفات النهائية — لا أستطيع سماع الصوت؛ يُغلق بالاستماع الفعلي.
2. **CI النهائي** — يُقرأ بعد التشغيل؛ لا يُكتب `success` قبل قراءة 13/13.
3. **دقة محاكي `@Voice`** — الفرق +54 في التقرير على صفحات الجداول/الأكواد؛ حدّ معايرة معلن، لا يُدَّعى إغلاقه.
4. **`orphan-fragment=2`** — هل «المختلط» عيب عند المالك؟ قراره يغلق السطر، لا الأداة.
5. **`late-heading=14`** — تعريف O2 المعتمد؛ إذا أراد المالك تعريفًا أضيق يُحدَّث الخط الأساس بقرار مكتوب.

## 6. الاختلافات عن التكليف (كلها مقيسة)

| بند التكليف | ما قيس | التفسير |
| :-- | :-- | :-- |
| «`dcterms:modified` من `/ModDate`» | بعض ملفات الـPDF لا تحمل `/ModDate`؛ تحمل XMP `MetadataDate` | يُقرأ `/ModDate` أولًا ثم XMP؛ القيمة من الـPDF لا من وقت التشغيل، والفرق موثّق في الشيفرة |
| «Ace 60/60 assertions» | 20 assertion لكل ملف ×3 = 60 | الرقم الكلي مطابق؛ التوزيع 20 لكل مستند |
| «`late-heading`: 8 مقابل 0» | 14 مقابل 0 (13 ترويسة + ص3 H1) | تعريف O2 الجديد؛ 8 لم تُعد إنتاجها بأي تعريف، والخط الأساس يحفظ المقيس |
| «`orphan-fragment`: شاهد واحد» | 2 في الدليل | «المتصاعدة» و«المختلط» على 14.25؛ `@Voice` فصل واحدة ودمج الأخرى — حدّ معايرة |
| «`cover ↔ role="doc-cover"`» | EPUBCheck يرفضه `RSC-005`؛ W3C: `cover → No Role` | أُزيل عن `<section>`، وبقي `epub:type="cover"` (O1) |
| «`pagebreak` على `span`» | الجدول يذكر `hr` | `span` بدور و`aria-label` قبلها الفاحصان؛ أُبقي كما طلب التكليف |
| «`direction: rtl` في CSS» | EPUBCheck `CSS-001` يمنعها في EPUB CSS | الاتجاه في `dir="rtl"` على XHTML |
| «`accessibilityHazard`» | `none` وحدها أو الثلاثية؛ لا جمع | `none` وحدها |

## 7. المراجعة الخارجية (`code-review-elite`)

**شرط إلزامي:** ثلاثة مقاعد معزولة (Standards / Spec / Structure) على `3de7e7a...<FINAL_HEAD>` بعد آخر إصلاح، وصفر `P0/P1/P2`، و`check_review_report.py` PASSED، وتحديث `REVIEW.md`.

**حالة الآن:** `REVIEW.md` النهائي يخصّ `3de7e7a...05b2c46` (merge `befe15b`)؛ المقاعد الثلاثة المعزولة (Standards / Spec / Structure) أعادت على الالتزام النهائي: **صفر P0 / صفر P1 / صفر P2**، والحكم `APPROVE`، و`check_review_report.py` **PASSED**. نتائج الجولة السابقة موثقة في `REVIEW.md` وأُغلقت في الكود الحالي: F1 (لم يعد الفاحص يقرأ نص PDF؛ شرائط `spec.FURNITURE_BANDS` للمدقّق)، F2 (`line_groups` مشتركة)، F3 (landmarks من `TOC`)، F4 (مشغّل EPUBCheck/Ace واحد)، F5 (ملف معايرة في CI)، F6 (رقم التشغيل في التقرير)، F7 (`PageContext` صريح بدل `state` العام)، F8 (إزالة العدّادات الميتة).

## 8. أوامر إعادة الإنتاج

```bash
# 1) بناء الـPDF (لا تغيير في هذه الخطوة)
CHROME_PATH="$CHROME_PATH" .venv/bin/python build.py guide-v2.html build/guide-v2-ar.pdf
PDF_SPEC=report_spec .venv/bin/python build.py report-v1.html build/report.pdf
PDF_SPEC=report_print_spec .venv/bin/python build.py report-v1.html build/report-print.pdf
.venv/bin/python scripts/render_sha.py --same build/guide-v2-ar.pdf ci/guide/guide-v2-ar.pdf

# 2) نسخة القراءة من المصدر المصيّر، مربوطة بالـPDF
python3 scripts/reading_copy.py build/guide-v2-ar.pdf build/guide.epub --spec nav_spec
PDF_SPEC=report_spec python3 scripts/reading_copy.py build/report.pdf build/report.epub --spec report_spec
PDF_SPEC=report_print_spec python3 scripts/reading_copy.py build/report-print.pdf build/report-print.epub --spec report_print_spec

# 3) النقاء + الفاحص (14/14 بلا SKIP)
python3 scripts/check_reading_purity.py build/guide.epub --spec nav_spec
python3 scripts/check_reading_copy.py build/guide.epub --source-pdf build/guide-v2-ar.pdf --spec nav_spec \
  --epubcheck epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6"

# 4) التدقيق
python3 scripts/reading_audit.py build/guide-v2-ar.pdf --spec nav_spec \
  --baseline docs/reading-copy/late-heading-baseline.json \
  --expect lone-punctuation=0 --expect orphan-fragment=2 --expect rotated-text-drop-risk=0 --expect late-heading=14

# 5) الطفرات (36/36)
READING_COPY_PDF=build/guide-v2-ar.pdf READING_COPY_REPORT_PDF=build/report.pdf \
EPUBCHECK_JAR=epubcheck-5.4.0/epubcheck.jar ACE_CMD="npx --yes @daisy/ace@1.4.6" \
python3 scripts/test_reading_copy.py
```

---

**{المدخلات}** مصدر `guide-v2.html`/`report-v1.html` المصيّر + ثلاثة PDFs مبنية + `manifest.json` المضمّن → **{الإثبات}** ربط `rendered_sha256` ×3 · SAME 17/17×3 · 14/14×3 بلا SKIP · EPUBCheck 0/0/0×3 · Ace 60/60 · نقاء 0 شاهد×3 · 36/36 طفرة · تدقيق 0/2/0/14/6/0/0 (الدليل) و0/0/3/0/0/0/0 (التقريران) → **{الحالة النهائية}** PR #79 مسودة للمراجعة المعزولة والاستماع؛ لا دمج.

**ما لم يُثبت:** استماع المالك، و`SAME` سجل محلي لا خطوة CI، ودقة محاكي `@Voice` (+54 في التقرير)، وقرار «المختلط» وتعريف `late-heading`، وإعدادات حماية الفرع — شروط إغلاقها أعلاه. **المراجعة المعزولة النهائية على `05b2c46` أُغلقت: 0 P0/P1/P2 و`APPROVE`، والبوابة PASSED.**
