# F1 — فاتورة عربية من XML الزكاة

**المرحلة أ: العقد والمدوّنة والرفض. لا رسم في هذه المرحلة.**

## ما يوجد الآن

| الملف | الدور |
|---|---|
| `pdf_gold/invoice/parse.py` | `parse_invoice(bytes) -> Invoice`، والرفض بالأكواد الستة |
| `pdf_gold/invoice/model.py` | النموذج: **سلاسل نصية فقط**، لا `float` ولا `Decimal` |
| `pdf_gold/invoice/fields.py` | جدول الحقول (50 صفًّا) وبصمته من Data Dictionary الهيئة |
| `pdf_gold/invoice/errors.py` | `RejectionCode` و`InvoiceRejected` (كل XPath مخالف في نداء واحد) |
| `docs/invoice/fields.md` | الجدول البشري — **مولَّد** من `fields.py` |
| `docs/invoice/dd_pin.json` | خلايا المصدر المثبَّتة (50 صفًّا) — تُفحص في كل بيئة |
| `conformance/corpus/invoices/` | ٩ حالات authored، مولَّدة بـ`scripts/invoice_corpus_build.py` |

`render_invoice` — العقد العام في §١ من التكليف — **غير موجود عمدًا**: يُضاف مع نصف الرسم في ب.
تصدير دالة بلا تنفيذ وعدٌ لا يوفّيه صاحب الحزمة.

**جدول الحقول هو مسار القراءة الوحيد.** كل قيمة تُقرأ من `fields.FIELDS[key].xpath`؛ ولا نسخة ثانية
من أي مسار داخل `parse.py`. الاختبار يثبت ذلك بتغيير مسار واحد في الذاكرة ومراقبة القراءة تتحرك.

## أوامر الرفض

| الكود | الشرط |
|---|---|
| `XML_UNSAFE` | إعلان DTD أو مجموعة كيانات، **أيًّا كان ترميز المستند** |
| `XML_NOT_UBL` | غير سليم نحويًا · جذره ليس `Invoice-2` · `@name` ليس `NNPNESB` |
| `TYPE_UNSUPPORTED_V1` | `InvoiceTypeCode` ≠ `388` (٣٨١ و٣٨٣ مؤجّلة إلى F2 بالاسم) |
| `STANDARD_NOT_CLEARED` | فاتورة قياسية (`01`) بلا `ext:UBLExtensions//ds:Signature` **أو** بلا مرجع QR |
| `SIMPLIFIED_NOT_SIGNED` | فاتورة مبسطة (`02`) بلا الختم أو بلا QR — كود مستقل، وإلا تجاوز التغيير `01`→`02` فحص التخليص |
| `XML_NOT_UBL` (الشكل) | قيمة نطبعها ليست بالشكل المعجمي لنوعها في UBL — الرسالة تحمل XPath الحقل |
| `FIELD_MISSING` | حقل يطبعه القالب غائب أو فارغ — الرسالة تحمل كل الـXPaths |
| `TOO_LONG_V1` | **غير منفّذ في أ**؛ الحدّ `N` يُقاس في ب |

**الترتيب جزء من العقد:** أمان ← هوية ← نطاق ← شرط قانوني ← اكتمال.
والعنصران اللذان **يعرّفان** المستند (`InvoiceTypeCode` و`@name`) يُفحَص وجودهما وشكلهما
قبل فحص النطاق، لأن مستندًا بلا نوع لا يُصنَّف أصلًا؛ غيابهما `FIELD_MISSING` لا `TYPE_UNSUPPORTED_V1`.

**الختم:** نتحقق من **وجود** البنية فقط، بمسار التكليف الحرفي. صحّتها التشفيرية عمل SDK الهيئة
(البوابة F-G10)، لا عملنا.

**الشكل قبل الرسم (قرار المالك 3 ديسمبر):** كل قيمة نطبعها تُفحص معجميًا بنوعها قبل أي رسم —
`decimal` للمبالغ والكميات والنِّسب (`^[+-]?(\d+(\.\d*)?|\.\d+)$`)، و`date`/`time` للتواريخ والوقت
بمداهما لا بشكلهما فقط (`2026-13-01` يُرفض). الفحص بالنمط، والطباعة بالسلسلة — لا تحويل إلى رقم.
**لا نتحقق من مخطط UBL كاملًا. نتحقق من الشكل المعجمي لكل قيمة نطبعها. التحقق الكامل عمل SDK الهيئة.**

## قياس العيّنات الرسمية

الـ19 عيّنة في `~/.cache/zatca-sdk/…/Data/Samples` (خارج المستودع، بالـsha256):

```
samples=19  accepted=15  rejected=4 (TYPE_UNSUPPORTED_V1=4), refused codes {381, 383}
DEFECTS of an official sample by any other code: 0
```

الشرط أُعلن **قبل** التشغيل: ١٥ مقبولة و٤ مرفوضة بالنطاق. أول تشغيل رفض الخمسة عشر كلها —
لأن بادئة `cac:InvoiceLine/` كانت تُطبَّق مرتين — فسقط الشرط كما صُمم ليُسقطه.

## المدوّنة (٩ حالات)

| # | الملف | المتوقّع | ما يُثبته |
|---|---|---|---|
| ١ | `standard-clear.xml` | مقبولة · standard | الأساس، برقم فاتورة غير لاتيني |
| ٢ | `simplified.xml` | مقبولة · simplified | الوضع الثاني |
| ٣أ | `standard-doc-allowance.xml` | مقبولة · خصم `100.00` | الخصم **موجب** (`ChargeIndicator=false`) كما تفرض BR-KSA-F-04 |
| ٣ب | `standard-rounding.xml` | مقبولة · `-0.01` | القيمة السالبة الوحيدة في عيّنات الهيئة |
| ٤ | `standard-no-crn.xml` | مقبولة · `schemeID="700"` | البائع معرَّف بـ`700` لا CRN (BR-KSA-08 يسمح ستة) |
| ٥ | `standard-latin-id.xml` | مقبولة · `INV-2026-001` | رقم يبدأ بحرف لاتيني — حدّ PDFium يُقاس في ب |
| ٦ | `standard-unsigned.xml` | `STANDARD_NOT_CLEARED` | لا ختم |
| ٧ | `xxe.xml` | `XML_UNSAFE` | DTD وكيان خارجي، **بلا أي اتصال** بمستمع محلي حقيقي |
| ٨ | `simplified-unsigned.xml` | `SIMPLIFIED_NOT_SIGNED` | المبسطة بلا ختم تُرفض بكودها |

كل التسعة تحمل البائع الوهمي `شركة اختبار`، ورقمًا ضريبيًا بصيغة BR-KSA-40 غير حقيقي،
و`TEST — NOT A TAX INVOICE`. والاختبار يقرأ خاصية كل ملف باسمه: رقم الحالة ٥ لاتيني، والحالة ٤
`schemeID=700` — لا يكفي أن يحمل الملف اسمًا.

## قياسات قادت التصميم (لا تُعاد من الذاكرة)

- **`cac:TaxTotal/cbc:TaxAmount` يطابق عقدتين في الـ19 كلها.** الفصل بـ`TaxSubtotal`
  (BR-KSA-EN16931-08/09) — والمنتِج `python3 scripts/invoice_samples.py --tax-split` يطبع القيم الأربع BT-110/111/112/115
  في سطر واحد لكل عيّنة مقبولة: على عيّنة USD القراءة الساذجة تعطي **1068.75 SAR** بدل **285 USD** —
  وهو **إجمالي الضريبة** بعملة الفاتورة، لا إجمالي الفاتورة (شامل الضريبة = 2185 USD).
- **`XML_UNSAFE` لا يُكشف بفحص بايتات `<!DOCTYPE`:** مستند UTF-16/UTF-32 يحمل DTD يُحلَّل بلا أن يُرى،
  والفحص الفعلي هو `docinfo` **بعد** التحليل (مع `resolve_entities=False` و`load_dtd=False`).
- **`"00.00"` و`"2000"` و`"2.000000"`**: السلسلة تُطبع حرفيًّا، ولا تحويل عشري. الـcollapse الوحيد
  المطبَّق على المبالغ هو `whiteSpace` الخاص بـ`xsd:decimal` على محارف XML الأربعة وحدها — وU+00A0
  لا يُمسّ، لأن `str.split()` أوسع من المخطّط.
- **العمود `H` في الـData Dictionary ليس نظيفًا**: أخطاء إملائية (`@curencyID`, `Referene`) وفراغ بعد `@`
  وعبارات وصفية. التصحيحات معلنة في `fields.ERRATA` ومربوطة بحقولها، والمسارات الخارجة عن الخلية
  معلنة في `fields.DERIVED_XPATHS` بشاهد sha256.
- **`ChargeIndicator` من نوع `xsd:boolean`:** `1` رسمٌ لا خصم؛ القيمة المعجمية تُحفظ كما هي.

## التشغيل

```bash
python3 scripts/invoice_corpus_build.py        # يولّد التسعة (المدوّنة)
python3 scripts/test_invoice_parse.py          # العقد والترتيب وقراءة الجدول
python3 scripts/test_invoice_corpus.py         # التسعة + UTF-16 + مستمع صامت + لا انحراف
python3 scripts/test_invoice_field_table.py    # الجدول مقابل الدبّوس، والتوثيق مقابل توليد جديد
python3 scripts/test_invoice_licence.py        # مسار المنتج بلا AGPL/GPL
python3 scripts/invoice_samples.py             # الـ19 (جهاز المالك؛ NOT RUN في CI)
python3 scripts/invoice_dd_pin.py --write      # تحديث الدبّوس من الـxlsx (مقصود، لا تلقائي)
```


## المرحلة ب — الرسم والتضمين

`XML → model → HTML (templates/invoice) → Chrome for Testing 157.0.8103.78 → fix_text_layer →
postprocess.apply (spec فاتورة) → embed.py (filespec واحد)`. المكوّنات نفسها التي يمرّ بها أي conformance
case، مُعاد استعمالها لا منسوخة.

| البوابة | ما تُثبته | التجهيزة التي تُسقطها |
|---|---|---|
| F-G1 | veraPDF 3b وua1 بلا قاعدة فاشلة، على الحالات المقبولة الست | حذف `/AFRelationship` ⇒ 3b يفشل |
| F-G2 | filespec واحد، `/AF[0]` هو كائن شجرة الأسماء، `/Data`، Subtype Name، `/F==/UF`، `/Size==len` | Subtype نصًّا · `/UF` محذوفًا · اسمًا بمسافة |
| F-G3 | `sha256(المستخرَج) == sha256(المدخل)` بايتًا ببايت | pretty-print · BOM · CRLF |
| F-G4 | الرفض قبل أي نداء لكروم | تعطيل فحص التخليص ⇒ يصل إلى كروم |
| F-G5 | QR الصفحة (150dpi) == سلسلة الـXML | QR من غير الـXML |
| F-G6 | كل قيمة مطبوعة تُستخرج من طبقة النص، والمبالغ بالضبط | تعديل مبلغ في القالب وحده |
| F-G9 | بناءان ⇒ طبقة نص متطابقة وXML متطابق | — |
| F-G10 | SDK الهيئة على الـXML المستخرج ⇒ `GLOBAL VALIDATION RESULT = PASSED` | محلية فقط؛ لا تُودَع |

**الحدّ N = 9** بندًا. الأمر: `scripts/invoice_n_measure.py`. المقيس اليوم:

| شكل وصف البند | أقصى عدد سطور في صفحة | التالي |
|---|---|---|
| سطر واحد | **9** | 10 ⇒ صفحتان |
| ثلاثة أسطر | **5** | 6 ⇒ صفحتان |

**الفرق بين الرقمين ليس هامشًا، بل حدّ ثانٍ معلن.** `MAX_LINES = 9` هو العدد الاسمي، و`render.build`
يعدّ صفحات الملف الذي أنتجه للتوّ ويرفض `TOO_LONG_V1` إن جاءتا اثنتين — فعدّ الورق يعلو على عدّ
النموذج، ولا تُطبع صفحة ثانية بصمت:

```
TOO_LONG_V1: 6 lines printed 2 pages: the template holds 9 one-line descriptions and 5 three-line ones.
Nothing is shrunk or split to force them in.
```

### الشكل: عاد إلى `main` بالضبط

قرار المالك (4 ديسمبر): الشكل المرئي هو شكل `main` — اسم البائع والعنوان ووصف البند كلٌّ في **سطر
واحد**، وجدول البيانات **تسمية وقيمة في صف**، ولا يختلف شكل الصفحة إلا بإصلاح عيب مرئي قائم. وهذا
الفرع لا يصلح عيبًا مرئيًّا، فلا يختلف في شيء:

**الدليل، بحدوده.** القياسان المودَعان (`docs/invoice/f2a/before.json` و`after.json`) **متطابقان بايتًا**:
٢٩٨ صفًّا، صفر اختلاف. وهذا يثبت أن القياس المودَع لم يتغيّر، **لا** أن قالبين مستقلين أُنتجا نفس الحكم —
الملفّان blob واحد ولا يحملان بصمة بناء أو قالب، فالأمر أدناه يقارن الملف بنفسه ويجب أن يُقرأ كذلك حتى
يُعاد توليد `before` من بناء `1555c0c` في مسار مستقل.

```bash
python3 scripts/invoice_copy_table.py --compare docs/invoice/f2a/before.json docs/invoice/f2a/after.json
```

### جدول القياس — العنصر × القارئ (مُولَّد)

الوحدة عنصر XML واحد. `normalize` يُسقط محارف Cf و**يطوي** المسافات (تتابعها يصير مسافة واحدة) — لا
يحذفها: حذفها كان عيب الأداة القديمة، إذ يمرّ «كلمتان ملتصقتان». و`row` يُفحص خانةً خانةً بالترتيب،
لأن PDFium يضمّ خانات السطر الواحد في سطر، وPDFKit يسلّم كل خانة في سطرها.

وأجزاء العنوان تُفحص **كتلةً** لا سطرًا ولا جزءًا جزءًا: بطاقة الطرف تطبع الأجزاء الستة على سطر منطقي
واحد **يلتفّ على ٢–٣ أسطر** عند عرض البطاقة، فالوحدة هي «أقصر نافذة من ١..٣ أسطر متتالية تحمل الأجزاء
الستة **متتالية بترتيبها**» (`find_in_block`).

وهوية الكتلة **الوسم**: البطاقة تطبع `العنوان` قبل الأجزاء، والترويسة تطبع الأربعة الأولى تحت الشعار
بلا وسم. فالنافذة لا تُقبل إلا أن يكون الوسم عليها أو على السطر الذي قبلها — وبهذا تسقط «أربعة من
الترويسة + اثنان من البطاقة» التي كانت تعود `exact` قبل هذا الشرط (طفرة `g4`). الحدّ الباقي، المعلن
في البند ١٠ أدناه: لو طُبع الوسم على سطر يليه الأربعة ثم الذيل لعادت النافذة `exact`، لأن الأجزاء
الستة مطبوعة فعلًا في تلك الحالة.

```bash
# القياس: يبني الحالات الست وعيّنتا الهيئة ويقارن كل قيمة مطبوعة بما في الـXML
CHROME_PATH=... python3 scripts/invoice_text_measure.py \
    --samples <sdk>/Data/Samples --json > docs/invoice/f2d/after.json
# الجدول أدناه، مُولَّدًا من الملف نفسه ومن الإعلانات في الحزمة:
python3 scripts/invoice_copy_table.py --declared docs/invoice/f2d/after.json
# الشهادة: عدد أسطر الإعلان لكل فاتورة — أربع فواتير: ١٧ · ١٧ · ١٨ · ١٧ (+٥ ثابتة ⇒ ٢٢ · ٢٢ · ٢٣ · ٢٢)
python3 scripts/invoice_copy_table.py --declarations
# البكسل: sha256 لكل صفحة عند 150 dpi — SAME يعني أن الطبقة لم تتحرك بكسلًا واحدًا
python3 scripts/render_sha.py --same old.pdf new.pdf
# علامات U+200F قبل/بعد لكل مستند وقارئ (٢→٦ · ٣→٧ · ٠→٢ في PDFKit، وثابتة في PDFium)
python3 experiments/f2d/f2d_bidi_count.py --totals <old-build-dir> <new-build-dir>
# مواقع قاعدة الذيل على المدوّنة — أمران، رقمان:
python3 experiments/f2d/f2d_tail_sites.py                                  # البناء السابق للكاتب: ١٥ · ٠
python3 experiments/f2d/f2d_tail_sites.py --pdf-dir <eight> --pdf-dir <big> # مخرَج الكاتب: ٠ / ١٢
# أرقام عتبة 1em
python3 experiments/f2d/f2d_gap_stats.py --y 544
# الحزمة تطبع عددها بنفسها (١٣٤/١٣٤) وتعلن INCOMPLETE لو توقّف فحص عن الجريان
CHROME_PATH=... python3 scripts/test_invoice_gates.py | tail -3
# بوابات المستندات الكبيرة: bash gate_big.sh <big-dir> → ALL GATES PASSED · BASELINE HELD · SELFTEST
```
> سجلات الجولة الأخيرة: `gates-brand.out` (الحزمة · ١٣٤ فحصًا، بأسمائها المختومة) · `chain10.out` (السلسلة
> كاملة في سجل واحد: `gates OK` · بناء ٨ · `measure OK` · بناء الطويلة · ١٢ سطر `SAME` · `gate_big OK` ·
> `chain exit=0`) · `gate_big3.log` (الطويلة) · `fg10-b11.out` (F-G10: سطرا `PASSED`) · `parity-b11.out` ·
> `vp-samples-b11.out` (أُعيد على البناء النهائي). كلها في `~/.hermes/cache/scratch/f2d/` خارج المستودع، لأنها مخرجات بناء لا مصادر.
> (`chain5.out` سبقه وتوقّف عند `2/6` بـ`chain exit=1`؛ **السجل لا يذكر السبب** — سجل تلك الخطوة كُتب فوقه،
> فلا يُدَّعى سببٌ بلا شاهد. `chain_rest1.out` أكمل خطواته، و`chain10.out` أعلاه هو التشغيل الكامل.)

**المجموع: PDFium 63/191 · PDFKit 191/191.** وكل فشل في الجدول أدناه مُعلَن بقرائه وصنفه وبالمستندات
التي قِيس عليها.

| العنصر | القارئ | مطابق | فشل | الصنف | أين قِيس |
|---|---|---|---|---|---|
| `buyer.address.building` | pdfium | 0/7 | 7 | `reordered`×7 | `reordered` (corpus) |
| `buyer.address.building` | pdfkit | 7/7 | 0 | — | — |
| `buyer.address.city` | pdfium | 0/7 | 7 | `reordered`×7 | `reordered` (corpus) |
| `buyer.address.city` | pdfkit | 7/7 | 0 | — | — |
| `buyer.address.country` | pdfium | 0/7 | 7 | `reordered`×7 | `reordered` (corpus) |
| `buyer.address.country` | pdfkit | 7/7 | 0 | — | — |
| `buyer.address.district` | pdfium | 0/7 | 7 | `reordered`×7 | `reordered` (corpus) |
| `buyer.address.district` | pdfkit | 7/7 | 0 | — | — |
| `buyer.address.postal` | pdfium | 0/7 | 7 | `reordered`×7 | `reordered` (corpus) |
| `buyer.address.postal` | pdfkit | 7/7 | 0 | — | — |
| `buyer.address.street` | pdfium | 0/7 | 7 | `reordered`×7 | `reordered` (corpus) |
| `buyer.address.street` | pdfkit | 7/7 | 0 | — | — |
| `buyer.identifier` | pdfium | 6/6 | 0 | — | — |
| `buyer.identifier` | pdfkit | 6/6 | 0 | — | — |
| `buyer.name` | pdfium | 0/7 | 7 | `reordered`×7 | `reordered` (corpus) |
| `buyer.name` | pdfkit | 7/7 | 0 | — | — |
| `buyer.vat` | pdfium | 7/7 | 0 | — | — |
| `buyer.vat` | pdfkit | 7/7 | 0 | — | — |
| `currency` | pdfium | 0/8 | 8 | `reversed-words`×8 | `reversed-words` (corpus) |
| `currency` | pdfkit | 8/8 | 0 | — | — |
| `document.pages` | pdfium | 8/8 | 0 | — | — |
| `document.pages` | pdfkit | 8/8 | 0 | — | — |
| `invoice.id` | pdfium | 0/8 | 8 | `mangled`×6, `reversed-groups`×2 | `mangled` (corpus), `reversed-groups` (samples) |
| `invoice.id` | pdfkit | 8/8 | 0 | — | — |
| `issue.date` | pdfium | 8/8 | 0 | — | — |
| `issue.date` | pdfkit | 8/8 | 0 | — | — |
| `issue.time` | pdfium | 8/8 | 0 | — | — |
| `issue.time` | pdfkit | 8/8 | 0 | — | — |
| `line1.row` | pdfium | 2/8 | 6 | `missing`×6 | `missing` (corpus) |
| `line1.row` | pdfkit | 8/8 | 0 | — | — |
| `line2.row` | pdfium | 1/1 | 0 | — | — |
| `line2.row` | pdfkit | 1/1 | 0 | — | — |
| `seller.address.building` | pdfium | 0/8 | 8 | `reordered`×8 | `reordered` (corpus) |
| `seller.address.building` | pdfkit | 8/8 | 0 | — | — |
| `seller.address.city` | pdfium | 0/8 | 8 | `reordered`×8 | `reordered` (corpus) |
| `seller.address.city` | pdfkit | 8/8 | 0 | — | — |
| `seller.address.country` | pdfium | 0/8 | 8 | `reordered`×8 | `reordered` (corpus) |
| `seller.address.country` | pdfkit | 8/8 | 0 | — | — |
| `seller.address.district` | pdfium | 0/8 | 8 | `reordered`×8 | `reordered` (corpus) |
| `seller.address.district` | pdfkit | 8/8 | 0 | — | — |
| `seller.address.postal` | pdfium | 0/8 | 8 | `reordered`×8 | `reordered` (corpus) |
| `seller.address.postal` | pdfkit | 8/8 | 0 | — | — |
| `seller.address.street` | pdfium | 0/8 | 8 | `reordered`×8 | `reordered` (corpus) |
| `seller.address.street` | pdfkit | 8/8 | 0 | — | — |
| `seller.identifier` | pdfium | 7/8 | 1 | `reordered`×1 | `reordered` (corpus) |
| `seller.identifier` | pdfkit | 8/8 | 0 | — | — |
| `seller.name` | pdfium | 0/8 | 8 | `reordered`×8 | `reordered` (corpus) |
| `seller.name` | pdfkit | 8/8 | 0 | — | — |
| `seller.vat` | pdfium | 8/8 | 0 | — | — |
| `seller.vat` | pdfkit | 8/8 | 0 | — | — |
| `totals.payable` | pdfium | 8/8 | 0 | — | — |
| `totals.payable` | pdfkit | 8/8 | 0 | — | — |

### حدود معلنة — حقلًا بحقل

`pdf_gold/invoice/copy_limits.py` هو عقد النسخ: كل (حقل، قارئ، صنف) مقيس، ومعه **نطاقه**:

- `scope: corpus` — البوابة F-G6 تراه في كل بناء، فيُعاد قياسه: إن شُفي الإعلان فشلت البوابة (إعلان
  متقادم يخفي العيب القادم)، وإن ظهر فشل غير معلن فشلت.
- `scope: samples` — قِيس على عيّنتَي الهيئة وحدهما، والبوابة لا ترى تلك العيّنة، فتقول ذلك في
  `scope` بدل أن تدّعي فحصًا لم يقع.

و`when` تُحدّد المستندات التي يخصّها الحدّ، **والبوابة تفحصها على المستند نفسه**: فشلٌ إعلانه لا يغطيه
مسنده يُسمّى `hidden` ويُسقط البوابة، لأن الشهادة كانت ستصمت عنه — وهي «الحاشية المخفية» نفسها بلباس
آخر. الطفرة التي تُثبت ذلك: يُعاد مسند `invoice.id` إلى `bilingual-or-mixed` فتسقط البوابة على
`standard-latin-id`.

`invoice.id` في PDFium معلن `always` لصنفيه، لأن المعرّف اللاتيني نفسه يُنسخ خطأً
(`INV-2026-001` ← `-2026-001INV`). وPDFKit لا يعلن له شيئًا لأنه ينسخه صحيحًا. والفحوص الأربعة:

```python
check("F-G6 the invoice-number limit IS printed for a Latin invoice number in PDFium, which copies it wrong", …)
check("F-G6 no invoice-number limit is printed for PDFKit, where the value copies exactly", …)
check("F-G6 the invoice-number limit IS printed for the mixed Arabic invoice number", …)
check("F-G6 fixture: a limit whose `when` stops covering the failing document drops the gate", …)
```

الشهادة تطبع الإعلانات في `limitations_applied`: **١٧ سطر إعلان + ٥ ثابتة = ٢٢** لفاتورة معرّفها عربي،
و**١٧ + ٥ = ٢٢** لمعرّفها لاتيني (والأمر: `python3 scripts/invoice_copy_table.py --declarations`) — الحدّ يُطبع حيث يفشل القياس لا حيث يشتهيه النصّ. (فاتورة `schemeID=700` تجمع ١٨ لأن تسمية
المعرّف نفسها تحمل قوسين ينقلبان.) ومنها ستة أسطر جديدة لعنوان المشتري في PDFium، وستة أسطر **حُذفت**
لأن PDFKit شُفي — إعلانًا لا يُبقى على قارئ يقرأ صحيحًا، والبوابة ترفض إعلانًا متقادمًا بمقارنته
**بالقياس المودَع** نفسه (`docs/invoice/f2d/after.json`) لا بقارئ لا تستطيع تشغيله.

### F2D — ذيل العنوان: RLM عند الطرفين، وقياس كتلة

**العيب:** آخر ثلاثة أجزاء من العنوان (`المدينة، الرمز البريدي، الدولة`) يكتبها كروم في طبقة النص
بالترتيب **البصري** `SA ،12345 ،Riyadh`. والـPDF لا يحمل اتجاه فقرة — فالـPDFKit يسلّمه كما هو
فيُنسخ مقلوبًا، وPDFium كذلك (حدّه المعلن أعلاه). قبل F2D قِيس البُعد بوحدة **الجزء** (`per_part_exact`): **٢٤/٤٨ في PDFium** (٢٤ جزءًا لم يُوجد) و
**٤٨/٤٨ في PDFKit** (كل الأجزاء وُجدت) — فعيب الأداة، وهو نافذة سطر واحد، لم يظهر في PDFKit أصلًا.
وبوحدة **الصف**: **٠/٤٨ `exact` في القارئين** (٤٢ `mangled` + ٦ `reordered`) — وهذا هو العيب الذي أصلحه
الفرع. بعده، وبوحدة **الكتلة**: **٠/٤٨ غير `exact` في PDFKit**، و**٤٨/٤٨ غير `exact` في PDFium**
(`reordered` كلها)؛ وعيب PDFKit الحقيقي كان ترتيب الكتلة: **٠/٨** منها صحيحة قبلًا. ومعه ٤٢ خلية مشتري
⇒ ٩٠ خلية عنوان.
وفي بطاقة المشتري الضيّقة يلتفّ الذيل داخل نفسه فيبقى `SA ،12222` وحده على سطر — وهو ذيلٌ بمقطعين لا ثلاثة،
وكان خارج القاعدة حتى قِيس.

**الآلية (رسمية):** UAX #9 §2.6 (Implicit Directional Marks) — «their effect on bidirectional ordering is
exactly the same as a corresponding strong directional character; the only difference is that they do
not appear in the display»؛ و§3.3.1 قاعدة **P2** («find the first character of type L, AL, or R») تحدد
اتجاه الفقرة، و**P3** يرفعه إلى 1. فزرع `RLM` (U+200F، صنفها R) عند طرفَي المقطع يقلب المخزون البصري
**مرة واحدة** إلى منطقي. <https://www.unicode.org/reports/tr9/#Implicit_Directional_Marks>

**القاعدة في `fix_text_layer.tail_extents`** — بنيوية، بلا أسماء ولا إحداثيات:
مقطع لا يحمل حرفًا عربيًّا قويًّا (`bidi ∈ {R, AL}`)، يُقطع أيضًا عند فجوة أفقية حقيقية
`x_next − (x_prev + advance) > 1em` (المقيس بأمر واحد: `experiments/f2d/f2d_gap_stats.py --y 544` —
الباقي داخل الذيل لا يتجاوز **+0.0147pt** ولا يقلّ عن **−0.1792pt**، والباقي بين الكرتين
**+257.1006pt = 20.086em**؛ فلا شيء بين 0.02 و257 نقطة)، ثم **جزءان أو أكثر** مفصولة بـ`U+060C` فيها جزءان بحرف أو رقم وواحد
بحرف لاتيني ASCII على الأقل (قائمة أرقام محضة خارج القاعدة). و**كل ذيل يُشترط أن يكون داخل كتلة RTL** —
بمقطعين كان أو ثلاثة، شرطٌ واحد لا تباين فيه — والكتلة هي **السطر الحامل للذيل نفسه** مع الأسطر المحاذية
لحافته (`1.5pt`) والتي لا يتجاوز عرضها `4×` عرضه، ضمن `6` صفوف (المقيس: سطر المشتري يبعد ٤ صفوف). فسطر
لاتيني في فقرة لاتينية ليس نهاية عنوان عربي.
العلامة تُكتب بـ`Tm` صريح **في نهاية** كتلة الحرف — الشكل الوحيد الذي قِيس أخضر — والـ`ET` تُثبَّت على
الكتلة نفسها (وجود `BT` بين الإظهار والـ`ET` يُسقط الموضع لا يُخمَّن). والقاعدة **عدمية**: مقطع طرفه
يحمل `RLM`/`ALM` يُترك — مقيس: القاعدة تجد **٠** موضعًا على مخرَج الكاتب نفسه.

**القياس:** `docs/invoice/f2d/after.json` (أمر التوليد أعلاه) — **PDFKit 101/149 → 149/149 ثم +٤٢ خلية مشتري ⇒ 191/191** (والوسيط بأمر: `--after docs/invoice/f2d/after.json --exclude buyer.address` ⇒ 149/149).
المقام القديم ١٤٩ لا ١٩١: خلايا المشتري الـ٤٢ لم تكن مُقاسَة قبل هذه الجولة، فإضافتها إلى البسط والمقام معًا كانت ستُخفي أن شفاء البائع هو الجولة السابقة.
**PDFium 63/149 → 63/191**: عدد `exact` لم يتغيّر. صفوف العنوان ٩٠ = ٤٨ للبائع (٤٢ كانت `mangled` و٦ `reordered`، وكلها صارت `reordered`)
 (لأن وحدة القياس صارت كتلة: «الحروف حاضرة والترتيب مغيَّر» بدل «الحروف مفقودة») + ٤٢ خلية
للمشتري أُضيفت وهي `reordered` كلها. تصنيف لا قراءة. والفشل كلُّه الآن في PDFium وحده، وكل صفّ مُعلن.

**البوابات المقيسة على هذا الفرع:** `test_invoice_gates.py` **١٣٤/١٣٤ PASS** (الرقم يطبعه الأمر نفسه) — وفيه **٧ فحوص انتحال** (SELFTEST) و**١٣ فحصًا** لكتلة العنوان، منها **٨ طفرات مسمّاة** تطبعها الحزمة بسطر `BLOCK MUTATIONS — 8` (فلا هي ولا عدّها يدويّ)،
ولقاعدة الذيل **٢٦ فحصًا** وحدات (أرقام · حرف عربي قوي · فجوة الكرتين · تمرير ثانٍ · مقطعين عربية/لاتينية · العلامات ليست
سياقًا · الحافة لا الترتيب · ١٫٤/١٫٦pt · الصفّ العريض) — والأعداد يطبعها `grep -c '^PASS F-G6 block'`
و`grep -c '^PASS F-G6 tail rule'` على سجل الحزمة ·
F-G10 على SDK الهيئة `GLOBAL VALIDATION RESULT = PASSED` ×٢ (`fg10-b11.out` على هذه الشجرة بعد آخر تعديل) · veraPDF
`3b` و`ua1` = ٠ قاعدة فاشلة على الثمانية · البكسل 150dpi متطابق على الثمانية وعلى المستندات الأربعة
الكبيرة (guide ١٢ · report ١٧ · report-print ١٧ · najd ١١ صفحة) · `test_fix_text_layer_parity` PASS
(الطبقة هي القديمة بايتًا ببايت على الأربعة).

### العرض المرئي لمعرّف الفاتورة

شرط المالك: العين ترى `فاتورة-2026-0001` كما في الـXML. القالب يطبع الخانة `<bdi dir="ltr">` كما في
`main`، والعرض صحيح — **والنسخ في PDFium خطأ معلن** (`mangled` في ستة مستندات، `reversed-groups` في
عيّنتَي الهيئة). لم يُعاد تشكيل الصفحة لتحسين النسخ: الشكل قرار مالك، والنسخ حدّ منشور.

### سطرا PDFium من المصدر

PDFium يبني سطر الصفحة من كائنات النص مرتّبة بإحداثي x (`core/fpdftext/cpdf_textpage.cpp`)، ويقطع
المخزون في `CloseTempLine` مقاطعَ اتجاه، ثم يقرّر اتجاه السطر بعدّ المقاطع (`nR2L > nL2R`) فيقلب
قائمة المقاطع كلها. فسطرٌ فيه اتجاهان قويّان نتيجته تتعلّق بعدد المقاطع التي أنتجتها مسافاته — ولذلك
تنجح قيمة وتفشل أخرى على الصفحة نفسها. الروابط على الفرع المطابق للشيفرة الثنائية المقيسة
(`pypdfium2` 5.15.2 / PDFium 159.0.8149.0):

- الترتيب البصري: <https://pdfium.googlesource.com/pdfium/+/refs/heads/chromium/8149/core/fpdftext/cpdf_textpage.cpp>
- اتجاه السطر وقطعه: <https://pdfium.googlesource.com/pdfium/+/refs/heads/chromium/8149/core/fxcrt/fx_bidi.cpp>
- **البلاغ الرسمي (مفتوح):** <https://issues.chromium.org/issues/593531962> — «Two or more LTR segments on
  an RTL-majority line, OR `nR2L <= nL2R`»: حدُّ PDFium الذي بقي بعد F2D، بمثال كرومي وحده وشاهدَين
  مضادّين (PDFKit وpoppler). ترويسة وحدة `copy_limits.py` تشير إليه، وكذلك `docs/invoice/README.md` و`ROADMAP.md`.

### عيبان في `fix_text_layer` — أُصلحا، ولكل واحد قياسه

1. **عنقود لام-ألف**: «الاختبار» ← «االختبار» عند 8.4pt، و«الإصدار» ← «اإ لصدار» في سياقات أخرى.
   **أُصلح**: النسخة المخفية للّام كانت تُوضع بـ`Td` مقيسًا من **أصل السطر**، والجليف مرسوم عند **القلم**
   (ISO 32000-1 Table 108: `Td` من بداية السطر الحالي؛ Table 109: الإظهار يحرّك `Tm` وحده). القياس على
   `standard-clear`: الجليف عند `523.95` والنسخة المخفية عند `521.08` — 2.87pt يساره، فدخلت المخزون قبله
   فتبادلا. الإصلاح: ممرّ قلم (`pen_offsets`) يُمرَّر إلى `letters_plan`، والنسخة المخفية تعود إلى `528.18`.
   الحارس: `scripts/test_fix_text_layer_ligature.py` (وطفرة تُسقطه)، والصورة متطابقة 150dpi.
2. **فقد مسافة بين كلمتين**: اسم البائع في بطاقة الطرف على عيّنتَي الهيئة يخرج «بأقصىسرعة» بينما نسخة
   الترويسة سليمة في المستند نفسه (مقاس البطاقة 9.6pt، الترويسة 14pt). **أُصلح** في `3558d7b` + `0041e93`:
   كروم يلفّ كل مسافة بـ`/ActualText <U+200E>`، والمحرّك صار يسأل الخط لا العرض (`is_space_glyph`).

**ما تبعَ الإصلاح الثاني ولم يكن ظاهرًا**: ترميم المسافات غيّر تصنيف محارفها، فأدخل `direction_marks`
علامة LRM قبل المبلغ، فانتقلت مسافة PDFium المولَّدة إلى الجهة الأخرى من ⃁ — فعادت 11 خانة كانت مطابقة
(`totals.payable` في الثمانية + ثلاثة صفوف في العيّنتين: `Simplified_Invoice` line1 وline2، و`Standard_Invoice` line1) إلى الفشل. القاعدة الآن: إشارة العملة والمسافة التي
تفصلها جزء من المبلغ. القياس والتفاصيل: `docs/invoice/f2b/fix-review.html`.

**سبب صنف `line1.row`**: بعد ترميم المسافات صار الصفّ يعود **مقلوبًا** (عدد مقاطع R يغلب فيُقلب كامل قائمة
المقاطع، `fx_bidi.cpp:102-106`)، والصفّ المقلوب لا تُبلَّطه نافذة رموز — فيسمّيه المصنّف `missing` بدل
`mangled`. المستندان المرجعيان (صفّ أقصر) يُنسخان مطابقين. الشكل لم يتغيّر؛ الصنف هو ما تغيّر.

**حدّ التصميم الذي بقي**: ترتيب السطر المختلط لكروم (2+ مقطع R و2+ L) مُغلق بقرار، وحدّ PDFium معلن؛ هذا
الفرع لا يعيد فتحه.

## ما لم يُثبت

1. **سعة 9 عند وصف من ثلاثة أسطر**: هي 5. الفرق مقيس ومعلن، ويُرفض في البناء بـ`TOO_LONG_V1` لا بصمت.
2. **PDFKit يُقاس حيًّا في البوابة** على ستة مستندات مبنية في كل تشغيل (وظيفة البناء في CI على `macos-15` و`pyobjc-framework-Quartz` مثبَّت)؛ و`after.json` لقطة منشورة للجدول، لا دليل البوابة.
   ولم يبقَ له إعلان واحد في `copy_limits` بعد F2D، فالشهادة لا تطبع له حدًّا — ويحرسه **القياس الحيّ في
   البوابة** على المستندات المبنية في التشغيل نفسه، و`docs/invoice/f2d/after.json` هو الجدول المنشور له.
3. **صنف واحد ظهر على عيّنتَي الهيئة وحدهما** (`invoice.id` → `reversed-groups`) — البوابة لا ترى تلك
   العيّنة، وهو معلن بـ`scope: samples` ومسنده `always` فلا يُخفي مستندًا. وأجزاء العنوان كانت صنفًا
   ثانيًا (`reordered` على العيّنتين) فصارت **في صنف المدوّنة نفسه** بعد أن وحّدت F2D التصنيف: ثمانية
   مستندات، صنف واحد، إعلان واحد.
4. **`fix_text_layer`**: الإصلاحات الأربعة (لام-ألف · المسافة · ذيل العنوان · الرمز النقدي) مقيسة في هذا
   الفرع. على المستندات الأربعة: البكسل متطابق 150dpi صفحةً صفحة (12/17/17/11)، و`test_fix_text_layer_parity`
   يقول إن الطبقة **هي نفسها بايتًا ببايت** — أي أن الكاتب على هذه المستندات لم يتغيّر سلوكه أصلًا لأن
   القاعدة لا تجد فيها ذيلًا. **ومع ذلك** بواباتها تُشغَّل في هذه الجولة على المخرجات الجديدة وأرقامها
   في `docs/invoice/f2d/review.html` §٦: `verify_pdf` نظيف على الأربعة، و`SELFTEST PASSED` بعدد الطفرات
   لكل مواصفة (63/63 · 63/63 · 55/55 · 58/58)، و`VERAPDF BASELINE HELD` ×٤ (٣ نكهات لثلاثة + 3b/ua1 لنجد).
5. **سعة الصفّ**: نافذة الصفّ تُبلَّط، لكن خانات الصفّ تُقرأ من خطوط متتالية؛ فصفٌّ فقد خانةً وجاء
   السطر التالي بالرموز الباقية وحدها قد يُمرَّر. لا يقع اليوم لأن سطر تسمية يفصل الصفّ عن المجاميع —
   **عيب بلا طفرة بعد**، مسجَّل لا مخفي.
6. **سبعة أشكال المعرّف** قِيست في القارئين لكن سكربت تلك التجربة لم يُودَع؛ أُعيدت في الجدول أعلاه
   بالقياس نفسه لا بالرواية.
7. **`@schemeID` للبائع** (BR-KSA-08) يُقرأ ولا يُلزم بقائمة القيم الست، ويُطبع كما ورد — حدّ معلن.
8. **مخطّط UBL الكامل غير مُتحقَّق منه** بقرار المالك؛ يلتقطه SDK الهيئة (F-G10) لا هذا الفحص.
9. **حافظة Preview/Acrobat/Word/iOS لم تُجرَّب باليد.** الدليل هو نصّ القارئ نفسه (`PDFKit = محرّك Preview`)،
   والعلامات تُرى فيه بالعدد المتوقَّع: `standard-clear` من ٢ `U+200F` إلى ٦ (ذيلان × علامتان)،
   و`Simplified_Invoice` من ٠ إلى ٢ — بينما PDFium لا يتغيّر (٢ و٠ كما هما). ما يُغلق البند: نسخٌ فعليّ من
   Preview ولصقه (`pbpaste | xxd | grep -i 'e2 80 8f'`) — خطوة بشرية، لا تُدَّعى.
10. **هوية الكتلة في القياس نصّية لا هندسية**: `find_in_block` يعرف الكتلة بوسمها — الثابت
    `html.ADDRESS_LABEL` نفسه، الذي تطبعه البطاقة ولا تطبعه الترويسة — لا بحدود صندوقها. والوسم يُطابَق
    كخليّة: السطر قد ينتهي به، أو يمتدّ منه إلى العنوان حين يدمج القارئ الخليتين، لكن ما بعد الوسم لا يكون
    **عنوانَ قسم** (`العنوان الوطني`) — وإلا منح أي نافذة هوية البطاقة (مقيس: `العنوان الوطني` →
    `extra-text`). فسطر يحمل الوسم ثم الأجزاء الأربعة ثم الذيل يعود `exact` حتى لو كانت الأربعة مطبوعة في
    ترويسة أعلى الصفحة — والأخير لا يحدث في هذا القالب (بينهما أكثر من `SPAN` سطرًا، مقيس على الصفحة
    المبنيّة). ما يُغلق البند: قياس هندسي (حدود الكتلة من `PageBlocks`) بدل النصّ.
11. **القرّاء الأربعة الآخرون** (poppler · MuPDF · pdf.js · pdfminer) لا تُقاس طبقةُ نصّهم في
    `after.json`: هو يقيس PDFium وPDFKit فقط. هؤلاء تُقاس حالتهم في `conformance` على ٦٦ حالة، والعلامة
    الجديدة لم تُختبر عليهم في هذه الجولة (مقيس في أ٢ أن poppler لا يتراجع، وpdf.js/pdftotext خارج نطاق
    البلاغ)، والحدّ معلن.
12. **`conformance ratchet` لا يُثبت HELD على هذا الجهاز**، ولسببين سابقين للتغيير ولا علاقة لهما به:
    `pdfjs` بلا أرضيات في `conformance/ratchet.json` أصلًا، وpoppler المثبّت هنا 26.07.0 بينما الأرضيات
    لـ26.11.0 (والـCI يثبّت 26.11.0 من conda-forge: `POPPLER_VERSION` في `build-pdf.yml`). القرّاء
    الأربعة الذين لهم أرضيات طُوبِقوا على ٦٦ حالة لكل منهم. **القرار للمالك**: `ratchet accept --from`
    نقلُ أرضيات إلى إصدار آخر — لا يُنفَّذ منّي.
