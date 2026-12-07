#!/usr/bin/env python3
"""Emit `docs/invoice/fields.md` from `pdf_gold/invoice/fields.py`.

WHY GENERATED: the table is the contract the parser enforces, and a hand-written copy of it is a
second truth that drifts the first time a row moves. `scripts/test_invoice_field_table.py` regenerates
into a temporary directory and diffs, so a row added to the code and not to the document fails a test
instead of shipping.

The Arabic label is the only thing that lives here rather than in `fields.py`: the code has no use for
it, and putting it in the module would make the shipped table carry presentation text.

Run: python3 scripts/invoice_fields_doc.py [--check]
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)

from pdf_gold.invoice import fields as F                                    # noqa: E402
from pdf_gold.invoice.format import (                                       # noqa: E402
    DOCUMENT_TITLE, PREPAYMENT_TITLE, SELF_BILLED_PREPAYMENT_TITLE, SELF_BILLED_TITLE,
)

OUT = os.path.join(PROJ, "docs", "invoice", "fields.md")

AR = {
    "invoice_id": "رقم الفاتورة",
    "issue_date": "تاريخ الإصدار",
    "issue_time": "وقت الإصدار",
    "type_code": "رمز نوع الفاتورة",
    "transaction_code": "رمز المعاملة (KSA-2)",
    "currency": "عملة الفاتورة",
    "tax_currency": "عملة الضريبة",
    "uuid": "المعرّف الفريد للفاتورة",
    "seller_id": "سجل البائع / هويته",
    "seller_name": "اسم البائع",
    "seller_vat": "الرقم الضريبي للبائع",
    "seller_street": "شارع البائع",
    "seller_building": "رقم مبنى البائع",
    "seller_district": "حي البائع",
    "seller_city": "مدينة البائع",
    "seller_postal": "الرمز البريدي للبائع",
    "seller_country": "دولة البائع",
    "buyer_id": "هوية المشتري",
    "buyer_name": "اسم المشتري",
    "buyer_vat": "الرقم الضريبي للمشتري",
    "buyer_street": "شارع المشتري",
    "buyer_building": "رقم مبنى المشتري",
    "buyer_district": "حي المشتري",
    "buyer_city": "مدينة المشتري",
    "buyer_postal": "الرمز البريدي للمشتري",
    "buyer_country": "دولة المشتري",
    "billing_reference": "مرجع الفاتورة السابقة",
    "note_reason": "سبب إصدار الإشعار",
    "supply_date": "تاريخ التوريد",
    "supply_end_date": "نهاية فترة التوريد",
    "qr": "رمز الاستجابة السريعة (QR)",
    "exemption_reason": "نصّ سبب الإعفاء",
    "line_extension_total": "مجموع صافي البنود",
    "tax_exclusive": "الإجمالي قبل الضريبة",
    "tax_inclusive": "الإجمالي شاملًا الضريبة",
    "vat_total": "إجمالي الضريبة (بعملة الفاتورة)",
    "vat_total_tax_currency": "إجمالي الضريبة (بعملة المحاسبة)",
    "allowance_total": "مجموع الخصومات",
    "charge_total": "مجموع الرسوم",
    "prepaid": "المدفوع مقدمًا",
    "rounding": "تسوية التقريب",
    "payable": "المستحق للدفع",
    "line_name": "وصف البند",
    "line_quantity": "كمية البند",
    "line_unit_price": "سعر الوحدة",
    "line_extension": "صافي مبلغ البند",
    "line_vat_amount": "ضريبة البند",
    "line_amount_incl_vat": "مبلغ البند شاملًا الضريبة",
    "line_vat_percent": "نسبة ضريبة البند",
    "line_vat_category": "فئة ضريبة البند",
}

HOW = {
    "standard": "يُطبع دائمًا",
    "simplified": "يُطبع دائمًا",
}
COND = "يُطبع إن وُجد"


def mode_cell(field: F.Field, document_profile: str) -> str:
    """One cell for one PROFILE — the six columns of the workbook, six columns here."""
    required = document_profile in field.required
    printed = document_profile in field.printed
    if required and printed:
        return "إلزامي + مطبوع"
    if required:
        return "إلزامي، لا يُطبع"
    if printed:
        return COND
    return "—"


#: The six profiles, in the workbook's own column order (O, P, Q, R, S, T). A collapsed column would
#: hide the one fact this table exists to show — that the notes differ from the invoice in exactly the
#: two rows the parser now reads instead of special-casing.
PROFILE_COLUMNS = ("invoice-standard", "debit-standard", "credit-standard",
                   "invoice-simplified", "debit-simplified", "credit-simplified")
PROFILE_HEADERS = ("388 قياسية (O)", "383 قياسي (P)", "381 قياسي (Q)",
                   "388 مبسطة (R)", "383 مبسط (S)", "381 مبسط (T)")


def render() -> str:
    lines = [
        "# حقول الفاتورة والإشعارات — F1 / F3a",
        "",
        "> **هذا الملف مولَّد.** مصدره `pdf_gold/invoice/fields.py`، و`scripts/test_invoice_field_table.py`",
        "> يعيد توليده ويقارنه، فالسطر الذي في الكود ولا في الوثيقة يُسقط الاختبار.",
        "",
        "## المصدر",
        "",
        f"| الوثيقة | الإصدار | sha256 |",
        "|---|---|---|",
        f"| {F.SOURCE_NAME} | 2023-05-19 | `{F.SOURCE_SHA256}` |",
        f"| {F.RULEBOOK_NAME} | v1.2 | `{F.RULEBOOK_SHA256}` |",
        "",
        f"صفحة الهيئة التي تربط الوثيقتين: {F.SPEC_PAGE} — فُحصت في {F.SOURCE_CHECKED_ON}.",
        "«الأحدث» **مرجّح** لا مُثبت: الصفحة لم تُشِر إلى نسخة بعد 2023-05-19 عند الفحص.",
        "",
        "## كيف قُرئ الجدول",
        "",
        "الحقل **إلزامي** في «ورقة تعريف» إذا كان عمود الظهور (`V` للقياسي و`W` للمبسّط) يقول `Required`",
        "**و** عمود الحالة في XML لتلك الورقة يقول `M`. والأوراق ستّ، وأعمدتها في المصدر:",
        "`O` للفاتورة 388، و`P` لإشعار المدين 383 القياسي، و`Q` لإشعار الدائن 381 القياسي،",
        "و`R` للفاتورة المبسطة 388، و`S` لإشعار المدين المبسط، و`T` لإشعار الدائن المبسط.",
        "عمود واحد لا يكفي: `BT-25` عموده «Required» وحالته `NA` في الفاتورة و`M` في الإشعارات،",
        "فطلبُه من الفاتورة يرفض كل فاتورة، وإسقاطُه من الإشعار يقبل إشعارًا بلا مرجع.",
        "",
        "قيمة الظهور لها **سبع** صور مقيسة، لا صورتان؛ والتصنيف تعداد مغلق في `fields.py`،",
        "والقيمة الخارجة عنه توقف البناء بدل أن تُخمَّن.",
        "",
        "## الجدول",
        "",
        "| # | الحقل | BT / KSA | XPath (نسبةً إلى `/ubl:Invoice`) | نوع القيمة | "
        + " | ".join(PROFILE_HEADERS) + " | صفّ DD |",
        "|---|---|---|---|---|" + "---|" * len(PROFILE_COLUMNS) + "---|",
    ]
    for i, f in enumerate(F.FIELDS, 1):
        label = AR.get(f.key, f.key)
        terms = " · ".join(f.terms) if f.terms else "—"
        lines.append(
            f"| {i} | {label} | `{terms}` | `{f.xpath}` | "
            f"{('`' + F.LEXICAL_TYPE[f.key] + '`') if f.key in F.LEXICAL_TYPE else '—'} | "
            + " | ".join(mode_cell(f, p) for p in PROFILE_COLUMNS)
            + f" | {f.dd_row} |"
        )

    lines += [
        "",
        "## فحص الشكل قبل الرسم",
        "",
        "كل قيمة نطبعها تُفحص معجميًا بنوعها في UBL قبل أي رسم، والمخالفة `XML_NOT_UBL` بمسار الحقل:",
        "`decimal` للمبالغ والكميات والنِّسب، و`date`/`time` للتواريخ والوقت (بمداهما لا بشكلهما فقط).",
        "**لا نتحقق من مخطط UBL كاملًا** — ذلك عمل SDK الهيئة (F-G10).",
        "",
        "## الأخطاء المصحَّحة في خلايا المصدر",
        "",
        "العمود `H` في الـData Dictionary ليس نظيفًا: فيه أخطاء إملائية وفراغ بعد `@` وعبارات وصفية.",
        "كل تصحيح مذكور هنا بنصّه الأصلي، لأن نسخ الخلية حرفيًّا كان سيُسقط **كل** فاتورة",
        "(`@curencyID` لا يطابق شيئًا أبدًا). صفّ بلا حقل يعني أن الجدول لا يستعمل ذلك الصفّ.",
        "",
        "| صفّ | النصّ الأصلي | المستعمل | السبب | الحقول |",
        "|---|---|---|---|---|",
    ]
    for row, verbatim, corrected, why, keys in F.ERRATA:
        used = " · ".join(f"`{k}`" for k in keys) if keys else "—"
        lines.append(f"| {row} | `{verbatim}` | `{corrected}` | {why} | {used} |")

    lines += [
        "",
        "## مسارات ليست نصّ الخلية",
        "",
        "كل مسار هنا يخالف نصّ العمود `H` بسبب **معلن** مع شاهدٍ بالـsha256. وما ليس في هذا الجدول",
        "يجب أن يطابق اشتقاق الخلية، وإلا أسقط الاختبار.",
        "",
        "| الحقل | السبب | الشاهد |",
        "|---|---|---|",
    ]
    for key, (why, witness) in sorted(F.DERIVED_XPATHS.items()):
        lines.append(f"| `{key}` | {why} | `{witness}` |")

    lines += [
        "",
        "## الإشعارات (381/383)",
        "",
        "الإشعارات ليست قالبًا ثانيًا: هي الأوراق **الأربع** الأخرى من الستّ، ونصوصها هي عين نصوص الفاتورة",
        "إلا في موضعين، كلاهما مقروء من الـData Dictionary لا مكتوب بيد:",
        "",
        "- **`BT-25` رقم الفاتورة المرجعية** (صفّ 15): `NA` في `O`/`R` و`M` في `P/Q/S/T`، و`BR-KSA-56`",
        "  يجعل وجوده إلزاميًا في 381/383. تعدّده `1..n`، فالقارئ يحفظ كل مرجع ويجعل الأول في `billing_reference`.",
        "- **`KSA-10` سبب الإصدار** (صفّ 48): نفس نمط الحالات، و`BR-KSA-17` يوجب وجود سبب واحد على الأقل",
        "  في `cac:PaymentMeans/cbc:InstructionNote`. تعدّده `0..*`، فالقارئ يحفظها كلها.",
        "",
        "الرمز `386` (فاتورة الدفعة المقدمة) مدعوم في الوضعين (`BR-KSA-05`: `388/383/381/386`)، والرمز `389`",
        "خارج مجموعة الزكاة ويُرفض بـ`TYPE_UNSUPPORTED_V1`؛ والفوترة الذاتية ليست رمزًا: هي `388` + الخانة",
        "السابعة `B=1` في `KSA-2`، وتُوسم في العنوان (Data Dictionary صفّ 10).",
        "وجذر `<CreditNote>` يُرفض بـ`XML_NOT_UBL` لأن عيّنات الهيئة نفسها جذرها `<Invoice>`.",
        "",
        "### عنوان كل مستند (`BT-3`)",
        "",
        "الخلية `V`/`W` للصفّ 9 تمنع طباعة **الرمز** وتطلب طباعة **النوع** في العنوان. النصوص في",
        "`format.document_title` (مصدر واحد يقرؤه القالب والـXMP وجدول التوقّعات والبوابة):",
        "",
        "| النوع | قياسي | مبسّط |",
        "|---|---|---|",
        f"| فاتورة `388` | {DOCUMENT_TITLE[('invoice', 'standard')]} | {DOCUMENT_TITLE[('invoice', 'simplified')]} |",
        f"| فاتورة الدفعة المقدمة `386` | {PREPAYMENT_TITLE['standard']} | {PREPAYMENT_TITLE['simplified']} |",
        f"| إشعار دائن `381` | {DOCUMENT_TITLE[('credit', 'standard')]} | {DOCUMENT_TITLE[('credit', 'simplified')]} |",
        f"| إشعار مدين `383` | {DOCUMENT_TITLE[('debit', 'standard')]} | {DOCUMENT_TITLE[('debit', 'simplified')]} |",
        f"| فوترة ذاتية (`388` + `B=1`) | {SELF_BILLED_TITLE} | — (`BR-KSA-31` يمنعها) |",
        f"| ذاتية + دفعة مقدمة (`386` + `B=1`) | {SELF_BILLED_PREPAYMENT_TITLE} | — |",
        "",
        "عنوان `386` + `B=1` **تركيبي (مرجّح)**: لا عيّنة هيئة مطبوعة، لكن SDK الهيئة يقبل التركيب (`PASSED`).",
        "وصف الـXMP الإنجليزي يقرأ النوع نفسه (`prepayment tax invoice` / `self-billed tax invoice`).",
        "",
        "## قاعدتان لا تظهران في عمود واحد",
        "",
        "- **BR-KSA-63:** عنوان مشترٍ سعودي إلزامي **كمجموعة** (شارع، مبنى، بريد، مدينة، حي، دولة).",
        "  طلبها دائمًا يرفض فاتورة التصدير؛ وعدم طلبها يقبل فاتورة سعودية ناقصة. الشرط هو القاعدة،",
        "  وهو منفَّذ في `parse.py` لا في هذا الجدول.",
        "- **BT-110 وBT-111** يقسمهما العمود `H` بمسار واحد؛ و`BR-KSA-EN16931-08/09` يفصلهما بوجود",
        "  `TaxSubtotal`. بلا هذا الفصل يُطبع إجمالي الضريبة بعملة المحاسبة بدل عملة الفاتورة —",
        "  قيس على عيّنة USD: 1068.75 بدل 285.",
        "",
        "## ما لا يُطبع عمدًا",
        "",
        "- **`BT-3`:** الـData Dictionary يمنع طباعة الرمز: «نوع الفاتورة لا الرمز يُطبع في العنوان».",
        "- **`KSA-12` في المبسطة:** يُطبع، ويُرفق بعبارة «شامل ضريبة القيمة المضافة» كما يشترط نصّ العمود `W`.",
        "- **`BT-115`:** يُطبع في الوضعين بقرار المالك (3 ديسمبر) ولو كان العمود شرطيًّا؛ أساسه أن",
        "  تعدّده `1..1` وحالته `M`، فوجوده مضمون ولا يخلق `FIELD_MISSING` كاذبًا.",
        "",
        "## ما لم يُثبت",
        "",
        "1. أن نسخة 2023-05-19 هي الأحدث — **مرجّح**؛ يُغلق بمراجعة الصفحة لا بالافتراض.",
        "2. معنى «الختم» في الشهادة: **وجود البنية** فقط. صحّته التشفيرية عمل SDK الهيئة (F-G10).",
        "3. `BR-KSA-60` يوجب الختم في المبسطة، و`STANDARD_NOT_CLEARED` في هذا التكليف للقياسية وحدها.",
        "   لا عيّنة رسمية تمارس الثغرة، وهي مسجّلة للمالك.",
        "4. أن الإشعار يقبل «سببًا واحدًا» فقط في التصميم: الجدول يسمح `0..*`، والمطبوع يحمل كل ما في",
        "   الـXML مفصولًا بـ`؛` — لكن لا عيّنة رسمية تحمل أكثر من سبب واحد، فصيغة التعدّد **مرجّحة**.",
        "5. أن فاتورة 388 لا تحمل `BT-25` مشروعًا: العمود `O` يقول `NA`، فوجودُه في فاتورة يُقرأ ولا",
        "   يُطلب — لكن لا يمنعه مانع، لأنه ليس مخالفة في الجدول.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    out = OUT
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    text = render()
    if "--check" in sys.argv:
        with open(out, encoding="utf-8") as f:
            current = f.read()
        if current != text:
            print(f"FAIL — {out} differs from the generator")
            return 1
        print(f"PASS — {out} equals the generator's output")
        return 0
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {out} ({len(F.FIELDS)} fields)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
