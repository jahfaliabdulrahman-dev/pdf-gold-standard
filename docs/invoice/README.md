# F1 — فاتورة عربية من XML الزكاة

**المرحلة أ: العقد والمدوّنة والرفض. لا رسم في هذه المرحلة.**

## ما يوجد الآن

| الملف | الدور |
|---|---|
| `pdf_gold/invoice/parse.py` | `parse_invoice(bytes) -> Invoice`، والرفض بالأكواد الستة |
| `pdf_gold/invoice/model.py` | النموذج: **سلاسل نصية فقط**، لا `float` ولا `Decimal` |
| `pdf_gold/invoice/fields.py` | جدول الحقول وبصمة مصدره من Data Dictionary الهيئة |
| `pdf_gold/invoice/errors.py` | `RejectionCode` و`InvoiceRejected` (يحمل كل XPath مخالف في نداء واحد) |
| `docs/invoice/fields.md` | الجدول البشري — **مولَّد** من `fields.py` |
| `docs/invoice/dd_pin.json` | خلايا المصدر المثبَّتة (49 صفًّا) — تُفحص في كل بيئة |
| `conformance/corpus/invoices/` | ٨ حالات authored، مولَّدة بـ`scripts/invoice_corpus_build.py` |

`render_invoice` — العقد العام في §١ من التكليف — **غير موجود عمدًا**: يُضاف مع نصف الرسم في ب.
تصدير دالة بلا تنفيذ وعدٌ لا يوفّيه صاحب الحزمة.

## أوامر الرفض

| الكود | الشرط |
|---|---|
| `XML_UNSAFE` | إعلان DTD أو مجموعة كيانات، **أيًّا كان ترميز المستند** |
| `XML_NOT_UBL` | غير سليم نحويًا · جذره ليس `Invoice-2` · `@name` ليس `NNPNESB` |
| `TYPE_UNSUPPORTED_V1` | `InvoiceTypeCode` ≠ `388` (٣٨١ و٣٨٣ مؤجّلة إلى F2 بالاسم) |
| `STANDARD_NOT_CLEARED` | فاتورة قياسية بلا بنية تخليص: توقيع UBL **أو** مرجع QR |
| `FIELD_MISSING` | حقل يطبعه القالب غائب أو فارغ — الرسالة تحمل كل الـXPaths |
| `TOO_LONG_V1` | **غير منفّذ في أ**؛ الحدّ `N` يُقاس في ب |

**الترتيب جزء من العقد:** أمان ← هوية ← نطاق ← شرط قانوني ← اكتمال. مستند بعيبين يُبلّغ الأعلى، ويثبته اختبار.

**الختم:** نتحقق من **وجود** البنية فقط. صحّتها التشفيرية عمل SDK الهيئة (البوابة F-G10)، لا عملنا.

## قياس العيّنات الرسمية

الـ19 عيّنة في `~/.cache/zatca-sdk/…/Data/Samples` (خارج المستودع، بالـsha256):

```
samples=19  accepted=15  rejected=4 (TYPE_UNSUPPORTED_V1=4)
DEFECTS of an official sample by any other code: 0
```

الشرط أُعلن **قبل** التشغيل: ١٥ مقبولة و٤ مرفوضة بالنطاق. أول تشغيل رفض الخمسة عشر كلها —
لأن بادئة `cac:InvoiceLine/` كانت تُطبَّق مرتين — فسقط الشرط كما صُمم ليُسقطه.

## المدوّنة

| # | الملف | المتوقّع | ما يُثبته |
|---|---|---|---|
| ١ | `standard-clear.xml` | مقبولة · standard | الأساس |
| ٢ | `simplified.xml` | مقبولة · simplified | الوضع الثاني |
| ٣أ | `standard-doc-allowance.xml` | مقبولة · خصم `100.00` | الخصم **موجب** (`ChargeIndicator=false`) كما تفرض BR-KSA-F-04 |
| ٣ب | `standard-rounding.xml` | مقبولة · `-0.01` | القيمة السالبة الوحيدة في عيّنات الهيئة |
| ٤ | `standard-no-crn.xml` | مقبولة | البائع معرَّف بـ`schemeID="700"` لا CRN (BR-KSA-08 يسمح ستة) |
| ٥ | `standard-latin-id.xml` | مقبولة | رقم فاتورة `INV-…` — حدّ PDFium يُقاس في ب |
| ٦ | `standard-unsigned.xml` | `STANDARD_NOT_CLEARED` | لا ختم |
| ٧ | `xxe.xml` | `XML_UNSAFE` | DTD وكيان خارجي **بلا أي طلب شبكة** |

البائع الوهمي معلن في كل ملف: `شركة اختبار`، ورقم ضريبي بصيغة BR-KSA-40 غير حقيقي، و`TEST — NOT A TAX INVOICE`.

## قياسات قادت التصميم (لا تُعاد من الذاكرة)

- **`cac:TaxTotal/cbc:TaxAmount` يطابق عقدتين في الـ19 كلها.** الفصل بـ`TaxSubtotal`
  (BR-KSA-EN16931-08/09): على عيّنة USD القراءة الساذجة تعطي **1068.75 SAR** بدل **285 USD**.
- **`XML_UNSAFE` لا يُكشف بفحص بايتات `<!DOCTYPE`:** مستند UTF-16/UTF-32 يحمل DTD يُحلَّل بلا أن يُرى،
  والفحص الفعلي هو `docinfo` **بعد** التحليل (مع `resolve_entities=False` و`load_dtd=False`).
- **`"00.00"` و`"2000"` و`"2.000000"`**: السلسلة تُطبع حرفيًّا، ولا تحويل عشري. الـcollapse الوحيد
  المطبَّق على المبالغ هو `whiteSpace` الخاص بـ`xsd:decimal` نفسه.
- **العمود `H` في الـData Dictionary ليس نظيفًا**: أخطاء إملائية (`@curencyID`, `Referene`) وفراغ بعد `@`
  وعبارات وصفية. التصحيحات معلنة في `fields.ERRATA` بنصّها الأصلي.

## التشغيل

```bash
python3 scripts/invoice_corpus_build.py        # يولّد الثمانية
python3 scripts/test_invoice_parse.py          # العقد والترتيب
python3 scripts/test_invoice_corpus.py         # الثمانية + UTF-16 + لا شبكة + لا انحراف
python3 scripts/test_invoice_field_table.py    # جدول الحقول مقابل دبّوس المصدر
python3 scripts/test_invoice_licence.py        # مسار المنتج بلا AGPL/GPL
python3 scripts/invoice_samples.py             # الـ19 (جهاز المالك؛ NOT RUN في CI)
python3 scripts/invoice_dd_pin.py --write      # تحديث الدبّوس من الـxlsx (مقصود، لا تلقائي)
```

## ما لم يُثبت

1. **الحدّ `N`** لسعة الصفحة — يُقاس في ب §ب-٤.
2. **`BR-KSA-60`** يوجب الختم في المبسطة، و`STANDARD_NOT_CLEARED` هنا للقياسية وحدها بحسب التكليف.
   لا عيّنة رسمية تمارس الثغرة (الـ19 كلها مختومة). **مسجّلة للمالك** ولم تُوسَّع من تلقاء نفسنا.
3. **إصدار الوثيقة (2023-05-19)**: «مرجّح الأحدث» لا مُثبت؛ يُغلق بمراجعة صفحة الهيئة لا بالافتراض.
4. **التحقق على مخطّط UBL (XSD)** غير منفَّذ في `XML_NOT_UBL`: المسوّغ أن الهيئة تجعله المرحلة الأولى
   في §4 من المواصفة، وتكلفته إدخال 15 ملف XSD (2.9MB) في المنتج — **قرار مالك**، مطروح في تقرير المرحلة أ.
