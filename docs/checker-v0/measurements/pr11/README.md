# PR-11 — حكم السطور المختلطة: مفتاح السطر عبر الجزيرة اللاتينية

**الفرع:** `feat/ltr-island` · **الأساس:** `161dcb7` (`origin/main`، دمج PR-10 #45) · **الرأس المقاس:** `3af2b45` (كود القاعدة) ثم `5fb8bec` (القياس والوثائق) · **التاريخ:** ١ ديسمبر ٢٠٢٦
**الحكم:** **ينجح** — عاد تحذير `doc:najd`/pdfjs إلى موضعين، وصفر موضع ساقط، وصفر اتهام خاطئ في كل موضع جديد.

## ٠ — الخلاصة للمالك

- **هل عاد تحذير نجد؟** نعم. `doc:najd`/pdfjs صار له **موضعان**: رنّ الصفحة ٨ الشريط ٢، وجزيرة السطر ١٥
  (الصفحة ٨ الشريط ١٠). قبل هذا الـPR كان موضعًا واحدًا لا يبلغ عتبة `segment_order_min = 2`، فلم تُطلق
  إشارة `segment-order` له. الصفحة تُقرأ «مخالفة في PDF/A-3b عند» وpdf.js يعيد «عند PDF/A-3b مخالفة في» —
  الصورة ٣٠٠ dpi تُثبت أن الموضع صحيح.
- **كم سطرًا مختلطًا صارت الأداة تحكم عليه؟** **٧٩ سطر قراءة** عبر المجموعات: **٧٢ منها بترتيب الصفحة نفسه**،
  و**٦ مواضع معكوسة على ٦ أسطر** (نجد ١، المالك ٤، المعايرة ١)، وواحد `other` لا يُتّهم. و**٥١٢٣** مفتاح
  جزيرة بلا مطابق multiset — تُحصى ولا يُتّهم بها أحد. المفاتيح المرجعية **٢٧٦١**، والقطع «LTR غير محكوم»
  **٩٦٢٣**.
- **هل ظهر اتهام خاطئ؟** لا. كل موضع جديد (**٦** مواضع، كلها ٢ كلمة) فُحص بالعين على صورة الصفحة ٣٠٠ dpi،
  وكذلك الفحص المؤجَّل (**٤** أزواج): **٠** موضع يخالف الصفحة. ٤٢ قطعة «خطرة» على صفحات لاتينية الغلبة
  (المحدَّدة قبل القياس) لم تُنتج أي موضع.

## ١ — القاعدة (أُعلنت قبل القياس، في الـcommit الأول `3af2b45`)

الوحدة الجديدة **قطعة** من الشريط: ما يقع بين فجوتَي عمود (`COLUMN_GAP = 1.0 em`)، لا الرنّ الذي تقطعه
الكلمة اللاتينية. ولكل قطعة تحمل ≥ ١ كلمة لاتينية:

- **شرط فقرة RTL هندسي:** أقصى مجموعة يمينًا بين المجموعات القوية (عربية/لاتينية) عربية، وعدد المجموعات
  العربية أكبر تمامًا من اللاتينية. وهو من صنف HL1 في UAX #9 (الإصدار 18.0.0، مراجعة 52، 2026-09-01):
  «A higher-level protocol may apply rules equivalent to P2 and P3 but default to level 1 (RTL)…» ويسمح
  صراحةً بهيوريستيك «more RTL characters than LTR».
- **مفتاح الجزيرة في المرجع:** كل الكلمات العربية في القطعة، تنازليًا بـ`x0`، مع تخطي اللاتينية والأرقام
  والترقيم. هذا هو ترتيب L2 (سطر 1635 من النصّ الرسمي) بعد عكس جزيرة المستوى ٢ ثم السطر كله: العربية على
  جانبي الجزيرة تحفظ ترتيبها المنطقي عبرها.
- **مفتاح القارئ:** لكل سطر يحمل ≥ ١ كلمة لاتينية، ولم يُحكم على أي رنّ فيه بالقاعدة الحالية (ولا سطر معكوس
  الحروف): كلمات العربية بترتيب القارئ، مع تخطي اللاتينية والأرقام والترقيم. سطر محكوم برنّ لا يُحكم مرتين.
- **الحكم:** multiset على الصفحة نفسها؛ تساوٍ ⇒ سليم؛ `words[::-1]` بالضبط ⇒ موضع `segment-order` بـ
  `scope: "line-across-ltr"`؛ أي ترتيب جزئي أو غير مطابق ⇒ غير محكوم، ولا اتهام. لا مطابقة كتلية/نافذة.
- **العتبة:** `segment_order_min = 2` على مجموع المواضع؛ نجد/pdfjs: رنّ واحد + جزيرة واحدة = ٢.
- **حدّ الكلمات:** اثنتان، لأن مفتاح نجد بعد إسقاط «في» (حرفان) كلمتان، وشرط القبول ب يقتضيه. ومفتاح
  الكلمتين له ترتيبان فقط، فكل ترتيب خاطئ عكسه التام — حدّ معلن، وكل مفاتيح الكلمتين تُفحص بالعين.

**حدود معلنة:** الهندسة لا ترى الفقرة التي يتابعها السطر (سطر متابعة LTR بشكل عربي–لاتيني–عربي قد يستوفي
الشرط)؛ عزل LTR (`<bdi>`، `dir=ltr`) داخل فقرة RTL؛ ومفتاح الكلمتين. الحارس: الفحص البصري لكل موضع جديد،
وأول ١٠ مواضع على المالك، وكل مفاتيح الكلمتين. راجع العدّاد المستقل للقطع «الخطرة» في §٥.

## ٢ — القياس

**المجموعات:** SDK (ZATCA، ١٦ ملفًا) · البيت (٤) · الحالة النظيفة (٦٦ حالة = المجموعة النظيفة السبعون مع
البيت) · المالك (٥٢) · المعايرة (٣) · `owner-tmp` (١٤ ملف PDF؛ المجلد ١٨ مدخلًا) · المزروعة (٦).
**قبل** = مواضع `scope=run` (المسار المشحون)؛ **بعد** = `run + line-across-ltr`. المساران من **قراءة واحدة**
لكل ملف، و«قبل» في شجرة `main` (`161dcb7`) هو قياس مستقلّ (شجرة عمل منفصلة، نفس الملفات).

| المجموعة | ملفات | رنّ قبل | رنّ بعد | جزيرة | ساقط | جديد رنّ | نسبة حكم الرنّ | مفاتيح الجزيرة | LTR غير محكوم | جزيرة محكومة (سليمة) | جزيرة بلا مطابق | محروس | كلمتان |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SDK (ZATCA) | 16 | 55 | 55 | 0 | 0 | 0 | 0.9479 | 1 | 1038 | 3 (3) | 32 | 787 | 0 |
| البيت (٤ وثائق) | 4 | 23 | 23 | 1 | 0 | 0 | 0.9528 | 91 | 114 | 5 (4) | 32 | 626 | 1 |
| الحالة النظيفة (٦٦) | 66 | 16 | 16 | 0 | 0 | 0 | 0.9503 | 6 | 9 | 0 (0) | 5 | 41 | 0 |
| المالك (٥٢) | 52 | 568 | 568 | 4 | 0 | 0 | 0.5814 | 2256 | 6671 | 62 (57) | 4593 | 12113 | 4 |
| المعايرة (٣) | 3 | 13 | 13 | 1 | 0 | 0 | 0.3474 | 46 | 212 | 2 (1) | 133 | 160 | 1 |
| owner-tmp (١٤) | 14 | 145 | 145 | 0 | 0 | 0 | 0.7408 | 360 | 1576 | 7 (7) | 326 | 2300 | 0 |
| المزروعة (٦) | 6 | 0 | 0 | 0 | 0 | 0 | 0.6154 | 1 | 3 | 0 (0) | 2 | 4 | 0 |
| **المجموع** | **161** | **820** | **820** | **6** | **0** | **0** | **0.5878** | **2761** | **9623** | **79 (72)** | **5123** | **16031** | **6** |

**قراءة الجدول:** «نسبة حكم الرنّ» = المحكوم/(المحكوم+غير المطابق) لتشكيلات الرنّ. وهي **متطابقة قبل/بعد**
لأن مسار الرنّ لم يُمسّ: `run_stat_changes = 0` لكل ملف في `compare.json`، و**٠ فرق عدّ** لكل (ملف، قارئ).
فتعريف تغطية PR-9 (من السطور التي حكمتها الأغلبية، ما حكمته الهندسة) لا يمكن أن ينخفض. أمّا تغطية مفتاح
الجزيرة فجديدة: **٧٩/(٧٩+٥١٢٣) = ٠٫٠١٥٢** — الباقي صمت لا اتهام. و**قبل** مفاتيح الجزيرة و«LTR غير محكوم»
كان **٠/٠** (المفهوم غير موجود في `main`).

**مستوى الملف:** `level_changes = 0` — لا تغيّر في `file_level` ولا في `overall_level` على أي ملف من ١٦١،
بما فيها نجد (كان `high` قبل الإضافة وبقي). إشارة `segment-order` إشارة قارئ، ولا ترفع `risk.file`.

## ٣ — الفحص البصري (الشرطان هـ/و)

**قاعدة الاختيار، قبل النظر:** كل موضع جديد على SDK والبيت و`owner-tmp` (وإن تجاوز ٢٠ فأول ٢٠ بترتيب المفتاح،
مع كل ما على البيت)، وأول ١٠ مواضع جديدة على المالك، وكل مفتاح من كلمتين، والفحص المؤجَّل `tmp-06`/pdfjs
و`tmp-08`/mupdf وpdfjs وpoppler. كل الصور ٣٠٠ dpi من `pymupdf 2.1`.

| المفتاح | الصفحة | band | run | كلمات | الحكم بالعين |
|---|---:|---:|---:|---:|---|
| `doc:najd`/pdfjs | 8 | 10 | 3 | 2 | يطابق الصفحة (الترتيب معكوس عند القارئ) ✓ |
| `owner-21`/poppler | 49 | 1 | 1 | 2 | يطابق الصفحة (الاتجاه معكوس) ✓ |
| `owner-27`/pdfium | 20 | 2 | 3 | 2 | يطابق الصفحة (الاتجاه معكوس) ✓ |
| `owner-39`/mupdf | 3 | 7 | 1 | 2 | يطابق الصفحة (الاتجاه معكوس) ✓ |
| `owner-39`/pdfjs | 3 | 7 | 1 | 2 | كما `owner-39`/mupdf ✓ |
| `calibration-55`/poppler | 17 | 3 | 1 | 2 | يطابق الصفحة (الاتجاه معكوس) ✓ |

**الفحص المؤجَّل (الشرط و):**

| المفتاح | الصفحة | band | run | كلمات | الحكم بالعين |
|---|---:|---:|---:|---:|---|
| `tmp-06`/pdfjs | 15 | 31 | 1 | 4 | يطابق الصفحة (الترتيب معكوس عند القارئ) ✓ |
| `tmp-08`/mupdf | 15 | 31 | 1 | 2 | يطابق الصفحة (الاتجاه معكوس) ✓ |
| `tmp-08`/pdfjs | 15 | 31 | 1 | 4 | كما `tmp-06`/pdfjs ✓ |
| `tmp-08`/poppler | 11 | 17 | 1 | 3 | يطابق الصفحة (الاتجاه معكوس) ✓ |

**العدّاد المستقل:** على الصفحات لاتينية الغلبة، ٤٢ قطعة تستوفي الشرط الهندسي (owner-tmp وحده: كتب Python/ISMS)
— **٠** منها أنتج موضعًا في القياس. وهذا هو الفرق المقاس بين «الشرط يمرّ» و«الشرط يُتّهم».

## ٤ — جدول الشروط أ–ك

| # | الشرط | الحكم | المقاس |
|---|---|---|---|
| أ | القاعدة وتعريف فقرة RTL في docstring وSPEC قبل القياس، في أول commit مع اختبارات اصطناعية | **ينجح** | `3af2b45` (أول commit): docstring + SPEC + `test_segment_order.py` ٦٧ فحصًا، منها الخمسة المطلوبة (شكل نجد، الترتيب الصحيح، سطر محكوم برنّ، أقصى اليمين لاتيني، ترتيب جزئي) |
| ب | `doc:najd`/pdfjs يصل إلى موضعين أو أكثر | **ينجح** | موضعان: رنّ (ص٨ الشريط ٢) + جزيرة (ص٨ الشريط ١٠ `line-across-ltr`) |
| ج | صفر موضع ساقط مقارنة بـ`main` في كل مجموعة | **ينجح** | `compare.json`: `dropped_run=0`، `new_run=0`، `run_stat_changes=0`، و٠ فرق عدّ لكل (ملف، قارئ) على ١٦١ ملفًا |
| د | لا قارئ غير pdfjs يكسب موضعًا على الملفات النظيفة | **ينجح** | `clean` (٧٠ ملفًا): جزيرة **pdfjs ١** (نجد)؛ pdfium/mupdf/poppler/pdfminer/pdfkit = **٠**. وSDK وowner-tmp = ٠ |
| هـ | كل موضع جديد على SDK والبيت و`owner-tmp` يُفحص بالعين، وأول ١٠ على المالك | **ينجح** | ٦ مواضع جديدة (كلها ٢ كلمة): ٥ على المالك/المعايرة + نجد؛ كلها طابقت العين ٣٠٠ dpi؛ ٠ مخالف. وSDK/`owner-tmp` جديد = ٠ |
| و | الفحص المؤجَّل: كل موضع يطابق العين | **ينجح** | ٤ أزواج (`tmp-06`/pdfjs، `tmp-08`/mupdf/pdfjs/poppler) — `deferred.json` و٤ صور ٣٠٠ dpi، كلها طابقت |
| ز | التغطية لا تنخفض، وعرض مفاتيح الجزيرة و«LTR غير محكوم» قبل/بعد | **ينجح** | مسار الرنّ متطابق (٠ فرق `judged/unmatched/correct`)؛ الجزيرة: ٢٧٦١ مفتاحًا، ٩٦٢٣ «LTR غير محكوم»، ٧٩ محكومة (٧٢ سليمة)، ٥١٢٣ بلا مطابق، ١٦٠٣١ محروس؛ قبل ٠/٠ |
| ح | ثبات mac6 ↔ linux4 بقياس جديد | **ينجح** | ٤٠٠ زوج (ملف، قارئ) على ١٠٠ ملف — نظيف + SDK + owner-tmp — **٤٠٠ متطابقة، ٠ مختلفة** (`cross-host.json`)، بقياس جديد بأربعة قرّاء |
| ط | مستوى الملف لا يتغيّر، و`segment_order_min = 2` | **ينجح** | `level_changes=0` (file + overall) على ١٦١ ملفًا؛ العتبة ٢ في `thresholds.json` وفي ثوابت القياس |
| ي | قائمة `checker-linux` في `git clone` نظيف بلا PDF مبني | **ينجح** | حاوية Debian نظيفة على `5fb8bec` بلا PDF مبني: **٢٢/٢٢ PASSED** (`ALL_OK`)؛ `test_controls` سجّل غياب Chrome كرفض مُعلن (الـCI يثبّت Chrome المثبَّت قبل القائمة) |
| ك | صفر نص مالك، مفاتيح فقط | **ينجح** | `manual-check.json` و`deferred.json` و`compare.json`: مفاتيح وأعداد وdigests فقط؛ `test_no_owner_names` = ٠ تسريب؛ README لا يحمل نصًّا لمالك |

## ٥ — ما لم يُثبت / الحدود

1. **اتجاه الفقرة من الهندسة (P0 المعلن):** شكل «عربي–لاتيني–عربي» في سطر متابعة لفقرة LTR يستوفي الشرط،
   فيُتّهم قارئ سليم. القياس على ١٦١ ملفًا: صفر اتهام خاطئ، و٤٢ قطعة «خطرة» على صفحات لاتينية الغلبة أنتجت
   صفر موضع. لكن **الحالة الاصطناعية تبقى ممكنة**؛ الحارس هو الفحص البصري لكل موضع جديد، لا القاعدة.
2. **مفتاح الكلمتين:** له ترتيبان فقط؛ كل ترتيب خاطئ عكسه التام. كل المواضع الستة من هذا الصنف، وكلها فُحصت.
3. **تغطية الجزيرة منخفضة (٠٫٠١٥٢):** ٥١٢٣ مفتاحًا بلا مطابق multiset (تطبيع، انقسام كلمة، عمود، reflow).
   الصمت مقصود؛ الاتهام بترتيب جزئي ممنوع. لا يُدّعى أن الأداة تحكم على كل سطر مختلط.
4. **عزل LTR** (`<bdi>`، `dir=ltr`، `unicode-bidi: isolate`) داخل فقرة RTL لم يُرصد في المجموعات؛ حدّ معلن.
5. **الثبات بين الهيئتين** على مجموعة معلنة (نظيف + SDK + owner-tmp)، لا على المالك (كلفة قراءة)؛
   والحكم لكل قارئ مستقلّ عن حجم المحلّف بناءً (لا تصويت)، والقياس الجديد يشهد على المجموعة المعلنة فقط.
6. **CI:** قائمة `checker-linux` نُفّذت في حاوية Debian على `3af2b45` (٢٢/٢٢)؛ إعادة التشغيل على الرأس
   النهائي مذكورة في §٦. `build` يبني الوثائق الأربع في CI؛ `najd.pdf` لا يُبنى هناك، فقياسه محلي.
7. **حدود قديمة باقية:** pdfminer مرجع لا قاضٍ؛ MuPDF يعكس الأرقام العربية (خارج هذا الـPR)؛ الأعداد
   في `segment-order.json` أُعيد توليدها بالقاعدة الجديدة (`head=3af2b45`).

## ٦ — الأوامر

```bash
# ١) القاعدة والاختبارات
env -u PYTHONPATH .venv/bin/python arabic_pdf_check/tests/test_segment_order.py

# ٢) قياس الفرع
export CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
env -u PYTHONPATH .venv/bin/python scripts/pr11_measure.py --out /tmp/pr11-branch.json

# ٢أ) شجرة main — مع ربط node_modules (pdf.js غير مُودَع في الشجرة النظيفة)
git worktree add --detach /tmp/pr11-main origin/main
ln -sfn "$PWD/conformance/readers/node_modules" /tmp/pr11-main/conformance/readers/node_modules
cp scripts/pr11_measure.py /tmp/pr11-main/scripts/pr11_measure.py
(cd /tmp/pr11-main && env -u PYTHONPATH "$OLDPWD/.venv/bin/python" scripts/pr11_measure.py \
  --docs-dir "$OLDPWD" --owner-tmp "$OLDPWD/owner-tmp" --out /tmp/pr11-main.json)

# ٣) المقارنة (يفشل إن سقط موضع أو تحرّك عدّاد رنّ)
env -u PYTHONPATH .venv/bin/python scripts/pr11_compare.py --main /tmp/pr11-main.json \
  --branch /tmp/pr11-branch.json --out docs/checker-v0/measurements/pr11/compare.json

# ٤) الفحص البصري
env -u PYTHONPATH .venv/bin/python scripts/pr11_manual_check.py \
  --compare docs/checker-v0/measurements/pr11/compare.json \
  --counts-json docs/checker-v0/measurements/pr11/manual-check.json
PR9_MANUAL_OUT=/tmp/pr11-manual env -u PYTHONPATH .venv/bin/python scripts/pr9_manual_check.py \
  --pairs "tmp-06:pdfjs,tmp-08:mupdf,tmp-08:pdfjs,tmp-08:poppler" \
  --counts-json docs/checker-v0/measurements/pr11/deferred.json

# ٥) الهيئتان
env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --owner-dir /nonexistent --out /tmp/pr11-linux4.json
env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --compare /tmp/pr11-branch.json \
  --linux /tmp/pr11-linux4.json --out docs/checker-v0/measurements/pr11/cross-host.json

# ٦) المجموعة المودَعة (segment-order.json، schema v4)
mkdir -p /tmp/clean-docs
for f in report.pdf report-print.pdf najd.pdf guide-v2-ar.pdf; do ln -sf "$PWD/$f" "/tmp/clean-docs/$f"; done
ZD="$HOME/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples/PDF-A3"
OUT=docs/checker-v0/measurements/segment-order.json
env -u PYTHONPATH .venv/bin/python scripts/segment_order_measure.py --dir "$ZD" --set zatca --out "$OUT"
env -u PYTHONPATH .venv/bin/python scripts/segment_order_measure.py --dir /tmp/clean-docs --set clean-documents --out "$OUT"
env -u PYTHONPATH .venv/bin/python scripts/segment_order_measure.py --dir /tmp/cases-a --set clean-corpus-cases --out "$OUT"

# ٧) قائمة checker-linux في نسخة نظيفة (Debian، بلا PDF مبني)
git clone --quiet --branch feat/ltr-island "$PWD" /tmp/pr11-clone
docker run --rm -v /tmp/pr11-clone:/repo -w /repo python:3.12-slim bash -c '
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq --no-install-recommends poppler-utils git
  python -m pip install --quiet -r requirements.txt
  python -m conformance.adapters.fetch_fonts
  python -m arabic_pdf_check controls --refresh
  python conformance/tests/test_hashing.py && python conformance/tests/test_lexical.py && \
  python conformance/tests/test_lexical_clitics.py && python conformance/tests/test_lcs.py && \
  python conformance/tests/test_parse_tu.py && python conformance/tests/test_pdfium_close.py && \
  python conformance/tests/test_reader_isolation.py && python conformance/tests/test_poppler_dash.py && \
  python arabic_pdf_check/tests/test_pages.py && python arabic_pdf_check/tests/test_controls.py && \
  python arabic_pdf_check/tests/test_lam_alef_signal.py && python arabic_pdf_check/tests/test_segment_order.py && \
  python arabic_pdf_check/tests/test_packaging.py && python scripts/test_build_wiki_lexicon.py && \
  python scripts/test_pr10_diagnosis.py && python scripts/test_lexicon_compare.py && \
  python scripts/test_calibration.py && python scripts/test_measure_guards.py && \
  python scripts/test_lam_alef_separation.py && python scripts/test_no_owner_names.py && \
  python scripts/test_zatca_forensics.py && python scripts/test_ci_wiring.py'
```
