# تجربة إصلاح L-2 — دمج كتل `/ReversedChars` على سطر واحد

- **التاريخ:** 2026-12-12.
- **الفرع:** `experiment/l2-merge` من `6ac9bd7` (رأس PR #75).
- **المدخلات:** بناءات p27 من `6ac9bd7` في worktree `~/.hermes/cache/scratch/sr-feat`: الدليل (2026-12-11 23:40، `sha256 4fabcaa7…`)، التقرير (2026-12-11 21:26، `6d280e22…`)، الطبعة (2026-12-11 21:26، `784c08a5…`). الجدول الكامل للمدد والبصمات في `evidence/inputs.txt`.
- **المرشّح:** `experiments/l2-merge/merge_reversed.py`؛ القياس: `measure_l2.py`.
- **القاعدة:** لا رقم بلا الأمر الذي أنتجه؛ وكل ادعاء يحمل وسَمه.

## 1. المصادر (قبل أي تجربة)

| المصدر | البند | ما يقوله، وما يعنيه هنا |
| :-- | :-- | :-- |
| ISO 32000-1:2008، نسخة Adobe المنشورة: https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/PDF32000_2008.pdf | §14.8.2.3.3 «Reverse-Order Show Strings»، ص578 | «The marked-content tag ReversedChars informs the conforming reader that show strings within a marked-content sequence contain characters in the reverse of page content order. **If the sequence encompasses multiple show strings, only the individual characters within each string shall be reversed; the strings themselves shall be in natural reading order.**» ويضيف: «The show strings may have a SPACE (U+0020) character at the beginning or end to indicate a word break … but shall not contain interior SPACEs.» ⇒ يجوز أن تمتد الكتلة على عدة `Tj`؛ والعكس داخل السلسلة لا بين السلاسل؛ وترتيب السلاسل نفسه شرط. |
| المصدر نفسه | §14.8.2.3 «Page Content Order» / §14.8.2.3.1 «General»، ص576 | ترتيب محتوى الصفحة (تسلسل الرسم) وترتيب الشجرة المنطقية **مختلفان**، والكاتب مسؤول عن إقامة الاثنين. يفسّر لماذا يقرأ Acrobat تدفّق المحتوى لا الشجرة وحدها. |
| PDF Reference 1.7: https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/pdfreference1.7old.pdf | §10.7 «Tagged PDF» — القسمان المسمّيان «Page Content Order» (ص889) و«Reverse-Order Show Strings» (ص890–891) | النص السابق نفسه (صيغة أقدم: «the strings themselves are in natural reading order»). **تنبيه بند:** §10.7 هو الفصل؛ «Page Content Order» يقابل ISO 14.8.2.3 (و§14.8.2.3.1 «General»)، و«Reverse-Order Show Strings» يقابل 14.8.2.3.3. |
| Skia، `src/pdf/SkPDFDevice.cpp`: https://github.com/google/skia/blob/main/src/pdf/SkPDFDevice.cpp | السطور 1014–1017 | `if (clusterator.reversedChars()) { out->writeText("/ReversedChars BMC\n"); }` … `EMC`: **كتلة واحدة لكل glyph run**، لا لكل محرف ولا لكل سطر. |
| Skia، `src/pdf/SkClusterator.cpp`: https://skia.googlesource.com/skia/+/refs/heads/main/src/pdf/SkClusterator.cpp | السطور 35–40 | تعليق المصدر: «"ReversedChars" is how PDF deals with RTL text: true if more than one cluster and monotonically decreasing to zero.» والشرط: `glyphCount >= 2 && clusters[0] != 0 && clusters[last] == 0 && nonIncreasing`. |
| Blink، `shape_result.h` و`shape_result.cc` و`harfbuzz_shaper.cc`: https://chromium.googlesource.com/chromium/src/+/refs/heads/main/third_party/blink/renderer/platform/fonts/shaping/shape_result.h · https://chromium.googlesource.com/chromium/src/+/refs/heads/main/third_party/blink/renderer/platform/fonts/shaping/shape_result.cc · https://chromium.googlesource.com/chromium/src/+/refs/heads/main/third_party/blink/renderer/platform/fonts/shaping/harfbuzz_shaper.cc | `ShapeResultRun` (السطور ~490)، `HasFallbackFonts` (880–890)، حلقة التشكيل (950–1003) | كل `ShapeResultRun` يحمل `font_data_` خاصًّا به، و`HasFallbackFonts` يقارن خط كل run بالأساس؛ والتشكيل يأخذ `FontDataForRangeSet` من `FontFallbackIterator`. ⇒ تغيّر الخط داخل السطر الواحد ينتج **run آخر**، ثم Skia تغلّفه بـ`/ReversedChars` مستقل. |
| Unicode UCD، `DerivedBidiClass.txt`: https://www.unicode.org/Public/UCD/latest/ucd/extracted/DerivedBidiClass.txt | السطور 1471–1472 | `003A ; CS # Po COLON` و`002E..002F ; CS`: النقطتان فئة Common Separator (محايد اتجاهيًا)، لا حرف عربي قوي. |

**ما أضافه القياس على البناء (لا مصدر، بل جسر بين المصادر والملف):** في ص2 من الدليل، الكتل الثلاث `50 + 2 + 31` ليست ثلاث فقرات: العربية في `/F30` (Amiri-Regular، 56 CID)، والنقطتان في `/F31` (Amiri-Regular، 3 CID فقط: مسافة، نقطة، نقطتان). أي أن حدود التشغيل الثلاثة في هذا البناء هي **حدود خط/مجموعة فرعية**، لا حدود اتجاه فقرة — وهذا ما يفسّر إصدار Skia ثلاث كتل `/ReversedChars` على سطر بصري واحد.

## 2. الحكم المختصر

- **المرشّح يمرّ بند القياس المطلوب:** ص2 `order_moved` من 1 إلى **0**، والقرّاء الخمسة المقيسون لم يتحرّك عندهم حرف، والبكسل SAME 17/17 في PDFium وMuPDF في الوثائق الثلاث. `مُثبت` (أوامر §4/§10).
- **ويحسّن ص10 من 15 إلى 13** بالقاعدة نفسها (خليتان من خلايا L-3 ذوات الفاصل المحايد)، ويحسّن التقرير والطبعة من 17 إلى 15 (ص16 من 5 إلى 3). لا تراجع في أي صفحة. `مُثبت`.
- **بوابة `acrobat-words` المثبّتة حمراء على المرشّح** لأنها ترفض أي حركة — تحسّنًا أو تراجعًا: ص2 وص10 تحت الأساس في عدد الكلمات (توكِنان فارغان)، وكتلتا ترتيب تحسّنتا. هذا سلوك R5/R6 المعلن، وليس تراجعًا؛ ولا تُعاد تثبيت الأساسات إلا بأمر المالك. التفاصيل في §5 و§7.
- **لكنه ليس إصلاحًا كاملًا لبند ISO:** الدمج لا يغيّر ترتيب السلاسل؛ تبقى في ترتيب الرسم (يسار→يمين)، وشرط «the strings themselves shall be in natural reading order» غير محقق قبل الدمج وبعده. المرشّح يعالج سلوك Acrobat المقاس، لا الامتثال الحرفي للبند. هذا هو الفرق الذي يحتاج **حكم جاهزية من Claude، وقرار المالك وحده**. `مُثبت` (نص البند + تدفّق المحتوى).
- **ينتظر قرار المالك.** لا دمج: القرار للمالك وحده بعد اكتمال الاستماع (P2-12؛ CONTRACT R7).

## 3. المرشّح — القاعدة والتنفيذ

**القاعدة المقاسة:** داخل MCID واحد (أقرب سلف يحمل `/MCID`)، وعلى خط أساس واحد (كل مشغّل تموضع نصي — `Tm` · `Td` · `TD` · `T*` — يعطي `y` واحدًا، والفرق بين كتلتين ≤ 0.001pt)، إذا تتابعت كتل `/ReversedChars BMC … EMC` ولم يكن بينها إلا مشغّلات حالة النص/التموضع — `Tf · Tm · Td · TD · T* · Tr · Tc · Tw · Tz · TL · Ts` — تُدمج في كتلة واحدة: يُحذف `EMC` الخاتم لكل كتلة غير الأخيرة، ويُحذف `/ReversedChars BMC` الفاتح لكل كتلة غير الأولى. **لا يُحذف `Tj` ولا `Tm/Td` ولا بايت نص واحد.**

**الحدود المعلنة للقاعدة:**
- لا تُدمج كتلتان إذا بينهما `Tj` **خارج** `/ReversedChars` (مسافة أو رقم مرسوم خارج الكتلة)، ولا `q/Q`، ولا `BDC/BMC` آخر. لهذا لا تُدمج أرقام تاريخ ص17: بين كتلتي `ديسمبر` و`١٤٤٨هـ` `Tj` للسنتين خارج `/ReversedChars`.
- لا تُدمج كتلتان في MCIDين مختلفين، ولو كان `y` واحدًا؛ هذا يمنع دمج خلايا جدول متجاورة.
- الكتلة المدموجة تبقى داخل الـMCID نفسه؛ ParentTree وشجرة الوسوم لا تُلمسان.

**المدى المقاس:**

| المستند | مجموعات الدمج | مناطق مدموجة | الحدود المدموجة | مواضع العلامات المحذوفة |
| :-- | --: | --: | --: | --: |
| الدليل | 57 | 180 | 123 | 246 |
| التقرير | 85 | 227 | 142 | 284 |
| الطبعة | 85 | 227 | 142 | 284 |

**إثبات أن التعديل علامات فقط:** `--verify` لا يعيد استعمال `analyse`؛ بل يحاذي تدفّق توكنات الأصل مع المرشّح، ويقبل الاختلاف فقط عندما يكون توكن الأصل `EMC` أو `/ReversedChars BMC`، ثم يحذف تلك المواضع من **بايتات الأصل** ويقارنها بالمرشّح بايتًا ببايت. الأمر يرفض التمرير الفارغ (0 حدود) ويطبع العدد: `VERIFY PASSED — 17 page(s), 0 differing, 123 boundary pair(s) / 246 marker edit(s) removed` (الدليل)، و142/284 (التقرير والطبعة). أي أن تدفّق المحتوى المرشّح = تدفّق الأصل ناقص علامات `BMC/EMC` وحدها. والعدادات: `/ReversedChars` 588→465 (الدليل)، 552→410 (التقرير والطبعة). المخرجات في `evidence/verify-marker-edit.txt`.

**اللزوجة (idempotence):** تشغيل المرشّح على ناتجه ثانيةً يعطي `TOTAL 0 group(s)` مع `--expect 0`، و`--verify candidate candidate --expect 0`، و`layer_sha` قبل/بعد متطابق. المخرج في `evidence/idempotence.txt`. (بدون `--expect 0` يفشل `--verify` لأنه لا يقبل تمريرًا فارغًا.)

**حارس القاعدة:** `test_merge_rule.py` يبني 12 فحصًا: حالتان تُدمجان (كتلتان، و`Td` أفقي داخل السطر)، وست حالات تُرفض (`q/Q`، `Tj` خارج الكتل، MCID آخر، `y` آخر، كتلة متعددة الأسطر بـ`Tm`، وأخرى بـ`Td`/`T*`)، وفحص `Tm` ناقص المشغّلات، وفحصا `marker_only_spans`. شرط الخط الأساسي الآن يضيف `y` عند **كل** مشغّل تموضع نصي (`Tm`، `Td`، `TD`، `T*`)، لا عند `Tm` وحده. المخرج: `RULE TESTS PASSED` (12/12).

## 4. القياس الإلزامي (كاملًا)

| المقياس | الدليل | التقرير | الطبعة | الوسم |
| :-- | :-- | :-- | :-- | :-- |
| PDFium render 150dpi | SAME 17/17 | SAME 17/17 | SAME 17/17 | `مُثبت` (`measure_l2` + `render-sha-three.txt`) |
| MuPDF render 150dpi | SAME 17/17 | SAME 17/17 | SAME 17/17 | `مُثبت` (`measure_l2`) |
| كلمات PDFium/MuPDF/poppler/pdfkit/pdfminer | 0 صفحة، 0 كلمة | 0 صفحة، 0 كلمة | 0 صفحة، 0 كلمة | `مُثبت`؛ **pdf.js غير مقيس — `مجهول`** |
| `verify_pdf.py` | 42/42 PASS | 42/42 PASS | 42/42 PASS | `مُثبت` |
| veraPDF 3b/ua1 | 0 قاعدة فاشلة؛ baseline held | 0؛ baseline held | 0؛ baseline held | `مُثبت` |
| `screen_reader.py` | at-read 334/335 · draw-order 51/51 · roles/parent-tree/annot/header PASS · **no-ctrl FAIL** (poppler 1، pdfjs مفقود) | at-read 310/313 · draw-order 69/69 · roles/parent-tree PASS · **no-ctrl FAIL** (poppler 5، pdfjs مفقود) | كالتقرير | `مُثبت` |
| ParentTree | `parent-tree` PASS · hash البايتات الخام مطابق | مطابق | مطابق | `مُثبت` (البايتات الخام؛ الدلالة من `screen_reader`) |
| ختم الفاتورة | `INVOICE LAYER SEAL PASSED — standard-no-crn.xml …` على البناء غير المتغيّر | — | — | `مُثبت`؛ **المرشّح لم يُشغَّل على الفاتورة** |

- `screen_reader` JSON للمرشّح مطابق للأساس في الوثائق الثلاث بعد إسقاط حقل اسم الملف؛ الأساس والمرشّح والـdiff في `evidence/` (`screen-reader-*.json`، `screen-reader-diff.txt`). هذا لا يشمل `no-ctrl-in-word`: هو **أحمر** في الثلاثة كما في الأساس.
- `no-ctrl-in-word` أحمر محليًا لأن `pdfjs` غير مثبت على هذا الجهاز (شرط «قارئ مطلوب مفقود» في الفحص)، وpoppler يترك 1/5 محارف اتجاه معلنة. ليس أثرًا من الدمج.
- `pdf.js` غير مقيس محليًا؛ أُعلن ولم يُخفَ. Preview/Falcon لم يُقاسا هنا.
- **الفاتورة:** لم يُطبَّق عليها المرشّح. اختبار الختم يبني الفاتورة غير المتغيّرة ويتحقق أن الختم يمكن أن يفشل. أي دمج في الكاتب يغيّر `/Contents` ويلزمه إعادة ختم `layer_sha` بسبب معلن (انظر §7).

## 5. Acrobat — ما الذي تغيّر فعلًا

### الدليل

`order_moved` (الأساس من `docs/layers/acrobat-baseline.json`، والمرشّح من `--write-baseline`):

```
base   [0,1,0,0,0,0,0,0,0,15,0,1,1,0,0,0,1]   # 19 كتلة / 5 صفحات
cand   [0,0,0,0,0,0,0,0,0,13,0,1,1,0,0,0,1]   # 16 كتلة / 4 صفحات
```

**حكم البوابة المثبّتة:** `scripts/acrobat_gate.py` على المرشّح **يفشل (exit 1)** أمام `docs/layers/acrobat-baseline.json`: صفحتان تحت الأساس في عدد الكلمات (ص2 وص10، كلاهما توكِن فارغ) وكتلتا `order_moved` **تحسّنتا** (ص2، ص10). البوابة ترفض الاتجاهين بقصد (R5/R6)، فهذا ليس تراجعًا؛ لكن **لا تُعاد تثبيت الأساسات إلا بأمر المالك** بعد الاستماع. المخرجات الكاملة (وفيها عيّنات MCID) في `evidence/acrobat-gate-guide-check.txt`؛ وقياس التقرير والطبعة في `acrobat-gate-{report,print}-check.txt`.

| الصفحة | قبل | بعد | ما حدث |
| --: | --: | --: | :-- |
| **2** | 1 | **0** | سطر الشعار: الكتل الثلاث 50/2/31 صارت كتلة واحدة؛ Acrobat يقرأ الآن: «للعربية حقها في الوثيقة الرقمية: أن تقرأ عينا بوقار، وأن تنسخ عقلا بغير تشويه، وأن تؤرشف دهورا بغير خلل…» بالترتيب المنطقي. |
| **5** | 0 | **0** | لم يتراجع. |
| **10** | 15 | **13** | أُصلحت خليتان بالفاصل المحايد: `MCID 10` «المحرك / القارئ» و`MCID 25` «موثق للسطر · سليم عربيا». المقدمة `MCID 9` تحسّن **داخليًا** (ترتيب «نصلح…» و«كل بناء…» انقلب إلى الصحيح) لكنها ما زالت محسوبة منقولة لعلّة أخرى: `getPageNthWord` يُسقط كلمة «لا» الأولى (لام-ألف) في الأساس والمرشّح معًا؛ والأرجح (`مرجّح`) أن التوكِن الفارغ `''` الذي ظهر في الأساس قبل «نصلح» كان يمثّلها، وقد اختفى في المرشّح. الباقي: 10 خلايا لعلل bdi/التفاف/y-shift، وفقرتان طويلتان (`MCID 49` و`52`) لعلّتهما المعلنة. |
| **12** | 1 | **1** | `MCID 10` = «٦٥٨ ٦٦٨» (كسر/عددان)؛ لا كتلة `/ReversedChars` في هذا البلوك أصلًا. ليست علّة الدمج. |
| **13** | 1 | **1** | دمج أرقام `2.1→21` و`4.10.2→4102`؛ فقدان حدّ كلمة لا حدّ كتلة معكوسة. |
| **17** | 1 | **1** | تاريخ الغلاف `MCID 5`: بين كتلتي `ديسمبر` و`١٤٤٨هـ` `Tj` للسنتين **خارج** `/ReversedChars`؛ القاعدة لا تدمج عبر محتوى غير معكوس. |

**الكلمات والتشكيل:**
- كلمات Acrobat: **2542 → 2540**. الفرق ليس كلمة في القياس المجرَّد: تفريغ `acrobat_gate` يستعمل `getPageNthWord` الافتراضي، وهو **ينزع الترقيم**؛ لذلك يطبع `diff_words.py` العبارة الدقيقة `NON-EMPTY STRIPPED TOKENS IDENTICAL`. الفرق توكِنان فارغان `''` فقط: واحد في ص2 وواحد في ص10، عند حدّ الكتلة القديمة. ص2: 76→75؛ ص10: 233→232. الأثر الكامل في `evidence/words-diff.txt`.
- **الترقيم بالاستخراج الخام:** بلا نزع، النقطتان تلتحقان بكلمتهما كما في المصدر — `الرقمية` + `:` → `الرقمية:` و`آخر` + `:` → `آخر:` في الدليل، و`التفاعلية` + `:` → `التفاعلية:` في التقرير. هذا **تحسّن** في التصاق الكلمة بعلامتها، وليس تطابقًا في الترقيم؛ لا يُدّعى الثاني.
- التشكيل (P2-9): الدليل **0/11** (11 وقوعة، 10 متمايزة، 0 مقروءة كاملة) قبل وبعد؛ لم يتحرك. `مُثبت` من `acrobat-guide-candidate.json`.

### التقرير والطبعة

```
base order  [3,1,1,1,0,0,1,1,0,0,0,0,0,1,0,5,3]   # 17/9
cand order  [3,1,1,1,0,0,1,1,0,0,0,0,0,1,0,3,3]   # 15/9
```

- ص16: 5→3؛ أُصلحت `MCID 10` و`MCID 19` (فاصل محايد)، وبقيت `6/14/18`. ص17 بلا تغيير (3).
- الكلمات: 1760→1759؛ الفرق توكِن فارغ واحد في ص16؛ لا توكِن غير فارغ تغيّر (`evidence/words-diff.txt`).
- التشكيل: التقرير **0/97**، الطبعة **0/98** — بلا تغيير (الطبعة قيست بـ`report_print_spec` لا `report_spec`). `مُثبت` من `acrobat-{report,print}-candidate.json`.

## 6. تفسير النتيجة — ما يصلحه الدمج وما لا يصلحه

**يصلح:** الكتل التي قسّمها المنتِج عند **فاصل محايد في خط آخر** (نقطتان، شرطة، `·`، `/`) على سطر واحد. هذه هي الحالة التي جعلت Acrobat يعالج كل كتلة كسطر داخلي ثم يقرأها بترتيب الرسم. جمعها في كتلة واحدة يجعله يقرأ السطر كوحدة، فيخرج الترتيب المنطقي. ص2، وخليتا ص10، وخليتا ص16 من هذا الصنف.

**لا يصلح:** (أ) اختلاط `bdi` اللاتيني داخل الخلية؛ (ب) الخلايا الملتفّة على أكثر من سطر؛ (ج) انزياح الصفّ بـ0.2pt؛ (د) دمج الأرقام؛ (هـ) كلمة «لا» (لام-ألف) التي يُسقطها Acrobat من أول السطر — في ص10 المقدمة. هذه علل أخرى، والدمج لا يدّعيها.

**الفجوة مع ISO:** البند §14.8.2.3.3 يطلب أن تكون السلاسل **نفسها** بترتيب القراءة الطبيعي. المرشّح يحذف حدود `BMC/EMC` فقط، ولا يعيد ترتيب `Tj`؛ السلاسل تبقى في ترتيب الرسم (يسار→يمين)، أي أن الشرط غير محقق قبل الدمج وبعده. الدمج يجعل Acrobat يتصرف كأن الكتلة وحدة واحدة — سلوك مفيد للمالك، لكنه ليس امتثالًا حرفيًا للبند. **البديل المطابق للبند** هو إعادة ترتيب السلاسل إلى الترتيب المنطقي مع إعطاء كل محرف `Tm` مطلقًا. `scripts/emit_proof.py` يبرهن على **سطر اصطناعي واحد** أن الترتيب لا يحرّك بكسلًا؛ لكنه لا يعيد بناء السطر داخل صفحته ولا يقيس 17/17، فالبديل `مرجّح` لا `مُثبت`، ولم يُجرَّب بأمر المراجعة («لا تجرّب غيره قبل أن يراجعه Claude»).

## 7. ما لم يُثبت (وما الذي يُغلقه)

- **بوابة Acrobat المثبّتة حمراء** على المرشّح (ص2/ص10 تحت الأساس في الكلمات، وكتلتا ترتيب تحسّنتا). لا تُعاد التثبيت إلا بأمر المالك بعد الاستماع؛ يُغلق بـ`--write-baseline` للأساسات الثلاثة بعد القرار. المخرجات في `evidence/acrobat-gate-*-check.txt`.
- **الفاتورة:** المرشّح لم يُشغَّل عليها؛ اختبار الختم على البناء غير المتغيّر يمر، لكن `layer_sha` يهشّ `/Contents`، فأي دمج في الكاتب يغيّر الختم ويلزمه إعادة تثبيت بسبب. يُغلق بتشغيل المرشّح على فاتورة ذيل ثم `test_invoice_layer_seal --seal --because …` بعد قرار.
- **Form XObjects:** الأداة تقرأ تدفّقات الصفحات فقط. المقيس: 50/47/47 form في الوثائق الثلاث، و**0** منها يحمل `/ReversedChars`؛ `measure_l2` يفشل بالاسم إن وُجد. يُغلق بمسح النماذج و`/Matrix` كما في `pdfops`.
- **pdf.js** غير مقيس محليًا (الحزمة غير مثبتة)؛ يُغلق بتشغيل `npm ci --prefix conformance/readers` ثم `measure_l2` على الثلاثة.
- **Falcon PDF** و**Acrobat Read Out Loud** لم يُستمعا؛ القياس كله `getPageNthWord`. يُغلق باستماع المالك مرة واحدة إلى ص2 وص5 وص10 بعد أي تثبيت (كما في §4 من المراجعة).
- **دمج المرشّح في الكاتب** (`fix_text_layer.join_lines` عند `RUN_GAP`) لم يُنفَّذ؛ التجربة تعدّل PDF مبنيًّا. السكربت الطويل **ليس** ناقل الدمج (P-1)؛ يُغلق بتنفيذ ~30 سطرًا في الكاتب، ثم إعادة بناء الوثائق الأربع و`render_sha --same` و`measure_l2` وإعادة تثبيت GOLDEN/parity/الختم بعد مراجعة.
- **آلية Acrobat الداخلية** التي تجعله يقرأ الكتلة المدموجة كوحدة: `مجهول`؛ المقيس هو الأثر لا السبب. يُغلق فقط بمصدر من Adobe.
- **سبب إسقاط «لا» الأولى في ص10** (لام-ألف): `مرجّح` أنه سلوك `getPageNthWord` مع الليجاتور/النسخ غير المرئية؛ لم يُشخَّص بضابط مصغّر. يُغلق بمسبار `getPageNthWord` على سطر واحد يبدأ بـ«لا» في ملف شاهد.
- **الأثر على قرّاء آخرين** (pdf.js، Preview، Falcon): Preview لم يُعَد قياسه هنا؛ pdf.js غائب. يُغلق بالقياس عليهما قبل أي تثبيت.
- **البكسل في Acrobat نفسه**: قياس البكسل هنا PDFium/MuPDF فقط؛ Acrobat ليس محرك مقارنة بكسل في هذا المستودع.
- **إعادة بناء المدخلات:** لم يُعَد بناؤها من المصدر في هذه الجولة؛ الاعتماد على بصمات `evidence/inputs.txt` و`source_sha256` في المانيفست. يُغلق بإعادة بناء من `6ac9bd7` ومقارنة `render_sha --same` للمدخلات.

## 7.1 توصية مستدامة — P-1 (لم تُنفَّذ بعد)

**P-1: اجعل القاعدة ملكًا واحدًا في الكاتب، لا سكربتًا ثانيًا.**
- **ما يُبنى:** دالة في `fix_text_layer.join_lines` عند موضع `RUN_GAP` (حيث تُدمج كتل السطر أصلًا)، تحتفظ بشرطي `y` و`MCID` وبقائمة `SAFE_BETWEEN`؛ حجمها ~30 سطرًا. تبقى `merge_reversed.py` ضابطًا خارجيًا (counter-check) لا ناقل الدمج.
- **ما يُقاس به:** إعادة بناء الوثائق الأربع؛ `render_sha --same` 17/17؛ `measure_l2` بالقرّاء الثلاثة المطلوبة؛ `--verify` بعدد حدود متوقع؛ إعادة ختم الفاتورة وparity/GOLDEN بسبب.
- **ما لا يُفرض بيد واحدة:** ترتيب الدمج داخل `join_lines` يغيّر ترتيب الزيارات في `FontState`؛ يجب قياس `layer_sha` قبل/بعد وإعلان الأثر. لا يُنفَّذ قبل قرار المالك.

## 8. تصحيحات هذه الجولة

- **P2-12:** «الدمج قرار المالك أو Claude» كُتبت مرتين؛ التصحيح الثاني ثُبّت في `docs/layers/CONTRACT.md` كقاعدة **R7**: **دمج الفرع/PR في main قرار المالك وحده**؛ ولا يُدمج تغيير محتوى يغيّر تجربة الاستماع قبل اكتمال جولة الاستماع (R2). مراجعة Claude حكم جاهزية لا قرار دمج، وتلك القاعدة تسود على أي نص سابق يخالفها. جملة «ينتظر قرار المالك» مكتوبة في §2 من هذا التقرير.
- **«تامة.» ص14:** المسافة اللاحقة التي ذكرها Claude في Acrobat لا تُحسب حركة: `order_moved` يجرّد كل ما ليس حرفًا/رقمًا (`letters()`)، وكذلك `word_only`. التفريغ يطبع التوكن «تامة» بلا مسافة لاحقة في الأساس والمرشّح، فلا أثر لها في العدّ.

## 9. الملفات

- `experiments/l2-merge/merge_reversed.py` — المرشّح + `--report` + `--verify` المستقل + `--expect`.
- `experiments/l2-merge/measure_l2.py` — البكسل (PDFium من `render_sha` + MuPDF) والقرّاء وParentTree؛ يفشل عند أي حركة مطلوبة أو اختلاف عدد صفحات أو Form يحمل `/ReversedChars`.
- `experiments/l2-merge/test_merge_rule.py` — حارس القاعدة (12 فحصًا مصطنعًا).
- `experiments/l2-merge/diff_words.py` — مقارنة تفريغات Acrobat (multiset غير الفارغ + التوكِنات الفارغة).
- `reports/l2-merge-2026-12-12/evidence/` — `measure-three.txt`، `render-sha-three.txt`، `verify-marker-edit.txt`، `verify-pdf.txt`، `verapdf-three.txt`، `idempotence.txt`، `rule-tests.txt`، `inputs.txt`، `words-diff.txt`، `screen-reader-diff.txt`، `acrobat-gate-*-check.txt`، `acrobat-*-candidate.json`، `screen-reader-*-{base,candidate}.json`، `invoice-seal.txt`.

## 10. الملاحق — أوامر إعادة القياس

```bash
# الدليل (والتقرير 85/142، والطبعة 85/142 بالتبديل)
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf --report --expect 57
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf -o guide-l2.pdf --expect 57
.venv/bin/python experiments/l2-merge/merge_reversed.py --verify guide-v2-ar.pdf guide-l2.pdf --expect 123
.venv/bin/python experiments/l2-merge/measure_l2.py guide-v2-ar.pdf guide-l2.pdf
.venv/bin/python experiments/l2-merge/test_merge_rule.py
.venv/bin/python scripts/render_sha.py --same guide-v2-ar.pdf guide-l2.pdf

# idempotence (0 حدود متوقعة، لا تمرير فارغ غير معلن)
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-l2.pdf --report --expect 0
.venv/bin/python experiments/l2-merge/merge_reversed.py --verify guide-l2.pdf guide-l2.pdf --expect 0

# كلمات Acrobat (تفريغان ثم diff)
.venv/bin/python scripts/acrobat_gate.py guide-v2-ar.pdf --dump /tmp/base-words.txt
.venv/bin/python scripts/acrobat_gate.py guide-l2.pdf --dump /tmp/cand-words.txt --baseline /tmp/l2-acrobat-guide.json
.venv/bin/python experiments/l2-merge/diff_words.py /tmp/base-words.txt /tmp/cand-words.txt

# Acrobat (macOS فقط؛ يرفض إغلاق مستند غير محفوظ).
# قياس المرشّح أمام الأساس المثبّت يفشل بقصد (improved + below baseline) حتى قرار إعادة التثبيت.
.venv/bin/python scripts/acrobat_gate.py guide-l2.pdf
.venv/bin/python scripts/acrobat_gate.py guide-l2.pdf --write-baseline /tmp/l2-acrobat-guide.json

# البوابات
PDF_SPEC=nav_spec .venv/bin/python scripts/verify_pdf.py guide-l2.pdf
PDF_SPEC=nav_spec .venv/bin/python scripts/verapdf_gate.py guide-l2.pdf 3b ua1
PDF_SPEC=nav_spec .venv/bin/python scripts/screen_reader.py guide-l2.pdf
```
