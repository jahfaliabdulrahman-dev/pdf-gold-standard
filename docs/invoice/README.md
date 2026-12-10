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
| `conformance/corpus/invoices/` | ٢٢ حالة authored (١٩ مقبولة + ٣ مرفوضة)، مولَّدة بـ`scripts/invoice_corpus_build.py` |

`render_invoice` — العقد العام في §١ من التكليف — **غير موجود عمدًا**: يُضاف مع نصف الرسم في ب.
تصدير دالة بلا تنفيذ وعدٌ لا يوفّيه صاحب الحزمة.

**جدول الحقول هو مسار القراءة الوحيد.** كل قيمة تُقرأ من `fields.FIELDS[key].xpath`؛ ولا نسخة ثانية
من أي مسار داخل `parse.py`. الاختبار يثبت ذلك بتغيير مسار واحد في الذاكرة ومراقبة القراءة تتحرك.

## أوامر الرفض

| الكود | الشرط |
|---|---|
| `XML_UNSAFE` | إعلان DTD أو مجموعة كيانات، **أيًّا كان ترميز المستند** |
| `XML_NOT_UBL` | غير سليم نحويًا · جذره ليس `Invoice-2` · `@name` ليس `NNPNESB` |
| `TYPE_UNSUPPORTED_V1` | `InvoiceTypeCode` ليس `388` ولا `386` ولا `381` ولا `383` — و`389` خارج مجموعة الزكاة (`BR-KSA-05`) ويبقى مرفوضًا بالاسم؛ الفوترة الذاتية `388` + `KSA-2` الخانة 7 `B=1` |
| `STANDARD_NOT_CLEARED` | فاتورة قياسية (`01`) بلا `ext:UBLExtensions//ds:Signature` **أو** بلا مرجع QR |
| `SIMPLIFIED_NOT_SIGNED` | فاتورة مبسطة (`02`) بلا الختم أو بلا QR — كود مستقل، وإلا تجاوز التغيير `01`→`02` فحص التخليص |
| `XML_NOT_UBL` (الشكل) | قيمة نطبعها ليست بالشكل المعجمي لنوعها في UBL — الرسالة تحمل XPath الحقل |
| `FIELD_MISSING` | حقل مطلوب غائب **أو نسخة فارغة منه** — في كل profile لا في الإشعارات وحدها (BR-KSA-F-03). الرسالة تحمل كل الـXPaths |
| `TOO_LONG_V1` | **متقاعد في F3b — لا يُرفع**: رُفع سقف الصفحة الواحدة؛ الكود باقٍ في المجموعة عقدًا فقط |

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
samples=19  accepted=19  rejected=0
accepted by BT-3: {'381': 2, '383': 2, '388': 15}
DEFECTS of an official sample: 0
```

الشرط الحالي أُعلن **قبل** تشغيل F3a: **١٩/١٩ مقبولة**، وتوزيع الرموز **مجموعةً** لا عددًا فقط
(`{'381': 2, '383': 2, '388': 15}`) حتى لا يمرّ تشغيل أقبل تسعة عشر لكنه فقد إشعارًا وكسب فاتورة.
وأول تشغيل في F1 رفض الخمسة عشر كلها — لأن بادئة `cac:InvoiceLine/` كانت تُطبَّق مرتين — فسقط الشرط
كما صُمم ليُسقطه. والإشعارات دخلت النطاق في F3a (`381`/`383`)، ورفضُها قبلها كان بالاسم (`TYPE_UNSUPPORTED_V1`).

## المدوّنة (٢٢ حالة)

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

وحالات F3a الخمس (إشعارات، بمرجع `BT-25` وسبب `KSA-10` في كلٍّ منها):

| # | الملف | المتوقّع | ما يُثبته |
|---|---|---|---|
| ٩ | `standard-credit-note.xml` | مقبولة · `381` · standard | إشعار دائن قياسي، وعنوانه `إشعار دائن للفاتورة الضريبية` |
| ١٠ | `standard-debit-note.xml` | مقبولة · `383` · standard | إشعار مدين قياسي |
| ١١ | `simplified-credit-note.xml` | مقبولة · `381` · simplified | إشعار دائن مبسّط |
| ١٢ | `simplified-debit-note.xml` | مقبولة · `383` · simplified | إشعار مدين مبسّط |
| ١٣ | `standard-credit-note-latin.xml` | مقبولة · `381` · standard | سبب واسم بند يبدآن لاتينيًا — الشكل الذي يقلبه PDFKit |

وحالات F3b الخمس (متعددة الصفحات؛ صفحاتها المعلنة في `invoice_text_measure.EXPECTED_PAGES`):

| # | الملف | المتوقّع | ما يُثبته |
|---|---|---|---|
| ١٤ | `standard-multipage.xml` | مقبولة · 12 بندًا · صفحتان | تجاوز السقف القديم (9)؛ صفحة 2 تحمل الإجماليات+QR بلا صفوف |
| ١٥ | `simplified-multipage.xml` | مقبولة · simplified · صفحتان | الوضع المبسّط متعدد الصفحات (صفحة 2 إجماليات) |
| ١٦ | `standard-credit-note-multipage.xml` | مقبولة · `381` · 10 بنود · صفحتان | إشعار تجاوز سقفه القديم (7) |
| ١٧ | `standard-wrapped-multipage.xml` | مقبولة · 6 بنود · صفحتان | وصف ملتفّ (٣ أسطر) يتجاوز الصفحة رغم قلّة البنود — وترويسة مكررة على صفحة الصفوف |
| ١٨ | `standard-multipage-60.xml` | مقبولة · 60 بندًا · 3 صفحات | الصفحة الوسطى (2/3): ترقيم وترويسة بلا كتلة إجماليات |

وحالات F3c الثلاث (توسيع النطاق: `386` والفوترة الذاتية):

| # | الملف | المتوقّع | ما يُثبته |
|---|---|---|---|
| ١٩ | `standard-prepayment.xml` | مقبولة · `386` · standard | فاتورة الدفعة المقدمة — `BR-KSA-05` يقبل `386`، والعنوان `فاتورة الدفعة المقدمة` |
| ٢٠ | `simplified-prepayment.xml` | مقبولة · `386` · simplified | النوع الفرعي الثاني (`Prepayment Simplified Tax Invoice`) وعنوانه `فاتورة الدفعة المقدمة المبسطة` |
| ٢١ | `standard-self-billed.xml` | مقبولة · `388` · `name=0100001` | الفوترة الذاتية ليست رمزًا: علم `B` في الخانة السابعة، والعنوان `فاتورة ذاتية ضريبية` (DD صف 10) |

**حدود F3c المقاسة:** `389` (Self-billed invoice في قائمة UN) ليس في مجموعة الهيئة: SDK الهيئة R3.4.8
يرفضه بـ`BR-KSA-05` (`GLOBAL VALIDATION RESULT = FAILED`)، وقائمة Schematron تقرأ `388 383 381 386`.
و`386` مقبول في الوضعين، ويمرّ `3b/ua1` في الوضعين و`F-G10` في القياسي وحده — انظر الحدّ أدناه؛
فلا profile سابع ولا جدول حقول ثانٍ.
المبسّطة + `B=1` ممنوعة بـ`BR-KSA-31`، فلا وسم ذاتية لها (والـ`W` في DD صف 10 لا يطلبه) — والتركيب غير
القانوني يكشفه SDK الهيئة لا نحن.

كل الحالات تحمل البائع الوهمي `شركة اختبار`، ورقمًا ضريبيًا بصيغة BR-KSA-40 غير حقيقي،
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
python3 scripts/invoice_corpus_build.py        # يولّد الاثنتين والعشرين (المدوّنة)
python3 scripts/test_invoice_parse.py          # العقد والترتيب وقراءة الجدول
python3 scripts/test_invoice_corpus.py         # الاثنتان والعشرون + UTF-16 + مستمع صامت + لا انحراف
python3 scripts/test_invoice_field_table.py    # الجدول مقابل الدبّوس، والتوثيق مقابل توليد جديد
python3 scripts/test_invoice_licence.py        # مسار المنتج بلا AGPL/GPL
python3 scripts/invoice_samples.py             # الـ19 ⇒ 19/19 (جهاز المالك؛ NOT RUN في CI)
python3 scripts/invoice_dd_pin.py --write      # تحديث الدبّوس من الـxlsx (مقصود، لا تلقائي)
```


## المرحلة ب — الرسم والتضمين

`XML → model → HTML (templates/invoice) → Chrome for Testing 157.0.8103.78 → fix_text_layer →
postprocess.apply (spec فاتورة) → embed.py (filespec واحد)`. المكوّنات نفسها التي يمرّ بها أي conformance
case، مُعاد استعمالها لا منسوخة.

| البوابة | ما تُثبته | التجهيزة التي تُسقطها |
|---|---|---|
| F-G1 | veraPDF 3b وua1 بلا قاعدة فاشلة، على الحالات المقبولة التسع عشرة + عنوان الـXMP = عنوان الصفحة | حذف `/AFRelationship` ⇒ 3b يفشل |
| F-G2 | filespec واحد، `/AF[0]` هو كائن شجرة الأسماء، `/Data`، Subtype Name، `/F==/UF`، `/Size==len` | Subtype نصًّا · `/UF` محذوفًا · اسمًا بمسافة |
| F-G3 | `sha256(المستخرَج) == sha256(المدخل)` بايتًا ببايت | pretty-print · BOM · CRLF |
| F-G4 | الرفض قبل أي نداء لكروم | تعطيل فحص التخليص ⇒ يصل إلى كروم |
| F-G5 | QR **الصفحة الأخيرة** (150dpi) == سلسلة الـXML، ولا باركود في أي صفحة سابقة | QR من غير الـXML · QR منسوخ على ص1 |
| F-G6 | كل قيمة مطبوعة تُستخرج من طبقة النص، والمبالغ بالضبط، وعدد الصفحات مطابق للمُعلَن | تعديل مبلغ في القالب وحده · وثيقة متعددة الصفحات تُعلَن صفحةً واحدة |
| F-G9 | بناءان ⇒ طبقة نص متطابقة وXML متطابق | — |
| F-G11 | ترقيم `صفحة k/n` صفحةً بصفحة · ترويسة البنود تتكرر على كل صفحة تحمل بندًا · كل بند كامل في صفحة واحدة · الإجماليات والـQR في الأخيرة · ولا رقم في مستند أحادي | إسقاط حراسة `break-inside` (ينقسم الصف) · `thead` مسطَّح (لا تكرار) · بناء بلا قاعدة الترقيم · ترقيم مستند أحادي (يرفضه شريط الأثاث) |
| F-G10 | SDK الهيئة على الـXML المستخرج ⇒ `GLOBAL VALIDATION RESULT = PASSED` | محلية فقط؛ لا تُودَع |

**لا سقف لعدد البنود (F3b).** كان القالب يقيس سعة الصفحة (`MAX_LINES = 9` للفاتورة و`7` للإشعار) ويرفض
`TOO_LONG_V1`؛ رُفع القيد: الفاتورة الأطول **تُكمل على صفحة تالية**، وترويسة جدول البنود تتكرر على كل صفحة
تحمل بندًا، ورقم `صفحة k/n` يُطبع في هامش أسفل **كل صفحة** — للمستندات متعددة الصفحات وحدها، فالأحادي
يُطبع مرة واحدة بترميزه السابق بلا تغيير بايتي.

- الترقيم **margin box** (`@page @bottom-center`) لا يدخل التدفّق: لذلك يُعدّ البناء صفحات الطبعة الأولى،
  وإن كانت أكثر من واحدة يعيد الطبعة بالقاعدة، **ويقارن العددين** ويرفض إن اختلفا.
- `TOO_LONG_V1` بقي في `RejectionCode` **عقدًا** (مجموعة مغلقة يبدّل عليها المستهلك) لكنه **متقاعد لا
  يُرفع**: `test_invoice_parse.py` يمشي أشجار AST لكل وحدات الحزمة ويثبت أن لا وحدة غير `errors.py` تذكره.
- **لا سقف أمان رقمي**: أي رقم سقف بلا قياس؛ الحارسان القائمان هما مهلة كروم (240ث) وذاكرة العملية.

| الحالة (المدوّنة) | البنود | الصفحات المعلنة |
|---|---|---|
| `standard-multipage` | 12 | 2 |
| `simplified-multipage` | 12 | 2 |
| `standard-credit-note-multipage` | 10 | 2 |
| `standard-wrapped-multipage` | 6 بوصف ملتف (3 أسطر) | 2 |
| `standard-multipage-60` | 60 | 3 |

الصفحات **مُعلنة** في `scripts/invoice_text_measure.EXPECTED_PAGES` لا مقاسة من الملف: تغييرٌ في ترقيم
القالب يجب أن يُسقط البوابة ويُعاد إعلانه، لا أن يُقرأ من المخرج الذي يحكم عليه.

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
# القياس: يبني الحالات التسع عشرة وعيّنات الهيئة الست ويقارن كل قيمة مطبوعة بما في الـXML
CHROME_PATH=... python3 scripts/invoice_text_measure.py \
    --samples <sdk>/Data/Samples --json > docs/invoice/f3c/after.json
# اللقطة لا تحمل نسختها: بعد كتابة الملف يطبع الأمر سطرًا على stderr —
#   # PDFKit 27.2.1 · PDFium 159.0.8149.0@sourcebuild-toolchained
# فالسطر أعلاه هو مصدر النسخة، والملف يبقى قائمة صفوف يقرؤها invoice_copy_table.py بلا وسوم.
# الجدول أدناه، مُولّدًا من الملف نفسه ومن الإعلانات في الحزمة:
python3 scripts/invoice_copy_table.py --declared docs/invoice/f3c/after.json
# الشهادة: عدد أسطر الإعلان لكل فاتورة — أربع فواتير: ١٧ · ١٧ · ١٨ · ١٧ (+٦ ثابتة ⇒ ٢٣ · ٢٣ · ٢٤ · ٢٣)
python3 scripts/invoice_copy_table.py --declarations
# البكسل: sha256 لكل صفحة عند 150 dpi — SAME يعني أن الطبقة لم تتحرك بكسلًا واحدًا
python3 scripts/render_sha.py --same old.pdf new.pdf
# ولمجموعة: شجرتان تُقارنان زوجًا بزوج (٢٩/٣٠ SAME + ١ MOVED معلن: عنوان عيّنة الفوترة الذاتية وحده، DD صف 10؛ بلا .raw)
python3 scripts/invoice_build_tree.py <tree> <out>          # لكل شجرة: 25 مستندًا + 5 إشعارات في final/
python3 scripts/render_sha.py --same-tree <old>/final <new>/final --dpi 150 \
  --expect-moved "official-Self-billing invoice.pdf"
# علامات U+200F قبل/بعد لكل مستند وقارئ (٢→٦ · ٣→٧ · ٠→٢ في PDFKit، وثابتة في PDFium)
python3 experiments/f2d/f2d_bidi_count.py --totals <old-build-dir> <new-build-dir>
# مواقع قاعدة الذيل على المدوّنة — أمران، رقمان:
python3 experiments/f2d/f2d_tail_sites.py                                  # البناء السابق للكاتب: ١٥ · ٠
python3 experiments/f2d/f2d_tail_sites.py --pdf-dir <eight> --pdf-dir <big> # مخرَج الكاتب: ٠ / ١٢
# أرقام عتبة 1em
python3 experiments/f2d/f2d_gap_stats.py --y 544
# الحزمة تطبع عددها بنفسها (٢٧١/٢٧١) وتعلن INCOMPLETE لو توقّف فحص عن الجريان
CHROME_PATH=... python3 scripts/test_invoice_gates.py | tail -3
# بوابات المستندات الكبيرة: bash gate_big.sh <big-dir> → ALL GATES PASSED · BASELINE HELD · SELFTEST
```
> سجلات الجولة الأخيرة: `gates-brand.out` (الحزمة · ١٣٥ فحصًا، بأسمائها المختومة) · `chain10.out` (السلسلة
> كاملة في سجل واحد: `gates OK` · بناء ٨ · `measure OK` · بناء الطويلة · ١٢ سطر `SAME` · `gate_big OK` ·
> `chain exit=0`) · `gate_big3.log` (الطويلة) · `fg10-b11.out` (F-G10: سطرا `PASSED`) · `parity-b11.out` ·
> `vp-samples-b11.out` (أُعيد على البناء النهائي). كلها في `~/.hermes/cache/scratch/f2d/` خارج المستودع، لأنها مخرجات بناء لا مصادر.
> (`chain5.out` سبقه وتوقّف عند `2/6` بـ`chain exit=1`؛ **السجل لا يذكر السبب** — سجل تلك الخطوة كُتب فوقه،
> فلا يُدَّعى سببٌ بلا شاهد. `chain_rest1.out` أكمل خطواته، و`chain10.out` أعلاه هو التشغيل الكامل.)

**المجموع على ١٫٥٢٢ صفًّا (٧٦١ خلية لكل قارئ) في ٢٥ مستندًا (١٩ مدوّنة + ٦ عيّنات): PDFium 243/761 · PDFKit 751/761** — ورقم PDFKit هذا على **`PDFKit 27.2.1` (macOS 27)**؛ وعلى **`PDFKit 15.8.2` (macOS 15)** تُنسخ ذيول العنوان الستة بالترتيب المنطقي وبعلامتَي `RLM` (مُثبت في سجل `run 47614071788`، السطران 11 و43)، لكن `exact` غير متاح هناك لأن أبل تُدخل مسافات داخل الكلمات العربية (`ال اختبار` · `المشت ري` · `ش ركة`) وتُخرج وسم `العنوان` بين سطري العنوان نفسه. البوابة تفحص الحي على كل نسخة، وتشترط `exact` على **27+** وحدها وتطبع النسخة والسبب. وكل فشل في الجدول أدناه مُعلَن بقرائه وصنفه وبالمستندات
التي قِيس عليها.

| العنصر | القارئ | مطابق | فشل | الصنف | أين قِيس |
|---|---|---|---|---|---|
| `billing.reference` | pdfium | 0/10 | 10 | `reordered`×6, `reversed-groups`×4 | `reordered` (corpus), `reversed-groups` (samples) |
| `billing.reference` | pdfkit | 10/10 | 0 | — | — |
| `buyer.address.building` | pdfium | 0/22 | 22 | `reordered`×22 | `reordered` (corpus) |
| `buyer.address.building` | pdfkit | 22/22 | 0 | — | — |
| `buyer.address.city` | pdfium | 0/22 | 22 | `reordered`×22 | `reordered` (corpus) |
| `buyer.address.city` | pdfkit | 22/22 | 0 | — | — |
| `buyer.address.country` | pdfium | 0/22 | 22 | `reordered`×22 | `reordered` (corpus) |
| `buyer.address.country` | pdfkit | 22/22 | 0 | — | — |
| `buyer.address.district` | pdfium | 0/22 | 22 | `reordered`×22 | `reordered` (corpus) |
| `buyer.address.district` | pdfkit | 22/22 | 0 | — | — |
| `buyer.address.postal` | pdfium | 0/22 | 22 | `reordered`×22 | `reordered` (corpus) |
| `buyer.address.postal` | pdfkit | 22/22 | 0 | — | — |
| `buyer.address.street` | pdfium | 0/22 | 22 | `reordered`×22 | `reordered` (corpus) |
| `buyer.address.street` | pdfkit | 22/22 | 0 | — | — |
| `buyer.identifier` | pdfium | 19/19 | 0 | — | — |
| `buyer.identifier` | pdfkit | 19/19 | 0 | — | — |
| `buyer.name` | pdfium | 0/22 | 22 | `reordered`×22 | `reordered` (corpus) |
| `buyer.name` | pdfkit | 22/22 | 0 | — | — |
| `buyer.vat` | pdfium | 22/22 | 0 | — | — |
| `buyer.vat` | pdfkit | 22/22 | 0 | — | — |
| `currency` | pdfium | 0/25 | 25 | `reversed-words`×25 | `reversed-words` (corpus) |
| `currency` | pdfkit | 25/25 | 0 | — | — |
| `doc.title` | pdfium | 25/25 | 0 | — | — |
| `doc.title` | pdfkit | 25/25 | 0 | — | — |
| `document.pages` | pdfium | 25/25 | 0 | — | — |
| `document.pages` | pdfkit | 25/25 | 0 | — | — |
| `invoice.id` | pdfium | 0/25 | 25 | `mangled`×19, `reversed-groups`×6 | `mangled` (corpus), `reversed-groups` (samples) |
| `invoice.id` | pdfkit | 25/25 | 0 | — | — |
| `invoice.type` | pdfium | 15/15 | 0 | — | — |
| `invoice.type` | pdfkit | 15/15 | 0 | — | — |
| `issue.date` | pdfium | 25/25 | 0 | — | — |
| `issue.date` | pdfkit | 25/25 | 0 | — | — |
| `issue.time` | pdfium | 25/25 | 0 | — | — |
| `issue.time` | pdfkit | 25/25 | 0 | — | — |
| `line1.row` | pdfium | 2/25 | 23 | `mangled`×1, `missing`×22 | `mangled` (corpus), `missing` (corpus) |
| `line1.row` | pdfkit | 20/25 | 5 | `mangled`×5 | `mangled` (corpus) |
| `line10.row` | pdfium | 0/4 | 4 | `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line10.row` | pdfkit | 4/4 | 0 | — | — |
| `line11.row` | pdfium | 0/3 | 3 | `missing`×3 | `mangled` (corpus), `missing` (corpus) |
| `line11.row` | pdfkit | 3/3 | 0 | — | — |
| `line12.row` | pdfium | 0/3 | 3 | `missing`×3 | `mangled` (corpus), `missing` (corpus) |
| `line12.row` | pdfkit | 3/3 | 0 | — | — |
| `line13.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line13.row` | pdfkit | 1/1 | 0 | — | — |
| `line14.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line14.row` | pdfkit | 1/1 | 0 | — | — |
| `line15.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line15.row` | pdfkit | 1/1 | 0 | — | — |
| `line16.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line16.row` | pdfkit | 1/1 | 0 | — | — |
| `line17.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line17.row` | pdfkit | 1/1 | 0 | — | — |
| `line18.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line18.row` | pdfkit | 1/1 | 0 | — | — |
| `line19.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line19.row` | pdfkit | 1/1 | 0 | — | — |
| `line2.row` | pdfium | 1/6 | 5 | `mangled`×1, `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line2.row` | pdfkit | 6/6 | 0 | — | — |
| `line20.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line20.row` | pdfkit | 1/1 | 0 | — | — |
| `line21.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line21.row` | pdfkit | 1/1 | 0 | — | — |
| `line22.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line22.row` | pdfkit | 1/1 | 0 | — | — |
| `line23.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line23.row` | pdfkit | 1/1 | 0 | — | — |
| `line24.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line24.row` | pdfkit | 1/1 | 0 | — | — |
| `line25.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line25.row` | pdfkit | 1/1 | 0 | — | — |
| `line26.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line26.row` | pdfkit | 1/1 | 0 | — | — |
| `line27.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line27.row` | pdfkit | 1/1 | 0 | — | — |
| `line28.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line28.row` | pdfkit | 1/1 | 0 | — | — |
| `line29.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line29.row` | pdfkit | 1/1 | 0 | — | — |
| `line3.row` | pdfium | 0/5 | 5 | `mangled`×1, `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line3.row` | pdfkit | 5/5 | 0 | — | — |
| `line30.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line30.row` | pdfkit | 1/1 | 0 | — | — |
| `line31.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line31.row` | pdfkit | 1/1 | 0 | — | — |
| `line32.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line32.row` | pdfkit | 1/1 | 0 | — | — |
| `line33.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line33.row` | pdfkit | 1/1 | 0 | — | — |
| `line34.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line34.row` | pdfkit | 1/1 | 0 | — | — |
| `line35.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line35.row` | pdfkit | 1/1 | 0 | — | — |
| `line36.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line36.row` | pdfkit | 1/1 | 0 | — | — |
| `line37.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line37.row` | pdfkit | 1/1 | 0 | — | — |
| `line38.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line38.row` | pdfkit | 1/1 | 0 | — | — |
| `line39.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line39.row` | pdfkit | 1/1 | 0 | — | — |
| `line4.row` | pdfium | 0/5 | 5 | `mangled`×1, `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line4.row` | pdfkit | 5/5 | 0 | — | — |
| `line40.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line40.row` | pdfkit | 1/1 | 0 | — | — |
| `line41.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line41.row` | pdfkit | 1/1 | 0 | — | — |
| `line42.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line42.row` | pdfkit | 1/1 | 0 | — | — |
| `line43.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line43.row` | pdfkit | 1/1 | 0 | — | — |
| `line44.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line44.row` | pdfkit | 1/1 | 0 | — | — |
| `line45.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line45.row` | pdfkit | 1/1 | 0 | — | — |
| `line46.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line46.row` | pdfkit | 1/1 | 0 | — | — |
| `line47.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line47.row` | pdfkit | 1/1 | 0 | — | — |
| `line48.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line48.row` | pdfkit | 1/1 | 0 | — | — |
| `line49.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line49.row` | pdfkit | 1/1 | 0 | — | — |
| `line5.row` | pdfium | 0/5 | 5 | `mangled`×1, `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line5.row` | pdfkit | 5/5 | 0 | — | — |
| `line50.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line50.row` | pdfkit | 1/1 | 0 | — | — |
| `line51.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line51.row` | pdfkit | 1/1 | 0 | — | — |
| `line52.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line52.row` | pdfkit | 1/1 | 0 | — | — |
| `line53.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line53.row` | pdfkit | 1/1 | 0 | — | — |
| `line54.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line54.row` | pdfkit | 1/1 | 0 | — | — |
| `line55.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line55.row` | pdfkit | 1/1 | 0 | — | — |
| `line56.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line56.row` | pdfkit | 1/1 | 0 | — | — |
| `line57.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line57.row` | pdfkit | 1/1 | 0 | — | — |
| `line58.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line58.row` | pdfkit | 1/1 | 0 | — | — |
| `line59.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line59.row` | pdfkit | 1/1 | 0 | — | — |
| `line6.row` | pdfium | 0/5 | 5 | `missing`×5 | `mangled` (corpus), `missing` (corpus) |
| `line6.row` | pdfkit | 5/5 | 0 | — | — |
| `line60.row` | pdfium | 0/1 | 1 | `missing`×1 | `mangled` (corpus), `missing` (corpus) |
| `line60.row` | pdfkit | 1/1 | 0 | — | — |
| `line7.row` | pdfium | 0/4 | 4 | `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line7.row` | pdfkit | 4/4 | 0 | — | — |
| `line8.row` | pdfium | 0/4 | 4 | `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line8.row` | pdfkit | 4/4 | 0 | — | — |
| `line9.row` | pdfium | 0/4 | 4 | `missing`×4 | `mangled` (corpus), `missing` (corpus) |
| `line9.row` | pdfkit | 4/4 | 0 | — | — |
| `note.reason` | pdfium | 0/10 | 10 | `reordered`×10 | `reordered` (corpus) |
| `note.reason` | pdfkit | 5/10 | 5 | `reordered`×5 | `reordered` (corpus) |
| `note.type` | pdfium | 10/10 | 0 | — | — |
| `note.type` | pdfkit | 10/10 | 0 | — | — |
| `seller.address.building` | pdfium | 0/25 | 25 | `reordered`×25 | `reordered` (corpus) |
| `seller.address.building` | pdfkit | 25/25 | 0 | — | — |
| `seller.address.city` | pdfium | 0/25 | 25 | `reordered`×25 | `reordered` (corpus) |
| `seller.address.city` | pdfkit | 25/25 | 0 | — | — |
| `seller.address.country` | pdfium | 0/25 | 25 | `reordered`×25 | `reordered` (corpus) |
| `seller.address.country` | pdfkit | 25/25 | 0 | — | — |
| `seller.address.district` | pdfium | 0/25 | 25 | `reordered`×25 | `reordered` (corpus) |
| `seller.address.district` | pdfkit | 25/25 | 0 | — | — |
| `seller.address.postal` | pdfium | 0/25 | 25 | `reordered`×25 | `reordered` (corpus) |
| `seller.address.postal` | pdfkit | 25/25 | 0 | — | — |
| `seller.address.street` | pdfium | 0/25 | 25 | `reordered`×25 | `reordered` (corpus) |
| `seller.address.street` | pdfkit | 25/25 | 0 | — | — |
| `seller.identifier` | pdfium | 24/25 | 1 | `reordered`×1 | `reordered` (corpus) |
| `seller.identifier` | pdfkit | 25/25 | 0 | — | — |
| `seller.name` | pdfium | 0/25 | 25 | `reordered`×25 | `reordered` (corpus) |
| `seller.name` | pdfkit | 25/25 | 0 | — | — |
| `seller.vat` | pdfium | 25/25 | 0 | — | — |
| `seller.vat` | pdfkit | 25/25 | 0 | — | — |
| `totals.payable` | pdfium | 25/25 | 0 | — | — |
| `totals.payable` | pdfkit | 25/25 | 0 | — | — |
### حدود معلنة — حقلًا بحقل

`pdf_gold/invoice/copy_limits.py` هو عقد النسخ: كل (حقل، قارئ، صنف) مقيس، ومعه **نطاقه**:

- `scope: corpus` — البوابة F-G6 تراه في كل بناء، فيُعاد قياسه: إن شُفي الإعلان فشلت البوابة (إعلان
  متقادم يخفي العيب القادم)، وإن ظهر فشل غير معلن فشلت.
- `scope: samples` — قِيس على عيّنات الهيئة وحدها (٦ بعد F3a: فاتورتان وأربعة إشعارات)، والبوابة لا
  ترى تلك العيّنات، فتقول ذلك في `scope` بدل أن تدّعي فحصًا لم يقع. وأمرُها المعلن:
  `python3 scripts/invoice_verapdf.py --samples <sdk>/Data/Samples` و`scripts/invoice_text_measure.py`.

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

الشهادة تطبع الإعلانات في `limitations_applied`: **١٧ سطر إعلان + ٦ ثابتة = ٢٣** لفاتورة معرّفها عربي،
و**١٧ + ٦ = ٢٣** لمعرّفها لاتيني (والأمر: `python3 scripts/invoice_copy_table.py --declarations`) — الحدّ يُطبع حيث يفشل القياس لا حيث يشتهيه النصّ. (فاتورة `schemeID=700` تجمع ١٨ لأن تسمية
المعرّف نفسها تحمل قوسين ينقلبان.) ومنها ستة أسطر جديدة لعنوان المشتري في PDFium، وستة أسطر **حُذفت**
لأن PDFKit شُفي — إعلانًا لا يُبقى على قارئ يقرأ صحيحًا، والبوابة ترفض إعلانًا متقادمًا بمقارنته
**بالقياس المودَع** نفسه (`docs/invoice/f3c/after.json`) لا بقارئ لا تستطيع تشغيله.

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

**البوابات المقيسة على هذا الفرع:** `test_invoice_gates.py` **٢٧١/٢٧١ PASS** (الرقم يطبعه الأمر نفسه) — وفيه **٧ فحوص انتحال** (SELFTEST) و**١٣ فحصًا** لكتلة العنوان، منها **٨ طفرات مسمّاة** تطبعها الحزمة بسطر `BLOCK MUTATIONS — 8` (فلا هي ولا عدّها يدويّ)،
ولقاعدة الذيل **٢٦ فحصًا** وحدات (أرقام · حرف عربي قوي · فجوة الكرتين · تمرير ثانٍ · مقطعين عربية/لاتينية · العلامات ليست
سياقًا · الحافة لا الترتيب · ١٫٤/١٫٦pt · الصفّ العريض) — والأعداد يطبعها `grep -c '^PASS F-G6 block'`
و`grep -c '^PASS F-G6 tail rule'` على سجل الحزمة ·
F-G10 على SDK الهيئة `GLOBAL VALIDATION RESULT = PASSED` ×٦ (`Standard_Invoice` · `Simplified_Invoice` ·
`Standard_Credit_Note` · `Standard_Debit_Note` · `Simplified_Credit_Note` · `Simplified_Debit_Note`؛ الأمر
في §f3a) · veraPDF `3b` و`ua1` = ٠ قاعدة فاشلة على **٢٥ مستندًا** (١٩ مدوّنة + ٦ عيّنات،
`python3 scripts/invoice_verapdf.py --samples …`) · البكسل 150dpi **٢٩/٣٠ SAME + ١ MOVED معلن**
(عيّنة الهيئة `Self-billing invoice` وحدها: عنوان «فاتورة ذاتية ضريبية» يفرضه DD صف 10؛ ١٥ فاتورة 388 رسمية
+ ستّ حالات مدوّنة + المستندات الأربعة الكبيرة — guide ١٢ · report ١٧ · report-print ١٧ · najd ١١ صفحة)
بأمرين: `python3 scripts/invoice_build_tree.py <tree> <out>` ثم
`render_sha.py --same-tree …/final …/final --expect-moved "official-Self-billing invoice.pdf"` · `test_fix_text_layer_parity`
PASS (الطبقة هي القديمة بايتًا ببايت على الأربعة).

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

**سبب صنف `line*.row`**: بعد ترميم المسافات صار الصفّ يعود **مقلوبًا** (عدد مقاطع R يغلب فيُقلب كامل قائمة
المقاطع، `fx_bidi.cpp:102-106`)، والصفّ المقلوب لا تُبلَّطه نافذة رموز — فيسمّيه المصنّف `missing` بدل
`mangled`. المستندان المرجعيان (صفّ أقصر) يُنسخان مطابقين. الشكل لم يتغيّر؛ الصنف هو ما تغيّر.

**حدّ التصميم الذي بقي**: ترتيب السطر المختلط لكروم (2+ مقطع R و2+ L) مُغلق بقرار، وحدّ PDFium معلن؛ هذا
الفرع لا يعيد فتحه.

### F3a — الإشعارات: ماذا تطبع، وما لا يُنسخ بالضبط

**ما تطبعه الصفحة زيادةً على الفاتورة** (كلّه من الـData Dictionary، لا من التصميم):

| العنصر | 381 قياسي | 381 مبسّط | 383 قياسي | 383 مبسّط |
|---|---|---|---|---|
| العنوان (`BT-3`، صف 9: النوع لا الرمز) | إشعار دائن للفاتورة الضريبية | إشعار دائن للفاتورة الضريبية المبسطة | إشعار مدين للفاتورة الضريبية | إشعار مدين للفاتورة الضريبية المبسطة |
| ترويسة القسم | بيانات الإشعار | بيانات الإشعار | بيانات الإشعار | بيانات الإشعار |
| وصف الرقم | رقم الإشعار | رقم الإشعار | رقم الإشعار | رقم الإشعار |
| نوع المستند | إشعار دائن قياسي | إشعار دائن مبسط | إشعار مدين قياسي | إشعار مدين مبسط |
| `BT-25` (صف 15) | رقم الفاتورة المرجعية | مثلها | مثلها | مثلها |
| `KSA-10` (صف 48) | سبب إصدار الإشعار | مثلها | مثلها | مثلها |

النصوص كلها في `format.document_title` وحدها — خرائطها الأساس `DOCUMENT_TITLE` (الستّ) و`PREPAYMENT_TITLE`
(`386`) وعلم الذاتية: القالب وجدول التوقّعات والبوابة **وعنوان المستند في الـXMP** (`format.xmp_title`)
تقرؤها من هناك، فتعديل عنوان يمشي على كل ما يجب أن يتّفق.
**و388 العادية (`B=0`) استثناء مكتوب**: عنوانها وعنوان الـXMP يبقيان السلسلة التي كتبها `main`
(`فاتورة ضريبية` + الوضع + الرقم، بلا «مبسطة») لأن قيد F3a أن ميتاداتا 388 لا تتحرك — وقد قيست بايتًا
ببايت (8/8) وبالفحص `document_title`/`xmp_title` في `test_invoice_parse`. **F3c** يضيف نوعين:
`386` يقرأ `PREPAYMENT_TITLE`، وعلم `B=1` يوسم القياسية `فاتورة ذاتية ضريبية`؛ والتركيب `386+B=1`
`فاتورة ذاتية ضريبية للدفعة المقدمة` (مرجّح: لا عيّنة مطبوعة، وSDK الهيئة يقبل التركيب `PASSED`).

**الإلزام** يُشتقّ من أعمدة الحالة الست في الـData Dictionary (`O,P,Q,R,S,T`)، لا من شرط في `parse.py`:
`BT-25` و`KSA-10` حالتُهما `NA` في `O`/`R` و`M` في `P/Q/S/T`، فالجدول يطلبهما من الإشعار ولا يطلبهما
من الفاتورة. والاختبار يقارن الستّ كلها بالدبّوس، ويُثبت أن الفرق بين الإشعار والفاتورة هذان الصفّان وحدهما.

**صفحات الإشعار**: لا سعة مقيسة له بعد F3b — الإشعار الطويل (`> 7` بنود) يُرقَّم ويُكمَل مثل الفاتورة،
و`standard-credit-note-multipage` (10 بنود، صفحتان) هو الحالة التي تُثبته في المدوّنة والبوابة F-G11.
`render.build` لم يعد يرفض عدد بنود، فالرقم المقيس لم يبق له حاكم.

**حدّان جديدان، مقيسان لا مخمّنان** (`copy_limits.DECLARED_LIMITS`، والصنف باسمه):

| الحقل | القارئ | الحالة | لماذا |
|---|---|---|---|
| `billing.reference` | PDFium | `reordered` (المدوّنة) · `reversed-groups` (العيّنات) | المرجع يُطبع معزولًا LTR كرقم الفاتورة، فيرث أصنافه نفسها؛ PDFKit ينسخه **9/9** |
| `note.reason` | PDFium | `reordered` (9/9) | نصّ حرّ ثنائي اللغة: المحرّك يقلب نصفيه |
| `note.reason` | PDFKit | `reordered` — بشرط `latin-led-reason` | ينسخه بالضبط حين يبدأ السبب بعربي (الأربعة المؤلَّفة)، ويقلب نصفيه حين يبدأ بمقطع لاتيني (عيّنات الهيئة الأربع و`standard-credit-note-latin`) |
| `line*.row` | PDFKit | `mangled` — بشرط `latin-led-line` | اسم بند يبدأ بمقطع لاتيني (`Pencil | قلم`) يُعاد مشوّهًا؛ مقيس حيًّا على `standard-credit-note-latin` بـ`scope: corpus` |

**لماذا لا علامة اتجاه في القالب.** جُرِّبت ثلاث صور لعلامة `RLM` داخل السبب، ثم — بعد مراجعة الجولة
الثانية — **أُزيلت من القالب كلّه**: زرع `\u200f` داخل `<bdi dir="auto">` حرّك HTML وبكسل فواتير `388`
الرسمية (أسماء بنود لاتينية-البداية مثل `Laptop | حاسوب محمول`) وقلب `Pencil | قلم` بصريًّا في الإشعار،
فصار `html._plain` جسم `b35a799` نفسه: `<bdi dir="auto">{esc(v)}</bdi>`، وأي علامة يحتاجها قارئ مكانها
طبقة النصّ في `fix_text_layer.py` — والبكسل **٢٩/٣٠ SAME + ١ MOVED معلن** (عنوان عيّنة الفوترة الذاتية وحده؛
٢٥ مستندًا + ٥ إشعارات؛ أمرُه: `invoice_build_tree.py` ثم `render_sha.py --same-tree … --expect-moved …`). **والحدّان الباقيان مُعلنان ومُقاسان، لا مرويّان:**
`line*.row`/PDFKit (`mangled`، `latin-led-line`) و`note.reason`/PDFKit (`reordered`، `latin-led-reason`)،
كلاهما **`scope: corpus`** لأن `standard-credit-note-latin` — إشعارٌ مؤلَّف بسبب واسم بند يبدآن لاتينيًا —
يُبنى ويُقاس في كل تشغيل، فلا حدّ معلَّق على عيّنة لا يراها البوابة. والقياس المنشور: PDFKit **751/761**
على ٢٥ مستندًا، والعشر غير المطابقة هي بالضبط الحالتان × خمسة إشعارات. ولم يُتّخذ «الطول» شرطًا قط،
وأُخذ الشكل: أول محرف قويّ.

### F3c — `386` والفوترة الذاتية: ما يقبله SDK، وما يبقى مرفوضًا

**الحقيقة قبل الرأي (مقيسة على SDK الهيئة R3.4.8):**

| السؤال | الأمر | الناتج |
|---|---|---|
| هل يقبل SDK الرمز `389`؟ | `-invoice` على `Standard_Invoice.xml` بعد `388→389` ثم `-validate` | **لا**: `BR-KSA-05` ثم `GLOBAL VALIDATION RESULT = FAILED`؛ وقائمة Schematron تقرأ `388 383 381 386` |
| هل يقبل `386`؟ | نفسه بعد `388→386` | **نعم**: `GLOBAL VALIDATION RESULT = PASSED`؛ والوضع المبسّط منصوص في §11.2.1 (لا PASSED مسبر — انظر الحدّ أدناه) |
| كيف تُمثَّل الفوترة الذاتية؟ | عيّنة الهيئة `Self-billing invoice.xml` | `388` + `name="0100001"` — أي `KSA-2` الخانة السابعة `B=1` (وليست `S=1`: تلك للملخّص) |

**إعادة إنتاج F-G10 على الحالتين (حرفيًا؛ `--payload` يقيس المحمول من `/AF`، لا ملفًا جانبيًا):**

```bash
SDK=~/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8
# (1) 386: نسخة من عيّنة الهيئة في /tmp — لا ملف مستودع
.venv/bin/python - <<'PY'
from pdf_gold.invoice.render import build
src = f"{__import__('os').path.expanduser('~')}/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples/Standard/Invoice/Standard_Invoice.xml"
data = open(src, "rb").read().replace(b">388</cbc:InvoiceTypeCode>", b">386</cbc:InvoiceTypeCode>", 1)
build(data, "/tmp/std386.pdf")
PY
python3 scripts/invoice_sdk_gate.py --payload /tmp/std386.pdf --sdk "$SDK"
# ⇒ F-G10 payload: PASS — GLOBAL VALIDATION RESULT = PASSED

# (2) عيّنة الفوترة الذاتية كما هي
.venv/bin/python - <<'PY'
from pdf_gold.invoice.render import build
src = f"{__import__('os').path.expanduser('~')}/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples/Standard/Invoice/Self-billing invoice.xml"
build(open(src, "rb").read(), "/tmp/self-billing.pdf")
PY
python3 scripts/invoice_sdk_gate.py --payload /tmp/self-billing.pdf --sdk "$SDK"
# ⇒ F-G10 payload: PASS — GLOBAL VALIDATION RESULT = PASSED

# (3) 389: الرفض نفسه، على XML مباشرة
sed 's/>388</>389</' "$SDK/Data/Samples/Standard/Invoice/Standard_Invoice.xml" > /tmp/std389.xml
JAVA_HOME=$(/usr/libexec/java_home -v 11) FATOORA_HOME="$SDK" \
  SDK_CONFIG="$SDK/Configuration/config.local.json" \
  "$JAVA_HOME/bin/java" -jar "$SDK/Apps/zatca-einvoicing-sdk-238-R3.4.8.jar" -invoice /tmp/std389.xml -validate
# ⇒ CODE : BR-KSA-05 … GLOBAL VALIDATION RESULT = FAILED
```

> حدّ مُعلن: `386` **المبسّط** مدعوم بنصّ §11.2.1 (صفّ `Prepayment Simplified Tax Invoice`) وبني ومرّ
> `3b/ua1`؛ أما تمريره على SDK فمحجوب في المسبر لأن **تغيير النوع في نسخة العيّنة يكسر التوقيع/الهاش**
> (`hashedXml`/`signatureValue`)، وهو عيب المسبر لا رفض BR-KSA-05. لا ندّعي PASSED لـ386 المبسّط.

**ما تغيّر:** `parse.KIND_BY_TYPE_CODE` يضيف `386` (قالب الفاتورة وحقولها بلا تغيير)، والعنوان/الـXMP يقرآن
`format.document_title` و`xmp_title` الجديدتين. **لا profile سابع، ولا جدول حقول ثانٍ، ولا مسّ لقالب أو CSS.**
العناوين: `386` → `فاتورة الدفعة المقدمة` / `فاتورة الدفعة المقدمة المبسطة`؛ والذاتية (قياسية فقط) →
`فاتورة ذاتية ضريبية` (نصّ PDF الهيئة)؛ والتركيب `386+B=1` → `فاتورة ذاتية ضريبية للدفعة المقدمة` (**مرجّح**).
وصف الـXMP الإنجليزي يقرأ النوع نفسه (`prepayment tax invoice` / `self-billed tax invoice`)، والشهادة تطبع
`document_type` و`self_billed` **مشتقّين من `_invoice_model`** لا من `facts`. **وصفّ `نوع الفاتورة`** في جدول
البيانات يطبع **الوضع** (`قياسية`/`مبسطة`) لـ`386` والذاتية، لا النوع — النوع في العنوان (DD صف 9)؛
و`test_invoice_corpus` يثبت ذلك للحالات الثلاث صراحةً.

**البوابات:** `test_invoice_gates.py` **271/271 PASS** — من ٢٥٤ إلى ٢٧١:
خمسة عشر لـF3c الأصلية (+٦ veraPDF للحالات الثلاث × نكهتين، +٣ عدّ صفحات، +٣ عناوين XMP، +١ تمايز
العناوين، +٢ طفرتا العنوان)، واثنان لجولة المراجعة (+١ الشهادة تقرأ الهوية من XML، +١ XMP المبسّط)؛
وسطر واحد أُعيدت تسميته (عدّ خلايا العنوان ١٩٢→٢٢٨). وصفّ `نوع الفاتورة` يُقاس على الصفحة عبر
`expected`/`sweep` (لا عبر عدّاد البوابة). الختم `be3d13db5fd8` (المراجعة الثانية)، وقبله `fc03d78701a0`
(المراجعة الأولى)، ثم `577ec2b499db` (F3c)، وأساس F3c `dfd1ae934ec1`.

**البكسل — تغيير واحد معلن:** DD صف 10 يفرض وسم العنوان، فصفحة عيّنة الهيئة `Self-billing invoice` وحدها
تتحرك: `29/30 SAME + 1 MOVED`، والأمر يعلنها صراحةً:
`render_sha.py --same-tree … --expect-moved "official-Self-billing invoice.pdf"` — وأي حركة أخرى (أو إعلان
لم يتحرك) تُفشل الأمر. هذا بديل صادق عن «30/30»: الرقم كان سيبقى فقط بإخفاء عيب DD.

**القياس المنشور:** `python3 scripts/invoice_text_measure.py --samples <sdk>/Data/Samples --json >
docs/invoice/f3c/after.json` (25 مستندًا: 19 مدوّنة + 6 عيّنات)، والأعداد في القسم أعلاه تُقرأ من الملف
بالأمر `invoice_copy_table.py --counts docs/invoice/f3c/after.json` و`--declared docs/invoice/f3c/after.json`، لا تُنسخ يدويًا.

**تحديث P3 (٨ ديسمبر ٢٠٢٦):** البوابة الآن **`278/278 PASS`** بختم `3a0b88aefda5` — سبعة فحوص لعقد الأثر
المغلق على **مستويين** `BuildFacts` + `AttachmentFacts` (مفتاح ناقص · مفتاح زائد · `dict` مفتوح · `dict`
مكان `AttachmentFacts` · مفتاح زائد في `AttachmentFacts` · الشهادة تنشر المفاتيح الخمسة المعلنة فقط)،
وفحص سابع: **محلّل يكذب في `type_code`** يُسقط ضابط الهوية. ومفاتيح الهوية تُقارَن بإعلان `InvoiceIdentity`
نفسه لا بقائمة منسوخة، والقيم الأربع (`kind`, `type_code`, `document_type`, `self_billed`) **شهود
حرفيون** معروفون من خارج المحلّل، كي لا يحرّك خطأٌ في `format` أو في `parse` طرفَي المقارنة معًا. **الختم
`be3d13db5fd8` مع `271` يبقى سجلّ F3c كما دُمج**، والوسيط `64303e67fac5` مع `274` كان خطوة هذه الجولة قبل
إغلاق ملاحظتي المراجعة، لا يُعاد كتابته. وأُضيف
ختم طبقة نص فاتورة ذيل واحدة (P-1): `docs/invoice/layer-seal.json` على **`standard-no-crn.xml`**
(`sha256:1f569fd9…`؛ أُعيد تثبيته على `5fce361e…` بعد C1 في ١٠ ديسمبر)، والفحص يطبع `tail_marks:4` من إحصاء الكاتب نفسه (لا نسخًا في تعليق). الحالة
المُختارة ليست أول فاتورة ذات ذيل: نقل مرحلة الذيل إلى ما بعد تخصيص `ins` **يحرّك الطبقة هنا وحدها**
(`1f569fd9…` → `54ea7e88…`) بين ١٩ مستندًا مقبولًا — في `standard-clear` وغيره العلامتان في خطّين مختلفين
أو على النص نفسه فلا يظهر الترتيب. لذلك طفرة الختم هي **نقل الذيل بعد `ins`** لا عكس زيارة `ins`؛ وختمٌ لا
تُحرّكه طفرته لا يحرس شيئًا (`scripts/test_invoice_layer_seal.py`). C1 حرّك الطبقة إلى `5fce361e…`
(نسخة glyph بعرض `hmtx`، بلا `U+2060`)، والكاتب الثاني لا يضيف شيئًا ولا يحرّكها، وطفرة نقل الذيل بعد `ins`
ما زالت تحرّكها — فالختم يحرسه.`

**تحديث (١٠ ديسمبر ٢٠٢٦):** ختمان في يوم واحد. `073a31c68998` = إصلاح عطب البناء-لكل-نداء في قارئ الصفحة
نفسه (get-then-insert داخل البوابة). ثم `aedd5abe9896` = إزالة تلك النسخة الخاصة وأخذ القارئ الكاش الواحد
`fix_text_layer.FontStates` الذي يستعمله `process()` — تغيّر الجسم وحده، والأسماء ٢٧٨ كما هي، والجولة
`278/278 PASS`. `3a0b88aefda5` يبقى سجلّ ٨ ديسمبر.

## ما لم يُثبت

1. **`PDFKit 15.8.2` (الـCI على `macos-15`) على مستند متعدد الصفحات** لم يُقَس محليًا: كل أرقام F3b
   أعلاه على `PDFKit 27.2.1`. يغلقه تشغيل الـCI الفعلي على الـPR؛ وصفحات البوابة F-G11 مكتوبة بـ`squash`
   (إسقاط كل المسافات) حتى لا يُسقطها عيب المسافات الداخلية في ذلك القارئ.
2. **PDFKit يُقاس حيًّا في البوابة** على الحالات التسع عشرة المقبولة المبنية في كل تشغيل (وظيفة البناء في CI
   على `macos-15` و`pyobjc-framework-Quartz` مثبَّت)؛ و`docs/invoice/f3c/after.json` لقطة منشورة للجدول،
   لا دليل البوابة. **وحدّان** لـPDFKit معلنان، وكلاهما `scope: corpus` لأن الحالة المؤلَّفة تُبنى في كل
   تشغيل: `note.reason` (`reordered`، `latin-led-reason`) و`line*.row` (`mangled`، `latin-led-line`).
   وعلى `PDFKit < 27` يفحص القياس الحيّ **ترتيب الذيلين وعلامتَيهما**، والصفوف التي لا يستطيعها ذلك القارئ
   (مسافات داخل العربية، وكتلة عنوان ملتفّة) تُعفى **باسم سببها** ويُطبع عددها، ويُرفض الإعلان المتقادم
   بمقارنته بالقائمة نفسها.
3. **أصناف ظهرت على عيّنات الهيئة وحدها** (`invoice.id` → `reversed-groups`، و`billing.reference` →
   `reversed-groups` على الإشعارات الأربع) — البوابة لا ترى تلك
   العيّنات، وهي معلنة بـ`scope: samples` وبمسندها فلا تُخفي مستندًا. **وصفّ البند** (`line*.row`) على
   الإشعارات الرسمية الأربعة يأتي `missing` كذلك، وهو داخل الإعلان نفسه (`bilingual-line`، `scope: corpus`)
   لأن الشرط يشمله؛ فاتورتا العيّنتين تُنسخان بالضبط، ولذلك بقي الإعلان واحدًا لا اثنين. وأجزاء العنوان كانت صنفًا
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
12. **صياغة عناوين الإشعارات الأربعة** هي اصطلاح المنتج (تكليف المالك §أ)، ومبنيّتها الرسمية هي حكم
    الصفّ 9 في الـData Dictionary (النوع لا الرمز يُطبع في العنوان) والمادة ٥٤ من لائحة ضريبة القيمة المضافة
    (الإشارة الواضحة إلى الفاتورة السابقة) — **ولا نصّ رسمي** يقتبس هذه الصياغة بعينها، فالبند مفتوح:
    يُغلق بوثيقة هيئة تسمّي عنوان الإشعار بحرفه.
13. **جذر `<CreditNote>`**: مرفوض `XML_NOT_UBL` لأن عيّنات الهيئة الأربع جذرها `<Invoice>`. هل تقبل
    الهيئة جذر `<CreditNote>` في الإنتاج (UBL يقول `CreditNote` لـ381)؟ **مجهول** — لم تُختبر بوابة
    التخليص على مستند بهذا الجذر. القرار الحالي: نطابق ما تُصدره عيّنات الهيئة نفسها.
14. **`KSA-10` متعدّد (`0..*`)**: النموذج والقالب يحملان كل سبب مفصولًا بـ`؛`، لكن **لا عيّنة تحمل أكثر
    من سبب واحد** — فصيغة التعدّد **مرجّحة** لا مُثبتة، ومكانها `fields.md` البند ٤.
15. **`conformance ratchet` لا يُثبت HELD على هذا الجهاز**، ولسببين سابقين للتغيير ولا علاقة لهما به:
    `pdfjs` بلا أرضيات في `conformance/ratchet.json` أصلًا، وpoppler المثبّت هنا 26.07.0 بينما الأرضيات
    لـ26.11.0 (والـCI يثبّت 26.11.0 من conda-forge: `POPPLER_VERSION` في `build-pdf.yml`). القرّاء
    الأربعة الذين لهم أرضيات طُوبِقوا على ٦٦ حالة لكل منهم. **القرار للمالك**: `ratchet accept --from`
    نقلُ أرضيات إلى إصدار آخر — لا يُنفَّذ منّي.
    **قرار المالك (2026-12-10):** نقل أرضيات
    poppler إلى 26.12.0 نُفِّذ في PR مستقل بعد قياسها على البناء المثبّت؛ وأي قارئ آخر يحتاج قرارًا مماثلًا.
16. **عنوان `386` المطبوع**: لا عيّنة PDF رسمية لـ`386` تُقتبس عنوانها؛ الصياغة
    `فاتورة الدفعة المقدمة` / `... المبسطة` مبنية على مصطلح الإرشادات التفصيلية العربية ونوع
    `Prepayment Invoice` في §11.2.1 — **قرار المالك D2 (خيار A)**. يُغلق بعيّنة PDF رسمية لـ`386`.
17. **عنوان `386` + `B=1`** (`فاتورة ذاتية ضريبية للدفعة المقدمة`): **مرجّح** — تركيب من عبارتين
    معتمدتين، وSDK الهيئة يقبل التركيب (`PASSED`) لكن لا عيّنة مطبوعة تحمله. يُغلق بعيّنة رسمية أو بقرار
    مالك مخالف (D3 خيار A اعتُمد).
18. **المبسّطة + `B=1`** ممنوعة بـ`BR-KSA-31`، ولا وسم ذاتية لها (DD صف 10 خانة `W` = `Not Required`).
    **لا نرفضها محليًا**: التحقق الكامل عمل SDK الهيئة (F-G10)، وإضافة رفض محلي خارجة عن نطاق F3c. يُغلق
    بفحص F-G10 على مستند حقيقي، أو بقرار مالك بإضافة رفض.
19. **البكسل**: بعد وسم الفوترة الذاتية صار القياس **`29/30 SAME + 1 MOVED معلن** — العيّنة الرسمية
    `official-Self-billing invoice.pdf` وحدها، لأن DD صف 10 يفرض العنوان «فاتورة ذاتية ضريبية» وعيّنة
    الهيئة نفسها تحمله. الأمر: `render_sha.py --same-tree … --expect-moved "official-Self-billing invoice.pdf"`.
    يُغلق بإعادة القياس إن تغيّرت مجموعة الـ30 أو عاد الوسم.
