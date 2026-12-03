# حقول الفاتورة — F1

> **هذا الملف مولَّد.** مصدره `pdf_gold/invoice/fields.py`، و`scripts/test_invoice_field_table.py`
> يعيد توليده ويقارنه، فالسطر الذي في الكود ولا في الوثيقة يُسقط الاختبار.

## المصدر

| الوثيقة | الإصدار | sha256 |
|---|---|---|
| ZATCA Electronic Invoice Data Dictionary, 19 May 2023 | 2023-05-19 | `61148ff46d174e5b1f04471418c2c209192de668198b7ae1de781f7032e9f038` |
| Electronic Invoice XML Implementation Standard, v1.2 (2023-05-19) | v1.2 | `5aa15ff95efb98d3696083c309470d116d7e93ea7e134cca63f9680bc112685e` |

صفحة الهيئة التي تربط الوثيقتين: https://zatca.gov.sa/en/E-Invoicing/SystemsDevelopers/Pages/E-Invoice-specifications.aspx — فُحصت في 2026-12-03.
«الأحدث» **مرجّح** لا مُثبت: الصفحة لم تُشِر إلى نسخة بعد 2023-05-19 عند الفحص.

## كيف قُرئ الجدول

الحقل **إلزامي** في وضع إذا كان عمود الظهور (`V` للقياسية و`W` للمبسطة) يقول `Required`
**و** عمود الحالة في XML لنوع المستند (`O` للقياسية 388 و`R` للمبسطة 388) يقول `M`.
عمود واحد لا يكفي: `BT-25` عموده «Required» وحالته `NA` في الفاتورة، فطلبُه يرفض كل فاتورة.

قيمة الظهور لها **سبع** صور مقيسة، لا صورتان؛ والتصنيف تعداد مغلق في `fields.py`،
والقيمة الخارجة عنه توقف البناء بدل أن تُخمَّن.

## الجدول

| # | الحقل | BT / KSA | XPath (نسبةً إلى `/ubl:Invoice`) | قياسية | مبسطة | صفّ DD |
|---|---|---|---|---|---|---|
| 1 | رقم الفاتورة | `BT-1` | `cbc:ID` | إلزامي + مطبوع | إلزامي + مطبوع | 5 |
| 2 | تاريخ الإصدار | `BT-2` | `cbc:IssueDate` | إلزامي + مطبوع | إلزامي + مطبوع | 7 |
| 3 | وقت الإصدار | `KSA-25` | `cbc:IssueTime` | إلزامي، لا يُطبع | إلزامي، لا يُطبع | 8 |
| 4 | رمز نوع الفاتورة | `BT-3` | `cbc:InvoiceTypeCode` | إلزامي، لا يُطبع | إلزامي، لا يُطبع | 9 |
| 5 | رمز المعاملة (KSA-2) | `KSA-2` | `cbc:InvoiceTypeCode/@name` | إلزامي، لا يُطبع | إلزامي، لا يُطبع | 10 |
| 6 | عملة الفاتورة | `BT-5` | `cbc:DocumentCurrencyCode` | إلزامي، لا يُطبع | إلزامي، لا يُطبع | 12 |
| 7 | عملة الضريبة | `BT-6` | `cbc:TaxCurrencyCode` | إلزامي + مطبوع | إلزامي + مطبوع | 13 |
| 8 | المعرّف الفريد للفاتورة | `KSA-1` | `cbc:UUID` | — | — | 6 |
| 9 | سجل البائع / هويته | `BT-29 · BT-29-1` | `cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID` | إلزامي + مطبوع | — | 21 |
| 10 | اسم البائع | `BT-27` | `cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName` | إلزامي + مطبوع | إلزامي + مطبوع | 32 |
| 11 | الرقم الضريبي للبائع | `BT-31` | `cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID` | إلزامي + مطبوع | إلزامي + مطبوع | 31 |
| 12 | شارع البائع | `BT-35` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:StreetName` | إلزامي + مطبوع | إلزامي + مطبوع | 22 |
| 13 | رقم مبنى البائع | `KSA-17` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber` | إلزامي + مطبوع | إلزامي + مطبوع | 24 |
| 14 | حي البائع | `KSA-3` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName` | إلزامي + مطبوع | إلزامي + مطبوع | 29 |
| 15 | مدينة البائع | `BT-37` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CityName` | إلزامي + مطبوع | إلزامي + مطبوع | 26 |
| 16 | الرمز البريدي للبائع | `BT-38` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:PostalZone` | إلزامي + مطبوع | إلزامي + مطبوع | 27 |
| 17 | دولة البائع | `BT-40` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode` | إلزامي + مطبوع | إلزامي + مطبوع | 30 |
| 18 | اسم المشتري | `BT-44` | `cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName` | إلزامي + مطبوع | يُطبع إن وُجد | 44 |
| 19 | الرقم الضريبي للمشتري | `BT-48` | `cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID` | يُطبع إن وُجد | يُطبع إن وُجد | 43 |
| 20 | شارع المشتري | `BT-50` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:StreetName` | إلزامي + مطبوع | يُطبع إن وُجد | 34 |
| 21 | رقم مبنى المشتري | `KSA-18` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber` | يُطبع إن وُجد | يُطبع إن وُجد | 36 |
| 22 | حي المشتري | `KSA-4` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName` | يُطبع إن وُجد | يُطبع إن وُجد | 41 |
| 23 | مدينة المشتري | `BT-52` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CityName` | إلزامي + مطبوع | يُطبع إن وُجد | 38 |
| 24 | الرمز البريدي للمشتري | `BT-53` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:PostalZone` | يُطبع إن وُجد | يُطبع إن وُجد | 39 |
| 25 | دولة المشتري | `BT-55` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode` | إلزامي + مطبوع | يُطبع إن وُجد | 42 |
| 26 | مرجع الفاتورة السابقة | `BT-25` | `cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID` | — | — | 15 |
| 27 | سبب إصدار الإشعار | `KSA-10` | `cac:PaymentMeans/cbc:InstructionNote` | — | — | 48 |
| 28 | تاريخ التوريد | `KSA-5` | `cac:Delivery/cbc:ActualDeliveryDate` | — | — | 45 |
| 29 | نهاية فترة التوريد | `KSA-24` | `cac:Delivery/cbc:LatestDeliveryDate` | — | — | 46 |
| 30 | رمز الاستجابة السريعة (QR) | `KSA-14` | `cac:AdditionalDocumentReference[cbc:ID='QR']/cac:Attachment/cbc:EmbeddedDocumentBinaryObject` | إلزامي + مطبوع | إلزامي + مطبوع | 19 |
| 31 | نصّ سبب الإعفاء | `BT-120` | `cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TaxExemptionReason` | يُطبع إن وُجد | يُطبع إن وُجد | 100 |
| 32 | مجموع صافي البنود | `BT-106` | `cac:LegalMonetaryTotal/cbc:LineExtensionAmount` | — | — | 73 |
| 33 | الإجمالي قبل الضريبة | `BT-109` | `cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount` | إلزامي + مطبوع | إلزامي + مطبوع | 79 |
| 34 | الإجمالي شاملًا الضريبة | `BT-112` | `cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount` | إلزامي + مطبوع | إلزامي + مطبوع | 85 |
| 35 | إجمالي الضريبة (بعملة الفاتورة) | `BT-110` | `cac:TaxTotal[cac:TaxSubtotal]/cbc:TaxAmount` | إلزامي + مطبوع | — | 81 |
| 36 | إجمالي الضريبة (بعملة المحاسبة) | `BT-111` | `cac:TaxTotal[not(cac:TaxSubtotal)]/cbc:TaxAmount` | — | — | 83 |
| 37 | مجموع الخصومات | `BT-107` | `cac:LegalMonetaryTotal/cbc:AllowanceTotalAmount` | يُطبع إن وُجد | يُطبع إن وُجد | 75 |
| 38 | مجموع الرسوم | `BT-108` | `cac:LegalMonetaryTotal/cbc:ChargeTotalAmount` | يُطبع إن وُجد | يُطبع إن وُجد | 77 |
| 39 | المدفوع مقدمًا | `BT-113` | `cac:LegalMonetaryTotal/cbc:PrepaidAmount` | يُطبع إن وُجد | يُطبع إن وُجد | 87 |
| 40 | تسوية التقريب | `BT-114` | `cac:LegalMonetaryTotal/cbc:PayableRoundingAmount` | يُطبع إن وُجد | يُطبع إن وُجد | 89 |
| 41 | المستحق للدفع | `BT-115` | `cac:LegalMonetaryTotal/cbc:PayableAmount` | إلزامي + مطبوع | إلزامي + مطبوع | 91 |
| 42 | وصف البند | `BT-153` | `cac:InvoiceLine/cac:Item/cbc:Name` | إلزامي + مطبوع | إلزامي + مطبوع | 136 |
| 43 | كمية البند | `BT-129` | `cac:InvoiceLine/cbc:InvoicedQuantity` | إلزامي + مطبوع | إلزامي + مطبوع | 108 |
| 44 | سعر الوحدة | `BT-146` | `cac:InvoiceLine/cac:Price/cbc:PriceAmount` | إلزامي + مطبوع | إلزامي + مطبوع | 140 |
| 45 | صافي مبلغ البند | `BT-131` | `cac:InvoiceLine/cbc:LineExtensionAmount` | إلزامي + مطبوع | — | 110 |
| 46 | ضريبة البند | `KSA-11` | `cac:InvoiceLine/cac:TaxTotal/cbc:TaxAmount` | إلزامي + مطبوع | — | 128 |
| 47 | مبلغ البند شاملًا الضريبة | `KSA-12` | `cac:InvoiceLine/cac:TaxTotal/cbc:RoundingAmount` | إلزامي + مطبوع | إلزامي + مطبوع | 130 |
| 48 | نسبة ضريبة البند | `BT-152` | `cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:Percent` | إلزامي + مطبوع | — | 143 |
| 49 | فئة ضريبة البند | `BT-151` | `cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:ID` | — | — | 142 |

## الأخطاء المصحَّحة في خلايا المصدر

العمود `H` في الـData Dictionary ليس نظيفًا: فيه أخطاء إملائية وفراغ بعد `@` وعبارات وصفية.
كل تصحيح مذكور هنا بنصّه الأصلي، لأن نسخ الخلية حرفيًّا كان سيُسقط **كل** فاتورة
(`@curencyID` لا يطابق شيئًا أبدًا).

| صفّ | النصّ الأصلي | المستعمل | السبب |
|---|---|---|---|
| 17 | `cac:AdditionalDocumentReferene` | `cac:AdditionalDocumentReference` | typo in the shipped cell |
| 131 | `@curencyID` | `@currencyID` | typo in the shipped cell |
| 109 | `@ unitCode` | `@unitCode` | stray space after @ |
| 141 | `@ currencyID` | `@currencyID` | stray space after @ |
| 151 | `@ currencyID` | `@currencyID` | stray space after @ |
| 153 | `@ currencyID` | `@currencyID` | stray space after @ |
| 21 | `where attribute schemeID is according to the description` | `` | descriptive clause, not a path |
| 19 | `where` | `` | the predicate is carried in the XPath instead |
| 31 | `cac:TaxScheme = VAT` | `cac:TaxScheme/cbc:ID = VAT` | the cell names the aggregate, the value is cbc:ID |
| 43 | `cac:TaxScheme = VAT` | `cac:TaxScheme/cbc:ID = VAT` | the cell names the aggregate, the value is cbc:ID |

## قاعدتان لا تظهران في عمود واحد

- **BR-KSA-63:** عنوان مشترٍ سعودي إلزامي **كمجموعة** (شارع، مبنى، بريد، مدينة، حي، دولة).
  طلبها دائمًا يرفض فاتورة التصدير؛ وعدم طلبها يقبل فاتورة سعودية ناقصة. الشرط هو القاعدة،
  وهو منفَّذ في `parse.py` لا في هذا الجدول.
- **BT-110 وBT-111** يقسمهما العمود `H` بمسار واحد؛ و`BR-KSA-EN16931-08/09` يفصلهما بوجود
  `TaxSubtotal`. بلا هذا الفصل يُطبع إجمالي الضريبة بعملة المحاسبة بدل عملة الفاتورة —
  قيس على عيّنة USD: 1068.75 بدل 285.

## ما لا يُطبع عمدًا

- **`BT-3`:** الـData Dictionary يمنع طباعة الرمز: «نوع الفاتورة لا الرمز يُطبع في العنوان».
- **`KSA-12` في المبسطة:** يُطبع، ويُرفق بعبارة «شامل ضريبة القيمة المضافة» كما يشترط نصّ العمود `W`.
- **`BT-115`:** يُطبع في الوضعين بقرار المالك (3 ديسمبر) ولو كان العمود شرطيًّا؛ أساسه أن
  تعدّده `1..1` وحالته `M`، فوجوده مضمون ولا يخلق `FIELD_MISSING` كاذبًا.

## ما لم يُثبت

1. أن نسخة 2023-05-19 هي الأحدث — **مرجّح**؛ يُغلق بمراجعة الصفحة لا بالافتراض.
2. معنى «الختم» في الشهادة: **وجود البنية** فقط. صحّته التشفيرية عمل SDK الهيئة (F-G10).
3. `BR-KSA-60` يوجب الختم في المبسطة، و`STANDARD_NOT_CLEARED` في هذا التكليف للقياسية وحدها.
   لا عيّنة رسمية تمارس الثغرة، وهي مسجّلة للمالك.
