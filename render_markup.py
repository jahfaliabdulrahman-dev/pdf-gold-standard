"""The markup handed to Chrome — one producer for the build and the gate.

A copy of what Chrome printed used to sit beside every build (`<out>.source.html`). A copy can go
missing, go stale, or belong to another build, and then the gate judges a document against text that
is not its own. This module derives that markup from the spec and the source template instead, so
both sides compute the same string: the build hashes it into `manifest.json` ("rendered_sha256") and
the gate recomputes it and compares.

Pure by design: no argv, no globals, no writes. `proj` defaults to this file's directory, so a
caller in `scripts/` gets the repository root without repeating the path.
"""
import base64
import functools
import io
import os
import re
from html import escape

_AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def arabic_digits(n: int) -> str:
    """The numeral as the documents print it (Arabic-Indic), so a spec never writes the count twice."""
    return str(int(n)).translate(_AR_DIGITS)


def _mime(path: str) -> str:
    return {".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf"}.get(
        os.path.splitext(path)[1], "font/ttf")


def _embed_css(css: str, font_dir: str) -> str:
    """Base64-embed every `url('file')` of a font stylesheet, so the print is offline and deterministic."""
    def _embed(m):
        fp = os.path.join(font_dir, m.group(1))
        with open(fp, "rb") as fh:
            payload = base64.b64encode(fh.read()).decode()
        return "url(data:" + _mime(fp) + ";base64," + payload + ")"
    return re.sub(r"url\('([^']+)'\)", _embed, css)


def _qr_datauri(url: str, dark: str = "#3d1a9e", light: str = "#ffffff") -> str:
    import segno
    q = segno.make(url, error="m")
    buf = io.BytesIO()
    q.save(buf, kind="svg", scale=10, border=2, dark=dark, light=light)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


def _art_for_print(path: str) -> bytes:
    """The art as embedded: capped at 300 dpi for its printed size. Source files stay untouched."""
    from PIL import Image
    target = (round(21.0 / 2.54 * 300), round(29.7 / 2.54 * 300))     # A4 at 300 dpi = 2480 x 3508
    im = Image.open(path)
    if im.width <= target[0] and im.height <= target[1]:
        with open(path, "rb") as fh:
            return fh.read()
    im = im.convert("RGB").resize(target, Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85, dpi=(300, 300))
    return buf.getvalue()


def markup_sha256(markup: str) -> str:
    """The hash the manifest carries and the gate recomputes — one function, one encoding.

    Hashing the string (not the bytes of a file written in text mode) keeps the two sides independent of
    newline translation on the platform that produced the file.
    """
    import hashlib
    return hashlib.sha256(markup.encode("utf-8")).hexdigest()


# A reading copy built BEFORE the PDF (so the PDF can embed it) cannot take its UUID or dcterms:modified
# from the PDF: the PDF does not exist yet, and the EPUB bytes are part of the PDF that would be hashed.
# Specs that embed the EPUB declare `EPUB_MODIFIED`; its identity is the rendered-markup hash that the
# manifest already binds to this build. One contract, read by the producer and the independent checker.
def reading_copy_identifier(spec, rendered: str) -> str:
    from uuid import NAMESPACE_URL, uuid5
    return f"urn:uuid:{uuid5(NAMESPACE_URL, f'pdf-gold-standard:{spec.DOC_TITLE}:{markup_sha256(rendered)}')}"


def reading_copy_identifier_from_sha(spec, rendered_sha: str) -> str:
    from uuid import NAMESPACE_URL, uuid5
    return f"urn:uuid:{uuid5(NAMESPACE_URL, f'pdf-gold-standard:{spec.DOC_TITLE}:{rendered_sha}')}"


def reading_copy_modified(spec) -> str:
    """The deterministic EPUB dcterms:modified declared by a pre-PDF reading-copy spec."""
    value = str(getattr(spec, "EPUB_MODIFIED", "") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        raise ValueError(f"{getattr(spec, '__name__', spec)!r} declares no valid EPUB_MODIFIED "
                         f"(YYYY-MM-DDThh:mm:ssZ): {value!r}")
    return value


# The pure, expensive steps are cached by their arguments. A file replaced inside one process is out of
# scope: a build reads each font/art file once, and nothing rewrites them mid-run.
_embed_css = functools.lru_cache(maxsize=8)(_embed_css)
_qr_datauri = functools.lru_cache(maxsize=64)(_qr_datauri)
_art_for_print = functools.lru_cache(maxsize=16)(_art_for_print)


def furniture_texts(markup: str) -> list[str]:
    """The text of every `.running-cat` block, whitespace-collapsed — one definition for the producer
    (which turns those blocks into `/Artifact /Pagination /Subtype /Header`) and the screen-reader gate
    (which checks that they are not in the structure tree)."""
    import html as _html

    out = []
    for match in re.finditer(r'<div[^>]*class="[^"]*\brunning-cat\b[^"]*"[^>]*>(.*?)</div>', markup,
                             flags=re.S | re.I):
        text = _html.unescape(re.sub(r"<[^>]+>", " ", match.group(1)))
        text = " ".join(text.split())
        if text:
            out.append(text)
    return out


def bug_report_rows(spec) -> str:
    """The report table, generated from the spec's one list — never typed into the HTML.

    Page 14's rows and its printed count used to be two independent truths: a ninth row added in the
    markup was invisible to the gate, and a deleted row left the count claiming eight. The markup now
    carries a placeholder, and this function is the only producer of the rows.
    """
    rows = getattr(spec, "BUG_REPORTS", None)
    if not rows:
        raise ValueError("the source prints {{BUG_REPORT_ROWS}} but the spec declares no BUG_REPORTS")
    out = []
    for engine, issue, rid in rows:
        out.append('<div class="brow" role="listitem"><div class="beng">' + escape(engine, quote=False) +
                   '</div><div class="bissue">' + escape(issue, quote=False) +
                   '</div><div class="bid">' + escape(rid, quote=False) + "</div></div>")
    return "".join(out)


def rendered_markup(spec, source_html: str, proj: str | None = None) -> str:
    """The exact markup this spec asks Chrome to print.

    The order of the substitutions is the order the build has always used; changing it would change
    the bytes, and the gate's whole job is to compare those bytes with the manifest's hash.
    """
    proj = proj or os.path.dirname(os.path.abspath(__file__))
    html = source_html
    fdir = os.path.join(proj, "fonts")
    if os.path.isdir(fdir):
        fcss = open(os.path.join(fdir, "fonts.css"), encoding="utf-8").read()
        html = html.replace("/*__FONTS__*/", _embed_css(fcss, fdir))
    ndir = os.path.join(proj, "najd")
    if "/*__FONTS_NAJD__*/" in html and os.path.isdir(ndir):
        ncss = open(os.path.join(ndir, "fonts.css"), encoding="utf-8").read()
        html = html.replace("/*__FONTS_NAJD__*/", _embed_css(ncss, ndir))
    html = re.sub(r"<link[^>]*fonts\.(?:googleapis|gstatic)\.com[^>]*>\s*", "", html)
    qr_dark = getattr(spec, "QR_DARK", "#3d1a9e")
    qr_light = getattr(spec, "QR_LIGHT", "#ffffff")
    for ph, url in getattr(spec, "QR_FIXED", []):
        html = html.replace(ph, _qr_datauri(url, qr_dark, qr_light))
    if "{{LINKS_CLAIM}}" in html:
        if not hasattr(spec, "LINKS_CLAIM"):
            raise ValueError("the source prints {{LINKS_CLAIM}} but the spec declares no LINKS_CLAIM")
        html = html.replace("{{LINKS_CLAIM}}", spec.LINKS_CLAIM)
    if "{{CHECKS_CLAIM}}" in html:
        # The check count is a claim about THIS variant too: the print copy declares eight fewer applicable
        # mutations but the SAME checks. It was typed as ٣٨ in three sources and went stale the moment a check
        # was added — the document then printed a number its own gate failed on. Derived from the spec.
        if not hasattr(spec, "GATE_CHECKS"):
            raise ValueError("the source prints {{CHECKS_CLAIM}} but the spec declares no GATE_CHECKS")
        html = html.replace("{{CHECKS_CLAIM}}", arabic_digits(spec.GATE_CHECKS))
    if "{{MUTATIONS_CLAIM}}" in html:
        # The mutation count is a claim about THIS variant: a print copy carries fewer applicable
        # mutations, and the printed number must be its own. Derived from the spec, never typed twice.
        if not hasattr(spec, "GATE_MUTATIONS"):
            raise ValueError("the source prints {{MUTATIONS_CLAIM}} but the spec declares no GATE_MUTATIONS")
        html = html.replace("{{MUTATIONS_CLAIM}}", arabic_digits(spec.GATE_MUTATIONS))
    if "{{INVOICE_CHECK_CLAIM}}" in html:
        # The invoice suite's own sealed count. 254 was typed into three places and survived a suite
        # that grew to 278; the page now prints the seal.
        if not hasattr(spec, "INVOICE_GATE_CHECKS"):
            raise ValueError("the source prints {{INVOICE_CHECK_CLAIM}} but the spec declares no INVOICE_GATE_CHECKS")
        html = html.replace("{{INVOICE_CHECK_CLAIM}}", arabic_digits(spec.INVOICE_GATE_CHECKS))
    if "{{INVOICE_TYPES_CLAIM}}" in html:
        if not hasattr(spec, "INVOICE_TYPES_CLAIM"):
            raise ValueError("the source prints {{INVOICE_TYPES_CLAIM}} but the spec declares no INVOICE_TYPES_CLAIM")
        html = html.replace("{{INVOICE_TYPES_CLAIM}}", spec.INVOICE_TYPES_CLAIM)
    if "{{BUG_REPORT_ROWS}}" in html:
        html = html.replace("{{BUG_REPORT_ROWS}}", bug_report_rows(spec))
    if "{{REPORTS_CLAIM}}" in html:
        if not getattr(spec, "BUG_REPORTS", None):
            raise ValueError("the source prints {{REPORTS_CLAIM}} but the spec declares no BUG_REPORTS")
        html = html.replace("{{REPORTS_CLAIM}}", arabic_digits(len(spec.BUG_REPORTS)))
    if "{{COPY_FRACTION_CLAIM}}" in html:
        if not hasattr(spec, "COPY_FRACTION_CLAIM"):
            raise ValueError("the source prints {{COPY_FRACTION_CLAIM}} but the spec declares no COPY_FRACTION_CLAIM")
        html = html.replace("{{COPY_FRACTION_CLAIM}}", spec.COPY_FRACTION_CLAIM)
    if "{{COPY_DOCS_CLAIM}}" in html:
        if not hasattr(spec, "COPY_DOCS_CLAIM"):
            raise ValueError("the source prints {{COPY_DOCS_CLAIM}} but the spec declares no COPY_DOCS_CLAIM")
        html = html.replace("{{COPY_DOCS_CLAIM}}", spec.COPY_DOCS_CLAIM)
    if "{{ATTACHMENTS_CLAIM}}" in html:
        # The number of attached files is not a claim to be read back: it is derived from the list the
        # producer actually attaches, so it cannot disagree with the file.
        if not getattr(spec, "ATTACHMENT_FILES", None):
            raise ValueError("the source prints {{ATTACHMENTS_CLAIM}} but the spec declares no ATTACHMENT_FILES")
        html = html.replace("{{ATTACHMENTS_CLAIM}}", arabic_digits(len(spec.ATTACHMENT_FILES)))
    if not getattr(spec, "NAV_VISIBLE", True):
        # A print copy carries no navigation chrome: the icons are ink on paper and take four click
        # targets that can never be clicked. Stripping the markup (not hiding it with CSS) removes both.
        cls = getattr(spec, "NAV_CLASS", None)
        if not cls:
            raise ValueError("the spec hides the navigation strip but declares no NAV_CLASS")
        html = re.sub(r'\s*<div class="%s">.*?</div>' % re.escape(cls), "", html, flags=re.S)
    for k, url in enumerate(getattr(spec, "REF_URLS", []), start=1):
        html = html.replace("{{QR_%d}}" % k, _qr_datauri(url, qr_dark, qr_light))
    # v2 generated-art layer: base64-embed local art so the print stays deterministic (Chrome renders
    # from a temp dir; relative paths would break).
    art = getattr(spec, "ART_FILES", None)
    if not art:
        raise ValueError("ART FILES: the spec declares none — every document names its own plates")
    for ph, fn in art:
        fp = fn if os.path.isabs(fn) else os.path.join(proj, "art", fn)
        # A declared plate that is absent used to be skipped in silence, leaving the placeholder in the
        # markup and failing much later as a blank page. The declaration is a contract: break it loudly.
        if not os.path.exists(fp):
            raise ValueError(f"ART FILES: {fn} is declared by the spec but missing at {fp}")
        if ph not in html:
            raise ValueError(f"ART FILES: placeholder {ph} for {fn} is not in the source HTML")
        payload = base64.b64encode(_art_for_print(fp)).decode()
        html = html.replace(ph, "data:image/jpeg;base64," + payload)
    if "{{ART_" in html:
        raise ValueError("ART FILES: an ART placeholder survived the substitution")
    if "{{QR_" in html:
        raise ValueError("QR: a QR placeholder survived — the spec declares fewer QR_FIXED / REF_URLS than the source prints")
    return html
