# حقول الفاتورة والإشعارات — F1 / F3a

> **هذا الملف مولَّد.** مصدره `pdf_gold/invoice/fields.py`، و`scripts/test_invoice_field_table.py`
> يعيد توليده ويقارنه، فالسطر الذي في الكود ولا في الوثيقة يُسقط الاختبار.

## المصدر

| الوثيقة | الإصدار | sha256 |
|---|---|---|
| ZATCA Electronic Invoice Data Dictionary, 19 May 2023 | 2023-05-19 | `61148ff46d174e5b1f04471418c2c209192de668198b7ae1de781f7032e9f038` |
| Electronic Invoice XML Implementation Standard, v1.2 (2023-05-19) | v1.2 | `5aa15ff95efb98d3696083c309470d116d7e93ea7e134cca63f9680bc112685e` |

صفحة الهيئة التي تربط الوثيقتين: https://zatca.gov.sa/en/E-Invoicing/SystemsDevelopers/Pages/E-Invoice-specifications.aspx — فُحصت في 2026-12-06.
«الأحدث» **مرجّح** لا مُثبت: الصفحة لم تُشِر إلى نسخة بعد 2023-05-19 عند الفحص.

## كيف قُرئ الجدول

الحقل **إلزامي** في «ورقة تعريف» إذا كان عمود الظهور (`V` للقياسي و`W` للمبسّط) يقول `Required`
**و** عمود الحالة في XML لتلك الورقة يقول `M`. والأوراق ستّ، وأعمدتها في المصدر:
`O` للفاتورة 388، و`P` لإشعار المدين 383 القياسي، و`Q` لإشعار الدائن 381 القياسي،
و`R` للفاتورة المبسطة 388، و`S` لإشعار المدين المبسط، و`T` لإشعار الدائن المبسط.
عمود واحد لا يكفي: `BT-25` عموده «Required» وحالته `NA` في الفاتورة و`M` في الإشعارات،
فطلبُه من الفاتورة يرفض كل فاتورة، وإسقاطُه من الإشعار يقبل إشعارًا بلا مرجع.

قيمة الظهور لها **سبع** صور مقيسة، لا صورتان؛ والتصنيف تعداد مغلق في `fields.py`،
والقيمة الخارجة عنه توقف البناء بدل أن تُخمَّن.

## الجدول

| # | الحقل | BT / KSA | XPath (نسبةً إلى `/ubl:Invoice`) | نوع القيمة | 388 قياسية (O) | 383 قياسي (P) | 381 قياسي (Q) | 388 مبسطة (R) | 383 مبسط (S) | 381 مبسط (T) | صفّ DD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | رقم الفاتورة | `BT-1` | `cbc:ID` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 5 |
| 2 | تاريخ الإصدار | `BT-2` | `cbc:IssueDate` | `date` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 7 |
| 3 | وقت الإصدار | `KSA-25` | `cbc:IssueTime` | `time` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 8 |
| 4 | رمز نوع الفاتورة | `BT-3` | `cbc:InvoiceTypeCode` | — | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | 9 |
| 5 | رمز المعاملة (KSA-2) | `KSA-2` | `cbc:InvoiceTypeCode/@name` | — | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | 10 |
| 6 | عملة الفاتورة | `BT-5` | `cbc:DocumentCurrencyCode` | — | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | إلزامي، لا يُطبع | 12 |
| 7 | عملة الضريبة | `BT-6` | `cbc:TaxCurrencyCode` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 13 |
| 8 | المعرّف الفريد للفاتورة | `KSA-1` | `cbc:UUID` | — | — | — | — | — | — | — | 6 |
| 9 | سجل البائع / هويته | `BT-29 · BT-29-1` | `cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 21 |
| 10 | اسم البائع | `BT-27` | `cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 32 |
| 11 | الرقم الضريبي للبائع | `BT-31` | `cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 31 |
| 12 | شارع البائع | `BT-35` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:StreetName` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 22 |
| 13 | رقم مبنى البائع | `KSA-17` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 24 |
| 14 | حي البائع | `KSA-3` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 29 |
| 15 | مدينة البائع | `BT-37` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:CityName` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 26 |
| 16 | الرمز البريدي للبائع | `BT-38` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cbc:PostalZone` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 27 |
| 17 | دولة البائع | `BT-40` | `cac:AccountingSupplierParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 30 |
| 18 | هوية المشتري | `BT-46 · BT-46-1` | `cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID` | — | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 33 |
| 19 | اسم المشتري | `BT-44` | `cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 44 |
| 20 | الرقم الضريبي للمشتري | `BT-48` | `cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID` | — | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | — | — | — | 43 |
| 21 | شارع المشتري | `BT-50` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:StreetName` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 34 |
| 22 | رقم مبنى المشتري | `KSA-18` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:BuildingNumber` | — | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | — | — | — | 36 |
| 23 | حي المشتري | `KSA-4` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CitySubdivisionName` | — | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | — | — | — | 41 |
| 24 | مدينة المشتري | `BT-52` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:CityName` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 38 |
| 25 | الرمز البريدي للمشتري | `BT-53` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:PostalZone` | — | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | — | — | — | 39 |
| 26 | دولة المشتري | `BT-55` | `cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 42 |
| 27 | مرجع الفاتورة السابقة | `BT-25` | `cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID` | — | — | إلزامي + مطبوع | إلزامي + مطبوع | — | إلزامي + مطبوع | إلزامي + مطبوع | 15 |
| 28 | سبب إصدار الإشعار | `KSA-10` | `cac:PaymentMeans/cbc:InstructionNote` | — | — | إلزامي + مطبوع | إلزامي + مطبوع | — | إلزامي + مطبوع | إلزامي + مطبوع | 48 |
| 29 | تاريخ التوريد | `KSA-5` | `cac:Delivery/cbc:ActualDeliveryDate` | `date` | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 45 |
| 30 | نهاية فترة التوريد | `KSA-24` | `cac:Delivery/cbc:LatestDeliveryDate` | `date` | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 46 |
| 31 | رمز الاستجابة السريعة (QR) | `KSA-14` | `cac:AdditionalDocumentReference[cbc:ID='QR']/cac:Attachment/cbc:EmbeddedDocumentBinaryObject` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 19 |
| 32 | نصّ سبب الإعفاء | `BT-120` | `cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TaxExemptionReason` | — | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | — | — | — | 100 |
| 33 | مجموع صافي البنود | `BT-106` | `cac:LegalMonetaryTotal/cbc:LineExtensionAmount` | `decimal` | — | — | — | — | — | — | 73 |
| 34 | الإجمالي قبل الضريبة | `BT-109` | `cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 79 |
| 35 | الإجمالي شاملًا الضريبة | `BT-112` | `cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 85 |
| 36 | إجمالي الضريبة (بعملة الفاتورة) | `BT-110` | `cac:TaxTotal[cac:TaxSubtotal]/cbc:TaxAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 81 |
| 37 | إجمالي الضريبة (بعملة المحاسبة) | `BT-111` | `cac:TaxTotal[not(cac:TaxSubtotal)]/cbc:TaxAmount` | `decimal` | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 83 |
| 38 | مجموع الخصومات | `BT-107` | `cac:LegalMonetaryTotal/cbc:AllowanceTotalAmount` | `decimal` | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 75 |
| 39 | مجموع الرسوم | `BT-108` | `cac:LegalMonetaryTotal/cbc:ChargeTotalAmount` | `decimal` | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 77 |
| 40 | المدفوع مقدمًا | `BT-113` | `cac:LegalMonetaryTotal/cbc:PrepaidAmount` | `decimal` | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 87 |
| 41 | تسوية التقريب | `BT-114` | `cac:LegalMonetaryTotal/cbc:PayableRoundingAmount` | `decimal` | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | يُطبع إن وُجد | 89 |
| 42 | المستحق للدفع | `BT-115` | `cac:LegalMonetaryTotal/cbc:PayableAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 91 |
| 43 | وصف البند | `BT-153` | `cac:InvoiceLine/cac:Item/cbc:Name` | — | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 136 |
| 44 | كمية البند | `BT-129` | `cac:InvoiceLine/cbc:InvoicedQuantity` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 108 |
| 45 | سعر الوحدة | `BT-146` | `cac:InvoiceLine/cac:Price/cbc:PriceAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 140 |
| 46 | صافي مبلغ البند | `BT-131` | `cac:InvoiceLine/cbc:LineExtensionAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 110 |
| 47 | ضريبة البند | `KSA-11` | `cac:InvoiceLine/cac:TaxTotal/cbc:TaxAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 128 |
| 48 | مبلغ البند شاملًا الضريبة | `KSA-12` | `cac:InvoiceLine/cac:TaxTotal/cbc:RoundingAmount` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | 130 |
| 49 | نسبة ضريبة البند | `BT-152` | `cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:Percent` | `decimal` | إلزامي + مطبوع | إلزامي + مطبوع | إلزامي + مطبوع | — | — | — | 143 |
| 50 | فئة ضريبة البند | `BT-151` | `cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory/cbc:ID` | — | — | — | — | — | — | — | 142 |

## فحص الشكل قبل الرسم

كل قيمة نطبعها تُفحص معجميًا بنوعها في UBL قبل أي رسم، والمخالفة `XML_NOT_UBL` بمسار الحقل:
`decimal` للمبالغ والكميات والنِّسب، و`date`/`time` للتواريخ والوقت (بمداهما لا بشكلهما فقط).
**لا نتحقق من مخطط UBL كاملًا** — ذلك عمل SDK الهيئة (F-G10).

## الأخطاء المصحَّحة في خلايا المصدر

العمود `H` في الـData Dictionary ليس نظيفًا: فيه أخطاء إملائية وفراغ بعد `@` وعبارات وصفية.
كل تصحيح مذكور هنا بنصّه الأصلي، لأن نسخ الخلية حرفيًّا كان سيُسقط **كل** فاتورة
(`@curencyID` لا يطابق شيئًا أبدًا). صفّ بلا حقل يعني أن الجدول لا يستعمل ذلك الصفّ.

| صفّ | النصّ الأصلي | المستعمل | السبب | الحقول |
|---|---|---|---|---|
| 17 | `cac:AdditionalDocumentReferene` | `cac:AdditionalDocumentReference` | typo in the shipped cell | — |
| 109 | `@ unitCode` | `@unitCode` | stray space after @; the field reads r108 | — |
| 131 | `@curencyID` | `@currencyID` | typo in the shipped cell; the amount field reads its attribute directly | `line_amount_incl_vat` |
| 141 | `@ currencyID` | `@currencyID` | stray space after @; the field reads r140 | — |
| 151 | `@ currencyID` | `@currencyID` | stray space after @ | — |
| 153 | `@ currencyID` | `@currencyID` | stray space after @ | — |
| 21 | `where attribute schemeID is according to the description` | `` | descriptive clause, not a path | `seller_id` |
| 19 | `where` | `` | the predicate is carried in the XPath instead | `qr` |
| 31 | `cac:TaxScheme = VAT` | `cac:TaxScheme/cbc:ID = VAT` | the cell names the aggregate, the value is cbc:ID | `seller_vat` |
| 43 | `cac:TaxScheme = VAT` | `cac:TaxScheme/cbc:ID = VAT` | the cell names the aggregate, the value is cbc:ID | `buyer_vat` |

## مسارات ليست نصّ الخلية

كل مسار هنا يخالف نصّ العمود `H` بسبب **معلن** مع شاهدٍ بالـsha256. وما ليس في هذا الجدول
يجب أن يطابق اشتقاق الخلية، وإلا أسقط الاختبار.

| الحقل | السبب | الشاهد |
|---|---|---|
| `buyer_vat` | the cell's WHERE clause is `PartyTaxScheme / TaxScheme = VAT` | `Standard/Invoice/Standard_Invoice.xml sha256 d5991b80316aa0c4b505311fccb06073980975058cdfc5d4f0af8a6e4d251d32` |
| `qr` | the cell's own WHERE clause is `cbc:ID = QR` | `Standard/Invoice/Standard_Invoice.xml sha256 d5991b80316aa0c4b505311fccb06073980975058cdfc5d4f0af8a6e4d251d32` |
| `seller_vat` | the cell's WHERE clause is `PartyTaxScheme / TaxScheme = VAT` | `Standard/Invoice/Standard_Invoice.xml sha256 d5991b80316aa0c4b505311fccb06073980975058cdfc5d4f0af8a6e4d251d32` |
| `vat_total` | the cell is one path for two rows; BR-KSA-EN16931-08 puts the total WITH TaxSubtotal in the document currency — measured: the naive first match reads 1068.75 SAR where this reads 285 USD | `Standard/Invoice/Advance Payment adjustments with foreign currency invoice.xml sha256 45cb49ce0f4cea4bf41ed54cb96298d6bf8bec26cebc1e7b17a1d5e946d7ec99` |
| `vat_total_tax_currency` | BR-KSA-EN16931-09: the twin WITHOUT TaxSubtotal is the accounting-currency total | `Standard/Invoice/Advance Payment adjustments with foreign currency invoice.xml sha256 45cb49ce0f4cea4bf41ed54cb96298d6bf8bec26cebc1e7b17a1d5e946d7ec99` |

## الإشعارات (381/383)

الإشعارات ليست قالبًا ثانيًا: هي الأوراق **الأربع** الأخرى من الستّ، ونصوصها هي عين نصوص الفاتورة
إلا في موضعين، كلاهما مقروء من الـData Dictionary لا مكتوب بيد:

- **`BT-25` رقم الفاتورة المرجعية** (صفّ 15): `NA` في `O`/`R` و`M` في `P/Q/S/T`، و`BR-KSA-56`
  يجعل وجوده إلزاميًا في 381/383. تعدّده `1..n`، فالقارئ يحفظ كل مرجع ويجعل الأول في `billing_reference`.
- **`KSA-10` سبب الإصدار** (صفّ 48): نفس نمط الحالات، و`BR-KSA-17` يوجب وجود سبب واحد على الأقل
  في `cac:PaymentMeans/cbc:InstructionNote`. تعدّده `0..*`، فالقارئ يحفظها كلها.

الرمز `386` (فاتورة الدفعة المقدمة) مدعوم في الوضعين (`BR-KSA-05`: `388/383/381/386`)، والرمز `389`
خارج مجموعة الزكاة ويُرفض بـ`TYPE_UNSUPPORTED_V1`؛ والفوترة الذاتية ليست رمزًا: هي `388` + الخانة
السابعة `B=1` في `KSA-2`، وتُوسم في العنوان (Data Dictionary صفّ 10).
وجذر `<CreditNote>` يُرفض بـ`XML_NOT_UBL` لأن عيّنات الهيئة نفسها جذرها `<Invoice>`.

### عنوان كل مستند (`BT-3`)

الخلية `V`/`W` للصفّ 9 تمنع طباعة **الرمز** وتطلب طباعة **النوع** في العنوان. النصوص في
`format.document_title` (مصدر واحد يقرؤه القالب والـXMP وجدول التوقّعات والبوابة):

| النوع | قياسي | مبسّط |
|---|---|---|
| فاتورة `388` | فاتورة ضريبية | فاتورة ضريبية مبسطة |
| فاتورة الدفعة المقدمة `386` | فاتورة الدفعة المقدمة | فاتورة الدفعة المقدمة المبسطة |
| إشعار دائن `381` | إشعار دائن للفاتورة الضريبية | إشعار دائن للفاتورة الضريبية المبسطة |
| إشعار مدين `383` | إشعار مدين للفاتورة الضريبية | إشعار مدين للفاتورة الضريبية المبسطة |
| فوترة ذاتية (`388` + `B=1`) | فاتورة ذاتية ضريبية | — (`BR-KSA-31` يمنعها) |
| ذاتية + دفعة مقدمة (`386` + `B=1`) | فاتورة ذاتية ضريبية للدفعة المقدمة | — |

عنوان `386` + `B=1` **تركيبي (مرجّح)**: لا عيّنة هيئة مطبوعة، لكن SDK الهيئة يقبل التركيب (`PASSED`).
وصف الـXMP الإنجليزي يقرأ النوع نفسه (`prepayment tax invoice` / `self-billed tax invoice`).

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
4. أن الإشعار يقبل «سببًا واحدًا» فقط في التصميم: الجدول يسمح `0..*`، والمطبوع يحمل كل ما في
   الـXML مفصولًا بـ`؛` — لكن لا عيّنة رسمية تحمل أكثر من سبب واحد، فصيغة التعدّد **مرجّحة**.
5. أن فاتورة 388 لا تحمل `BT-25` مشروعًا: العمود `O` يقول `NA`، فوجودُه في فاتورة يُقرأ ولا
   يُطلب — لكن لا يمنعه مانع، لأنه ليس مخالفة في الجدول.
