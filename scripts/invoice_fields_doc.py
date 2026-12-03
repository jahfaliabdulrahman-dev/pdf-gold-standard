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


def mode_cell(field: F.Field, mode: str) -> str:
    required = mode in field.required
    printed = mode in field.printed
    if required and printed:
        return "إلزامي + مطبوع"
    if required:
        return "إلزامي، لا يُطبع"
    if printed:
        return COND
    return "—"


def render() -> str:
    lines = [
        "# حقول الفاتورة — F1",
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
        "الحقل **إلزامي** في وضع إذا كان عمود الظهور (`V` للقياسية و`W` للمبسطة) يقول `Required`",
        "**و** عمود الحالة في XML لنوع المستند (`O` للقياسية 388 و`R` للمبسطة 388) يقول `M`.",
        "عمود واحد لا يكفي: `BT-25` عموده «Required» وحالته `NA` في الفاتورة، فطلبُه يرفض كل فاتورة.",
        "",
        "قيمة الظهور لها **سبع** صور مقيسة، لا صورتان؛ والتصنيف تعداد مغلق في `fields.py`،",
        "والقيمة الخارجة عنه توقف البناء بدل أن تُخمَّن.",
        "",
        "## الجدول",
        "",
        "| # | الحقل | BT / KSA | XPath (نسبةً إلى `/ubl:Invoice`) | نوع القيمة | قياسية | مبسطة | صفّ DD |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, f in enumerate(F.FIELDS, 1):
        label = AR.get(f.key, f.key)
        terms = " · ".join(f.terms) if f.terms else "—"
        lines.append(
            f"| {i} | {label} | `{terms}` | `{f.xpath}` | "
            f"{('`' + F.LEXICAL_TYPE[f.key] + '`') if f.key in F.LEXICAL_TYPE else '—'} | "
            f"{mode_cell(f, 'standard')} | "
            f"{mode_cell(f, 'simplified')} | {f.dd_row} |"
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
