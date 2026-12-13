# الفهرس الجانبي — إصلاح العيب `2-4` على `#75` (2026-12-13)

- **الفرع:** `feat/screen-reader-layers` · **PR مسودة #75** · **الالتزام:** `aae54b0` · **تشغيل CI:** `49157230263`.
- **المرجع التشخيصي:** `2026-12-12-outline-defect.md` (بلاغ المالك وتشخيص Claude، أعيد التحقق منه على `1699880`).
- **الحالة:** الإصلاح والحارس والطفرة السلبية مكتملة؛ البوابات المحلية خضراء؛ CI: **49157230263** على **`aae54b0`** — **success 12/12** (`release` skipped لأنه ليس وسمًا). `#75` و`#78` مسودتان — **لا دمج؛ القرار للمالك بعد الاستماع الشامل (R7)**.

## 0. المصادر (مقتبسة في هذه الجلسة)

| المصدر | ما يُثبته | الوسم |
| :-- | :-- | :-- |
| **WCAG 2.2 Technique PDF2** — <https://www.w3.org/WAI/WCAG22/Techniques/pdf/PDF2.html> | «The table-of-contents entries in the converted document will be linked to the headings in the document. In addition, the headings will appear as PDF Bookmarks». وخطوة الاختبار الثانية: «Check that the bookmarks link to the correct sections in the document». ومثال 4 يُظهر شجرة `/Outlines` لكل مدخل فيها `/Title` و**`/Dest` خاص به** (`/Dest [3 0 R /XYZ 0 792 0]` للأب، `/Dest [3 0 R /XYZ null 701 null]` للابن). | مُثبت (نص مقتبس) |
| **ISO 32000-1:2008 §12.3.3 (Document Outline)** | الفهرس شجرة هرمية من مدخلات، ولكل مدخل عنوان ووجهة خاصة به. | مُثبت (البنية) — المرجع نفسه مُشار إليه في Related Resources لـPDF2، والبنية مُبيَّنة في مثال 4؛ **النص الحرفي للمعيار لم يُقتبس** (ملف الـ756 صفحة تجاوز مهلة الاستخراج) |
| **PDF Association — Tagged PDF Best Practice Guide: Syntax v1.0** (§3.2.1 · §3.3 · Annex A.3.2.1 · §8) | «Heading content must be tagged with the correct structure element (<H1>–<H6>), to provide an unambiguous relationship between the heading content and other content in the document» · «outline entries (commonly referred to as bookmarks)» · «Since headings commonly appear in Tables of Contents…» · «bookmarks or internal link destinations connected with page content objects be handled appropriately». | مُثبت (نص مقتبس) |
| **PDF Association — Well-Tagged PDF (WTPDF) 1.0 (2024)** | «requirements for intra-document links leveraging the structure destinations feature introduced in PDF 2.0». | مُثبت (نص مقتبس؛ سياق PDF 2.0) |

## 1. العيوب المقيسة على `1699880`

1. **سبعة مداخل وهمية من المستوى الثالث** عناوينها ليست عناوين في صفحاتها، ووجهاتها **وجهة الأب نفسها** (أعلى الصفحة، `(72, 36)`):
   - الدليل (`nav_spec.py`): «لوحة الزمرد والذهب والورق العاجي» ص6 · «الميزان التايبوغرافي وبوابة قبول الخط» ص6 (الظاهر: «الميزان التايبوغرافي المزدوج») · «الإصلاحات الحتمية وعنقود لام ألف» ص9 · «فاحص النسخ العربي الخالي من القيود» ص10 (الظاهر: «… الخالي من قيود الترخيص») · «الإشعارات وتعدد الصفحات والاعتماد» ص12.
   - التقرير (`report_spec.py`، ترثه الطبعة): «النسخ المخفية وعرض الشكل» ص8 · «اثنان وعشرون شكلًا، مئة وتسعة وثلاثون موضعًا» ص9 (جملة من الفقرة الافتتاحية، لا عنوانًا).
2. **رقم متقادم في إشارة البوابة**: العنوان اليدوي «البوابة: أربعة وثلاثون فحصًا» بينما الصفحة تطبع العدد المولَّد `٤٢` من `GATE_CHECKS` (عبر `render_markup.py`).
3. **عمى الحارس**: `verify_pdf.py` كان يفحص `toc == NS.TOC` — أي يقارن الفهرس بالقائمة اليدوية نفسها التي بُني منها، فلا يرى عنوانًا مختلقًا ولا ابنًا يشير إلى وجهة أبيه.

## 2. ما نُفِّذ

| المكوّن | الملف | التغيير |
| :-- | :-- | :-- |
| مواصفة الدليل | `nav_spec.py` | حذف المداخل الخمسة الوهمية → **17** مدخلًا |
| مواصفة التقرير | `report_spec.py` | حذف المدخلين الوهميين؛ توليد عنوان البوابة من `GATE_CHECKS` مباشرةً (`f"البوابة: {arabic_digits(GATE_CHECKS)} فحصا"`) → **17** مدخلًا؛ الطبعة ترث |
| الحارس | `scripts/verify_pdf.py` | فحص `outline` واحد أقوى: (أ) مطابقة `TOC` · (ب) كل عنوان يجب أن يكون تسلسل كلمات من عناوين صفحته الحقيقية في المصدر المُولَّد (`h1/h2/h3` + شارة القسم `div-badge`/`eyebrow`)، ويُسمح لعنوان المستوى الأول باستخدام عنوان الصفحة التالية (نمط «القسم الأول — …» / «النموذج والمراجع») · (ج) لا ابن يشير إلى وجهة أبيه · (د) طيّ متتاليات الأرقام الهندية (٤٢ ↔ ٢٤) لتحمّل انعكاس الأرقام في طبقة النص دون قبول رقم مختلف |
| الضابط السلبي | `scripts/test_outline_gate.py` | **جديد**: يبني ثلاث طفرات حقيقية (الفهرس القديم · ابن بوجهة أبيه · عنوان مختلق) ويثبت أن البوابة CLI تفشل (`exit != 0` + `FAIL outline`)، وأن الوثيقة المُصلحة تنجح |
| CI | `.github/workflows/build-pdf.yml` | تشغيل `test_outline_gate.py` في `build-guide` و`build-reports` و`build-report-print` |

**لم يتغيّر**: `GATE_CHECKS = 42` و`GATE_MUTATIONS = 65` (الفحص نفسه قُوِّي، لا زيد عدده)، ولا `render_markup` ولا أي محتوى صفحة.

## 3. القياس

| البند | النتيجة |
| :-- | :-- |
| البكسل مقابل `1699880` (`render_sha.py --same`) — على **مخرجات CI** `aae54b0` | **SAME 17/17 × 3** (الدليل/التقرير/الطبعة) |
| عدد المداخل | 22 → **17** (الدليل) · 19 → **17** (التقرير والطبعة) |
| `verify_pdf.py` | **PASS × 3** — `outline`: «17 entries: every title is a heading on its page, every child has its own destination» · `contents-numbers` بلا تغيير: الدليل `[5,6,7,9,10,12,13,14]`، التقرير/الطبعة `[5,6,8,12,13,14,16]` · `gate-count` 42 كما هو |
| `test_outline_gate.py` | **PASSED × 3** — الوثيقة المُصلحة تنجح؛ الفهرس القديم (7 عناوين مختلقة + رقم متقادم + 7 وجهات مكررة) يسقط؛ ابن بوجهة أبيه يسقط؛ عنوان مختلق يسقط |
| `test_outline_gate.py` + `verify_pdf.py` على **مخرجات CI نفسها** | **PASS × 3** — الدليل/التقرير/الطبعة من `49157230263`: كل عنوان عنوانٌ حقيقي، وكل ابن بوجهته، والطفرات الثلاث تسقط |
| `test_ci_test_list.py` | **PASSED** — أمر `test_outline_gate` يُلتقط في `build-guide`/`build-reports` |
| `gate_selftest.py` | **65/65** طفرة على الجانب الصحيح |
| `check_table_separators.py` | **28/28 · 48/48 · 48/48** |
| `test_table_separator.py` | **8/8 caught** |
| `test_fix_text_layer_parity.py` | **PASSED ×3** (بلا تغيير بصمات) |
| `scripts/acrobat_gate.py` (Mac) | **PASS ×3** — 2568 / 1807 / 1807 كلمة · 0 مقلوبة · 0 جملة مكررة · 0 كلمة وصل مكسورة · `order_moved` 16/15 (بلا تغيير في الأساسات) |
| veraPDF | `3b` = 0 · `UA-1` = 0 · `4f` = `BASELINE HELD` (6) |
| ضوابط المحتوى | `test_guide_claims` 10/10 · `constructs` PASS · `claim_probe` HELD · `furniture-band` PASS · `line_order_report` PASS |
| CI | **49157230263** على `aae54b0` — **success 12/12** (`release` skipped): `changes` · `checker-bare` · `build-invoice` · `build-guide` · `build-reports` · `build-report-print` · `build-conformance` · `build-screen-reader` · `build-checker-tests` · `build-checker-measure` · `checker-linux` · `build` |

**ملفا الاستماع من CI** (نسخ إلى مجلد التقارير):

| الملف | sha256 |
| :-- | :-- |
| `guide-pr75-aae54b0.pdf` | `79e78c67378ae7d518652b8bf44ed328857a2090202a5ae56a286e87ac4efcad` |
| `report-pr75-aae54b0.pdf` | `f62bce41dabc1f4b07ded57270c6f6b4d361e25495c01b7d5d5bb499922c28c9` |
| `report-print-pr75-aae54b0.pdf` | `6422b278c25b50103ae45dc37c87f6293ca47b0e0a868cdb165248b0652075fa` |

## 4. قبل / بعد (لقطات لوحة الفهرس الجانبي)

في `مجلد التقارير/outline-pr75-2026-12-13/preview/` — خارج المستودع العام:

| اللقطة | العارض | ما تُظهره |
| :-- | :-- | :-- |
| `guide-before.png` | Acrobat | «الهوية البصرية وهندسة الخط العربي» موسومة بقابلية التوسيع، وتحتها المدخلان الوهميان: «لوحة الزمرد والذهب والورق العاجي» و«الميزان التايبوغرافي وبوابة قبول الخط» |
| `guide-after.png` | Acrobat | «القسم الأول — الجذور والهوية» مفتوح على أبنائه الثلاثة الشرعيين فقط؛ «الهوية البصرية…» بلا سهم توسيع |
| `report-before.png` | Preview | «إصلاح ١» و«إصلاح ٢» موسومان، وتحتهما «النسخ المخفية وعرض الشكل» و«اثنان وعشرون شكلًا…»، وعنوان البوابة «أربعة وثلاثون فحصًا» |
| `report-after.png` | Preview | الأبناء الشرعيون فقط، وعنوان البوابة «البوابة: ٤٢ فحصا» |

sha256: `guide-before` = `7cb23dbc…d184` · `guide-after` = `377cfca3…f766b` · `report-before` = `8738ef4e…13f6b` · `report-after` = `a97fa989…491e7`.

## 5. ما لم يُثبت

1. **قرار المالك على الصورتين**: الصور تُقرأ من مجلد المعاينة؛ أي تعديل على قاعدة المستوى الأول قرار مالك.
2. **قاعدة المستوى الأول**: عناوين الأقسام («القسم الأول — …» و«النموذج والمراجع») تُطابق شارة القسم و/أو عنوان الصفحة التالية — قاعدة مطابقة معلنة، لا ادعاء أنه عنوان مفرد في الصفحة.
3. **نص ISO 32000-1 §12.3.3 الحرفي** لم يُقتبس في هذه الجلسة؛ البنية مُثبتة من مثال PDF2 (4) وإحالة PDF2 إلى القسم.
4. **`najd`** لم يُبنَ (خطّه غير المشحون).
5. **`pdfjs` محليًا غير متاح** → `no-ctrl-in-word` أحمر محليًّا فقط؛ CI `build-screen-reader` success.
6. **لا دمج** لـ`#75` ولا `#78`؛ الدمج بعد الاستماع الشامل (R7) بقرار المالك وحده.
