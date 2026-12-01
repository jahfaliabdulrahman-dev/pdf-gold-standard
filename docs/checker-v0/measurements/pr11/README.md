# PR-11 — حكم السطور المختلطة: مفتاح السطر عبر الجزيرة اللاتينية

**الفرع:** `feat/ltr-island` · **الأساس:** `161dcb7` (`origin/main`، دمج PR-10 #45) · **الرأس المقاس:** `82c78e2`؛ **الرأس النهائي للكود:** `9121902` (إصلاحات المراجعة الثالثة؛ لا تغيير سلوك في القاعدة، والاختبارات 73/73)؛ آخر commit توثيقي: رأس الفرع الحالي · **التاريخ:** ١ ديسمبر ٢٠٢٦
**الحكم:** **ينجح** — عاد تحذير `doc:najd`/pdfjs إلى موضعين، وصفر موضع ساقط، وصفر اتهام خاطئ في كل موضع جديد.

## ٠ — الخلاصة للمالك

- **هل عاد تحذير نجد؟** نعم. `doc:najd`/pdfjs صار له **موضعان**: رنّ الصفحة ٨ الشريط ٢، وجزيرة السطر ١٥
  (الصفحة ٨ الشريط ١٠). قبل هذا الـPR كان موضعًا واحدًا لا يبلغ عتبة `segment_order_min = 2`، فلم تُطلق
  إشارة `segment-order` له. الصفحة تُقرأ «مخالفة في PDF/A-3b عند» وpdf.js يعيد «عند PDF/A-3b مخالفة في» —
  الصورة ٣٠٠ dpi تُثبت أن الموضع صحيح.
- **كم سطرًا مختلطًا صارت الأداة تحكم عليه؟** **٧٨ سطر قراءة** عبر المجموعات: **٧٢ منها بترتيب الصفحة نفسه**،
  و**٦ مواضع معكوسة على ٦ أسطر** (نجد ١، المالك ٤، المعايرة ١). وسطر واحد بترتيب جزئي **غير محكوم**،
  و**٤٨٦٥** سطرًا بلا مطابق multiset، و**٦٦١٣** سطرًا معكوس الحروف (يخصّها `visual-order`)، و**٥٩** قطعة
  دون كلمتين — كلها تُحصى ولا يُتّهم بها أحد. المفاتيح المرجعية **٢٧٦١**، والقطع «LTR غير محكوم» **٩٦٢٣**.
- **هل ظهر اتهام خاطئ؟** لا. كل موضع جديد (**٦** مواضع، كلها ٢ كلمة) فُحص بالعين على صورة الصفحة ٣٠٠ dpi،
  وكذلك الفحص المؤجَّل (**٤** أزواج): **٠** موضع يخالف الصفحة. وعلى صفحات لاتينية الغلبة **١٧٣** مفتاح جزيرة
  (منها ٤٢ في `owner-tmp`)، ومنها **موضعان فقط** (المالك ١، المعايرة ١) — وكلاهما طابق العين: عدّاد الخطر
  ليس حكمًا.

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
  `scope: "line-across-ltr"`؛ أي ترتيب جزئي ⇒ `island_lines_other`، وغير مطابق ⇒ `island_lines_unmatched`،
  كلاهما **غير محكوم ولا اتهام**. لا مطابقة كتلية/نافذة.
- **العتبة:** `segment_order_min = 2` على مجموع المواضع؛ نجد/pdfjs: رنّ واحد + جزيرة واحدة = ٢.
- **الترميز:** `line = band * 1000 + run` (الشريط < ١٠٠٠ مفتاح، والحد يُفحص قبل الترميز)؛ `band`/`run` هما
  موضع النظر، و`line` فرز داخلي لا رقم سطر نصّي.
- **حدّ الكلمات:** اثنتان، لأن مفتاح نجد بعد إسقاط «في» (حرفان) كلمتان، وشرط القبول ب يقتضيه. ومفتاح
  الكلمتين له ترتيبان فقط، فكل ترتيب خاطئ عكسه التام — حدّ معلن، وكل **مواضع** الكلمتين تُفحص بالعين
  (٦)، وكل **مفتاح** كلمتين يُحصى (٣٨١).

**حدود معلنة:** الهندسة لا ترى الفقرة التي يتابعها السطر (سطر متابعة LTR بشكل عربي–لاتيني–عربي قد يستوفي
الشرط)؛ عزل LTR (`<bdi>`، `dir=ltr`) داخل فقرة RTL؛ مفتاح الكلمتين؛ ومفتاح palindrome يُبنى ولا يُحكم.
الحارس: الفحص البصري لكل موضع جديد، وكل **مواضع** الكلمتين، والعدّاد المستقل للقطع «الخطرة».

## ٢ — القياس

**المجموعات:** SDK (ZATCA، ١٦ ملفًا) · البيت (٤) · الحالة النظيفة (٦٦ حالة) · المالك (٥٢) · المعايرة (٣) ·
`owner-tmp` (١٤) · المزروعة (٦). **قبل** = مواضع `scope=run`؛ **بعد** = `run + line-across-ltr`. المساران من
**قراءة واحدة** لكل ملف، و«قبل» في شجرة `main` (`161dcb7`) قياس مستقلّ (شجرة عمل منفصلة، نفس الملفات).

| المجموعة | ملفات | رنّ قبل | رنّ بعد | جزيرة | ساقط | جديد رنّ | مفاتيح | سطر محكوم (سليم) | بلا مطابق | جزئي | محروس | LTR | دون كلمتين | معكوس الحروف |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SDK (ZATCA) | 16 | 55 | 55 | 0 | 0 | 0 | 1 | 3 (3) | 31 | 0 | 319 | 1038 | 0 | 469 |
| البيت (٤ وثائق) | 4 | 23 | 23 | 1 | 0 | 0 | 91 | 5 (4) | 32 | 0 | 510 | 114 | 5 | 116 |
| الحالة النظيفة (٦٦) | 66 | 16 | 16 | 0 | 0 | 0 | 6 | 0 (0) | 4 | 0 | 34 | 9 | 0 | 8 |
| المالك (٥٢) | 52 | 568 | 568 | 4 | 0 | 0 | 2256 | 61 (57) | 4373 | 1 | 7597 | 6671 | 48 | 4736 |
| المعايرة (٣) | 3 | 13 | 13 | 1 | 0 | 0 | 46 | 2 (1) | 133 | 0 | 96 | 212 | 0 | 64 |
| owner-tmp (١٤) | 14 | 145 | 145 | 0 | 0 | 0 | 360 | 7 (7) | 290 | 0 | 1119 | 1576 | 6 | 1217 |
| المزروعة (٦) | 6 | 0 | 0 | 0 | 0 | 0 | 1 | 0 (0) | 2 | 0 | 1 | 3 | 0 | 3 |
| **المجموع** | **161** | **820** | **820** | **6** | **0** | **0** | **2761** | **78 (72)** | **4865** | **1** | **9676** | **9623** | **59** | **6613** |

**قراءة الجدول:** «سطر محكوم» و«بلا مطابق» و«جزئي» و«محروس» و«معكوس الحروف» كلها **أسطر قراءة**، لا
مفاتيح؛ و«مفاتيح» عدّ مرجعي. «محروس» = سطر مختلط حكمه مسار الرنّ فامتنع مسار الجزيرة. «معكوس الحروف» =
سطر فيه كلمة يقلبها المعجم (`n[::-1] in vocab`) فيخصّه `visual-order`. و«دون كلمتين» قطعة مرّت شرط RTL ولم
تعطِ كلمتين. **نسبة حكم الرنّ** = المحكوم/(المحكوم+غير المطابق) = ٠٫٥٨٧٨، **متطابقة قبل/بعد** لأن مسار الرنّ
لم يُمسّ (`run_stat_changes=0` و`position_changes=0`، و٠ فرق عدّ لكل (ملف، قارئ)). الأعداد الخام لكل مجموعة
(`main_run_judged`/`main_run_unmatched`/`main_run_correct` ونظائرها) في `compare.json` — النسبة مشتقة منها لا مكتوبة بلا سند. **نسبة حكم أسطر الجزيرة**
= ٧٨/(٧٨+٤٨٦٥) = ٠٫٠١٥٨؛ والسطر الجزئي الواحد خارج المقام.

| المجموعة | مفاتيح كلمتين | مواضع كلمتين | مفاتيح على صفحة لاتينية الغلبة | منها مواضع |
|---|---:|---:|---:|---:|
| SDK | 1 | 0 | 0 | 0 |
| البيت | 18 | 1 | 0 | 0 |
| الحالة النظيفة | 0 | 0 | 0 | 0 |
| المالك | 324 | 4 | 130 | 1 |
| المعايرة | 3 | 1 | 1 | 1 |
| owner-tmp | 35 | 0 | 42 | 0 |
| المزروعة | 0 | 0 | 0 | 0 |
| **المجموع** | **381** | **6** | **173** | **2** |

**عدّاد الخطر المستقل:** ١٧٣ مفتاح جزيرة على صفحات عدد مجموعاتها اللاتينية أكبر من العربية، منها **٤٢** في
`owner-tmp` وحدها؛ وموضعان فقط (المالك ١، المعايرة ١) — وكلاهما فُحص بالعين ٣٠٠ dpi وطابق الصفحة. فالخطر
المعلن (سطر متابعة LTR) يُقاس ولا يُخفى، وعدّاده ليس حكمًا.

**مستوى الملف:** `level_changes = 0` — لا تغيّر في `file_level` ولا `overall_level` على أي ملف من ١٦١،
بما فيها نجد (كان `high` قبل الإضافة وبقي). إشارة `segment-order` إشارة قارئ، ولا ترفع `risk.file`.

## ٣ — الفحص البصري (الشرطان هـ/و)

**قاعدة الاختيار، قبل النظر:** **كل** موضع جديد على SDK والبيت و`owner-tmp`، و**كل** موضع جديد على المالك
والمعايرة (لا سقف)، وكل **موضع** من كلمتين، والفحص المؤجَّل `tmp-06`/pdfjs و`tmp-08`/mupdf وpdfjs وpoppler.
كل الصور ٣٠٠ dpi من `pymupdf 2.1`.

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

## ٤ — جدول الشروط أ–ك

| # | الشرط | الحكم | المقاس |
|---|---|---|---|
| أ | القاعدة وتعريف فقرة RTL في docstring وSPEC قبل القياس، في أول commit مع اختبارات اصطناعية | **ينجح** | `3af2b45`: docstring + SPEC + `test_segment_order.py` **٦٧ فحصًا** (الرأس الحالي: **٧٣**)، منها الخمسة المطلوبة (شكل نجد، الترتيب الصحيح، سطر محكوم برنّ، أقصى اليمين لاتيني، ترتيب جزئي) |
| ب | `doc:najd`/pdfjs يصل إلى موضعين أو أكثر | **ينجح** | موضعان: رنّ (ص٨ الشريط ٢) + جزيرة (ص٨ الشريط ١٠ `line-across-ltr`) |
| ج | صفر موضع ساقط مقارنة بـ`main` في كل مجموعة | **ينجح** | `compare.json`: `dropped_run=0`، `new_run=0`، `run_stat_changes=0`، `position_changes=0` (Counter، لا set)، و٠ فرق عدّ لكل (ملف، قارئ) على ١٦١ ملفًا |
| د | لا قارئ غير pdfjs يكسب موضعًا على الملفات النظيفة | **ينجح** | `clean` (٧٠ ملفًا): جزيرة **pdfjs ١** (نجد)؛ pdfium/mupdf/poppler/pdfminer/pdfkit = **٠**. وSDK وowner-tmp = ٠ |
| هـ | كل موضع جديد على SDK والبيت و`owner-tmp` يُفحص بالعين، وأول ١٠ على المالك | **ينجح** | ٦ مواضع جديدة (كلها ٢ كلمة): ٥ على المالك/المعايرة + نجد؛ كلها طابقت العين ٣٠٠ dpi؛ ٠ مخالف. وSDK/`owner-tmp` جديد = ٠ |
| و | الفحص المؤجَّل: كل موضع يطابق العين | **ينجح** | ٤ أزواج (`tmp-06`/pdfjs، `tmp-08`/mupdf/pdfjs/poppler) — `deferred.json` و٤ صور ٣٠٠ dpi، كلها طابقت |
| ز | التغطية لا تنخفض، وعرض مفاتيح الجزيرة و«LTR غير محكوم» قبل/بعد | **ينجح** | مسار الرنّ متطابق (٠ فرق `judged/unmatched/correct`)؛ الجزيرة: ٢٧٦١ مفتاحًا، ٩٦٢٣ «LTR غير محكوم»، ٧٨ سطرًا محكومًا (٧٢ سليمة)، ٤٨٦٥ بلا مطابق، ١ جزئي، ٦٦١٣ معكوس الحروف، ٥٩ دون كلمتين؛ قبل ٠/٠ |
| ح | ثبات mac6 ↔ linux4 بقياس جديد | **ينجح** | **١٠٠ ملف · ٤٠٠ زوج (ملف، قارئ): ٤٠٠ متطابقة، ٠ مختلفة**؛ منها **٢٩ زوجًا تحمل مواضع رنّ: ٢٩/٢٩** والباقي فارغ من الطرفين (`run_pairs` في `cross-host.json`، والمنصّة وإصدارات القرّاء مسجّلة: Darwin arm64 ↔ Linux aarch64)؛ و**عيّنة الجزيرة** ٤ ملفات · ١٦ زوجًا: **٤/٤ أزواج تحمل جزيرة، و١٢ بلا جزيرة** (`island_pairs` و`island_identical` في `island-cross-host.json`: owner-21/poppler، owner-27/pdfium، owner-39/mupdf، calibration-55/poppler) |
| ط | مستوى الملف لا يتغيّر، و`segment_order_min = 2` | **ينجح** | `level_changes=0` (file + overall) على ١٦١ ملفًا؛ العتبة ٢ في `thresholds.json` وفي ثوابت القياس |
| ي | قائمة `checker-linux` في `git clone` نظيف بلا PDF مبني | **ينجح** | حاوية Debian نظيفة على `9121902` بلا PDF مبني: **٢٢/٢٢ PASSED** (`ALL_OK`)، والسجل المودَع `checker-linux-9121902.log`؛ `test_controls` سجّل غياب Chrome كرفض مُعلن (الـCI يثبّت Chrome المثبَّت قبل القائمة) |
| ك | صفر نص مالك، مفاتيح فقط | **ينجح** | `manual-check.json` و`deferred.json` و`compare.json`: مفاتيح وأعداد وdigests فقط؛ `test_no_owner_names` = ٠ تسريب؛ README لا يحمل نصًّا لمالك |

## ٥ — ما لم يُثبت / الحدود

1. **اتجاه الفقرة من الهندسة (P0 المعلن):** شكل «عربي–لاتيني–عربي» في سطر متابعة لفقرة LTR يستوفي الشرط،
   فيُتّهم قارئ سليم. القياس على ١٦١ ملفًا: صفر اتهام خاطئ، و١٧٣ مفتاحًا على صفحات لاتينية الغلبة أنتجت
   موضعين صحيحين فقط. لكن **الحالة الاصطناعية تبقى ممكنة**؛ الحارس هو الفحص البصري لكل موضع جديد، لا القاعدة.
2. **مفتاح الكلمتين:** له ترتيبان فقط؛ كل ترتيب خاطئ عكسه التام. كل المواضع الستة من هذا الصنف فُحصت، و٣٨١
   مفتاح كلمتين مرجعيًا يُحصى؛ ما لم يُنتج موضعًا لا يُفحص بالعين.
3. **تغطية الجزيرة منخفضة (٠٫٠١٥٨):** ٤٨٦٥ سطرًا بلا مطابق multiset، و٦٦١٣ سطرًا معكوس الحروف (يخصّها
   `visual-order`)، و٥٩ قطعة دون كلمتين. الصمت مقصود؛ الاتهام بترتيب جزئي ممنوع. لا يُدّعى أن الأداة تحكم
   على كل سطر مختلط.
4. **عزل LTR** (`<bdi>`، `dir=ltr`، `unicode-bidi: isolate`) داخل فقرة RTL لم يُرصد في المجموعات؛ حدّ معلن.
5. **الثبات بين الهيئتين** على مجموعة معلنة (نظيف + SDK + owner-tmp) **وعيّنة جزيرة** (الملفات الأربعة التي
   تحمل موضع جزيرة على قارئ مشترك)؛ لا على المالك كله (كلفة قراءة). والحكم لكل قارئ مستقلّ عن حجم المحلّف.
6. **CI:** قائمة `checker-linux` نُفّذت في حاوية Debian على الرأس `9121902` (السجل `checker-linux-9121902.log`)؛ الـCI يبني الوثائق الأربع،
   و`najd.pdf` لا يُبنى هناك، فقياسه محلي.
7. **حدود قديمة باقية:** pdfminer مرجع لا قاضٍ؛ MuPDF يعكس الأرقام العربية (خارج هذا الـPR)؛ الأعداد
   في `segment-order.json` أُعيد توليدها بالقاعدة الجديدة في شجرة نظيفة عند `3a689f2` (`schema /5`، `scopes` لكل مجموعة، `dirty=false`).
8. **+2 في عدّاد clean:** الأثر القديم كان عند `bc65736` بـ`dirty=true` (قبل PR-9/PR-10)؛ الأثر الجديد عند
   `3a689f2` يسجّل موضعين إضافيين في `report`/`report-print` لأن الأساس تقدّم، **لا** لأن قاعدة الرنّ تغيّرت
   (`run_stat_changes=0` و`position_changes=0`). الفرق تفسير أساس، لا أثر PR-11.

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
cp scripts/pr11_measure.py scripts/pr11_common.py /tmp/pr11-main/scripts/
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

# ٥) الهيئتان — ١٠٠ ملف بأربعة قرّاء (mac6 ثم linux4 في حاوية)
env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --label mac6 --out /tmp/pr11-mac.json
mkdir -p /tmp/pr11-cross-out
docker run --rm -v "$PWD":/repo -v /tmp/cases-a:/tmp/cases-a -v "$HOME/Projects/.owner-corpus-55":/owner \
  -v "$HOME/.cache/zatca-sdk":/root/.cache/zatca-sdk -v /tmp/pr11-cross-out:/out \
  -w /repo python:3.12-slim bash -c 'apt-get update -qq && apt-get install -y -qq --no-install-recommends poppler-utils git \
  && python -m pip install --quiet -r requirements.txt && python -m conformance.adapters.fetch_fonts \
  && python -m arabic_pdf_check controls --refresh \
  && python scripts/pr11_cross_host.py --owner-dir /owner --label linux4 --out /out/pr11-linux4.json'
env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --compare /tmp/pr11-mac.json \
  --linux /tmp/pr11-cross-out/pr11-linux4.json --out docs/checker-v0/measurements/pr11/cross-host.json

# ٥أ) عيّنة الجزيرة — الملفات التي تحمل موضع جزيرة على قارئ مشترك، على الهيئتين
env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --include-owner \
  --only owner-21,owner-27,owner-39,calibration-55 --label mac6-islands --out /tmp/islands-mac.json
mkdir -p /tmp/pr11-islands-out
docker run --rm -v "$PWD":/repo -v /tmp/cases-a:/tmp/cases-a -v "$HOME/Projects/.owner-corpus-55":/owner \
  -v "$HOME/.cache/zatca-sdk":/root/.cache/zatca-sdk -v /tmp/pr11-islands-out:/out \
  -w /repo python:3.12-slim bash -c 'apt-get update -qq && apt-get install -y -qq --no-install-recommends poppler-utils git \
  && python -m pip install --quiet -r requirements.txt && python -m conformance.adapters.fetch_fonts \
  && python -m arabic_pdf_check controls --refresh \
  && python scripts/pr11_cross_host.py --owner-dir /owner --include-owner \
     --only owner-21,owner-27,owner-39,calibration-55 --label linux4-islands --out /out/islands-linux.json'
env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --compare /tmp/islands-mac.json \
  --linux /tmp/pr11-islands-out/islands-linux.json --out docs/checker-v0/measurements/pr11/island-cross-host.json

# ٦) المجموعة المودَعة (segment-order.json، schema v5) — من شجرة نظيفة عند الرأس
mkdir -p /tmp/clean-docs
for f in report.pdf report-print.pdf najd.pdf guide-v2-ar.pdf; do ln -sf "$PWD/$f" "/tmp/clean-docs/$f"; done
ZD="$HOME/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples/PDF-A3"
OUT=docs/checker-v0/measurements/segment-order.json
env -u PYTHONPATH .venv/bin/python scripts/segment_order_measure.py --dir "$ZD" --set zatca --out "$OUT"
env -u PYTHONPATH .venv/bin/python scripts/segment_order_measure.py --dir /tmp/clean-docs --set clean-documents --out "$OUT"
env -u PYTHONPATH .venv/bin/python scripts/segment_order_measure.py --dir /tmp/cases-a --set clean-corpus-cases --out "$OUT"

# ٧) قائمة checker-linux على رأس مثبّت بالـsha — لا باسم فرع متحرّك (PR-12) — وبصورة مثبّتة بالـdigest.
#    القائمة تُقرأ من الـworkflow نفسه بـ`ci_test_list.py`؛ النسخة اليدوية السابقة كانت قد انحرفت
#    (`--self-test` كان في الـworkflow وغائبًا عن النسخة).
SHA=<الرأس المطبوع داخل السجل>
git clone --quiet "$PWD" /tmp/pr12-clone && git -C /tmp/pr12-clone checkout --quiet "$SHA"
docker run --rm --init -v /tmp/pr12-clone:/repo -w /repo \
  python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 bash -c '
  set -euo pipefail
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq --no-install-recommends poppler-utils git
  python -m pip install --quiet -r requirements.txt
  python -m conformance.adapters.fetch_fonts
  python -m arabic_pdf_check controls --refresh
  echo "HEAD $(git rev-parse HEAD)"
  echo "DIRTY $(git status --porcelain | wc -l)"
  python -V; pdftotext -v 2>&1 | head -1
  python3 scripts/ci_test_list.py --run'
```

**`--init` ليس تزيينًا (مقاس في PR-12):** بلا مُعالِج للمتقاعدين (PID 1 = `bash`) يبقى الحفيد الذي قتلته
`test_reader_isolation` ميتًا-معلّقًا فينجح `os.kill(pid, 0)` ويُبلَّغ الفحص **فشلًا كاذبًا**؛ وبـ`--init`
(‏`/sbin/docker-init`) نجح **٣/٣**، وبلا `--init` فشل **١/١**.

## المدخلان المؤرشفان (`inputs/`)

المقارنة تُعاد من ملفَّين مودوعين لا من `/tmp`، وبصمتهما معلنة:

| الملف | الحجم | SHA-256 |
|---|---|---|
| `main-161dcb7.json` | ٢٤٦٠٦٩ بايت | `2dd97a77f0465c23491c53fc80c5d4258ff7b7bfb895c031ca64fb4faa34bca2` |
| `branch-82c78e2.json` | ٢٧٤١٣٠ بايت | `48c3ba9f6ec0b4e2ee933718887e3af7ee209ba8690790893634cb8e875584b1` |

```bash
(cd docs/checker-v0/measurements/pr11/inputs && shasum -a 256 -c SHA256SUMS)
```

المدخلان سابقان لراية `dirty` (PR-12)، فلا تدّعي شجرة نظيفة: الغياب مُعلن، والاختبار
`scripts/test_evidence_provenance.py` يطبعه بدل أن يملأه بقيمة لم تُقس.
