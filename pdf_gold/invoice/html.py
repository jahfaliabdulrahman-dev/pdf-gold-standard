"""Invoice model -> A4 HTML, one page or a numbered continuation. Every value comes from the model.

Money is a STRING with commas added and nothing else: `"1000.005"` prints `1,000.005`, `"00.00"` prints
`00.00`, and `"2000"` prints `2,000`. There is no float and no Decimal anywhere on this path — the printing
gate (F-G6) compares the text PDFium extracts against the XML string with the commas removed, so a numeric
round trip would fail it on the very first sample.

The riyal sign (U+20C1) comes from the `riyal` face and sits one space AFTER the value in logical order,
which puts it to the value's left in an RTL container, and to its right if the container is LTR — the sign's
logical position is fixed, its physical side is the container's business.
"""
from __future__ import annotations

import base64
import os
import re
from dataclasses import dataclass

import segno

from conformance.adapters.cells import cell, esc, no_substance

from .. import invoice as _pkg  # noqa: F401  (kept for the import-time licence gate)
from conformance.adapters import fonts

from .format import (
    DOCUMENT_TYPE_LABEL,
    ID_LABEL,
    REASON_LABEL,
    REASON_SEPARATOR,
    REFERENCE_LABEL,
    REFERENCE_SEPARATOR,
    RIYAL,
    SECTION_LABEL,
    TYPE_LABEL,
    document_title,
    is_note,
    money,
    scheme_label,
)
from .model import Amount, Invoice, Party

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
TEMPLATE = os.path.join(PROJ, "templates", "invoice", "invoice.css")

#: MULTI-PAGE ONLY (F3b). A CSS page-box margin box: the number is drawn in the bottom margin and adds
#: NOTHING to the flow, which is why the two-pass build can number the pagination it just measured.
#: The label is followed by a NO-BREAK SPACE and the two counters are separated by a tight `/`:
#: measured — spaces around the slash make an RTL page box display `1 / 2` as `2 / 1`, while
#: `صفحة\u00a01/2` extracts as `صفحة 1/2` on PDFium and PDFKit and reads correctly in the render.
#: The rule is appended only when the document really is longer than one page (`render.build`).
PAGE_NUMBER_CSS = (
    "/* multi-page only: the number is a page-box margin box, not flow content */\n"
    '@page { @bottom-center { content: "صفحة\\00a0" counter(page) "/" counter(pages); '
    'font-family: "IBM Plex Sans Arabic", sans-serif; font-size: 8pt; color: #5b6b78; } }'
)

#: The glyph is a symbol, not a letter: it must never take the bidi direction of the surrounding text.
_SYMBOL = f'<span class="riyal">{RIYAL}</span>'


@dataclass(frozen=True)
class SellerDisplay:
    """Presentation only — a logo, an accent colour, a footer line. No financial data, by contract."""

    logo: bytes | None = None
    logo_mime: str = "image/png"
    accent: str | None = None
    footer: str | None = None


def amount(el: Amount | None, *, currency: bool = True) -> str:
    """A money cell: the number, then the sign, isolated LTR so the sign stays left of the digits."""
    if el is None:
        return ""
    # the SAME isolation the conformance adapter uses for a signed amount (`cells.ltr`): a second
    # spelling of it here is what let `-0.01` print as an untagged run and fail the build
    # LRM either side, not a <bdi> and not `unicode-bidi:isolate`: an isolate box makes Chrome emit the
    # signed value as a run that `fix_text_layer` re-paints OUTSIDE the tag (measured: 0 untagged runs on
    # the raw page, 3 after the fixer, on the only page that carries -0.01), and postprocess then refuses
    # to hide untagged text as an artifact. U+200E keeps the run LTR and keeps it inside the tag.
    body = f"\u200e{esc(money(el.value))}\u200e"
    if not currency:
        return body
    return f"{body} {_SYMBOL}"


def _plain(value: str | None) -> str:
    """One XML value, isolated, as cell content.

    The isolation is the fix for the owner's round-1 finding: without it `Test Company | اختبار شركة` was
    extracted with the Arabic words reversed and the invoice number scattered, because every value
    inherited the row's direction. Built here rather than through `cell()`, which escapes its argument —
    feeding it markup prints the markup.

    `cell()`'s empty-cell rule still applies: a value with no character of substance becomes ONE
    non-breaking space, because Chrome drops a truly empty `<td>` and PDF/UA-1 7.2-43 follows.

    NO DIRECTION MARKS. F3a once planted `U+200F` at each edge of a Latin-led value here, and it moved the
    page: `<bdi dir="auto">` with an RLM at the edges re-orders the FIRST Latin run of the cell, so the
    owner's own 388 invoices (`Laptop | حاسوب محمول`, `Printing equipment | آلة طباعة`, `Summary Invoice`)
    rendered differently — an HTML change the 「zero change on 388」 constraint forbids, and a visual flip
    on the note whose name is `Pencil | قلم`. Any mark that a reader needs belongs in the TEXT LAYER
    (`fix_text_layer.py`), where it moves no ink; this template stays byte-identical to `b35a799`.
    """
    if value is None or no_substance(value):
        return "&#160;"
    # An IDENTIFIER is laid out LTR by the CALLER that prints it (the invoice id and the billing
    # reference pass `dir="ltr"` themselves); a value here keeps `dir="auto"` so a pure-Arabic name is not
    # forced into an LTR box. This is `b35a799`'s body, character for character.
    return f'<bdi dir="auto">{esc(value)}</bdi>'


ARABIC_CHAR = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def _segments(value: str) -> list[tuple[str, str]]:
    """Split a value into (segment, direction) so every run gets its own box.

    One box for the whole value is not enough: in an RTL cell the neutral hyphen between an Arabic word and
    a number binds to the wrong side, and `فاتورة-2026-0001` comes back as `فاتورة0001-2026-` — measured, and
    the reason this function exists. Each Arabic run becomes `dir="rtl"`, each other run `dir="ltr"`, and
    the separators travel with the run that follows them so a leading hyphen stays with the digits.
    """
    classes = ["ar" if ARABIC_CHAR.match(ch) else ("other" if not ch.isspace() else "space") for ch in value]
    out: list[tuple[str, str]] = []
    buffer, current = "", None
    for ch, cls in zip(value, classes):
        if cls == "space":
            buffer += ch
            continue
        if current is None:
            buffer += ch
            current = cls
        elif cls == current:
            buffer += ch
        else:
            out.append((buffer, "rtl" if current == "ar" else "ltr"))
            buffer, current = ch, cls
    if buffer:
        out.append((buffer, "rtl" if current == "ar" else "ltr"))
    return out


def _identifier(p) -> tuple[str, str] | None:
    """(label, text): the LABEL from @schemeID (BR-KSA-08), the VALUE from cbc:ID."""
    if p is None or not p.party_id:
        return None
    code = (p.scheme_id or "").strip()
    label = scheme_label(code)
    return label, p.party_id


#: The label the card prints before the address. It is the block's IDENTITY for the copy measurement
#: (`invoice_text_measure.find_in_block`), and it is defined HERE, beside the template that prints it, so a
#: rename cannot pass unnoticed: the gate renders a document and asserts this constant is in the HTML.
ADDRESS_LABEL = "العنوان"


def _party(p: Party | None, label: str) -> str:
    if p is None:
        return ""
    # every value is HTML by the time it reaches a <dd>
    rows: list[tuple[str, str]] = []
    if p.vat_number:
        rows.append(("الرقم الضريبي", _plain(p.vat_number)))
    ident = _identifier(p)
    if ident:
        rows.append((ident[0], _plain(ident[1])))
    parts = [_plain(x) for x in (p.building_number, p.street, p.district, p.city, p.postal_code,
                                 p.country_code) if x]
    if parts:
        rows.append((ADDRESS_LABEL, "، ".join(parts)))
    items = "".join(f"<dt>{esc(key)}</dt><dd>{value}</dd>" for key, value in rows)
    return f'<section><div class="label">{esc(label)}</div><div class="who">{_plain(p.registration_name)}</div><dl>{items}</dl></section>'


def _qr_data_uri(text: str) -> str:
    """The QR the issuer wrote in the XML, drawn — never generated from the template's own data."""
    qr = segno.make(text, error="m")
    return qr.png_data_uri(scale=10, border=1)


def _kv(rows: list[tuple[str, str]]) -> str:
    """Identifiers as key/value, two cells per row (owner decision G#5, 21 November)."""
    body = "".join(f"<tr><th>{esc(k)}</th><td>{v}</td></tr>" for k, v in rows if v)
    return f'<table class="kv">{body}</table>'


def _reference_cell(values: tuple[str, ...]) -> str:
    """`BT-25` is `1..n`: every reference is an LTR-isolated value, joined by the template's separator.

    `dir="ltr"` on each value — the SAME spelling the invoice number uses two rows above, so an identifier
    has one isolation in this package and not two (F3a's first attempt used `cells.ltr`, whose extra
    `unicode-bidi:isolate` is a style the page never needed; the review asked for the literal spelling).
    An identifier shared between two references must not let one number's direction leak into the next.
    """
    return REFERENCE_SEPARATOR.join(f'<bdi dir="ltr">{esc(value)}</bdi>' for value in values)


def _reason_cell(values: tuple[str, ...]) -> str:
    """`KSA-10` is `0..*` and each instance is free text: isolated like every other printed value.

    No marks planted, for the same reason `_plain` plants none: a mark that a reader needs belongs in the
    text layer, and this cell is measured with and without them. The limit is declared by the shape that
    actually decides the copy (`copy_limits.WHEN`: a Latin-led value), and — since F3a's review — a corpus
    note carries a Latin-led reason so that shape is measured by the gate instead of a footnote.
    """
    return REASON_SEPARATOR.join(_plain(value) for value in values)


def render(inv: Invoice, display: SellerDisplay | None = None, *, css: str | None = None,
           page_numbers: bool = False) -> str:
    """The page markup. `page_numbers` is False for every one-page document, byte for byte.

    The flag exists because the number is only legitimate on a document that HAS a second page: a
    single-page invoice keeps the exact markup `main` produced, and `render.build` sets the flag only
    after the first print measured more than one page.
    """
    display = display or SellerDisplay()
    css = css if css is not None else open(TEMPLATE, encoding="utf-8").read()
    # `BT-3`: the TYPE is printed in the title, never the code. ONE function, in `format`, read by the
    # template, the XMP and the assertion table — a 386 adds the prepayment title, the self-billing flag
    # marks a standard invoice, and a 388 with `B=0` yields the same string as before.
    title = document_title(inv)
    note = is_note(inv.kind)

    faces = "\n".join(fonts.font_face_css(k) for k in ("plex", "plex-bold", "riyal"))
    accent = f":root {{ --accent: {display.accent}; }}" if display.accent else ""
    logo = ""
    if display.logo:
        logo = (f'<img class="logo" alt="شعار البائع" src="data:{display.logo_mime};base64,'
                f'{base64.b64encode(display.logo).decode()}" />')

    head = f"""<header>
  <div class="seller"><div class="account">{logo}</div>
    <div class="name">{_plain(inv.seller.registration_name)}</div>
    <div class="addr">{'، '.join(_plain(x) for x in (inv.seller.building_number, inv.seller.street, inv.seller.district, inv.seller.city) if x)}</div>
  </div>
  <div class="doctitle"><h1 class="kind">{esc(title)}</h1>
    <div class="meta">{esc(inv.currency)} · {esc(inv.issue_date)}</div></div>
</header>"""

    rows = [
        (ID_LABEL[inv.kind], f'<bdi dir="ltr">{esc(inv.invoice_id)}</bdi>'),
        ("تاريخ الإصدار", _plain(inv.issue_date)),
        ("وقت الإصدار", _plain(inv.issue_time)),
        (TYPE_LABEL[inv.kind], esc(DOCUMENT_TYPE_LABEL[(inv.kind, inv.mode)])),
        ("الرقم الضريبي للبائع", _plain(inv.seller.vat_number)),
    ]
    if note:
        # The two rows that exist only on a note. Their ORDER is the order the assignment lists them in,
        # and both are required for 381/383 by `fields` (BT-25: BR-KSA-56, KSA-10: BR-KSA-17) — a note
        # that reached this line has at least one of each, so neither cell is a placeholder.
        rows.append((REFERENCE_LABEL, _reference_cell(inv.billing_references)))
        rows.append((REASON_LABEL, _reason_cell(inv.note_reasons)))
    # The label comes from @schemeID and the value from cbc:ID. The summary table used to print the CODE as
    # the value (`السجل التجاري CRN`) — the same defect the party card had, measured in the text layer.
    for party, suffix in ((inv.seller, "للبائع"), (inv.buyer, "للمشتري")):
        ident = _identifier(party) if party is not None else None
        if ident:
            rows.append((f"{ident[0]} {suffix}", _plain(ident[1])))
    if inv.buyer is not None and inv.buyer.vat_number:
        rows.append(("الرقم الضريبي للمشتري", _plain(inv.buyer.vat_number)))
    rows.append(("العملة", _plain(inv.currency)))
    identifiers = _kv(rows)

    required = inv.mode == "standard"
    # The header and the body must name the same columns in the same order: one extra <th> fails
    # PDF/UA-1 7.2-43 "rows span different number of columns" (measured on the first build).
    head_cells = '<tr><th class="idx">#</th><th>الوصف</th><th class="num">الكمية</th><th class="num">سعر الوحدة</th>'
    if required:
        head_cells += '<th class="num">قبل الضريبة</th><th class="num">الضريبة</th>'
    else:
        # KSA-12: a simplified invoice prints every line's amount INCLUDING VAT (appendix 1, item 2).
        head_cells += '<th class="num">شامل ضريبة القيمة المضافة</th>'
    body = ""
    for line in inv.lines:
        cells = f'<td class="idx">{line.index}</td><td>{_plain(line.name)}</td>'
        cells += f'<td class="num">{_plain(line.quantity)}</td>'
        cells += f'<td class="num">{amount(line.unit_price)}</td>'
        if required:
            cells += (f'<td class="num">{amount(line.line_extension)}</td>'
                      f'<td class="num">{amount(line.vat_amount)}</td>')
        else:
            cells += f'<td class="num">{amount(line.amount_incl_vat)}</td>'
        body += f"<tr>{cells}</tr>"
    head_cells += "</tr>"

    totals = [("الإجمالي قبل الضريبة", inv.totals.tax_exclusive)]
    for allowance in inv.document_allowances:
        label = "خصم" if not allowance.is_charge else "رسوم"
        totals.append((label, allowance.amount))
    totals += [("ضريبة القيمة المضافة", inv.totals.vat_total),
               ("الإجمالي شاملًا الضريبة", inv.totals.tax_inclusive)]
    if inv.totals.prepaid is not None:
        totals.append(("المدفوع مقدمًا", inv.totals.prepaid))
    if inv.totals.rounding is not None:
        totals.append(("التقريب", inv.totals.rounding))
    rows = ""
    for label, value in totals:
        cls = ' class="grand"' if label.startswith("الإجمالي شاملًا") else ""
        rows += f'<tr{cls}><td class="label">{esc(label)}</td><td class="num">{amount(value)}</td></tr>'
    if inv.totals.payable is not None:
        rows += (f'<tr class="payable"><td class="label">المستحق</td>'
                 f'<td class="num">{amount(inv.totals.payable)}</td></tr>')

    statement = ""
    if not required:
        statement = ('<p class="statement">المبالغ أعلاه شاملة ضريبة القيمة المضافة.</p>')

    qr = ""
    if inv.qr_base64:
        # In the FLOW, not absolutely positioned: Chrome does not tag positioned text, and postprocess
        # refuses to hide untagged text as an artifact (measured: `standard-rounding` failed the build on
        # exactly that). In flow, the caption is ordinary tagged content.
        # The caption names the document it belongs to: a note's QR is the note's, and a reader hearing
        # `رمز الفاتورة` on a credit note is told the wrong object. A 388 keeps its two strings verbatim.
        qr_alt = "رمز الاستجابة السريعة للإشعار" if note else "رمز الاستجابة السريعة للفاتورة"
        qr_cap = "رمز الإشعار" if note else "رمز الفاتورة"
        qr = (f'<div class="qr"><img alt="{qr_alt}" '
              f'src="{_qr_data_uri(inv.qr_base64)}" /><div class="cap">{qr_cap}</div></div>')

    footer = ""
    if display.footer:
        footer = f"<footer>{esc(display.footer)}</footer>"

    # The numbering rule is appended INSIDE the style element and only when asked for: a single-page
    # document's markup stays character-for-character what it was before F3b.
    style_extra = f"\n{PAGE_NUMBER_CSS}" if page_numbers else ""

    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8" /><title>{esc(title)} {esc(inv.invoice_id)}</title>
<style>{faces}
{css}
{accent}{style_extra}</style></head>
<body>
{head}
<h2>{esc(SECTION_LABEL[inv.kind])}</h2>
{identifiers}
<h2>الأطراف</h2>
<div class="parties">{_party(inv.seller, 'البائع')}{_party(inv.buyer, 'المشتري')}</div>
<h2>البنود</h2>
<table class="lines"><thead>{head_cells}</thead><tbody>{body}</tbody></table>
<div class="settle"><div class="qr-slot">{qr}</div><div class="totals"><table><tbody>{rows}</tbody></table></div></div>
{footer}
</body></html>
"""
