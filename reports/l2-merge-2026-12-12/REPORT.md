# تجربة إصلاح L-2 — دمج كتل `/ReversedChars` على سطر واحد

- **التاريخ:** 2026-12-12.
- **الفرع:** `experiment/l2-merge` من `6ac9bd7` (رأس PR #75).
- **المدخلات:** بناءات p27 نفسها التي قاست عليها الجولة السابقة: `guide-v2-ar.pdf`، `report.pdf`، `report-print.pdf` (mtime 2026-12-11 23:40، `6ac9bd7`) من worktree `~/.hermes/cache/scratch/sr-feat`.
- **المرشّح:** `experiments/l2-merge/merge_reversed.py`؛ القياس: `measure_l2.py`.
- **القاعدة:** لا رقم بلا الأمر الذي أنتجه؛ وكل ادعاء يحمل وسَمه.

## 1. المصادر (قبل أي تجربة)

| المصدر | البند | ما يقوله، وما يعنيه هنا |
| :-- | :-- | :-- |
| ISO 32000-1:2008، نسخة Adobe المنشورة: https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/PDF32000_2008.pdf | §14.8.2.3.3 «Reverse-Order Show Strings»، ص578 | «The marked-content tag ReversedChars informs the conforming reader that show strings within a marked-content sequence contain characters in the reverse of page content order. **If the sequence encompasses multiple show strings, only the individual characters within each string shall be reversed; the strings themselves shall be in natural reading order.**» ويضيف: «The show strings may have a SPACE (U+0020) character at the beginning or end to indicate a word break … but shall not contain interior SPACEs.» ⇒ يجوز أن تمتد الكتلة على عدة `Tj`؛ والعكس داخل السلسلة لا بين السلاسل؛ وترتيب السلاسل نفسه شرط. |
| المصدر نفسه | §14.8.2.3.1 «Page Content Order»، ص576 | ترتيب محتوى الصفحة (تسلسل الرسم) وترتيب الشجرة المنطقية **مختلفان**، والكاتب مسؤول عن إقامة الاثنين. يفسّر لماذا يقرأ Acrobat تدفّق المحتوى لا الشجرة وحدها. |
| PDF Reference 1.7: https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/pdfreference1.7old.pdf | §10.7 «Tagged PDF» — القسمان المسمّيان «Page Content Order» (ص889) و«Reverse-Order Show Strings» (ص890–891) | النص السابق نفسه (صيغة أقدم: «the strings themselves are in natural reading order»). **تنبيه بند:** §10.7 هو الفصل؛ الأقسام المسمّاة فيه تقابلها في ISO 14.8.2.3.1 و14.8.2.3.3. |
| Skia، `src/pdf/SkPDFDevice.cpp`: https://github.com/google/skia/blob/main/src/pdf/SkPDFDevice.cpp | السطور 1014–1017 | `if (clusterator.reversedChars()) { out->writeText("/ReversedChars BMC\n"); }` … `EMC`: **كتلة واحدة لكل glyph run**، لا لكل محرف ولا لكل سطر. |
| Skia، `src/pdf/SkClusterator.cpp`: https://skia.googlesource.com/skia/+/refs/heads/main/src/pdf/SkClusterator.cpp | السطور 35–40 | تعليق المصدر: «"ReversedChars" is how PDF deals with RTL text: true if more than one cluster and monotonically decreasing to zero.» والشرط: `glyphCount >= 2 && clusters[0] != 0 && clusters[last] == 0 && nonIncreasing`. |
| Blink، `shape_result.h` و`shape_result.cc` و`harfbuzz_shaper.cc`: https://chromium.googlesource.com/chromium/src/+/refs/heads/main/third_party/blink/renderer/platform/fonts/shaping/shape_result.h · https://chromium.googlesource.com/chromium/src/+/refs/heads/main/third_party/blink/renderer/platform/fonts/shaping/shape_result.cc · https://chromium.googlesource.com/chromium/src/+/refs/heads/main/third_party/blink/renderer/platform/fonts/shaping/harfbuzz_shaper.cc | `ShapeResultRun` (السطور ~490)، `HasFallbackFonts` (880–890)، حلقة التشكيل (950–1003) | كل `ShapeResultRun` يحمل `font_data_` خاصًّا به، و`HasFallbackFonts` يقارن خط كل run بالأساس؛ والتشكيل يأخذ `FontDataForRangeSet` من `FontFallbackIterator`. ⇒ تغيّر الخط داخل السطر الواحد ينتج **run آخر**، ثم Skia تغلّفه بـ`/ReversedChars` مستقل. |
| Unicode UCD، `DerivedBidiClass.txt`: https://www.unicode.org/Public/UCD/latest/ucd/extracted/DerivedBidiClass.txt | السطور 1471–1472 | `003A ; CS # Po COLON` و`002E..002F ; CS`: النقطتان فئة Common Separator (محايد اتجاهيًا)، لا حرف عربي قوي. |

**ما أضافه القياس على البناء (لا مصدر، بل جسر بين المصادر والملف):** في ص2 من الدليل، الكتل الثلاث `50 + 2 + 31` ليست ثلاث فقرات: العربية في `/F30` (Amiri-Regular، 56 CID)، والنقطتان في `/F31` (Amiri-Regular، 3 CID فقط: مسافة، نقطة، نقطتان). أي أن حدود التشغيل الثلاثة في هذا البناء هي **حدود خط/مجموعة فرعية**، لا حدود اتجاه فقرة — وهذا ما يفسّر إصدار Skia ثلاث كتل `/ReversedChars` على سطر بصري واحد.

## 2. الحكم المختصر

- **المرشّح يمرّ بند القياس المطلوب:** ص2 `order_moved` من 1 إلى **0**، والقرّاء الخمسة المقيسون لم يتحرّك عندهم حرف، والبكسل SAME 17/17 في PDFium وMuPDF في الوثائق الثلاث.
- **ويحسّن ص10 من 15 إلى 13** بالقاعدة نفسها (خليتان من خلايا L-3 ذوات الفاصل المحايد)، ويحسّن التقرير والطبعة من 17 إلى 15 (ص16 من 5 إلى 3). لا تراجع في أي صفحة.
- **لكنه ليس إصلاحًا كاملًا لبند ISO:** الدمج لا يغيّر ترتيب السلاسل؛ تبقى في ترتيب الرسم (يسار→يمين)، وشرط «the strings themselves shall be in natural reading order» غير محقق قبل الدمج وبعده. المرشّح يعالج سلوك Acrobat المقاس، لا الامتثال الحرفي للبند. هذا هو الفرق الذي يحتاج قرار Claude والمالك.
- **لا دمج:** القرار للمالك وحده بعد اكتمال الاستماع (P2-12؛ وُثّق في CONTRACT R7).

## 3. المرشّح — القاعدة والتنفيذ

**القاعدة المقاسة:** داخل MCID واحد (أقرب سلف يحمل `/MCID`)، وعلى خط أساس واحد (`y` من أول `Tm` داخل الكتلة، بفرق ≤ 0.001pt)، إذا تتابعت كتل `/ReversedChars BMC … EMC` ولم يكن بينها إلا مشغّلات حالة النص/التموضع — `Tf · Tm · Td · TD · T* · Tr · Tc · Tw · Tz · TL · Ts` — تُدمج في كتلة واحدة: يُحذف `EMC` الخاتم لكل كتلة غير الأخيرة، ويُحذف `/ReversedChars BMC` الفاتح لكل كتلة غير الأولى. **لا يُحذف `Tj` ولا `Tm/Td` ولا بايت نص واحد.**

**الحدود المعلنة للقاعدة:**
- لا تُدمج كتلتان إذا بينهما `Tj` **خارج** `/ReversedChars` (مسافة أو رقم مرسوم خارج الكتلة)، ولا `q/Q`، ولا `BDC/BMC` آخر. لهذا لا تُدمج أرقام تاريخ ص17: بين كتلتي `ديسمبر` و`١٤٤٨هـ` `Tj` للسنتين خارج `/ReversedChars`.
- لا تُدمج كتلتان في MCIDين مختلفين، ولو كان `y` واحدًا؛ هذا يمنع دمج خلايا جدول متجاورة.
- الكتلة المدموجة تبقى داخل الـMCID نفسه؛ ParentTree وشجرة الوسوم لا تُلمسان.

**المدى المقاس:**

| المستند | مجموعات الدمج | كتل `/ReversedChars` المدموجة | أزواج العلامات المحذوفة |
| :-- | --: | --: | --: |
| الدليل | 57 | 180 | 123 |
| التقرير | 87 | 241 | 154 |
| الطبعة | 87 | 241 | 154 |

**إثبات أن التعديل علامات فقط:** `--verify` يقارن تدفّق كل صفحة في المرشّح بتدفّق الأصل بعد حذف مواضع العلامات المخطّطة حرفيًا: `VERIFY PASSED — 17 page(s), 0 differing` في الثلاثة. أي أن تدفّق المحتوى المرشّح = تدفّق الأصل ناقص بايتات `BMC/EMC` وحدها. والعدادات: `/ReversedChars` 588→465 (الدليل)، 552→398 (التقرير والطبعة) — الفرق يساوي عدد الأزواج المحذوفة.

**اللزوجة (idempotence):** تشغيل المرشّح على ناتجه ثانيةً يعطي `TOTAL 0 group(s)`، و`layer_sha` قبل/بعد متطابق، والبكسل SAME 17/17.

## 4. القياس الإلزامي (كاملًا)

| المقياس | الدليل | التقرير | الطبعة |
| :-- | :-- | :-- | :-- |
| PDFium render 150dpi | SAME 17/17 | SAME 17/17 | SAME 17/17 |
| MuPDF render 150dpi | SAME 17/17 | SAME 17/17 | SAME 17/17 |
| كلمات PDFium/MuPDF/poppler/pdfkit/pdfminer | 0 صفحة، 0 كلمة | 0 صفحة، 0 كلمة | 0 صفحة، 0 كلمة |
| `verify_pdf.py` | 42/42 PASS | 42/42 PASS | 42/42 PASS |
| veraPDF 3b/ua1 | 0 قاعدة فاشلة؛ baseline held | 0؛ baseline held | 0؛ baseline held |
| `screen_reader.py` | at-read 334/335 · draw-order 51/51 · roles/parent-tree/annot/header PASS | at-read 310/313 · draw-order 69/69 · roles/parent-tree PASS | كالتقرير |
| ParentTree (هاش) | مطابق قبل/بعد | مطابق | مطابق |
| ختم الفاتورة | `INVOICE LAYER SEAL PASSED — standard-no-crn.xml …` | — | — |

- `screen_reader` JSON للمرشّح مطابق للأساس في الوثائق الثلاث عدا اسم الملف وحده؛ لا فرق في أي فحص.
- `no-ctrl-in-word` أحمر محليًا في الثلاثة، كما في الجولة السابقة: `pdfjs` غير مثبت على هذا الجهاز (`pdfjs-dist` مفقود)، وpoppler يترك 1/5 محارف اتجاه معلنة. ليس أثرًا من الدمج.
- `pdf.js` غير مقيس محليًا؛ أُعلن ولم يُخفَ.

## 5. Acrobat — ما الذي تغيّر فعلًا

### الدليل

`order_moved` (الأساس من `docs/layers/acrobat-baseline.json`، والمرشّح من `--write-baseline`):

```
base   [0,1,0,0,0,0,0,0,0,15,0,1,1,0,0,0,1]   # 19 كتلة / 5 صفحات
cand   [0,0,0,0,0,0,0,0,0,13,0,1,1,0,0,0,1]   # 16 كتلة / 4 صفحات
```

| الصفحة | قبل | بعد | ما حدث |
| --: | --: | --: | :-- |
| **2** | 1 | **0** | سطر الشعار: الكتل الثلاث 50/2/31 صارت كتلة واحدة؛ Acrobat يقرأ الآن: «للعربية حقها في الوثيقة الرقمية: أن تقرأ عينا بوقار، وأن تنسخ عقلا بغير تشويه، وأن تؤرشف دهورا بغير خلل…» بالترتيب المنطقي. |
| **5** | 0 | **0** | لم يتراجع. |
| **10** | 15 | **13** | أُصلحت خليتان بالفاصل المحايد: `MCID 10` «المحرك / القارئ» و`MCID 25` «موثق للسطر · سليم عربيا». المقدمة `MCID 9` تحسّن **داخليًا** (ترتيب «نصلح…» و«كل بناء…» انقلب إلى الصحيح) لكنها ما زالت محسوبة منقولة لعلّة أخرى: `getPageNthWord` يُسقط كلمة «لا» الأولى (لام-ألف) في الأساس والمرشّح معًا؛ والأرجح (`مرجّح`) أن التوكِن الفارغ `''` الذي ظهر في الأساس قبل «نصلح» كان يمثّلها، وقد اختفى في المرشّح. الباقي: 10 خلايا لعلل bdi/التفاف/y-shift، وفقرتان طويلتان (`MCID 49` و`52`) لعلّتهما المعلنة. |
| **12** | 1 | **1** | `MCID 10` = «٦٥٨ ٦٦٨» (كسر/عددان)؛ لا كتلة `/ReversedChars` في هذا البلوك أصلًا. ليست علّة الدمج. |
| **13** | 1 | **1** | دمج أرقام `2.1→21` و`4.10.2→4102`؛ فقدان حدّ كلمة لا حدّ كتلة معكوسة. |
| **17** | 1 | **1** | تاريخ الغلاف `MCID 5`: بين كتلتي `ديسمبر` و`١٤٤٨هـ` `Tj` للسنتين **خارج** `/ReversedChars`؛ القاعدة لا تدمج عبر محتوى غير معكوس. |

**الكلمات والتشكيل:**
- كلمات Acrobat: **2542 → 2540**. الفرق ليس كلمة: على 17 صفحة، لا يوجد أي توكِن غير فارغ أُضيف أو حُذف (multiset متطابق). الفرق توكِنان فارغان `''` فقط: واحد في ص2 وواحد في ص10، عند حدّ الكتلة القديمة. ص2: 76→75؛ ص10: 233→232.
- التشكيل (P2-9): `0/11` (11 وقوعة، 10 متمايزة) قبل وبعد؛ لم يتحرك.

### التقرير والطبعة

```
base order  [3,1,1,1,0,0,1,1,0,0,0,0,0,1,0,5,3]   # 17/9
cand order  [3,1,1,1,0,0,1,1,0,0,0,0,0,1,0,3,3]   # 15/9
```

- ص16: 5→3؛ أُصلحت `MCID 10` و`MCID 19` (فاصل محايد)، وبقيت `6/14/18`. ص17 بلا تغيير (3).
- الكلمات: 1760→1759؛ الفرق توكِن فارغ واحد في ص16؛ لا توكِن غير فارغ تغيّر.
- التشكيل: التقرير 97/97، الطبعة 98/98 — بلا تغيير (الطبعة قيست بـ`report_print_spec` لا `report_spec`).

## 6. تفسير النتيجة — ما يصلحه الدمج وما لا يصلحه

**يصلح:** الكتل التي قسّمها المنتِج عند **فاصل محايد في خط آخر** (نقطتان، شرطة، `·`، `/`) على سطر واحد. هذه هي الحالة التي جعلت Acrobat يعالج كل كتلة كسطر داخلي ثم يقرأها بترتيب الرسم. جمعها في كتلة واحدة يجعله يقرأ السطر كوحدة، فيخرج الترتيب المنطقي. ص2، وخليتا ص10، وخليتا ص16 من هذا الصنف.

**لا يصلح:** (أ) اختلاط `bdi` اللاتيني داخل الخلية؛ (ب) الخلايا الملتفّة على أكثر من سطر؛ (ج) انزياح الصفّ بـ0.2pt؛ (د) دمج الأرقام؛ (هـ) كلمة «لا» (لام-ألف) التي يُسقطها Acrobat من أول السطر — في ص10 المقدمة. هذه علل أخرى، والدمج لا يدّعيها.

**الفجوة مع ISO:** البند §14.8.2.3.3 يطلب أن تكون السلاسل **نفسها** بترتيب القراءة الطبيعي. المرشّح يحذف حدود `BMC/EMC` فقط، ولا يعيد ترتيب `Tj`؛ السلاسل تبقى في ترتيب الرسم (يسار→يمين)، أي أن الشرط غير محقق قبل الدمج وبعده. الدمج يجعل Acrobat يتصرف كأن الكتلة وحدة واحدة — سلوك مفيد للمالك، لكنه ليس امتثالًا حرفيًا للبند. **البديل المطابق للبند** هو إعادة ترتيب السلاسل إلى الترتيب المنطقي مع إعطاء كل محرف `Tm` مطلقًا (وهو ما يثبت `scripts/emit_proof.py` أنه لا يحرّك بكسلًا)؛ لم يُجرَّب بأمر المراجعة («لا تجرّب غيره قبل أن يراجعه Claude»).

## 7. ما لم يُثبت (وما الذي يُغلقه)

- **pdf.js** غير مقيس محليًا (الحزمة غير مثبتة)؛ يُغلق بتشغيل `npm ci --prefix conformance/readers` ثم `measure_l2` على الثلاثة.
- **Falcon PDF** و**Acrobat Read Out Loud** لم يُستمعا؛ القياس كله `getPageNthWord`. يُغلق باستماع المالك مرة واحدة إلى ص2 وص5 وص10 بعد أي تثبيت (كما في §4 من المراجعة).
- **دمج المرشّح في الكاتب** (`fix_text_layer`) لم يُنفَّذ؛ التجربة تعدّل PDF مبنيًّا. يُغلق بتنفيذ القاعدة في الكاتب وإعادة بناء الوثائق الأربع و`render_sha --same` وإعادة تثبيت GOLDEN/parity بعد مراجعة.
- **آلية Acrobat الداخلية** التي تجعله يقرأ الكتلة المدموجة كوحدة: `مجهول`؛ المقيس هو الأثر لا السبب. يُغلق فقط بمصدر من Adobe.
- **سبب إسقاط «لا» الأولى في ص10** (لام-ألف): `مرجّح` أنه سلوك `getPageNthWord` مع الليجاتور/النسخ غير المرئية؛ لم يُشخَّص بضابط مصغّر. يُغلق بمسبار `getPageNthWord` على سطر واحد يبدأ بـ«لا» في ملف شاهد.
- **الأثر على قرّاء آخرين** (pdf.js، Preview، Falcon): Preview لم يُعَد قياسه هنا؛ pdf.js غائب. يُغلق بالقياس عليهما قبل أي تثبيت.
- **البكسل في Acrobat نفسه**: قياس البكسل هنا PDFium/MuPDF فقط؛ Acrobat ليس محرك مقارنة بكسل في هذا المستودع.

## 8. تصحيحات هذه الجولة

- **P2-12:** «الدمج قرار المالك أو Claude» كُتبت مرتين؛ التصحيح الثاني ثُبّت في `docs/layers/CONTRACT.md` كقاعدة **R7**: الدمج قرار المالك وحده بعد اكتمال الاستماع، ومراجعة Claude حكم على الجاهزية لا قرار دمج. (تعليق PR السابق يبقى مصحَّحًا بهذا التقرير.)
- **«تامة.» ص14:** المسافة اللاحقة التي ذكرها Claude في Acrobat لا تُحسب حركة: `order_moved` يجرّد كل ما ليس حرفًا/رقمًا (`letters()`)، وكذلك `word_only`. التفريغ يطبع التوكن «تامة» بلا مسافة لاحقة في الأساس والمرشّح، فلا أثر لها في العدّ.

## 9. الملفات

- `experiments/l2-merge/merge_reversed.py` — المرشّح + `--report` + `--verify`.
- `experiments/l2-merge/measure_l2.py` — البكسل (PDFium/MuPDF) والقرّاء وParentTree.
- `reports/l2-merge-2026-12-12/evidence/` — مخرجات القياس الخام: `measure-three.txt`، `render-sha-three.txt`، `acrobat-*-candidate.json`، `screen-reader-*-candidate.json`، `verify-*.txt`، `verapdf-*.txt`، `invoice-seal.txt`.

## 10. المالحق — أوامر إعادة القياس

```bash
# الدليل (والتقرير والطبعة بالتبديل)
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf -o guide-l2.pdf
.venv/bin/python experiments/l2-merge/merge_reversed.py --verify guide-v2-ar.pdf guide-l2.pdf
.venv/bin/python experiments/l2-merge/measure_l2.py guide-v2-ar.pdf guide-l2.pdf

# Acrobat (macOS فقط؛ يغلق مستندات Acrobat غير المحفوظة يرفض)
.venv/bin/python scripts/acrobat_gate.py guide-l2.pdf --write-baseline /tmp/l2-acrobat-guide.json

# البوابات
PDF_SPEC=nav_spec .venv/bin/python scripts/verify_pdf.py guide-l2.pdf
PDF_SPEC=nav_spec .venv/bin/python scripts/verapdf_gate.py guide-l2.pdf 3b ua1
PDF_SPEC=nav_spec .venv/bin/python scripts/screen_reader.py guide-l2.pdf
```
