# experiments/diacritics — قياس مربّعات تحديد PDFKit للحروف المشكولة

**الفرع:** `fix/diacritic-selection-boxes` · **الأساس:** `87d46bb` ·
**المسبار:** `c2ffd270df7b…`
**الحالة:** المرحلة 1 — قياس. **المرحلة 2 أُغلقت سلبيًا** بعد أربع رافعات مقيسة: انظر `H2-CLOSURE.md`
(الحدّ المعلن، أرقام كل رافعة، وشرط رفعه مستقبلًا). **لا ملف إنتاجي مُسّ.** الأرقام كلها في `results.json`؛
هذا الملف يشرح الطريقة.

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
git clone https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard.git
cd pdf-gold-standard
git fetch origin fix/diacritic-selection-boxes && git checkout FETCH_HEAD
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
VENV=.venv/bin/python

$VENV experiments/diacritics/make_source.py
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source.html --out experiments/diacritics/run
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-plex.html --out experiments/diacritics/run-plex
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-guide.html --out experiments/diacritics/run-guide --only full,no-hoist,no-rlm,no-hoist-no-rlm,no-join,no-gaps,no-direction

git worktree add /tmp/guide-ac46134 ac46134
(cd /tmp/guide-ac46134 && env -u PYTHONPATH CHROME_PATH="$CHROME_PATH" "$OLDPWD/$VENV" build.py guide-v2.html /tmp/guide-ac46134-full.pdf)
cp /tmp/guide-ac46134-full.pdf experiments/diacritics/run-guide-real/artifact-built.pdf
$VENV experiments/diacritics/build_variants.py --raw /tmp/guide-ac46134-full.raw.pdf --out experiments/diacritics/run-guide-real --only full,no-hoist,no-rlm,no-hoist-no-rlm,no-join,no-gaps,no-direction,rlm-wj,no-sep,rlm-line-one

gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard -D experiments/diacritics/control --clobber
swiftc -O experiments/diacritics/probe_selection.swift -o experiments/diacritics/run/probe_selection
for d in run run-plex run-guide run-guide-real; do
  (cd experiments/diacritics && ./run/probe_selection $d/*.pdf > $d/probe.json)
done
$VENV experiments/diacritics/collect_results.py
$VENV experiments/diacritics/make_report.py --check
```

`source-plex.html` و`source-guide.html` (الخطوط مضمّنة base64) متجاهَلان، ويُعاد توليدهما بـ`make_source.py`
بصمة `source_sha256` المسجّلة في `results.json`. الضابط `control/guide-v2-ar.pdf` يُنزَّل من أصل الإصدار
`v3.0.0` ويُتحقَّق من بصمته `6d61ae62491047510f220e1a5a2e351e5fd9f4e3ac8e5f874d8e1015bbcf3907` قبل أي قياس — ملف محلي مختلف بالإصدار نفسه لا يُقبل.

## الخلاصة المقيسة

- الوثيقة الفاشلة: `badX = 18` · `badLineBoxes = 15`.
  **النسخ:** `copyShort = 0` من 325 سطرًا
  مُختبَرًا (59 معفى) — أي أن **لم يُرجع أي سطر مُختبَر أقل من نصف حروفه الأساسية**
  عبر واجهة PDFKit؛ نطاق 50–100% من الحروف غير مقيس، وسلامة الحركات واللصق التطبيقي غير مقيسين. `drag` (13) مقياس تشخيصي
  يبالغ (Plex: 20 رغم `copyShort = 0`) ولا يُستخدم حكمًا.
  أصل الإصدار v3.0.0 (بصمة `6d61ae6249104751…`) — **فحص سلامة إصدار مجرَّد، لا ضابط مشكول**:
  `badX = 0` · `badLine = 0` ·
  `copyShort = 0` من 344 (55 معفى).
- خام Chrome نفسه يحمل `3` محارف خارجة؛ من الزيادة (`15`):
  `13` لمساعد RLM (مُثبت)، `4` لمرحلة الرفع (مرجّح)، `-2`
  لبقية المراحل (المجموع `15`).
- في وجه البيت: `full` = 3 مربّع سطر و20 سحبًا ناقصًا
  (تشخيصي)، `copyShort = 0`؛
  `rlm-wj` = 0/0 بعمران متطابق، لكن PDFKit لا يستخرج U+200B إطلاقًا (`page.string` 1206
  مقابل `no-rlm` 1206)، وMuPDF: `no-rlm` 0.327 →
  `rlm-wj` 0.124 (ثمن التبديل فوق ثمن إزالة المساعد).
  `GeezaPro` = صفر في `badX`/`badLineBoxes` وفي `copyShort` (0 من 32 سطرًا مُختبَرًا) في كل المتغيّرات المقيسة (15)، والسحب
  التشخيصي 1 في معظم المتغيّرات (11 من 15) و19 في `rlm-width` (وهو الوحيد الذي يغيّر الهندسة: أسطره 56
  بدل 32)؛ والضابطان يفترقان في وجه الخط وحده.
- مرشّح H1 (مساعد واحد لكل خط أساس): `rlm-line-one` — مربّعات السطر 3 →
  0، و`copyShort` = 0،
  ونسخ MuPDF 0.248 → 0.558،
  لكن على الوثيقة الحقيقية يبقى 9 badX و
  12 مربّع سطر — أي أنه **لا يبلغ badLineBoxes = 0**، فالاتجاه صحيح
  غير كافٍ وحده.

## الحدود المعلنة

- **البناء غير حتمي بايت-ببايت**: إعادة تشغيل الأنبوب تُغيّر `sha256` لكل PDF تقريبًا مع تطابق المقاييس
  وبصمات البكسلات المسجّلة (150dpi) على 17 صفحة؛ 300dpi غير مسجّل. بصمات المانيفست تعرّف تشغيل الحزمة فقط، و`check()` يربط
  `artifact_built` بالملف على القرص لا بهوية بناء. يغلقه: بناء بـmetadata مثبّتة أو مقارنة مقاييس لا بايتات.

`مُثبت`: وجود العيب على الوثيقة الحقيقية، ونسبة المساعد إليه بالفرق، ونظافة أصل الإصدار v3.0.0 بهذا المقياس
(فحص سلامة إصدار مجرَّد)، ونسخ نطاق السطر عبر واجهة PDFKit **بمقياس ≥ نصف الحروف الأساسية**. `مرجّح`: آلية PDFKit
الداخلية، مرحلة الرفع (مشتبكة مع `join_lines`)، ومقياس النسخ كبديل عن لصق تطبيقي، ومقياس السحب. `مجهول`: اللصق
في تطبيق فعلي، وسلامة الحركات في النسخ (المقياس يعدّ الحروف الأساسية فقط)، ومشغّل CI على macOS 15.x، وAcrobat،
ووجه ثالث، وتضاعف حرف واحد في سطر GeezaPro — كلها في «ما لم يُثبت» مع شرط إغلاق لكل بند.
