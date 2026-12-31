"""The Arabic report — the surface a non-developer reads (and what an interview receives).

Rules it enforces by construction:
  · no «PASS», no percentage, no quality score: the blind report says a risk level, a confidence and the
    named evidence behind them;
  · every reader that ran is listed with its version, and every reader that could not run is listed with
    its reason — a report that silently dropped a reader would be a measurement of a different matrix;
  · every reported page number comes from the reader's own page texts (`page: null` when it cannot be
    located, never a guess);
  · the declared reader limits are printed as declarations about the READER, with the sentence that says
    they do not count against the file.
"""
import re

LEVEL_AR = {"low": "منخفض", "medium": "متوسط", "high": "عالٍ"}
# The reader's working name, in the words a customer knows it by. Used when a statement has to name who voted.
READER_AR = {"pdfium": "PDFium (Chrome)", "pdfjs": "pdf.js (Firefox)", "pdfminer": "pdfminer",
             "poppler": "poppler", "mupdf": "MuPDF", "pdfkit": "PDFKit (Preview)"}


ORDER_AR = {"reversed": "معكوس", "logical": "سليم", "inconclusive": "غير حاسم"}

# TXT-8: the kind of an error in words a customer reads beside the machine token.
KIND_AR = {
    "reordered": "معاد الترتيب",
    "wrong-char": "حرف خاطئ",
    "missing-char": "حرف ناقص",
    "extra-char": "حرف زائد",
    "mixed": "أخطاء أحرف مختلطة",
    "split": "كلمة مقطوعة",
    "glued": "كلمات ملتصقة",
    "space-moved": "مسافة انتقلت",
    "displaced": "في غير موضعها",
    "missing-word": "كلمة ناقصة",
    "extra-word": "كلمة زائدة",
}
REVERSAL_AR = {"full": "كامل", "partial": "جزئي"}
ERRORS_MD_LIMIT = 200


def _error_line(e: dict) -> str:
    kind = e["kind"]
    label = KIND_AR.get(kind, kind)
    if e.get("reversal"):
        label += f" ({REVERSAL_AR.get(e['reversal'], e['reversal'])})"
    where = "المتن" if e.get("where") == "body" else "الرأس/التذييل"
    head = "—" if e.get("page") is None else f"ص {e['page']}، س {e['line']}"
    if kind == "missing-word":
        anchor = ("بعد آخر كلمة صحيحة" if e.get("anchor") == "after"
                  else "في البداية — لا موضع سابق")
        body = f"المرجع «{e.get('expected')}» · {anchor}"
    elif kind == "extra-word":
        body = f"القارئ «{e.get('got')}»"
    else:
        body = f"المرجع «{e.get('expected')}» · القارئ «{e.get('got')}»"
        if kind == "displaced":
            after = e.get("expected_after")
            body += f" · موضعها الصحيح بعد «{after}»" if after is not None else " · موضعها الصحيح في البداية"
    ctx = f" · السطر: {_code(e['line_text'])}" if e.get("line_text") else ""
    return f"- {head} · `{kind}` ({label}) · {where}: {body}{ctx}"


def _errors_section(cert: dict) -> list[str]:
    """TXT-8/CHK-8: the counts table then the errors, per reader, in the reader's own pages.

    The JSON certificate carries the full list with no cap; the Markdown may stop at 200 per reader, and
    when it does it says how many remain and where they are found (`readers.<name>.errors`).
    """
    if not any("errors" in r for r in cert["readers"].values()):
        return []
    out = ["", "## الأخطاء — بالحرف (CHK-8)", "",
           "كل خطأ بموضعه في نص القارئ نفسه: `page` صفحة القارئ، و`line` من `splitlines()` على نص الصفحة "
           "الخام (ليس السطر المرئي بالضرورة). `where` إسناد مرجّح من المحاذاة (المتن أو الرأس/التذييل). "
           "مجموع `chars` ليس مسافة Levenshtein.", ""]
    for name, r in cert["readers"].items():
        errs = r.get("errors")
        if errs is None:
            reason = r.get("errors_reason")
            if reason == "furniture-not-supplied":
                why = ("الملف يحمل نص `/Artifact /Pagination` ولم يُعطَ مرجعه — أعطِ `--furniture-truth FILE` "
                       "لتصنيف الأخطاء.")
            else:
                why = f"لم تُصنَّف الأخطاء ({reason})."
            out += [f"### `{name}` — لا قائمة أخطاء", "", why, ""]
            continue
        out.append(f"### `{name}` — {len(errs)} خطأ")
        if r.get("errors_reason") == "furniture-marking-mismatch":
            out.append("القائمة فارغة لأن أحرف مرجع الرأس/التذييل لا تساوي أحرف ما وُسم `/Artifact /Pagination` "
                       "— الخطأ في وسم الملف لا في نصّه.")
        if not errs:
            out += ["", "لا أخطاء.", ""]
            continue
        counts = r.get("error_counts") or {}
        by_kind = counts.get("by_kind") or {}
        by_chars = counts.get("by_chars") or {}
        out += ["", "| النوع | العدد |", "|---|---|"]
        for kind in KIND_AR:
            if by_kind.get(kind):
                out.append(f"| `{kind}` ({KIND_AR[kind]}) | {by_kind[kind]} |")
        out += ["", "| الأحرف | `missing` | `extra` | `wrong` | `moved` |", "|---|---|---|---|---|",
                f"| العدد | {by_chars.get('missing', 0)} | {by_chars.get('extra', 0)} | "
                f"{by_chars.get('wrong', 0)} | {by_chars.get('moved', 0)} |", ""]
        out += [_error_line(e) for e in errs[:ERRORS_MD_LIMIT]]
        if len(errs) > ERRORS_MD_LIMIT:
            out += ["", f"… وبقي {len(errs) - ERRORS_MD_LIMIT} خطأ — القائمة الكاملة في شهادة JSON تحت "
                        f"`readers.{name}.errors`."]
        out.append("")
    return out


def _copy_order_section(report: dict) -> list[str]:
    """The copy-order table, near the header, in every report — built from `copy_order`, never from a literal.

    The reversal is a property of the reader's copy: the same file is reversed in some programs and logical in
    others. So this section names the programs. It never says the file is the problem, and it never disappears
    when nothing is reversed — a table that only appears on bad news is a verdict wearing a table's clothes.
    """
    order = report.get("copy_order") or {}
    rows = order.get("rows") or []
    if not rows:
        return []
    def names(key):
        return "، ".join(READER_AR.get(n, n) for n in order.get(key) or [])
    parts = []
    if order.get("reversed"):
        parts.append("عند النسخ يخرج النص معكوسًا في: " + names("reversed"))
    if order.get("logical"):
        parts.append("ويخرج سليمًا في: " + names("logical"))
    if order.get("inconclusive"):
        parts.append("ولم يحسم الأمر في: " + names("inconclusive"))
    head = "؛ ".join(parts) if parts else "لم يُقرأ الملف بعد."
    out = ["## ترتيب النص عند النسخ", "", head + ".",
           "الانعكاس صفة نسخة القارئ لا عيب في الملف: التقرير يسمّي البرامج ولا يتّهم الملف.", "",
           "| القارئ | عند النسخ | الدرجة | مقلوبة الحروف |", "|---|---|---|---|"]
    for row in rows:
        score = row.get("score")
        # BIDI: a signed number in an RTL table renders as «0.61+» without an isolate, which reads as a
        # different number to an Arabic eye. LRI…PDI fences it so the sign stays where it was written.
        shown = "—" if score is None else f"\u2066{score:+.2f}\u2069"
        # WORDS: the order column answers for the line, this one for the words inside it. A reader that was
        # not judged gets a dash — a zero it did not earn would read as «this program is fine» on a file
        # nobody could judge.
        words = row.get("words_judged")
        revd = row.get("letters_reversed")
        letters = "—" if not words or revd is None else f"{revd} من {words} كلمة"
        out.append(f"| {_cell(READER_AR.get(row['reader'], row['reader']))} | "
                   f"{ORDER_AR.get(row['order'], row['order'])} | {shown} | {letters} |")
    missing = order.get("missing") or {}
    if missing:
        reasons = (report.get("missing_reasons") or {})
        out += ["", "**غير مثبَّت:** " + "؛ ".join(
            f"`{n}` ({reasons.get(n) or why})" for n, why in missing.items())
                + " — لم يُقرأ، فغيابه ليس ترتيبًا سليمًا."]
    out.append("")
    return out


CONF_AR = {"low": "منخفضة", "medium": "متوسطة", "high": "عالية"}


def _statement(sig: dict) -> str:
    """A signal's sentence for a human: Arabic where a sentence is a claim, the machine's `detail` elsewhere."""
    if sig["id"] == "visual-order":
        # A reader-level orientation signal: the COPY is reversed for this reader, and the score says so with
        # the sign convention a reader of the table can check (+1 reversed, −1 logical).
        score = (sig.get("evidence") or {}).get("score")
        shown = "—" if score is None else f"{score:+.2f}"
        return (f"يعيد النص معكوسًا عند النسخ (الدرجة {shown}؛ +1 معكوس، −1 منطقي) — "
                f"صفّ هذا القارئ في جدول «ترتيب النص عند النسخ»")
    if sig["id"] == "letter-reversal":
        # One line, two numbers, no page and no word: the customer's question is «will my employee paste
        # garbage?», and the answer is how many of how many words come out letter-reversed. The sentence is
        # built by the checker (single source) and imported here rather than copied, so the branch that fired
        # and the sentence that prints can never disagree. TWO causes, two sentences: every program reverses
        # these words, or this one does — blaming five programs for a file's defect sends the customer to fix
        # the wrong thing, and blaming the file when one reader disagrees hides a reader.
        from .blind import letter_reversal_file_sentence, letter_reversal_sentence
        numbers = sig.get("evidence") or {}
        return (letter_reversal_file_sentence(numbers) if sig.get("cause") == "file"
                else letter_reversal_sentence(numbers))
    if sig["id"] == "segment-order":
        # The judge is the page, so the sentence says so: a reader whose line reverses what the page shows.
        # The page and the segment number are numbers only — the place a human can look at.
        ev = sig.get("evidence") or {}
        # `runs`, not lines: a line with a Latin word between two Arabic runs carries two. `band` is the visual
        # line a human opens the PDF at; `line` is the encoded band*1000+run and is not a text line.
        return (f"{ev.get('runs', '؟')} موضعًا يخرج فيه ترتيب الكلمات معكوسًا عمّا يظهر على الصفحة "
                f"(المرجع: مواضع الحروف على الصفحة، لا تصويت قرّاء؛ أوّلها ص {ev.get('page', '؟')}، "
                f"شريط {ev.get('band', '؟')})")
    return sig["detail"]


def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _code(text) -> str:
    """A Markdown code span that survives backticks in the excerpt.

    A single backtick pair breaks as soon as the excerpt carries one; the fence is therefore one backtick
    longer than the longest run in the text (CommonMark), with a space when the text itself starts or ends
    with a backtick.
    """
    value = str(text)
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", value)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if value.startswith("`") or value.endswith("`") else ""
    return f"{fence}{pad}{value}{pad}{fence}"


def render_blind(report: dict) -> str:
    risk = report["risk"]
    file_claim = risk["file"]
    withheld = file_claim.get("level") is None
    voters, floor, declared = file_claim.get("voters"), risk.get("floor"), (report.get("majority") or {}).get("declared")
    # The report's own sentence for a withheld verdict is English (it is the machine field); the Markdown is
    # Arabic and composes its own from the numbers, because a customer reads this page, not the JSON.
    withheld_ar = (f"لا حكم — قرأ {voters} من {declared or '؟'}، والحكم على الملف يحتاج {floor or '؟'} قرّاء"
                   if withheld else "")
    def cause_ar(signal: dict) -> str:
        # With no file verdict there is no «file cause» to print: a withheld signal is judged per reader.
        if signal.get("cause") == "file" and not withheld:
            return "الملف"
        return "القارئ"
    reader_top = max(list(risk["readers"].values()) + ["low"], key=lambda lv: {"low": 0, "medium": 1, "high": 2}[lv])
    lines = [f"# فحص النسخ العربي — تقرير تشخيصي",
             "",
             f"**الملف:** `{report['file']['sha256'][:16]}…` · {report['file']['bytes']:,} بايت · "
             f"{report['file']['pages']} صفحة",
             (f"**حكم الملف:** {LEVEL_AR[risk['file']['level']]} · "
              f"**الثقة:** {CONF_AR[risk['file']['confidence']]}"
              if not withheld else
              # A withheld verdict is NOT «low»: a reader that prints «منخفض» for «we could not judge» is the
              # PASS this mode forbids. The sentence is Arabic and built from the numbers.
              f"**حكم الملف:** {withheld_ar}"),
             (f"**أعلى خطر لدى قارئ:** {LEVEL_AR[reader_top]}"
              + (" · السبب: " + " و".join(
                  sorted({cause_ar(s)
                          for r in report["readers"].values() if r["risk"] == reader_top
                          for s in r["signals"] if s["level"] == reader_top}))
                 if reader_top != "low" else "")),
             ("" if risk["file"].get("level") == "high"
              else ("**ملاحظة:** لا حكم على الملف؛ الإشارات أدناه تُحسب على أداة النسخ، وثبّت القرّاء الغائبين "
                    "ليصدر الحكم." if withheld else
                    "**ملاحظة:** إشارات القرّاء أدناه تُحسب على أداة النسخ، لا على الملف.")),
             ""]
    lines += _copy_order_section(report)
    lines += ["## القرّاء", "", "| القارئ | الإصدار | الخطر | الثقة | الإشارات |", "|---|---|---|---|---|"]
    for name, r in report["readers"].items():
        ids = "، ".join(sorted({s["id"] for s in r["signals"]})) or "—"
        lines.append(f"| {name} | {_cell(r['version'])} | {LEVEL_AR[r['risk']]} | "
                     f"{CONF_AR[r['confidence']]} | {ids} |")
    nos = [n for n, r in report["readers"].items() if r.get("pages") == "unsupported"]
    if nos:
        lines += ["", "**بلا رقم صفحة:** " + "، ".join(f"`{n}`" for n in nos)
                  + " — يقرأ النص لكنه لا يسمّي صفحاته، فأمثلته بلا رقم صفحة."]
    if report["missing_readers"]:
        # The class alone («ImportError») tells a customer nothing they can act on; the reason does, and it is
        # the path-scrubbed one (`why_reason`), so the privacy rule still holds.
        reasons = report.get("missing_reasons") or {}
        lines += ["", "**لم يعمل:** " + "؛ ".join(
            f"`{n}`: {reasons.get(n) or why}" for n, why in report["missing_readers"].items())]
    lines += ["", "## إشارات الملف", ""]
    held = [s for s in report["signals"] if not s.get("withheld_from_file_level")]
    withheld_here = [s for s in report["signals"] if s.get("withheld_from_file_level")]
    if held:
        lines += ["| الإشارة | المستوى | الثقة | البيان |", "|---|---|---|---|"]
        for s in held:
            lines.append(f"| `{s['id']}` | {LEVEL_AR[s['level']]} | {CONF_AR[s['confidence']]} | "
                         f"{_cell(_statement(s))} |")
    elif not withheld_here:
        lines.append("لا إشارة على الملف: غطاء ToUnicode مكتمل، ولا أشكال عرض، ولا أرقام مخالفة.")
    if withheld_here:
        # Its own section, not a footnote: a signal nobody was allowed to promote to the file must not be read
        # as a file verdict that merely looks quiet.
        lines += ["", f"### إشارات محجوبة عن حكم الملف — محجوب: {voters} من {floor} قرّاء", "",
                  "| الإشارة | مستوى القارئ | البيان |", "|---|---|---|"]
        for s in withheld_here:
            lines.append(f"| `{s['id']}` | {LEVEL_AR[s['level']]} | {_cell(_statement(s))} |")
    per_reader = [(n, r) for n, r in report["readers"].items() if r["signals"]]
    if per_reader:
        lines += ["", "## إشارات القرّاء وأمثلة", ""]
        for name, r in per_reader:
            lines.append(f"### {name} — {LEVEL_AR[r['risk']]}")
            for s in r["signals"]:
                tag = cause_ar(s)
                if s.get("withheld_from_file_level"):
                    tag = f"{tag} — محجوب عن حكم الملف: {voters} من {floor}"
                lines.append(f"- `{s['id']}` ({LEVEL_AR[s['level']]}, {tag}): {_statement(s)}")
            for ex in r["examples"]:
                where = f"ص {ex['page']}" if ex["page"] else "صفحة غير محددة"
                lines.append(f"  - {where}: {_code(ex['text'])}")
            lines.append("")
    lines += ["## حدود قرّاء معلنة (تُعلَن ولا تُحسب على الملف)", ""]
    if report["known_limits"]:
        for lim in report["known_limits"]:
            state = ("ينطبق" if lim["kind"] == "limit" else "مُعاد إنتاجه") if lim["applies"] else "مرفوض"
            on = (f" · مُثبت على {lim['measured_on']}" if lim.get("measured_on")
                  and lim["measured_on"] != lim["version"] else "")
            lines.append(f"- `{lim['id']}` — {lim['reader']} {lim['version']} ({state}){on}: {lim['statement']}")
    else:
        lines.append("- لا حدّ معلن ينطبق على هذه البيئة.")
    lines += ["", "## ما لا يعنيه هذا التقرير", ""]
    lines += [f"- {sentence}" for sentence in report["not_judged"]]
    lines += ["", f"*فاحص النسخ العربي {report['tool']['version']} · "
                  f"`{report['tool']['commit'][:12]}` · arafix {report['tool']['arafix']}*", ""]
    return "\n".join(lines)


def render_reference(cert: dict) -> str:
    source = cert.get("source") or {}
    lines = ["# شهادة مطابقة نصّية — الوضع المرجعي", "",
             f"**الحكم:** {cert['verdict']} — {cert['verdict_detail']}",
             f"**الملف:** `{cert['file']['sha256'][:16]}…` · {cert['file']['pages']} صفحة"]
    if source.get("kind") == "truth":
        lines.append(f"**النصّ المرجعي:** `{str(source.get('text_sha256') or source.get('sha256'))[:16]}…` · "
                     f"{source['chars']} محرفًا"
                     + (f" · {source['name']}" if source.get("name") else ""))
    else:
        lines.append(f"**الحالة:** {source.get('case')} ({source.get('category')})")
    lines += ["", "## القرّاء", "",
              "| القارئ | الإصدار | مطابقة تامة | word_f1 | الترتيب | الأرقام | بلا تشكيل | الثقة |",
              "|---|---|---|---|---|---|---|---|"]
    for name, r in cert["readers"].items():
        lines.append(f"| {name} | {_cell(r['version'])} | {r['exact']:.0f} | {r['word_f1']:.3f} | "
                     f"{r['order']:.3f} | {r['digit_runs']:.3f} | {r['skeleton_exact']:.0f} | "
                     f"{CONF_AR.get(r.get('confidence'), '—')} |")
    if cert["tier1_unavailable"]:
        lines += ["", "**قارئ أساسي غائب:** " + "؛ ".join(f"{u['reader']}: {u['reason'][:80]}"
                                                         for u in cert["tier1_unavailable"])]
    missing = cert.get("missing_readers") or {}
    if missing:
        lines += ["", "**قرّاء لم يعملوا:** " + "؛ ".join(f"`{n}`: {why[:80]}" for n, why in missing.items())]
    examples = [(n, r) for n, r in cert["readers"].items() if r.get("examples")]
    if examples:
        lines += ["", "**أمثلة (حتى 5 لكل قارئ · الصفحة null لأن النصّ الحرّ بلا بنية صفحات):**"]
        for name, r in examples:
            lines.append(f"- `{name}`: " + " · ".join(f"«{ex['text']}»" for ex in r["examples"]))
    lines += _errors_section(cert)
    lines += ["", "## الفحوص", "", "| الفحص | الحالة | البيان |", "|---|---|---|"]
    for c in cert["checks"]:
        # the TXT-7 checks print in full: `pagination-excluded` IS the per-page list of what was excluded,
        # and a human is asked to review it (the 160-char cap is for one-line reasons elsewhere);
        # `artifact-nesting` names the words too.
        limit = len(c["reason"]) if (c["id"].startswith("pagination") or c["id"] == "artifact-nesting") else 160
        lines.append(f"| `{c['id']}` | {c['status']} | {_cell(c['reason'][:limit])} |")
    if cert.get("claims"):
        lines += ["", "## الادعاءات المقاسة", "",
                  f"PDF/UA-1: {cert['claims']['pdfua']} · PDF/A: {cert['claims']['pdfa']}"]
    lines += ["", "## ما لا يعنيه هذا التقرير", "",
              f"- {cert['not_checked']['note']}",
              "- الشهادة لا تُثبت المنتِج: هويّة خط الإنتاج مُعلنة لا مقيسة.",
              ""]
    return "\n".join(lines)
