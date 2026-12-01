# PR-12 — قائمة التنظيف: ستّ ملاحظات P3 على PR-11

**الأساس:** `99dd61c` (`main`، دمج PR-11 #46) · **الفرع:** `feat/cleanup-p3` · **الدليل الكامل:**
[`docs/checker-v0/12-cleanup-2026-12-01.md`](docs/checker-v0/12-cleanup-2026-12-01.md)

## ماذا ولماذا

مراجعة PR-11 أقرّت الدمج وتركت ستّ ملاحظات P3 تُسجَّل في «قائمة التنظيف». هذا الـPR يغلقها **عند جذرها**.
**لا قاعدة جديدة، ولا إشارة جديدة، ولا عتبة تتحرّك، ولا حكم على أي ملف يتغيّر** — وأول بوابة فيه هي إعادة إنتاج
أرقام PR-11 نفسها.

| # | العطل | الجذر | الإصلاح |
|---|---|---|---|
| P3-1 | `head`/`verdict` كُتبا بيد، والرأس المدّعى `82c78e2` (18:18) لم يكن رأس الفحص البصري (18:05) | حقول مشتقّة تُركت للمحرّر | المنتِج يكتب `head`+`dirty`+`crop_sha256`+`verdict_of(checks)` |
| P3-2 | `pr11_measure` يصل مقياس الأغلبية المتقاعد عبر `pr8_measure.measure` | قراءة مخلوطة بمقياس | `scripts/reading.py::read_once` + حارس إغلاق استيراد (`ast`) |
| P3-3 | `line` تغيّر `*100 → *1000` تحت `/1` (والملف عُدّل في مكانه ١٨ مرة) | تعديل عقد بلا إصدار | `report.v2.json` + `SCHEMA_VERSION` + خاتم وسوم `checker-v*` **مقارنة بايت** |
| P3-4 | رأس الأثر ≠ رأس الكود، والمدخلان في `/tmp` | الأثر يربط المدخل لا المنتِج | `producer.{head,dirty,command}` + أرشفة المدخلين بـ`SHA256SUMS` |
| P3-5 | سجلّ `checker-linux` لا يطبع HEAD وقائمته منسوخة يدويًا (وفقدت `--self-test`) | إعادة إنتاج بقائمة ثانية | نسخ بالـsha + صورة بالـdigest + `--init` + القائمة من الـworkflow |
| P3-6 | نصّ `scope` مكرّر في تسعة ملفات | العقد مكتوب حيث يُستهلك | `SCOPE_RUN`/`SCOPE_ISLAND`/`SCOPES` + `$defs.scope` + حارس يمنع الكتابة اليدوية |

## الدليل (كل رقم بمخرجه)

```
arabic_pdf_check/tests/test_segment_order.py     SEGMENT-ORDER RULE PASSED — 77 check(s)
arabic_pdf_check/tests/test_schema_seal.py       SCHEMA SEAL PASSED — 5/5 (وسم حقيقي: نظيف PASS · حقل معدَّل FAIL · const مرفوع FAIL · بلا وسم لا حكم)
arabic_pdf_check/tests/test_schema.py            CHECKER SCHEMA PASSED — report.v2 and certificate/2
scripts/test_manual_verdict.py                   MANUAL VERDICT PASSED — 6 check(s), 0 pending
scripts/test_evidence_provenance.py              EVIDENCE PROVENANCE PASSED — producer + inputs + neutrality
scripts/test_ci_test_list.py                     CI TEST LIST PASSED — no form of a test command is dropped
scripts/test_ci_wiring.py                        60 test file(s) · 60 wired · 0 exempt
measurements/pr12/checker-linux-753f708.log      ALL_OK — 25 command(s) · 541 PASS · EXIT=0
measurements/pr12/neutrality.json                161 files · 0 differences · dirty: false
```

**الحياد:** إعادة قياس كاملة لكل المجموع (١٦١ ملفًا) عند شجرة نظيفة، ومقارنة بالمدخل المؤرشف **بالـdigest**:
صفر فرق في أي `run_digests`/`island_digests`/مستوى ملف/عدّاد. الأثر يحمل رأسه و`dirty: false` وحقل المقارنة،
و`test_evidence_provenance.py` يفتحه ويحاسبه.

## المراجعة المستقلة (ثلاثة مقاعد على `99dd61c...50fa696`)

٢٦ finding، **كل واحد أُعيد قياسه قبل تبنّيه**، وأُغلق إمّا بتغيير مقيس أو بحدّ معلن بسببه. أهمّ ثلاث:

1. **الخاتم كان معطوبًا بثلاث طرق**، وأُثبت بوسم حقيقي: كان يقارن نصًّا مُجرَّدًا (فأول وسم كان سيتّهم عقدًا نظيفًا)،
   ويتخطّى فرعَي `const` متغيّر و`blob` غير مقروء، و`actions/checkout` **لا يجلب الوسوم** فلا يعمل نصفه في CI أبدًا
   (`fetch --tags`: ٠ → ١١ وسمًا).
2. **`ci_test_list` كان يُسقط ثلاث صيغ** (٥٦ من ٥٨، ثم سطر ثالث لم يسمّه أي مقعد): `run: python3 …`،
   `PDF_SPEC=… python3 …`، وقائمة `- name:`. صار يقرأ الأمر كاملًا وينفّذه بـ`bash -c`، وحارسه بعين ثانية **أوسع**.
3. **حارس التصويت كان مسحًا نصّيًا** فلم يرَ `pr9_house_drops` (يصل بالاستدعاء لا بالاسم)؛ صار إغلاق استيراد
   (`ast`) بـ٨ وحدات معلنة، وضابطُه (حقن `import pr8_measure` ⇒ FAIL) يعمل.

## ما لم يُثبت (كما في الدليل §٩)

- **لا وسم `checker-v*` بعد** ⇒ النصف الإنتاجي من الخاتم لم يجرِ على عقد منشور؛ جرى على وسم مصطنع أثبت الطرفين.
- **أثر الحياد يسمّي `ea9c518`** لا الرأس المسلَّم: الفرق ملفّان (`pr11_manual_check.py`، `test_hashing.py`) خارج
  إغلاق استيراد `pr11_measure`، وإعادة توليد القصاصات أعطت البصمات الستّ نفسها.
- **بصمات قصاصات 18:05** غير قابلة للتحقق من المستودع (الصور استبدلها إعادة الرسم)؛ المودَع يحمل بصمة القصاصة الحالية.
- **`pr9_silence` لم يُنقل إلى `read_once`** (يحتاج التصويت عدًّا) — حدّ معلن بسببه.
- **ورقة الفحص البشري لا تُودَع**: قصاصاتها شذرات من مستندات المالك؛ المودَع يحمل العدّ والبصمة فقط.

## كيف يُراجع

اقرأ `12-cleanup-2026-12-01.md` (§٢ جدول العطل/الجذر/الإصلاح/الدليل، §٨ المراجعة وكل ما أُغلق)، ثم شغّل
§٦ منها حرفيًا. النطاق المثبّت للمراجعة: `99dd61c...رأس الفرع` (والالتزامات الأخيرة أثرٌ وتوثيق فقط).
