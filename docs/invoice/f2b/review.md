## Verdict — الحكم

**APPROVE** — بعد دورة إصلاح واحدة. المراجعة الأولى أعطت `APPROVE WITH FIXES`: 47 finding (3 حرجة · 27 P2 ·
17 P3)، أُصلح منها 39، وأُعلن 8 بسبب مقيس. البوابة الحمراء الوحيدة (`B5-الفاحص`) بيئية ومتطابقة على `main`.

| | |
|---|---|
| المدى | `0041e93...f1ba458` (three-dot)؛ وما بعده أُسند صراحة: `9b244a0` وهذه الدورة |
| المقاعد | ثلاثة معزولة: Standards · Spec · Structure — كل واحد بسياقه المصاغ، بلا تاريخ الجلسة |
| الكاتب | لم يراجع نفسه؛ المقاعد قرأت المدى بـ`git show`/`git diff` فقط |
| الحدّ | المقاعد حكمت على `f1ba458`؛ العمل غير المودَع حينها (حراسة `Tr`/`Tc`/`Tz`) نبّه مقعدان أنهما لم يحكما عليه |

## Standards — هل بُني صحيحًا؟

- P0 · `scripts/fix_text_layer.py:717` حراسة `- {0}` ترفض أي `3 Tr`، ومخرَج الكاتب نفسه `3 Tr`، و`scripts/test_fix_text_layer_parity.py:69` يعيد تشغيله على ملف مبني ⇒ بناء CI يسقط. أُصلح في `9b244a0`: الوضعان `0` و`3` مُنمذجان، وparity `FAILED → PASSED` على أربعة مستندات — **PROVEN**
- P1 · `docs/invoice/README.md:190` الجدول يقول `line1.row = missing` والأمر الموثَّق `--declared docs/invoice/f2a/after.json` يطبع `mangled` من `docs/invoice/f2a/after.json:93`. أُصلح: قياس f2b مودَع في `docs/invoice/f2b/after.json` والأمر يشير إليه؛ الجدول المولَّد يطابق المنشور (0 فرق) — **PROVEN**
- P2 · `scripts/fix_text_layer.py:825` `pen_at` يرجع `0.0` عند غياب الإظهار، وهي الهندسة نفسها التي يزيلها الإصلاح. أُصلح: `RuntimeError` بالاسم + فحص `refuses-a-show-it-cannot-place` — **PROVEN**
- P2 · `scripts/fix_text_layer.py:138` خطّ بلا جدول عروض يُسكت القلم (`st = None`)، فكل إزاحة بعده مقصورة. أُصلح: `pen_gap_at` يرفض أي span بعد الفجوة — **PROVEN**
- P2 · `scripts/fix_text_layer.py:102` `_advance` يجمع عروض الجليفات وحدها ولا `Tc`/`Tz`/`Tw`، والحراسة ترفض `Tr` وحده. أُصلح: `TC_MODE`/`TZ_MODE` يرفضان التدفّق بالاسم — **PROVEN**
- P2 · `scripts/fix_text_layer.py:90` `PEN_TOK` مُمشٍّ رابع على قواعد العمليات نفسها (`TOK:335`، `POS:395`، `HT:279`). أُعلن دَينًا بنيويًّا: توحيده يمسّ أربعة ممرّات ويُبطل مجموعة الأدلة كاملة (164 خانة · 6 نسب · 24 صفحة B1 · F-G1..F-G9) — **PROVEN**
- P2 · `scripts/fix_text_layer.py:827` `tr0` ميت لأن الحراسة ترفض كل وضع غير 0، وأربعة مواضع (`:339`، `:407`، `:616`، `:640`) تكتب `0 Tr` صريحًا. أُصلح: `{0,3}` تُحيي `tr0`، و`restore_mode()` تُستعمل في الأربعة — **PROVEN**
- P2 · `scripts/f2b_block_index.py:42` `x` لا يتقدّم بعرض الجليف، فإظهاران بلا `Td` يطبعان أصل السطر نفسه؛ والخطة (`docs/invoice/f2b/plan.md:11`) تسمّيه مصدر `523.95`. أُصلح: يستهلك `pen_offsets` و`parse_w` من المحرّك — **PROVEN**
- P2 · `scripts/f2b_block_index.py:64` يطبع `y=` وهو حجم الخط و`size=` وهو وضع العرض. أُصلح: الصف صار `(x, y, cid, text, tr, size)` — **PROVEN**
- P2 · `scripts/f2b_block_index.py:22` `cmap_of` نسخة ثانية من القارئ الواحد وتسقط `bfrange` (تُرجع 19 مدخلًا مقابل 18 لـ`conformance.cmap.parse_tu`). أُصلح: `FontState.map` — قارئ واحد — **PROVEN**
- P2 · `scripts/f2b_fix_review.py:127` أرقام §١ مكتوبة في القالب والرأس يقول «كل رقم من ملف». أُصلح: `geometry` في `docs/invoice/f2b/gates.json:30` تُقرأ وتُعرض — **PROVEN**
- P2 · `docs/invoice/f2b/gates.json:8` مدخلَا القياس غير مودَعين فالصفحة غير قابلة لإعادة التوليد. أُصلح: `docs/invoice/f2b/before.json` و`after.json` مودَعان (59KB لكل، كسابقة `f2a/`) — **PROVEN**
- P2 · `scripts/test_fix_text_layer_ligature.py:141` الاختبار يغطّي مسار القلم وحده ولا اختبار لأي رفض من الرفوضات الجديدة (النمط في `scripts/test_fix_text_layer_span.py:120`). أُصلح: 13 فحصًا = 3 مواقع × (نسخ/موضع + طفرة) + 3 رفضات — **PROVEN**
- P3 · `docs/invoice/f2b/plan.md:66` يسمّي `scripts/f2b_render_sha.py` (يُضاف) والملف `scripts/render_sha.py`. أُصلح — **PROVEN**
- P3 · `scripts/test_fix_text_layer_ligature.py:11` الوثيقة تقول «Three checks» وتشغّل خمسًا، و`tiny_font` يقول «three-letter» لِرابع الحروف. أُصلح: النص أُعيد كتابته مع 13 فحصًا — **PROVEN**
- P3 · `scripts/test_fix_text_layer_ligature.py:18` `import re` غير مستعمل في الاختبار، و`scripts/f2b_fix_review.py:12` `import collections` غير مستعمل. أُصلح — **PROVEN**
- P3 · `scripts/fix_text_layer.py:465` تعليق bidi يستشهد بخطة §٦ وهي تسرد مخاطر أخرى. أُصلح: يستشهد بـ`gates.json` → `declared` — **PROVEN**

## Spec — هل هو الشيء الصحيح؟

- P1 · `docs/invoice/f2b/fix-review.html:85` «قبل» في B4 مُسمّى «نفس الشجرة بقلم مُعطَّل» وهو في الحقيقة شجرة `0041e93` بلا قاعدة العملة، فالإحدى عشرة نُسبت إلى القلم وهي لقاعدة العملة. أُصلح وأُثبت: قياس جديد بقلم مُعطَّل على الشجرة الحالية أعطى `63/149 = المنشور`، و`0` خانة تغيّر صنفها بالقلم — **PROVEN**
- P1 · `docs/invoice/f2b/gates.json:25` `B5-الفاحص` أحمر والـPR جاهز. **أُغلق بالقياس**: البوابة تمرّ في الـCI (poppler المثبّت 26.11.0) بعد إعادة تثبيت `pun-quotes` من `results.json` الخاص بالمشغّل؛ ورفضها محليًّا هو هوية إصدار poppler (26.07.0)، ومتطابق على `main` — **PROVEN**
- P1 · `docs/invoice/f2b/gates.json:18` ثلاث نسب من الخمس تحت أرقام رأس `scripts/fix_text_layer.py:27` (mupdf .7849<80.0 · pdfjs .5749<58.7 · pdfkit .9821 مقابل 98.8). حُسم بالقياس: كاتب `main` وكاتب الفرع أعطيا الأرقام الستة نفسها على `guide-v2-ar.raw.pdf` نفسه؛ و`98.8` في الرأس هو **Preview** لا PDFKit؛ وmupdf/pdfjs أدنى بنفس المقدار على `main` ⇒ انحراف رأس «guide v2.1» لا عيب فرع — **PROVEN** للأرقام · السبب **UNKNOWN** ومُعلن
- P1 · `docs/invoice/f2b/gates.json:18` B5 مقيس على الدليل وحده، و`split_multi` يعمل على التقرير ونجد. قِيس: النسب الستة متطابقة قبل/بعد على التقرير (0.1805 · 0.1895 · 0.1677 · 0.1857 · 0.0423 · 0.1434) وعلى نجد (0.0499 · 0.0320 · 0.0179 · 0.0499 · 0.0090 · 0.0512). **قيد:** `scripts/sequence_ratios.py` يقيس مقابل `nav_spec` الدليل، فالقيم المطلقة لهما بلا معنى — المقارنة قبل/بعد هي الصحيحة — **PROVEN**
- P1 · `scripts/test_fix_text_layer_ligature.py:106` الطفرة تغطّي موقعًا واحدًا من ثلاثة التي تسمّيها الخطة (`scripts/fix_text_layer.py:928`، `:752`، `:823`). أُصلح: ثلاثة مواقع × طفرة، كلها تسقط عند «القلم = أصل السطر» — **PROVEN**
- P2 · `docs/invoice/f2b/gates.json:8` أوامر B1/B4/B7 بلا مدخلات أو سجلات مودَعة، و`gates.json` مكتوب بيد. جُزئيًّا: مدخلَا القياس مودَعان وقياس القلم المبدئي مودَع (`scripts/f2b_penoff_measure.py`)؛ سجلات B1/F-G/veraPDF ما زالت غير مودَعة — **PROVEN**
- P2 · `docs/invoice/README.md:292` يقول إن أثر القلم على بوابات المستندات الثلاثة مقيس، والمقيس البكسل والنسب. أُصلح: «البكسل فقط، والنسب على الدليل، ولم تُعَد البوابات الكاملة» — **PROVEN**
- P2 · `docs/invoice/README.md:164` أمر جدول النسخ يشير إلى `docs/invoice/f2a/after.json` الذي يطبع `mangled`. أُصلح: الأمر يشير إلى `docs/invoice/f2b/after.json` — **PROVEN**
- P2 · `docs/invoice/f2b/diagnosis.md:129` §6.3 ما زال يعلن سببًا مسحوبًا (`AddCharInfo` يُضيف حرفًا ثالثًا). أُصلح: شُطب وكُتب تصحيح مؤرَّخ يشير إلى الخطة والبرهان — **PROVEN**
- P2 · `docs/invoice/README.md:273` تفصيل الإحدى عشرة يقول «8 + 2» وهو 8 + 3 (`Simplified` line1 وline2 و`Standard` line1). أُصلح — **PROVEN**
- P2 · `scripts/f2b_fix_review.py:55` كل انقلاب يُلوَّن أخضر بلا اتجاه، فتراجع مستقبلي يُطبع أخضر. أُصلح: أحمر لـ`exact→غيرها`، أخضر للعكس، برتقالي لغيرهما — **PROVEN**
- P2 · `scripts/fix_text_layer.py:999` قاعدة العملة زيادة نطاق ليست في خطة §4، وهي مصدر الإحدى عشرة. أُعلن بقرار: لا تُفصل — فصلها يترك `0041e93` يبني مستندًا بـ11 خانة أسوأ؛ الوصف والصفحة ينسبان الإحدى عشرة إليها صراحةً — **PROVEN**
- P2 · `pdf_gold/invoice/copy_limits.py:41` صفر إعلان محذوف، والوصف يقول «كل إعلان شُفي يُحذف». أُصلح في الوصف: قيل صفرٌ ولماذا (خانة العنوان تبقى `mangled` لسبب آخر) — **PROVEN**
- P2 · `scripts/fix_text_layer.py:930` رفض `'`/`"` مشروط بـ`pending`، و`PEN_TOK` لا تُنمذجهما، فتدفّق يستعملهما قبل الانقسام يُقاس خطأً بلا رفض. أُصلح: `UNMODELLED` يرفض التدفّق كله وله فحص — **PROVEN**
- P2 · `scripts/fix_text_layer.py:465` `drawn_width_mismatches` غير مُبلَّغ على الثمانية بعد تغييرات الدورة. أُعلن: لم يُعَد — **UNKNOWN**
- P3 · `scripts/f2b_fix_review.py:59` بصمة `4e49ea1e1a09c0d6` ست عشرة خانة وليست sha256. أُصلح: البصمة الكاملة `4e49ea1e1a09c0d6706f282b4894bd62f268b49ddef3328164748cd5aaff2a99` في الصفحة و`gates.json` — **PROVEN**
- P3 · `scripts/test_fix_text_layer_ligature.py:155` الطفرة تُثبت الحضور الخطأ ولا تنفي الصواب. أُصلح: تُثبت الحضور **وغياب** `Aلا` — **PROVEN**
- P3 · `docs/invoice/f2b/plan.md:69` أداتا `lam_alef_measure.py` و`line_order_report.py` لم تُشغَّلا. أُعلن: بديلهما المقيس جدول النسخ وB1 — **PROVEN**
- P3 · `scripts/f2b_block_index.py:64` ترتيب الحقول مقلوب في `--all`. أُصلح — **PROVEN**

## Structure — هل التصميم أفضل؟

- P1 · `scripts/fix_text_layer.py:90` ستة مُمشّين على قواعد العمليات ونموذج هندسة ثانٍ؛ والثلاثة القديمة (`TOK`/`POS`/`HT`) ما زالت تضع الإظهار بلا `Td` عند أصل السطر — أي العيب نفسه في ممرّات أخرى. أُعلن دَينًا: التوحيد (مُمشٍّ واحد يُنتج `(op, pos, font, size, x, y, pen)`) يُبطل مجموعة الأدلة كاملة ويُنفَّذ كفرع مستقل — **PROVEN**
- P2 · `scripts/fix_text_layer.py:99` `tr0` ميت وأربعة مواقع تكتب `0 Tr`. أُصلح: `restore_mode()` تقرأ الوضع من الكتلة، والحراسة تسمح `{0,3}` — **PROVEN**
- P2 · `scripts/fix_text_layer.py:294` `%%%%ADJ`/`pending` قائمة منع تُسرّب: `TD` يُعاد كـ`Td` فيسقط أثر `TL`. جُزئي: فروع `'`/`"` أُغلقت بالرفض؛ إعادة كتابة `TD` كـ`TD` أُعلنت (لا تدفّق في المدونة يستعمل `TD`) — **PROVEN**
- P2 · `scripts/fix_text_layer.py:733` دالتان بتسع وسائط تحملان closure على `m` وسكالرًا، وكل واحدة تستدعي `pen_at` مرة واحدة. أُعلن: الشكل الصحيح كائن `Span`؛ تغييره الآن يعيد قياس كل شيء — **PROVEN**
- P2 · `scripts/fix_text_layer.py:102` نموذج القلم أضيق من حالة النص (`Tc`/`Tz`)، وكل مجهول يرجّع الهندسة القديمة (`0.0`). أُصلح: الحراسة ترفض `Tc`/`Tz`، والغياب يرفض بالاسم، وفجوة العروض تُرفض — **PROVEN**
- P2 · `scripts/f2b_fix_review.py:21` نسخة ثانية من حساب جدول النسخ بلا `_check_pair` (الحارس الذي يرفض تشغيلين قاسا حقولًا مختلفة). أُصلح: يستورد `invoice_copy_table` (`load` + `_check_pair`) — **PROVEN**
- P3 · `scripts/fix_text_layer.py:1` الملف 958 سطرًا من سقف 1000، و128 سطرًا منها لقارئ ليس عمل الكاتب. أُعلن: نقله إلى وحدة قرب `conformance/cmap.py` عمل لاحق مع T1 — **PROVEN**
- P3 · `scripts/f2b_block_index.py:18` مُمشٍّ سابع وقارئ CMap ثانٍ خارج القاعدة (`conformance/cmap.py`). أُصلح: يستعيد المحرّك نفسه — **PROVEN**

## After the review — ثابتان أُعيد تثبيتهما بالقياس

- البوابة الآلية (CI) أسقطت `scripts/test_fix_text_layer_parity.py` على `report` و`report-print` بعد الدفع: الـCI يبني المستندات أولًا ثم يعيد تشغيل الكاتب عليها، فصار المرور الثاني يبدأ من بناء هذا الكاتب — والنسخ المخفية تحرّكت إلى x الجليف. أُعيد التثبيت بعد قياس البكسل: `scripts/render_sha.py:1` أعطى `SAME · 17 vs 17` للمستندين، والقيم الجديدة (`32eaffb3…` و`faf403ea…`) هي ما طبعَه الـCI نفسه، ومطابقة محليًّا — **PROVEN**

## Not proven — ما لم يُثبت

- أن القلم يصلح أي **خانة** في جدول النسخ: العكس هو المقيس — 0 انقلاب صنف، و63/149 قبلًا وبعدًا.
- أن أرقام رأس `scripts/fix_text_layer.py:27` (guide v2.1) تُقاس على `guide-v2-ar` اليوم: المقيس أن `main`
  وHEAD متطابقان، لا أن الرأس صحيح. سبب الانحراف (1.5 و1.2 نقطة على mupdf/pdfjs) **UNKNOWN** ومعلن.
- أن `UNMODELLED`/`restore_mode`/رفض `pen_gap_at` لا تمسّ تدفّقًا لم يُقس: المقيس المدونة الثمانية والدليل
  والتقرير ونجد، والقياس يعيد نفسه بايتًا ببايت؛ لكن لا مستند عربيًّا آخر دخل.
- سعة `TJ` في المدونة: `docs/invoice/f2b/plan.md` يقول لا `TJ` في أي مستند مبني — لم يُعَد التحقق.
- بوابات المستندات الثلاثة الكاملة (verify_pdf · gate_selftest · veraPDF): لم تُعَد؛ المقيس البكسل
  (12/17/11 صفحة) والنسب على الدليل.
- `RATCHET HELD`: **مُنطَق في الـCI** (خطوة `build` خضراء، 40m26s). محليًّا يرفض على هوية إصدار poppler (26.07.0 مقابل المثبّت 26.11.0) — رفض بيئي متطابق على `main`؛ و`pdfjs` لا يُثبَّت محليًّا.
- `drawn_width_mismatches` و`lam_alef_measure`/`line_order_report`: لم تُشغَّل في هذه الدورة.
- المقاعد الثلاثة لم تحكم على العمل غير المودَع في `f1ba458` (حراسة `Tr`/`Tc`/`Tz`)؛ حُكم عليه بالقياس هنا
  فقط (parity وF-G1..F-G9 والقياس المعاد).
