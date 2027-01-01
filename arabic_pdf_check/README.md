# arabic-pdf-check · فاحص النسخ العربي

أداة سطر أوامر تقرأ **أي PDF من أي منتِج** وتقول أين ينكسر نسخ العربية، **ولكل قارئ على حدة**:
PDFium (Chrome/Edge) · PDFKit (Preview على macOS) · MuPDF · poppler · pdfminer · pdf.js (Node، Apache-2.0).

تعمل من **حزمة مثبّتة (wheel)** ومن أي مجلد، بلا حاجة إلى مستودع في المسار. طبقة رقيقة فوق `conformance/`:
القرّاء، والمقاييس، والتطبيع، وفحص ToUnicode، والحدود المعلنة — كلها مستوردة، لا نسخة ثانية منها. والدليل:
`arabic_pdf_check/tests/test_isolation.py`.

## التثبيت

الطريقة الأولى — من PyPI (من الإصدار 0.2.0)، و`pipx` يعزل الفاحص في بيئته وحدها:

```bash
pipx install arabic-pdf-check
arabic-pdf-check install-pdfjs
arabic-pdf-check controls --refresh
```

بلا `pipx`؟ [دليل تثبيت pipx](https://pipx.pypa.io/stable/how-to/install-pipx.html). وإن كان بايثون الافتراضي عندك أقدم من 3.11: `pipx install --python python3.12 arabic-pdf-check`.

الطريقة الثانية — من إصدار GitHub بملف الـwheel نفسه:

```bash
pipx install https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/checker-v0.2.0/arabic_pdf_check-0.2.0-py3-none-any.whl
arabic-pdf-check install-pdfjs
arabic-pdf-check controls --refresh
```

الطريقة الثالثة — بيئة `venv` خاصة:

```bash
python3.12 -m venv .venv    # أو أي بايثون 3.11 فأعلى
source .venv/bin/activate
python -m pip install https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/checker-v0.2.0/arabic_pdf_check-0.2.0-py3-none-any.whl
arabic-pdf-check install-pdfjs
arabic-pdf-check controls --refresh
```

**لا تثبّته في بيئة المستخدم العامة:** الفاحص يثبّت نسخ `pypdfium2` و`rapidfuzz` و`fonttools` المحددة عمدًا للقياس، وقد تغيّر نسخًا تحتاجها أدوات أخرى؛ العزل هو العلاج.

**المتطلبات:**

- **Python 3.11 فأعلى.** بايثون 3.9 المشحون مع macOS لا يكفي.
- **حكم `check` على الملف يحتاج أربعة قرّاء.** لينكس: `pdfium` و`pdfminer` ومعهما `poppler` و`pdf.js`. ماك:
  `pdfium` و`pdfminer` و`PDFKit` (يحتاج `swift`، وتكفي أدوات سطر الأوامر من Xcode) ومعها `poppler` أو
  `pdf.js`. ومن دون الأربعة يعرض الإشارات ويقول «لا حكم». أما `verify` فيعمل بأقل من ذلك.
- **`pdf.js` يحتاج Node.js 22.13 فأعلى** كما في `package-lock.json` المشحون.
- **ماك بمعالج Apple وmacOS 15 فأعلى:** `pikepdf==10.18.1` لا ينشر ملفًا جاهزًا لغيرهما من ماك. ويندوز
  لم يُختبر.

`arabic-pdf-check install-pdfjs` يعمل على macOS/Linux؛ على Windows يُرفض بسبب واضح لغياب `fcntl.flock`.

**للمطوّر — التثبيت من المستودع:**

```bash
python3.12 -m venv .venv && source .venv/bin/activate
python3 -m pip install .                          # يبني الـwheel ويثبّته: التبعيات المشحونة وحدها + الأمر arabic-pdf-check
# أو من ملف wheel مبنيّ: python3 -m pip install arabic_pdf_check-*.whl
# اختياري: قارئ MuPDF (PyMuPDF بترخيص AGPLv3 أو تجاري — ليس جزءًا من التبعيات المشحونة)
python3 -m pip install '.[mupdf]'
arabic-pdf-check install-pdfjs
```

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
| **مرجعي** — بنص مصدر | `arabic-pdf-check verify FILE.pdf --truth TEXT.txt` | `certificate/3` — الشهادة نفسها التي يصدرها بوّابة المدوّنة، بمصدر نصّ حرّ بدل حالة، وقائمة **كل** خطأ بنوعه وموضعه (صفحة وسطر) وعدّه بالأحرف |

```bash
arabic-pdf-check check invoice.pdf -o invoice.report.json --md invoice.report.md
arabic-pdf-check verify invoice.pdf --truth invoice.txt -o invoice.cert.json --md invoice.cert.md
arabic-pdf-check verify invoice.pdf --truth invoice.txt \
    --furniture-truth header-footer.txt -o invoice.cert.json   # TXT-7: نصّ الرأس/التذييل وحده
arabic-pdf-check controls --refresh                   # يشغّل الضوابط مرة ويخزّنها؛ `check` لا يشغّلها
arabic-pdf-check manifest                            # العتبات وأمر إنتاجها + حالة ضوابط الحدود
arabic-pdf-check validate invoice.cert.json invoice.pdf --recheck --truth invoice.txt
```

السطر الأخير يعيد فحص الشهادة على الملف، ويحتاج النص المرجعي نفسه.

**TXT-7 في `verify`:** نصّ ما هو موسوم `/Artifact` بنوع `/Pagination` (الرأس والتذييل) يُستبعد من المقارنة
الحرفية — بشرط أن يطابق نصُّه **وحده** نصًّا مرجعيًّا مستقلًّا (`--furniture-truth FILE`) بالتطابق نفسه: كلمات
القارئ تشابكٌ (interleaving) لكلمات النص المرجعي وكلمات مرجع الرأس/التذييل، كلٌّ بترتيبه، بلا زيادة ولا نقص،
وأحرف المرجع = أحرف ما دخل `/Artifact /Pagination` في الملف. **وبلا هذا المرجع لا تُدّعى المطابقة**: `exact`
يبقى 0 و`pagination-text: na` («لم يُفحص») والحكم ليس PASS (CHK-2، AGT-6). لا شرط تكرار: ما يظهر على صفحة
واحدة يُستبعد كذلك ويُسمّى في التقرير باسمه وصفحته للمراجعة (`pagination-excluded`). ومحتوى حقيقي وُسم زخرفة
يرسب: `pagination-content` (كل `/Artifact` ولو بلا نوع) و`artifact-nesting` (نصّ يحمل `/MCID` داخل `/Artifact`
أو `/Artifact` داخل نص موسوم). القاعدة في `docs/checker-v0/pagination.md`.

## الأخطاء — TXT-8 وCHK-8

لكل قارئ في `certificate/3` قائمة `errors` — **كل** خطأ في TXT-7، بموضعه ونوعه، لا درجة إجمالية — و`error_counts`
(بالنوع وبالأحرف)، تُحلّان محل `examples` في `/2`. الحكم `PASS`/`FAIL` و`exact` لا يتغيّران: القائمة تشرح الحكم
ولا تصنعه. `error_counts` يساوي `null` حين تكون `errors` ‏`null`، لا أصفارًا.

- **الأنواع:** `reordered` (ومعه `reversal: full|partial`)، `wrong-char`، `missing-char`، `extra-char`، `mixed`،
  `split`، `glued`، `space-moved`، `displaced` (ومعه `expected_after`)، `missing-word` (ومعه `anchor: after|start`)،
  `extra-word`. والمقارنة كلماتٍ ثم أحرفًا بمحاذاة `Indel` للكلمات (أكثر كلمات مطابقة، فلا تُسمّى كلمة في مكانها
  «منقولة») و`Levenshtein` داخل الزوج؛ والنقل والالتصاق يطبّقهما هذا المستودع فوق المكتبة.
- **الموضع:** `page` صفحة القارئ (من `pages_many`) و`line` من `splitlines()` على **نص الصفحة الخام** للقارئ،
  يبدأ من 1 والأسطر الفارغة معدودة — سطر نص القارئ لا السطر المرئي بالضرورة. وهو موضع أول كلمة من `got`؛
  والكلمة الناقصة بـ`anchor: after` مع موضع آخر كلمة صحيحة قبلها في القسم نفسه، أو `anchor: start` وبلا موضع
  («لا تخترع موضعًا»). `line_text` نافذة من 80 حرفًا **حول** `got` لا أول 80. و`where` (`body`/`furniture`)
  إسناد مرجّح من محاذاة القارئ مع مرجع الرأس/التذييل ثم المتن (أو بالعكس).
- **العدّ بالأحرف (CHK-8):** `chars` ‏`{missing, extra, wrong, moved}`: من عمليات الأحرف للأخطاء الحرفية
  و`mixed`؛ أحرف الكلمة للكلمة الناقصة/الزائدة؛ مسافة لكل فاصل في `glued`/`split` (والمسافات المفقودة
  والجديدة في `space-moved`)؛ أحرف الكلمات المنقولة في `moved` وحده لـ`reordered`/`displaced`.
  **مجموع `chars` ليس مسافة Levenshtein.**
- **الجداول:** `ref_index`/`got_index` مدى `[بداية، نهاية)` كلماتٍ في مرجع القسم (النص أو مرجع الرأس/التذييل)
  وفي كلمات القارئ في القسم نفسه (والطرف الغائب مدى فارغ عند موضع الإدراج)؛ ومنهما تُعاد البناء.
  `codepoints` للطرفين دائمًا مع أخطاء الأحرف و`mixed`، ومع أي خطأ غيّر `sanitize_line` أحد طرفيه.
- **متى تكون فارغة أو null:** `exact == 1` ← `[]`؛ وفي الملف نص `/Pagination` بلا مرجع ← `null` و
  `errors_reason: furniture-not-supplied` (أعطِ `--furniture-truth`)؛ وكلمات القارئ تشابك سليم لكن أحرف
  مرجع الرأس/التذييل لا تساوي ما وُسم `/Artifact /Pagination` ← `[]` و`errors_reason:
  furniture-marking-mismatch` (الخطأ في وسم الملف). وعلى مستوى الشهادة `furniture_chars_match`
  ‏`true/false/null` (null إذا لم يُحكم) — ليس فحصًا جديدًا في `checks`.
- **`validate --recheck`:** يعيد اشتقاق أخطاء PDFium وPDFKit و`furniture_chars_match` ويقارنها؛ وإن اختلف إصدار
  `rapidfuzz` عن المسجل في `tools` فالجواب «أعد الإصدار» لا «مزوّرة». **أخطاء القرّاء الأربعة الآخرين لا يُعاد
  فحصها**، ولا يقارن `--recheck` الأخطاء في `/1` و`/2`.

مثال من مخرج حقيقي (التقرير، PDFium — سطر Markdown ثم سجل JSON مختصر):

```
- ص 6، س 8 · `mixed` (أخطاء أحرف مختلطة) · المتن: المرجع «(Firefox)» · القارئ «)Firefox» · السطر: `)Firefox (js.pdf ١٢ ٥٩ الحد الأعلى المتبقي`
- ص 13، س 16 · `glued` (كلمات ملتصقة) · المتن: المرجع «نصّي حمل» · القارئ «نصّيحمل» · السطر: `لماذا UA/PDF الآن؟ لأن كل محتوى زخرفي صار Artifact، وكل تشغيل نصّيحمل MCID؛ نعلن`
```

```json
{
 "kind": "mixed", "where": "body",
 "expected": "(Firefox)", "got": ")Firefox",
 "page": 6, "line": 8,
 "line_text": ")Firefox (js.pdf ١٢ ٥٩ الحد الأعلى المتبقي",
 "ref_index": [376, 377], "got_index": [375, 376],
 "chars": {"missing": 1, "extra": 0, "wrong": 1, "moved": 0},
 "codepoints": {"expected": [40, 70, 105, 114, 101, 102, 111, 120, 41],
                "got": [41, 70, 105, 114, 101, 102, 111, 120]}
}
```

JSON الشهادة كامل بلا حد أعلى؛ وMarkdown يعرض جدول العدّ ثم الأخطاء، ويقف عند 200 لكل قارئ ذاكرًا كم بقي وأين
تجدها (`readers.<name>.errors`).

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

المعالجة في الذاكرة: لا نسخة من الملف ولا ملف مؤقت يكتبه الفاحص. تقرير `check` (الأعمى) يحمل `sha256`
والحجم وعدد الصفحات، ولا يحمل المسار؛ ومقتطفاته ≤ 5 لكل قارئ و≤ 80 محرفًا — وهذا الوعد لم يتغيّر.
`tests/test_privacy.py` يثبت ذلك بخطّاف تدقيق على الكتابة، لا بجملة في توثيق.

**شهادة `verify` (`certificate/3`) قد تحمل نصًّا كثيرًا من المستند:** قائمة الأخطاء الكاملة تعيد كلمات المستند
في `expected` و`got` و`line_text` (نافذة 80 حرفًا حول كل خطأ)، وقد تغطّي قائمة طويلة معظم نصّ الوثيقة. لا
تُرسل الشهادة إلا لمن يحق له قراءة المستند نفسه.

## ما لا يفعله

- لا إصلاح، ولا OCR، ولا واجهة ويب، ولا Acrobat (خارج v0).
- لا يحكم على رسم الحروف — يقرأ طبقة النص لا الشكل المرئي.
- ليس حكم PDF/UA ولا PDF/A؛ الشهادة المرجعية تعلن ما لم يُفحص.
