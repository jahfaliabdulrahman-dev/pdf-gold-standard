# experiments/diacritics — قياس مربّعات تحديد PDFKit للحروف المشكولة

**الفرع:** `fix/diacritic-selection-boxes` · **الأساس:** `87d46bb` ·
**القياس على:** `87d46bb`
**الحالة:** المرحلة 1 — قياس فقط. **لا ملف إنتاجي مُسّ.** الأرقام كلها في `results.json`؛ هذا الملف يشرح الطريقة.

## ما يفعله

يبني أربعة مدخلات ويقيس، لكل متغيّر، هندسة تحديد `PDFKit` (characterBounds / selectionsByLine / سحب داخل السطر):

1. `source.html` — متن قرآن كامل التشكيل (الضحى/الشرح/التين) بوجه `GeezaPro`، محاذاة يمين.
2. `source-plex.html` — المتن نفسه بوجه البيت `IBM Plex Sans Arabic` (base64 من `fonts/`)، **نفس CSS إلا وجه الخط**.
3. `source-guide.html` — شريحة من صفحة الدليل الفاشلة كما شحنت في `ac46134` (Amiri + Plex، صندوق ثابت).
4. الوثيقة الحقيقية: دليل `ac46134` يُبنى بنفس الأنبوب، ثم تُطبّق على خام Chrome نسخة هذا الفرع من الكاتب.

العزل بلا نسخة من الكاتب: كل مرحلة تُعطّل بربط اسمها العام في `fix_text_layer` بدالة محايدة، وكل ما عداها هو كود
الإنتاج حرفيًا. استثناء واحد (`no-rlm`) يلفّ `hoist_marks` ويزيل كائن المساعد بدقة بعد إنشائه، مع عدّ ما أزال
(ويفشل البناء إن لم يُزل العدد الكامل).

## المتغيّرات

`full` · `no-direction` · `no-gaps` · `no-hoist` · `no-hoist-no-rlm` · `no-join` · `no-rlm` · `no-sep` · `raw` · `rlm-alm` · `rlm-line-one` · `rlm-lrm` · `rlm-page-one` · `rlm-width` · `rlm-wj`

`no-sep` ظهر بلا مفعول (`sep_removed = 0`) فصار **void** ولا يُستشهد به؛ و`no-hoist` يوقف الرفع ويغيّر
`join_lines` معًا، فالإسناد إليه مرجّح لا مُثبت.

## التشغيل (حرفيًا، من clone نظيف)

```bash
CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
VENV=.venv/bin/python

$VENV experiments/diacritics/make_source.py
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source.html --out experiments/diacritics/run
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-plex.html --out experiments/diacritics/run-plex
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-guide.html --out experiments/diacritics/run-guide

git worktree add /tmp/guide-ac46134 ac46134
(cd /tmp/guide-ac46134 && env -u PYTHONPATH CHROME_PATH="$CHROME_PATH" "$OLDPWD/$VENV" build.py guide-v2.html /tmp/guide-ac46134-full.pdf)
cp /tmp/guide-ac46134.built.pdf experiments/diacritics/run-guide-real/artifact-built.pdf
$VENV experiments/diacritics/build_variants.py --raw /tmp/guide-ac46134-full.raw.pdf --out experiments/diacritics/run-guide-real

gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard -D experiments/diacritics/control --clobber
swiftc -O experiments/diacritics/probe_selection.swift -o experiments/diacritics/run/probe_selection
$VENV experiments/diacritics/collect_results.py
$VENV experiments/diacritics/make_report.py --check
```

`source-plex.html` و`source-guide.html` (الخطوط مضمّنة base64) متجاهَلان، ويُعاد توليدهما بـ`make_source.py`
بصمة `source_sha256` المسجّلة في `results.json`. الضابط `control/guide-v2-ar.pdf` يُنزَّل من أصل الإصدار
`v3.0.0` ويُتحقَّق من بصمته `6d61ae62491047510f220e1a5a2e351e5fd9f4e3ac8e5f874d8e1015bbcf3907` قبل أي قياس — ملف محلي مختلف بالإصدار نفسه لا يُقبل.

## الخلاصة المقيسة

- الوثيقة الفاشلة: `badX = 18` · `badLineBoxes = 15`.
  **النسخ:** `copyShort = 0` من 384 سطرًا — أي أن **فقدان النص عند نسخ سطر
  كامل لم يُعَد إنتاجه**؛ المقيس هندسة صناديق لا فقدان نص. `drag` (13) مقياس تشخيصي
  يبالغ (Plex: 20 رغم `copyShort = 0`) ولا يُستخدم حكمًا.
  أصل الإصدار v3.0.0 (بصمة `6d61ae6249104751…`):
  `badX = 0` · `badLine = 0` · `copyShort = 0`.
- خام Chrome نفسه يحمل `3` محارف خارجة؛ من الزيادة (`15`):
  `13` لمساعد RLM (مُثبت)، `4` لمرحلة الرفع (مرجّح)، `-2`
  لبقية المراحل (المجموع `15`).
- في وجه البيت: `full` = 3 مربّع سطر و20 سحبًا ناقصًا
  (تشخيصي)، `copyShort = 0`؛
  `rlm-wj` = 0/0 بعمران متطابق، لكن PDFKit لا يستخرج U+200B إطلاقًا (`page.string` 1206
  مقابل `no-rlm` 1206)، وMuPDF ينحدر 0.248 →
  0.124. `GeezaPro` = صفر في `badX`/`badLineBoxes` في كل المتغيّرات
  المقيسة (15)، مع سطر copyShort واحد (قيد معلن)؛ والضابطان يفترقان في وجه الخط وحده.
- مرشّح H1 (مساعد واحد لكل خط أساس): `rlm-line-one` — مربّعات السطر 3 →
  0، و`copyShort` = 0،
  والسحب التشخيصي 20 → 1، ونسخ MuPDF
  0.248 → 0.558، لكن على
  الوثيقة الحقيقية يهبط 18 → 9 فقط — اتجاه صحيح غير كافٍ وحده.

## الحدود المعلنة

`مُثبت`: وجود العيب على الوثيقة الحقيقية، ونسبة المساعد إليه بالفرق، ونظافة أصل الإصدار v3.0.0 بهذا المقياس.
`مرجّح`: آلية PDFKit الداخلية، مرحلة الرفع (مشتبكة مع `join_lines`)، ومقياس النسخ (PDFKit API لا لصق تطبيق).
`مجهول`: PDFKit 15.8.2 وAcrobat ووجه ثالث — كلها في قسم «ما لم يُثبت» بتقرير المراجعة مع شرط إغلاق لكل بند.
