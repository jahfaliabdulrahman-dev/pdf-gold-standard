# Reflow-reader order — قارئات إعادة التدفق (@Voice)

**القاعدة:** قارئ إعادة التدفق لا يقرأ شجرة الوسوم؛ يقرأ **ترتيب الرسم**، ويقدّر العنوان **بحجم الخط**، ويدمج
الأسطر المتقاربة رأسياً في فقرة واحدة. لذلك يجب أن يكون **ترتيب الرسم = ترتيب القراءة** لكل كتلة، وأن يكون
العنوان أكبر بوضوح من نصه، وأن يبقى كل سطر مستقلًا بفاصل حقيقي.

## القواعد الملزمة

1. **ترتيب الرسم = ترتيب القراءة لكل كتلة:** التعليق يُرسم **بعد** صورته، والكلمة فوق الصورة تُرسم **بعد**
   الصورة. لا يُرسم التعليق قبل الصورة ولا قبل الكلمة الكبيرة.
2. **العنوان أكبر بوضوح من نصه وفي سطر مستقل؛** والسطر اللاتيني التابع لعنوان في سطر مستقل تحته.
3. **كل شطر بيت سطر مستقل بفاصل لا يُدمج؛** لا تُترك الأشطر على شبكة baseline متقاربة.
4. **النص فوق الصور لا يتقدّم الصورة في الرسم؛** يُرسم بعدها، والتعليق بعد الاثنين.
5. **لا يُقبل «الوسم صحيح» دليلًا على قارئ إعادة التدفق:** يجب أن يمرّ الفحص على **PDFium وpdf.js** (ترتيب
   الرسم + حجم الخط)، ويُقاس سلوك @Voice على المحاكي عند توفّره.

## المصادر

- **ISO 32000-1 §14.8.2.3.3 (`/ReversedChars`):** وسم محتوى يقول إن الحروف مرسومة بترتيب معكوس؛ يفسّر
  لماذا يُخرج استخراج بالترتيب الخام نصًا معكوسًا، ولا يُلزم قارئًا بإعادة ترتيبه. (انظر أيضًا
  `docs/layers/CONTRACT.md` §L5 و§L2؛ ISO 32000-1 §14.8.2.3.3.)
- **PDF Association — Tagged PDF Best Practice Guide: Syntax v1.0.1 (2023):**
  <https://pdfa.org/wp-content/uploads/2023/07/Tagged-PDF-Best-Practice-Guide.pdf> — بند **Caption**: التعليق
  «a brief portion of text describing a table or figure»، ويكون أول أو آخر عنصر في الأب؛ ترتيب القراءة
  الدلالي يأتي من الشجرة. لا يقول الدليل إن كل قارئ يحترم الشجرة؛ @Voice لا يحترمها.
- **@Voice (@Voice Aloud Reader, `com.hyperionics.avar`، الإصدار 41.6.3):**
  <https://play.google.com/store/apps/details?id=com.hyperionics.avar> و<https://hyperionics.com/>.
  فحص APK (2026-12-17): `libHyperionics_pdf.so` يحمل `Java_com_hyperionics_PdfNativeLib_PdfDoc_*`
  ورسائل xpdf (`.xpdfrc`، `Xpdf no longer supports X fonts`)، و`.dex` يحمل `com.tom_roush.pdfbox`
  و`PdfExtractService`. فخيار «Extract text from PDF as: HTML with images» يمرّ بمسار xpdf/PDFBox
  الذي يتبع ترتيب الرسم ويدمج الكتل القريبة، لا شجرة الوسوم.
- **قياسنا على المحاكي (2026-12-17، `najd-gift.pdf`، @Voice 41.6.3، HTML with images):**
  - ص11/ص12 قبل الإصلاح: `<p class="fs40"><span>دجن طخ نم ةاحوتسم ةحول</span><img .../></p>` ثم الكلمة؛
    بعد جعل ترتيب الرسم صورة → كلمة → تعليق: `<p><img .../></p>` ثم `<p>نجد</p>` ثم
    `<p>لوحة مستوحاة من خط نجد</p>` (صحيح).
  - ص10: الرقم والجملة في `<p>` واحد؛ زيادة الفاصل الرأسي جرّبت **تجربةً لم تُعتمد** (البند مُعفى ولم
    يتغيّر في الملف). عنوان البطاقة 12pt اندمج مع الجملة، وبعد رفعه إلى 20pt صار عنوانًا مستقلًا؛ وفي v2c
    حُذف سطر `OpenType Sanitizer` نهائيًّا فبقي العنوان 20pt (H2) والجملة تحته، ولا كلمة إنجليزية في ص10.
  - ص8: @Voice يدمج أشطر البيت المتقاربة؛ ص16: يخرج «حرف من طين» قبل «نجد». أعيد إنتاجهما بملفات ضابطة
    بسيطة **خارج المشروع** (`najd-gift-v2b-2026-12-17/controls/`): `control-verse.pdf` خرجت أشطره
    «تمتع... / فما بعد...» في فقرة واحدة، و`control-backcover.pdf` خرج «حرف من طين» ثم `<sup>نجد</sup>`.
    المحركات الثلاثة (PDFium/MuPDF/pdf.js) تقرأ الملفات الضابطة والوثيقة الأصلية سليمة الأسطر؛ العيب في
    **قارئ إعادة التدفق**، وأي إصلاح له في الوثيقة يحتاج فاصلًا بصريًّا (حركة عنصر) — أُعلن ولم يُنفَّذ
    وفق تعليمة المالك 2026-12-17.
  - **ص8 — بحث المصادر ومحاولة v2c (فشلت، فبقي الإعفاء):** مصادر التقسيم: xpdf 4.06 `TextOutputDev.cc`
    (<https://dl.xpdfreader.com/xpdf-4.06.tar.gz>): `buildColumn` يبني الفقرات بـ`spaceThresh =
    paragraphSpacingThreshold * getAverageLineSpacing(lines)` (السطر 5011؛ العتبة 1.25 سطر 123)، وبفارق حجم
    خط > `paragraphFontSizeDelta = 1` (سطر 127)، و`getLineIndent` يقيس `line->xMin - blk->xMin` (سطر 5130)
    وتعليقه يقرّ: «this doesn't handle right-to-left scripts (need to look for indents on the right…)»
    (سطور 5016–5018) — والمحاذاة المتعاكسة للصدر/العجز تكسران هذا القياس؛ و`splitChars` يفرز المحارف بـ`cmpX`
    (سطر 3704) فلا يهم ترتيب الرسم أو عدد كائنات النص. وPDFBox 2.0 `PDFTextStripper.java`
    (<https://github.com/apache/pdfbox/blob/2.0/pdfbox/src/main/java/org/apache/pdfbox/text/PDFTextStripper.java>):
    الفصل في `isParagraphSeparation` (سطر 1610) بـ`yGap > 2.5 * maxHeightForLine` (سطر 1630؛
    `defaultDropThreshold = 2.5f` سطر 69) أو `xGap > 2 * widthOfSpace` (سطر 1634؛ `defaultIndentThreshold =
    2.0f` سطر 68) أو `xGap < -widthOfSpace` (سطر 1646) — لا قاعدة لمحرف نهاية سطر، ولا يعتمد على كسر
    كائنات `BT` (كل شطر في PDF أصلاً MCID مستقل و`BT..ET` مستقل). **التجربة الوحيدة (ترتيب رسم معكوس لص8
    في نسخة مؤقتة):** أخرجها @Voice أربع فقرات منفصلة فعلاً، لكن بترتيب مقروء معكوس (L4→L3→L2→L1) مع
    52,684 بكسل مختلف (max 29) في طبقة التلوين — رُفضت فورًا ولم تُعتمد؛ لا حل بلا تغيير بكسل يوافق المصدرين،
    فبقي الشعر كما هو وبقي إعفاء `verse-line-separation` قائمًا (قرار المالك).

## البوابة

`scripts/reflow_gate.py` — تقرأ الكتل **بترتيب الرسم مع حجم الخط** بمحركين: **PDFium** (`pypdfium2` عبر
`scripts/reading_pdf.py`) و**pdf.js** (`scripts/pdfjs_reflow.mjs`، `pdfjs-dist 6.5.438`)، وتفحص:
`figure-caption-order`, `caption-text`, `display-number-separation`, `verse-line-separation`,
`back-cover-title-separation`, `heading-size-floor`. تفشل على `3826d28` (8 مخالفات: تعليقا sp11/sp12
قبل الكلمة + عنوانا بطاقة ص10) وتنجح بعد الإصلاح مع 8 بنود معلنة **WAIVED** (تحتاج تغيير شكل).
اختبار البذور `scripts/test_reflow_gate.py` مربوط في CI.
