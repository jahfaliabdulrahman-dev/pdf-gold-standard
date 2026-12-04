"""Invoice model -> one A4 HTML page. Every printed value is read from the model, never recomputed.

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

from conformance.adapters.cells import cell, esc, ltr, no_substance

from .. import invoice as _pkg  # noqa: F401  (kept for the import-time licence gate)
from conformance.adapters import fonts

from .format import SCHEME_LABELS
from .model import Amount, Invoice, Party

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
TEMPLATE = os.path.join(PROJ, "templates", "invoice", "invoice.css")

RIYAL = "\u20c1"

#: The glyph is a symbol, not a letter: it must never take the bidi direction of the surrounding text.
_SYMBOL = f'<span class="riyal">{RIYAL}</span>'


@dataclass(frozen=True)
class SellerDisplay:
    """Presentation only — a logo, an accent colour, a footer line. No financial data, by contract."""

    logo: bytes | None = None
    logo_mime: str = "image/png"
    accent: str | None = None
    footer: str | None = None


def money(value: str) -> str:
    """The XML string with thousands separators added to its integer part. Nothing else changes."""
    sign = ""
    text = value
    if text[:1] in "+-":
        sign, text = text[0], text[1:]
    whole, dot, fraction = text.partition(".")
    whole = whole or "0"
    # group from the right, three digits at a time; a leading zero run is kept as written ("00.00")
    groups, index = [], len(whole)
    while index > 0:
        groups.append(whole[max(0, index - 3):index])
        index -= 3
    grouped = ",".join(reversed(groups))
    return f"{sign}{grouped}{dot}{fraction}"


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


def _mixed_identifier(value: str) -> bool:
    """An identifier that mixes Arabic letters with ASCII digits or hyphens — measured, not guessed.

    `فاتورة-2026-0001` is the one shape the two readers disagree about in OPPOSITE directions: the
    segmented form (`<span dir=rtl>فاتورة</span><span dir=ltr>-2026-0001</span>`) copies right in PDFium
    and reversed in PDFKit, and the single `dir=auto` form copies right in PDFKit and reversed in PDFium.
    Four constructs were measured; each repairs exactly one reader. So the template prints the segmented
    form — PDFium is Chrome, Edge and Android, and it is the reader the gate can see — and the PDFKit
    difference is declared as a limit with this exact scope (assignment §4-1c).
    """
    return (" " not in value and bool(ARABIC_CHAR.search(value))
            and bool(re.search(r"[0-9\-]", value)))


def _plain(value: str | None) -> str:
    """One XML value, isolated, as cell content — and every bilingual value as TWO visible lines.

    The rule is the owner's: one visible line carries one direction. PDFium assembles a page line from
    the text objects sorted by x (`cpdf_textpage.cpp`), cuts that visual buffer into direction segments,
    and then emits each segment — RTL segments character-reversed, LTR segments forward — after possibly
    reversing the WHOLE segment list, which it decides by COUNTING segments (`fx_bidi.cpp`). On a line
    that carries two strong directions the outcome therefore depends on how many segments the spaces
    happened to produce: measured on this template, the seller name came back "Test Company | اختبار
    شركة" (visual run order) while the buyer name came back "مؤسسة المشتري | Est Buyer." (reversed run
    list) — same page, same construct. Splitting the value into one line per direction removes the
    counting: a line with one strong direction has exactly one outcome, and it is the logical one.

    The split is on the LITERAL ` | ` and nothing else; the separator stays on the first line, so the
    two lines joined with one space are the XML string again. A value with no separator is untouched.
    """
    if value is None or no_substance(value):
        return "&#160;"
    head, marker, tail = value.partition(" | ")
    if marker:
        return (f'<span class="blk"><span class="bi" dir="auto">{esc(head)} |</span>'
                f'<span class="bi" dir="auto">{esc(tail)}</span></span>')
    if _mixed_identifier(value):
        # one run per script, each laid out in its own direction: see `_mixed_identifier`
        runs = "".join(f'<span dir="{direction}">{esc(run)}</span>' for run, direction in _segments(value))
        return f'<span class="blk">{runs}</span>'
    # `dir="auto"` per value: measured, not preferred. Forcing the page direction instead (`dir=rtl`
    # plus an isolate) is the tidier CSS, and it cost six `buyer.name` rows in PDFium — the reader's
    # segment count moved. The alignment that `auto` takes away is put back with `text-align` in the
    # stylesheet, which changes nothing about the bidi.
    return f'<span class="blk"><bdi dir="auto">{esc(value)}</bdi></span>'


def _address(values: list[str | None]) -> str:
    """One address element per visible line, in the XML's order — and NO comma between them.

    The comma was measured, not assumed. It is bidi class CS (weak), so PDFium copies it forward
    whatever the line's direction does to the runs around it, and on a digits-only part it came back
    MIRRORED — `،1234` instead of `1234،`, in both readers. It is the template's decoration, and a
    line break already separates the parts, so the decoration is dropped rather than tuned: a glyph
    that can only ever land on the wrong side is not worth a reader-specific trick.
    """
    kept = [v for v in values if v]
    lines = []
    for value in kept:
        head, marker, tail = value.partition(" | ")
        if marker:
            lines.append(f'<span class="blk"><span class="bi" dir="auto">{esc(head)} |</span>'
                         f'<span class="bi" dir="auto">{esc(tail)}</span></span>')
        else:
            lines.append(f'<span class="blk"><bdi dir="auto">{esc(value)}</bdi></span>')
    return "".join(lines)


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
    label = SCHEME_LABELS.get(code) or (f"معرّف ({code})" if code else "معرّف")
    return label, p.party_id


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
    parts = [p.building_number, p.street, p.district, p.city, p.postal_code, p.country_code]
    if any(parts):
        rows.append(("العنوان", _address(parts)))
    items = "".join(
        f'<dt{" class=\"wide\"" if key == "العنوان" else ""}>{esc(key)}</dt>'
        f'<dd{" class=\"wide\"" if key == "العنوان" else ""}>{value}</dd>'
        for key, value in rows)
    return f'<section><div class="label">{esc(label)}</div><div class="who">{_plain(p.registration_name)}</div><dl>{items}</dl></section>'


def _qr_data_uri(text: str) -> str:
    """The QR the issuer wrote in the XML, drawn — never generated from the template's own data."""
    qr = segno.make(text, error="m")
    return qr.png_data_uri(scale=10, border=1)


def _facts(rows: list[tuple[str, str]]) -> str:
    """The document's key facts: the label on its own line, the value under it, three to a row.

    The label is Arabic and several values are Latin or alphanumeric, so a label and its value on one
    baseline is a mixed line — the thing this change exists to remove. Stacking them costs one extra
    line per pair; packing three pairs across the sheet keeps the block from growing past the old
    two-column table.

    The label is 8.2pt and that is NOT a capacity trick: at the sheet's 9.6pt the same label, alone on its
    line, comes back from PDFium as `تاريخ اإ لصدار` — the lam-alef cluster split — on every document
    (measured: 149 exact falls to 133). The size is the one that survives a defect in `fix_text_layer`,
    which is named in the README and out of scope here. When that defect is fixed this label returns to
    9.6pt, and the row it costs is measured, not negotiated (N = 5 today).

    Plain `<div>`s, not a table: this is not two-dimensional data, so table semantics would be wrong
    (and would drag in TH/Scope rules that a layout has no answer for).
    """
    items = "".join(f'<div class="fact"><span class="k">{esc(k)}</span><span class="v">{v}</span></div>'
                    for k, v in rows if v)
    return f'<div class="facts">{items}</div>'


def render(inv: Invoice, display: SellerDisplay | None = None, *, css: str | None = None) -> str:
    display = display or SellerDisplay()
    css = css if css is not None else open(TEMPLATE, encoding="utf-8").read()
    kind = "فاتورة ضريبية" if inv.mode == "standard" else "فاتورة ضريبية مبسطة"

    faces = "\n".join(fonts.font_face_css(k) for k in ("plex", "plex-bold", "riyal"))
    accent = f":root {{ --accent: {display.accent}; }}" if display.accent else ""
    logo = ""
    if display.logo:
        logo = (f'<img class="logo" alt="شعار البائع" src="data:{display.logo_mime};base64,'
                f'{base64.b64encode(display.logo).decode()}" />')

    head = f"""<header>
  <div class="seller"><div class="account">{logo}</div>
    <div class="name">{_plain(inv.seller.registration_name)}</div>
  </div>
  <div class="doctitle"><h1 class="kind">{esc(kind)}</h1>
    <div class="meta">{esc(inv.currency)} · {esc(inv.issue_date)}</div></div>
</header>"""

    rows = [
        ("رقم الفاتورة", _plain(inv.invoice_id)),
        ("تاريخ الإصدار", _plain(inv.issue_date)),
        ("وقت الإصدار", _plain(inv.issue_time)),
        ("نوع الفاتورة", esc("قياسية" if inv.mode == "standard" else "مبسطة")),
        ("الرقم الضريبي للبائع", _plain(inv.seller.vat_number)),
    ]
    # The label comes from @schemeID and the value from cbc:ID. The summary table used to print the CODE as
    # the value (`السجل التجاري CRN`) — the same defect the party card had, measured in the text layer.
    for party, suffix in ((inv.seller, "للبائع"), (inv.buyer, "للمشتري")):
        ident = _identifier(party) if party is not None else None
        if ident:
            rows.append((f"{ident[0]} {suffix}", _plain(ident[1])))
    if inv.buyer is not None and inv.buyer.vat_number:
        rows.append(("الرقم الضريبي للمشتري", _plain(inv.buyer.vat_number)))
    rows.append(("العملة", _plain(inv.currency)))
    identifiers = _facts(rows)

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
        qr = (f'<div class="qr"><img alt="رمز الاستجابة السريعة للفاتورة" '
              f'src="{_qr_data_uri(inv.qr_base64)}" /><div class="cap">رمز الفاتورة</div></div>')

    footer = ""
    if display.footer:
        footer = f"<footer>{esc(display.footer)}</footer>"

    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8" /><title>{esc(kind)} {esc(inv.invoice_id)}</title>
<style>{faces}
{css}
{accent}</style></head>
<body>
{head}
<h2>بيانات الفاتورة</h2>
{identifiers}
<h2>الأطراف</h2>
<div class="parties">{_party(inv.seller, 'البائع')}{_party(inv.buyer, 'المشتري')}</div>
<h2>البنود</h2>
<table class="lines"><thead>{head_cells}</thead><tbody>{body}</tbody></table>
<div class="settle"><div class="qr-slot">{qr}</div><div class="totals"><table><tbody>{rows}</tbody></table></div></div>
{footer}
</body></html>
"""
