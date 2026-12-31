# معيار PDF الذهبي 🜔 · PDF Gold Standard

معيار إنتاج ملفات PDF تفاعلية عربية بجودة دار نشر: أزرار تنقل دائمة، فهرس جانبي
ثنائي المستويات (١٧ مدخلًا)، اتجاه RTL أصيل، وفن مولّد ثلاثي الأبعاد — من HTML مصمم إلى PDF نهائي.

[![Build PDF](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/actions/workflows/build-pdf.yml/badge.svg)](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/actions/workflows/build-pdf.yml)

**⬇️ التحميل المباشر:**
[الدليل المرجعي — الإصدار ٣٫٢ (PDF)](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/latest/download/guide-v3-ar.pdf) ·
[الدليل المرجعي — نسخة القراءة الصوتية (EPUB 3.3)](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/latest/download/guide-reading-copy.epub) ·
[«الحرف المقلوب» — التقرير (PDF)](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/latest/download/report.pdf) ·
[«الحرف المقلوب» — نسخة القراءة الصوتية (EPUB 3.3)](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/latest/download/report-reading-copy.epub)

**فاحص النسخ العربي (CLI):** [التعليمات والتثبيت](arabic_pdf_check/README.md) — يقرأ أي PDF ويسمّي كل خطأ نسخ وموضعه ولكل قارئ.

الطريقة الأولى — `pipx` يعزل الفاحص في بيئته وحدها، أو البديل بيئة `venv` خاصة؛ لا تثبّته في بيئة المستخدم العامة لأنه يثبّت نسخ `pypdfium2` و`rapidfuzz` و`fonttools` المحددة للقياس وقد تغيّر نسخًا تحتاجها أدوات أخرى:

```bash
pipx install https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/checker-v0.1.0/arabic_pdf_check-0.1.0-py3-none-any.whl
```

![غلاف الدليل](docs/images/cover.jpg)

## ماذا يوجد هنا؟

| المسار | الوصف |
|---|---|
| `docs/PDF-Gold-Standard.md` | **المعيار المرجعي** — فحص جنائي كامل لدليل مرجعي حقيقي: 155 رابطاً، 38 مدخلاً، أزرار بمواضع بكسلية |
| `docs/recipes/` | **الوصفات الموثقة (5)**: الطبقة التفاعلية · الفن المولّد · المعيار المهني · تقاطعات الطباعة · تدقيق PDF الجنائي |
| `docs/automation-plan.md` | **خطة الأتمتة** — بوابة الاختيار، تحليل سير العمل، الحوكمة، مؤشرات KPI (وفق دليل الأتمتة) |
| `skill/arabic-rtl-pdf/` و`skill/arabic-rtl-epub/` | **المهارتان — المصدر الوحيد لكلٍّ منهما** (SKILL.md + مراجع). لا تنسخهما: وجّه الوكيل إلى مجلدي `skill/` (انظر «مزامنة المهارتين») |
| `nav_spec.py` | **رقم واحد لكل شيء**: الفهرس، مواضع الأزرار ووجهاتها، صفوف المحتويات، الخطوط المسموحة — يبني منه `build.py` ويفحص عليه البوابة |
| `scripts/verify_pdf.py` + `scripts/gate_selftest.py` | **بوابة التسليم** واختبارها الذاتي (٤٢ فحصاً، منها فحص يقرأ بكسلات الأزرار وشكل كل أيقونة · ٦٥ عطلاً مزروعاً في الاختبار الذاتي + ٤ أعطال معزولة وضابط موجب واحد للفحوص الجديدة في `scripts/test_gate_mutations_extra.py`، كلها يجب أن تُحتجز) |
| `scripts/axe_gate.py` + `tools/axe/` | **بوابة التباين** بـaxe-core 4.10.2 (مثبّت محلياً): صفر مخالفة `color-contrast` خطيرة/حرجة، وكل عقدة `incomplete` تُطبع بسببها، و`color:var(--c-gold)` ممنوع في النص — والطفرة تعيد `#B8893A` فتفشل بالاسم |
| `scripts/verapdf_gate.py` + `scripts/claim_probe.py` | **بوابة المطابقة**: veraPDF مقابل أساس كل مستند (`3b` · `ua1` · `4f`) — لا قاعدة جديدة ولا استثناء ميت ولا قاعدة مُصلحة تعود · و`claim_probe` يقيس على نسخة ما يبقى لو أُعلن الادعاء |
| `scripts/test_vocalised.py` + `tests/` | **اختبار النص المشكول**: فقرتان مشكولتان من مخرج Chrome الخام يجب أن تُنسخا مطابقتين بعد `fix_text_layer.py` (والخام يجب أن يفشل) |
| `docs/layers/CONTRACT.md` + `scripts/table_separator.py` + `scripts/acrobat_gate.py` | **عقد طبقات قارئات الشاشة وفاصل الجداول (`F-5`)**: الطبقات الست ومن يقرأ كل طبقة وحارسها، والفاصل غير المرئي `3 Tr` بعد كل خلية جدول موسومة، وبوابة Acrobat الحية على الماك (صفر كلمة مكسورة/معكوسة/مكررة) |
| `scripts/reading_copy.py` + `scripts/check_reading_copy.py` + `scripts/reading_audit.py` | **نسخ القراءة الصوتية `EPUB 3.3 + Accessibility 1.1`**: مولّد من الترميز المصيّر، وفاحص مستقل بـ١٥ حارسًا + `EPUBCheck 5.4.0` + `Ace 1.4.6`، وتدقيق @Voice السبعة، ونقاء النص |
| `guide-v3.html` + `build.py` | **المصدر**: صفحات HTML مصممة → `python3 build.py guide-v3.html out.pdf` (الترميز الذي يُسلَّم لـChrome يشتقّه `render_markup.py` من المواصفة والمصدر — لا نسخة محفوظة بجانب المخرج) |
| `report-v1.html` + `report_spec.py` | **الوثيقة الثانية**: «الحرف المقلوب» — ١٧ صفحة، مواصفتها وحدها (`PDF_SPEC=report_spec`)، تُبنى بنفس البوابة والاختبار الذاتي |
| `spec_loader.py` + `<name>_spec.py` | **المواصفة لكل مستند**: `PDF_SPEC` يختار الملف، والبناء والبوابة والاختبار الذاتي يقرؤون منه واحدًا (لا مواصفة مكرّرة في الكود) |
| `postprocess.py` + `conformance/pdfops.py` | **المرحلة ٥**: تسميات الصفحات، المنافذ المسمّاة، XMP، OutputIntent، المرفقات (`manifest.json` و`features.toml` وأساس veraPDF — بلا مرفق مصدر)، وسم الروابط — وعمليات الرسم المشتركة بين المنتِج والبوابة |
| `arabic_pdf_check/` | **فاحص النسخ العربي v0**: أداة CLI تقول أين ينكسر نسخ العربية ولكل قارئ — وضع أعمى (إشارات ومستوى خطر) ووضع مرجعي (`certificate/3` بنصّ حرّ وقائمة أخطاء بنوعها وموضعها). طبقة رقيقة فوق `conformance/`: [README](arabic_pdf_check/README.md) · [الأدلة](docs/checker-v0/) |
| `features.toml` + `verapdf-baseline*.toml` | **الميزان**: كل ميزة معلنة يُفحص وجودها · وأساس veraPDF لكل مستند (‏`-report`، `-najd`) |
| `pdfium-shaping/` + `artifacts/` | **أرشيف البحث**: لقطة `hb_probe` (ليست الترقيع) · وصور أدلة الاستخراج |
| `gen_art.py` | توليد فن الأغلفة (OpenRouter Image API — `gemini-3-pro-image`) |
| `fonts/` | IBM Plex Sans Arabic + Amiri (SIL OFL 1.1) — تُضمَّن base64 في البناء |
| [آخر إصدار](https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/latest) | المخرج النهائي (17 صفحة · 64 رابطاً حياً · ≈ 2.24 MiB · PDF/A-3b + PDF/UA-1) — النسخة المنشورة الوحيدة، يبنيها CI عند كل وسم `v*`. لا نسخة PDF داخل المستودع: نسخة `main` تُبنى بـ`python3 build.py guide-v3.html out.pdf` |

## مزامنة المهارتين (مصدر واحد)

هذا المستودع هو المرجع الوحيد لمهارتَي `arabic-rtl-pdf` و`arabic-rtl-epub`. أي تعديل يتم هنا أولاً، ويمر على البوابة واختبارها الذاتي في CI.

- **Hermes:** أضف مجلد `skill/` من نسخة المستودع المحلية إلى `skills.external_dirs` في `~/.hermes/config.yaml`، واحذف أي نسخة بنفس الاسم من `~/.hermes/skills/` (النسخة المحلية تتقدم على المجلد الخارجي).
- **Gemini CLI:** وجّه الوكيل إلى مجلدي `skill/arabic-rtl-pdf/` و`skill/arabic-rtl-epub/` في نسخة المستودع، أو اربط كلاً منهما باسمه داخل `~/.gemini/config/skills/` بدل نسخ منفصلة (`ln -sfn <repo>/skill/arabic-rtl-pdf ~/.gemini/config/skills/arabic-rtl-pdf`).
- **Claude:** تُحدَّث نسختا المهارتين في الحساب من هذين المجلدين بعد كل تغيير.
- **التحقق:** `diff -r skill/arabic-rtl-pdf <نسخة الوكيل>` و`diff -r skill/arabic-rtl-epub <نسخة الوكيل>` لا يُظهران فرقاً.

## كيف تبني؟

```bash
python3.12 -m venv .venv && source .venv/bin/activate   # نسخة Python التي يستخدمها CI
python3 -m pip install -r requirements.txt
# Chrome مثبّت الإصدار: النسخة في conformance/chrome_pin.py. بدونه لا يبني — لا بديل صامت إلى Chrome النظامي.
npx --yes @puppeteer/browsers install chrome@157.0.8103.78 --path "$HOME/.cache/cft"
export CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
python3 build.py guide-v3.html out.pdf
PDF_SPEC=report_spec python3 build.py report-v1.html report.pdf   # الوثيقة الثانية، بنفس البوابة
```

كل وثيقة تحمل مواصفتها: `nav_spec.py` للدليل، و`report_spec.py` للتقرير، و`report_print_spec.py` لنسخة الطباعة،
و`najd_spec.py` لعيّنة نجد، و`najd_gift_spec.py` لهدية «مجلة نَجْد» — يختارها `PDF_SPEC` أو `--spec`، ويقرؤها البناء
والبوابة والاختبار الذاتي من مكان واحد (`spec_loader.py`). الأرقام المقاسة (حبر كل صفحة، كلماتها، صورها) تُولَّد بـ`scripts/calibrate.py`، لا تُكتب يدويًا.
ومحرّك الرسم نفسه مثبّت: `conformance.chrome_pin.CHROME_VERSION` — البناء يقرأ `CHROME_PATH` وحده ويرفض أي إصدار آخر بالاسم،
لأن Skia هي التي تكتب طبقة النص التي تُرقَّع وتُقاس (مسارات ‎darwin/arm64‎؛ غيّر المسار حسب معماريتك).

**نسخ القراءة الصوتية** تُشتق من الترميز المصيّر نفسه وترتبط تشفيريا بالملفات المبنية:

```bash
python3 scripts/reading_copy.py dist/guide/guide-v3-ar.pdf dist/guide.epub --spec nav_spec
python3 scripts/check_reading_copy.py dist/guide.epub --source-pdf dist/guide/guide-v3-ar.pdf --spec nav_spec \
  --epubcheck /tmp/epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6" --json dist/check-guide.json
python3 scripts/check_reading_purity.py dist/guide.epub --spec nav_spec
python3 scripts/reading_audit.py dist/guide/guide-v3-ar.pdf --spec nav_spec --baseline docs/reading-copy/late-heading-baseline.json

# هدية «مجلة نَجْد» — نفس السلسلة، بمفتاح najd_gift_spec (الـEPUB يضمّن subset من Najd للعرض الخاص؛ granted:false)
python3 scripts/reading_copy.py najd-gift.pdf najd-gift-reading-copy.epub --spec najd_gift_spec
python3 scripts/check_reading_copy.py najd-gift-reading-copy.epub --source-pdf najd-gift.pdf --spec najd_gift_spec \
  --epubcheck /tmp/epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6" --json check-najd-gift.json
python3 scripts/check_reading_purity.py najd-gift-reading-copy.epub --spec najd_gift_spec
# اختبار الطفرات الكامل بما فيه ست طفرات الخطوط المضمّنة (الخط المحلي):
READING_COPY_EMBED_PDF=najd-gift.pdf python3 scripts/test_reading_copy.py
python3 scripts/reading_audit.py najd-gift.pdf --spec najd_gift_spec --baseline docs/reading-copy/late-heading-baseline.json \
  --expect lone-punctuation=0 --expect orphan-fragment=0 --expect rotated-text-drop-risk=0 --expect late-heading=13 \
  --expect sibling-split-risk=0 --expect weird-char=0 --expect missing-source-text=0
```

**CI (macOS)** يبني الدليل والتقرير ويشغّل عليهما البوابة والاختبار الذاتي وveraPDF و`claim_probe`، ثم اختبار النص المشكول،
وبوابة قارئات الشاشة، ونسخ القراءة الصوتية بـ`EPUBCheck 5.4.0 -u` و`Ace 1.4.6 -E` و`check_reading_copy` (١٥ حارسًا) والنقاء والتدقيق.
وبوابة التباين (axe-core) تعمل على ترميز المصدر للدليل والتقرير ونسخة الطباعة ونجد — خط نجد لا يُشحن، والتباين لا يعتمد على الخط.
**نجد لا يُبنى في CI** (خطه غير مشحون)، فأوامره إلزامية محليًا قبل أي دمج:

```bash
PDF_SPEC=najd_spec python3 build.py najd.html najd.pdf
PDF_SPEC=najd_spec python3 scripts/axe_gate.py
PDF_SPEC=najd_spec python3 scripts/verify_pdf.py najd.pdf
PDF_SPEC=najd_spec python3 scripts/gate_selftest.py najd.pdf      # 59/59 (5 معلنة لكائنات غائبة)
PDF_SPEC=najd_spec python3 scripts/verapdf_gate.py najd.pdf 3b ua1
PDF_SPEC=najd_spec python3 scripts/claim_probe.py najd.pdf --check

# هدية «مجلة نَجْد — العدد التذكاري الخاص» (١٦ صفحة) — خط نجد محلي أيضًا
PDF_SPEC=najd_gift_spec python3 build.py
PDF_SPEC=najd_gift_spec python3 scripts/verify_pdf.py
PDF_SPEC=najd_gift_spec python3 scripts/gate_selftest.py --jobs 4
PDF_SPEC=najd_gift_spec python3 -m verapdf_gate
PDF_SPEC=najd_gift_spec python3 scripts/claim_probe.py --check
PDF_SPEC=najd_gift_spec python3 scripts/axe_gate.py --selftest
PDF_SPEC=najd_gift_spec python3 scripts/screen_reader.py
PDF_SPEC=najd_gift_spec python3 scripts/acrobat_gate.py
PDF_SPEC=najd_gift_spec python3 scripts/table_separator.py
PDF_SPEC=najd_gift_spec python3 scripts/najd_gift_facts.py
```

الخطوط تُضمَّن محلياً والبناء حتمي المحتوى بلا إنترنت (النص والصفحات والروابط نفسها في كل بناء؛ البايتات تختلف بتاريخ الإنشاء). يتطلب Google Chrome (طباعة headless).

## ما يميز المخرج؟

- **٦٤ رابطاً حياً** — أربعة أزرار تنقل دائمة مقترنة بتسميات عربية واضحة (التالي · السابق · الفهرس · الغلاف)، وفهرس تفاعلي، ورموز استجابة، مع خطي `Amiri` و`IBM Plex Sans Arabic` وبطاقة مراجعة تفاعلية عربية (`AcroForm` بـ٣ حقول)
- **فهرس جانبي** بمستويين (١٧ مدخلًا) في شريط أي قارئ PDF
- **نسخة قراءة صوتية** (`EPUB 3.3` + `Accessibility 1.1`) مشتقة من المصدر نفسه، مفحوصة بـ`EPUBCheck 5.4.0` (صفر خطأ/تحذير؛ ويُقبل CSS-028 فقط للخطوط المضمّنة — w3c/epubcheck#1741) و`Ace 1.4.6` (صفر فشل) ومربوطة تشفيريًا بالـPDF
- **طبقة قارئات الشاشة** موثقة في `docs/layers/CONTRACT.md` (الطبقات الست وحارس كل منها)، مع فاصل الجداول غير المرئي `F-5` وبوابة Acrobat الحية على الماك (صفر كلمة مكسورة أو معكوسة أو مكررة)
- **صفحات مستقلة** (`/SinglePage`) + اتجاه قراءة `R2L` مثل المرجع الأصلي
- **Tagged PDF** (`/MarkInfo Marked` + شجرة بنية + `Lang=ar`) و**نسخ عربي سليم**: `scripts/fix_text_layer.py` يعيد بناء طبقة النص بعد Chrome (كل شكل يحمل حرفاً واحداً) دون تغيير الرسم — ٩٨٫٨٪ من الكلمات بترتيبها في Preview (استدعاء 0.988 وتسلسل 0.949، ومصفوفة 6 قراء مع محرك `MuPDF` بتسلسل 0.924). الحدود الباقية في ROADMAP
- **فن مولّد**: غلاف وأغلفة فواصل وحقيبة خلفية بهوية الزمرد والذهب المعتّق والورق العاجي ضمن عائلة بصرية واحدة
- **مطابقة مُعلنة ومُثبتة**: الدليل (الإصدار ٣٫٢) و«الحرف المقلوب» وعيّنة نجد جميعها تعلن `PDF/A-3b` و`PDF/UA-1` في XMP، و`veraPDF` يعطيها **صفر مخالفة** تحت الادعاءين — والبوابة ترفض أي إعلان ما دام خط الأساس يسجّل مخالفة

## المهارتان الجاهزتان (Hermes + Gemini CLI + Claude)

`skill/arabic-rtl-pdf/` و`skill/arabic-rtl-epub/` هما المهارتان التشغيليتان الكاملتان اللتان تُديران هذا الخط من البداية للنهاية —
قواعد القرار، الوصفة، تقاطعاتها، تدقيق أي PDF مرجعي جنائياً، وبناء/فحص EPUB 3.3 العربي. لا تنسخهما — وجّه الوكيل إلى مجلد
`skill/` (انظر «مزامنة المهارتين»). مثال Hermes في `~/.hermes/config.yaml`:

```yaml
skills:
  external_dirs:
    - ~/Projects/pdf-gold-standard/skill
```

## الوثائق الخمس

```bash
PDF_SPEC=report_spec       python build.py report-v1.html report.pdf        # نسخة الشاشة (٦٣ رابطًا)
PDF_SPEC=report_print_spec python build.py report-v1.html report-print.pdf  # نسخة الطباعة (١١ رابطًا، بلا أزرار)
PDF_SPEC=najd_spec         python build.py najd.html najd.pdf               # عيّنة خط نجد (لا حقول كتابة)
PDF_SPEC=najd_gift_spec    python build.py najd-gift.html najd-gift.pdf     # هدية «مجلة نَجْد» (١٦ صفحة، صفحة نسخ واستماع بلا حقول)
```

ملفّات خط نجد لا تُرفَق بالمستودع (ترخيصها «كل الحقوق محفوظة»)؛ ضعها في `najd/` محليًا لبناء المستند.

## خارطة الطريق

[ROADMAP.md](ROADMAP.md) — مراجعة دمج ١٧ نوفمبر · المتبقي بالأولوية · حدود معروفة مقاسة · طبقة نص عربية صحيحة · ثيمات (١٧ متغيراً + فحص تباين).

## English

Arabic-first pipeline producing genuinely interactive PDFs (nav buttons, a two-level 17-entry bookmark
index, RTL reading direction) from designed HTML: HTML → Chrome headless → PyMuPDF interactivity layer.
Content-deterministic, offline, font-embedded. A delivery gate (42 checks, 65 planted faults in the self-test + 4 isolated phase-2 faults and 1 positive control; the reading-copy negative-mutation suite adds the embedded-font controls — 66/66 negative controls on the embedded run) and veraPDF baselines per document guard every build; the Guide (Edition 3.2, `guide-v3-ar.pdf`),
the Report, the Najd specimen, and the Najd gift magazine all declare PDF/A-3b + PDF/UA-1 and measure zero violations.
The same source derives EPUB 3.3 + Accessibility 1.1 reading copies (`guide-reading-copy.epub` /
`report-reading-copy.epub`) checked by 15 independent guards, EPUBCheck 5.4.0 (`0/0/0`; CSS-028-only usage notices are permitted when a spec declares `EPUB_EMBED_FONTS`, w3c/epubcheck#1741) and
Ace 1.4.6 (`0 failed assertions`), cryptographically bound to their PDFs. Screen-reader layers and the F-5 invisible
table separator are documented in `docs/layers/CONTRACT.md` and gated by `scripts/screen_reader.py`,
`scripts/table_separator.py` and the macOS `scripts/acrobat_gate.py` (zero broken/reversed/repeated
words). The forensic standard behind it: `docs/PDF-Gold-Standard.md`.
Both unified operating skills live under `skill/arabic-rtl-pdf/` and `skill/arabic-rtl-epub/` — point
your agent at those directories (Hermes: `skills.external_dirs`; Gemini CLI: `~/.gemini/config/skills/`) instead
of copying them, so there is one source.

MIT © 2026 Abdulrahman Jahfali
