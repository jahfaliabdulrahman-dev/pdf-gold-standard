# arabic-pdf-check · فاحص النسخ العربي

أداة سطر أوامر تقرأ **أي PDF من أي منتِج** وتقول أين ينكسر نسخ العربية، **ولكل قارئ على حدة**:
PDFium (Chrome/Edge) · PDFKit (Preview على macOS) · MuPDF · poppler · pdfminer · pdf.js (Node، Apache-2.0).

تعمل من **حزمة مثبّتة (wheel)** ومن أي مجلد، بلا حاجة إلى مستودع في المسار. طبقة رقيقة فوق `conformance/`:
القرّاء، والمقاييس، والتطبيع، وفحص ToUnicode، والحدود المعلنة — كلها مستوردة، لا نسخة ثانية منها. والدليل:
`arabic_pdf_check/tests/test_isolation.py`.

## أمر مساند: الكلمات الملتصقة والمقطوعة

```bash
arabic-pdf-check words FILE.pdf --truth TEXT.txt [-o words.json]
```

يقارن كلمات كل صفحة (فواصل الصفحات `\f` في ملف النص) بكلمات كل قارئ متاح، ويسمّي ما التصق وما انقطع. بلا
فواصل صفحات تُقارَن الوثيقة جملةً. **رمز الخروج:** `0` لا شيء في PDFium · `1` في PDFium التصاق أو قطع (بقية
القرّاء تُعرض ولا تحكم) · `2` رُفض (ملف نص لا يُقرأ، PDFium غير متاح، أو عدد صفحات النص يخالف الوثيقة).

## وضعان

| الوضع | الأمر | المخرج |
|---|---|---|
| **أعمى** — بلا نص مصدر | `arabic-pdf-check check FILE.pdf` | إشارات مسمّاة + مستوى خطر (منخفض/متوسط/عالٍ) + ثقة، **بلا نسبة مئوية وبلا PASS** |
| **مرجعي** — بنص مصدر | `arabic-pdf-check verify FILE.pdf --truth TEXT.txt` | `certificate/2` — الشهادة نفسها التي يصدرها بوّابة المدوّنة، بمصدر نصّ حرّ بدل حالة |

```bash
python3.12 -m venv .venv && source .venv/bin/activate
python3 -m pip install .                          # يبني الـwheel ويثبّته: التبعيات المشحونة وحدها + الأمر arabic-pdf-check
# أو من ملف wheel مبنيّ: python3 -m pip install arabic_pdf_check-*.whl
# اختياري: قارئ MuPDF (PyMuPDF بترخيص AGPLv3 أو تجاري — ليس جزءًا من التبعيات المشحونة)
python3 -m pip install '.[mupdf]'
# القارئ الرابع على Linux (والخامس على macOS): pdf.js — يحتاج Node.js (أي LTS) وأمرًا صريحًا يشغّل npm ci
# من القفل المشحون في مجلد الكاش (لا داخل site-packages). لا تنزيل تلقائي أثناء check.
arabic-pdf-check install-pdfjs

arabic-pdf-check install-pdfjs يعمل على macOS/Linux؛ على Windows يُرفض بسبب واضح لغياب `fcntl.flock`.

arabic-pdf-check check invoice.pdf -o invoice.report.json --md invoice.report.md
arabic-pdf-check verify invoice.pdf --truth invoice.txt -o invoice.cert.json --md invoice.cert.md
arabic-pdf-check verify invoice.pdf --truth invoice.txt \
    --furniture-truth header-footer.txt -o invoice.cert.json   # TXT-7: نصّ الرأس/التذييل وحده
arabic-pdf-check controls --refresh                   # يشغّل الضوابط مرة ويخزّنها؛ `check` لا يشغّلها
arabic-pdf-check manifest                            # العتبات وأمر إنتاجها + حالة ضوابط الحدود
```

**TXT-7 في `verify`:** نصّ ما هو موسوم `/Artifact` بنوع `/Pagination` (الرأس والتذييل) يُستبعد من المقارنة
الحرفية — بشرط أن يطابق نصُّه **وحده** نصًّا مرجعيًّا مستقلًّا (`--furniture-truth FILE`) بالتطابق نفسه: كلمات
القارئ تشابكٌ (interleaving) لكلمات النص المرجعي وكلمات مرجع الرأس/التذييل، كلٌّ بترتيبه، بلا زيادة ولا نقص،
وأحرف المرجع = أحرف ما دخل `/Artifact /Pagination` في الملف. **وبلا هذا المرجع لا تُدّعى المطابقة**: `exact`
يبقى 0 و`pagination-text: na` («لم يُفحص») والحكم ليس PASS (CHK-2، AGT-6). لا شرط تكرار: ما يظهر على صفحة
واحدة يُستبعد كذلك ويُسمّى في التقرير باسمه وصفحته للمراجعة (`pagination-excluded`). ومحتوى حقيقي وُسم زخرفة
يرسب: `pagination-content` (كل `/Artifact` ولو بلا نوع) و`artifact-nesting` (نصّ يحمل `/MCID` داخل `/Artifact`
أو `/Artifact` داخل نص موسوم). القاعدة في `docs/checker-v0/pagination.md`.

إن غاب `node`/`npm` يقول `install-pdfjs` ورسالة القارئ ما ينقص وكيف يُثبَّت. ضابط `pdfium-rtl-row-order`
يقرأ ملف ضابط محفوظًا ومشحونًا (`conformance/readers/controls/pdfium-row-order-fixture.pdf`) وبصمته
ثابتة، فلا يحتاج Chrome ولا أدوات المنتِج وقت `--refresh`؛ لذلك يعمل الضابطان في الـwheel المستقل ويعيد
`controls --refresh` النتيجة `2 stored, 0 refused`. إعادة توليد الملف (`--write-fixture`) إجراء منتِج
على نسخة المستودع فقط ويحتاج Chrome (`CHROME_PATH`) و`scripts/fix_text_layer.py` و`postprocess.py`.

هوية الكود: الـwheel يختم رقم الالتزام وقت البناء (عبر `setuptools-scm`) في `conformance/_version.py`
ويقرؤه وقت التشغيل؛ لا يقرأ git أبدًا. نسخة المطوّر (بلا ملف مخزون) تقرأ git فقط بعد التحقق أن جذر المستودع
هو مستودع هذا المشروع، فلا تلتقط التزام مستودع مستخدم آخر.

`requirements.txt` في جذر المستودع هو قائمة **المنتِج** (بناء PDF، ومولّد الملفات المزروعة، وضوابط MuPDF)،
وفيها PyMuPDF. **لا تستعمله لتثبيت الفاحص:** `pip install .` وحدها تكفي، ويصير قارئ MuPDF «غير متاح»
بسببه المعلن في كل تقرير. `test_packaging.py` يفشل إن عاد أي ترخيص AGPL إلى التبعيات المشحونة.

`check` يطبع تقرير Markdown العربي إن لم تُعطِ `-o`/`--md`. `verify` يعيد 0 عند `PASS` و1 عند `FAIL`
و2 عند الرفض — كشهادة `conformance certify`.

## الإشارات (الوضع الأعمى)

| # | id | ماذا تقيس | المستوى |
|---|---|---|---|
| 1 | `tounicode-gaps` | خط مركّب بلا ToUnicode، أو رموز مرسومة بلا قيمة، أو خريطة إلى PUA/`U+FFFD`/`0000`/`FEFF`، أو `.notdef`. **خريطة فارغة وحدها ليست حكمًا:** إن أعادت الأغلبية نصًّا معجميًا سليمًا فهي تحذير «قارئ لا يستنتج من الخط سينسخ فراغًا» | عالٍ (أو متوسط عند الاسترداد) |
| 2 | `presentation-forms` | نسبة أشكال العرض `FB50–FDFF`/`FE70–FEFF` في الطبقة أو في نصّ قارئ | عالٍ |
| 3 | `visual-order` | ترتيب مقلوب: **أغلبية من قرأ فعلًا** (need = ⌊n/2⌋+1، وn عدد القرّاء الذين قرؤوا؛ المصفوفة المعلنة 5) ⇒ السبب الملف؛ أقل ⇒ السبب القارئ. تجاوز معلن لقاعدة ST-5 «3 من 5» مع جدول قلب منشور في `docs/checker-v0/06-plan-2026-11-24.md` | عالٍ |
| 4 | `lexical-validity` | كلمات كل قارئ: نسبة التشكيلات العربية (≥3 حروف) الموجودة في معجم، بالترتيب أو بالعكس؛ عالٍ إذا فشلت **أغلبية** القرّاء، وإلا فخطر ذلك القارئ. لا يُحكم على قراءة أقل من 20 تشكيلة | عالٍ |
| 5 | `reader-disagreement` | صفحة يعيدها قارئ فارغة ويقرؤها قارئان أو أكثر (الشكل الحتمي الوحيد) | عالٍ |
| 6 | `numerals-persian` / `numerals-mixed` | أرقام فارسية، أو رقم يخلط نظامين (دوال البوّابة نفسها) | عالٍ / متوسط |
| 7 | `no-text-layer` | لا طبقة نصية قابلة للنسخ (مسح ضوئي) — **إضافة معلنة** على الإشارات الست في التكليف: الملف بلا طبقة لا يُنسخ منه شيء، ولا يُصلح بـOCR | عالٍ |
| 8 | `tounicode-unparsable` | خريطة ToUnicode لم تُحلَّل كاملة (بنية مكسورة، أو `UseCMap` غير محلول، أو سقف 65,536 نطاقًا) — لا تُستبدل بـ`{}` بصمت | عالٍ |
| 9 | `reader-failure` | قارئ انهار أو تجاوز **120 ثانية** (مهلة معلنة) — يُسمّى في `failed_readers` ولا يُسقط حساب الأغلبية؛ لكل قارئ فاشل إشارة | متوسط |

**الأغلبية:** `need = ⌊عدد من قرأ / 2⌋ + 1`، ولا حكم بملف إذا قرأ أقل من قارئين. كتلة `majority` في
التقرير تطبع `declared` (المصفوفة: ٥) و`readers.read` و`readers.needed` لكل إشارة. القاعدة القديمة
«٣ من ٥» **مُتجاوَزة ومعلَنة**، لا صامتة.

**الحكم على مستويين:** `risk.file` (الملف) و`risk.readers.<name>` (أداة النسخ). حدّ قارئ معلن يفسّر
خطر ذلك القارئ ولا يرفع حكم الملف — نصّ التكليف «تُعلَن ولا تُحسب على الملف».

## العتبات والأدلة

- القيم في `thresholds.json` **مشتقة** من `scripts/checker_measure.py`، ومكتوب معها أمرها و`measured_at`.
- المخرجات المودعة: `docs/checker-v0/measurements/` — المزروعة الخمس، والمجموعة النظيفة (4 مستندات +
  66 حالة)، وتوزيع مجلد المالك (تجميعي فقط، بلا أسماء).
- **المعجم:** `conformance/data/ar_words_wiki50k.txt.gz` — أعلى 50,000 كلمة من قائمة تكرار ويكيبيديا العربية
  (`arwiki-2022-08-29`، التزام مثبّت)؛ النص CC-BY-SA والقائمة MIT. يبقى `ar_words_50k.txt.gz` (FrequencyWords /
  OpenSubtitles) كخط أساس للمقارنة. البناء: `scripts/build_wiki_lexicon.py`، والتقرير:
  `docs/checker-v0/08-pr2-evidence-2026-11-24.md`.
  رخصة المحتوى CC-BY-SA كما في `conformance/data/LICENSE-ar_words.txt` (ملف FrequencyWords يبقى 4.0)،
  والقراءة عبر
  `conformance/checks/lexical.py` وحده. معجم arafix المضمَّن (1,716 كلمة لأجل لام-ألف) قيس ورُفض: يعرف
  0.1–3.1% من كلمات مستند عربي سليم، فلا يفصل سليمًا من مشوّه.
- إشارة لا تنفصل عن النظيف بفاصل ≥ 0.2 **لا تُشحن**. مثال مُعلن: الشكل المتري لخلاف القرّاء رُفض لأن
  أدنى تشابه بين قرّاء نظيفين بلغ 0.0 في حالات قصيرة.
- كاشف الانعكاس `arafix` (MIT، بلا تبعيّات) عبر غلاف واحد `conformance/checks/visual_order.py`؛ مقياسه
  وفرقه عن تعريف التكليف في `docs/checker-v0/00-sources.md` §3.

## الخصوصية

المعالجة في الذاكرة: لا نسخة من الملف ولا ملف مؤقت يكتبه الفاحص. التقرير يحمل `sha256` والحجم وعدد
الصفحات، ولا يحمل المسار؛ والمقتطفات ≤ 5 لكل قارئ و≤ 80 محرفًا. `tests/test_privacy.py` يثبت ذلك بخطّاف
تدقيق على الكتابة، لا بجملة في توثيق.

## ما لا يفعله

- لا إصلاح، ولا OCR، ولا واجهة ويب، ولا Acrobat (خارج v0).
- لا يحكم على رسم الحروف — يقرأ طبقة النص لا الشكل المرئي.
- ليس حكم PDF/UA ولا PDF/A؛ الشهادة المرجعية تعلن ما لم يُفحص.
