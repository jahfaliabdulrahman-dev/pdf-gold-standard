# PR-15 stage B — إشارتا خانات النماذج (٣ ديسمبر ٢٠٢٦)

> **توقف الشرط «ج» (العيّنة الجديدة).** التفاصيل والقرار المطلوب في [`STOP.md`](STOP.md).

**القاعدتان والمستوى وغير المحكوم معلنة في `docs/checker-v0/SPEC.md` وفي docstring
`arabic_pdf_check/form_field_signals.py` قبل أي قياس، ولا تُعدَّل بعده.**

## المنتِجون — القائمة كُتبت **قبل** بناء أي منهم

1. **Firefox / pdf.js على macOS**: تعبئة `pr15/fixtures/form-empty.pdf` بالقيم الوهمية في العارض
   ثم حفظ نسخة معبَّأة. **لم يُبنَ** — توقّف الشرط C قبل استكماله، ولا يُعدّ نجاحًا.
2. **Chrome / PDFium على نموذج ثانٍ مختلف الشكل**: خانتان — سطر واحد (حجم 14) ومتعددة الأسطر
   (حجم 9) — يُعبَّأ بمحرك PDFium نفسه. **بُني**: `fixtures/second-form-filled.pdf`، **وأوقف الشرط C**.
3. **pypdf مع خط عربي مضمَّن في `/DR`**: **لم يُبنَ** — توقّف الشرط C.
4. **qpdf `--generate-appearances`**: **لم يُبنَ ولم يُعدّ نجاحًا** — `command -v qpdf` فارغ
   (غير مثبت)؛ السبب معلن قبل البناء.

## شروط القبول أ–ط

| # | الشرط | النتيجة |
|---|---|---|
| أ | القاعدتان والمستوى وغير المحكوم في docstring وSPEC في أول commit + اختبارات اصطناعية | **مرّ**: 70 فحصًا في `arabic_pdf_check/tests/test_form_fields.py` |
| ب | التكافؤ على `pr15/fixtures` العشرة، خانة بخانة مع `pr15_fields --guarded` | **مرّ**: 10/10 مقابل أداة المرحلة أ المجمَّدة عند `04d318b`، `equivalence.json` |
| ج | العيّنة الجديدة: 100% اتفاق مع العين؛ خانة تختلف ⇒ توقّف واعرض | **توقف**: خانتان تختلفان — انظر `STOP.md` |
| د | صفر إشارة على المراقبات | الدليل داخل جدول التكافؤ (Preview/Latin/Empty/C-ours-flat)؛ الـ155 لم تُقَس — توقّف C |
| هـ | الحياد بأداة PR-12 على الـ155 | لم يُقَس — توقّف C |
| و | ثبات mac6 وlinux4 بقياس جديد | لم يُقَس — توقّف C |
| ز | `checker-linux` في clone نظيف وكل اختبار مسجّل | لم يُقَس — توقّف C؛ الاختبار الجديد مسجّل في CI |
| ح | صفر نص مالك ومسار جهاز | **مرّ محليًا**: `test_no_owner_names` |
| ط | التقرير المطبوع بصورتيه | لم يُنفَّذ — توقّف C |

## النتيجة التي أوقفت العمل

| الخانة | المدقق | عين PDFium (طريقة المرحلة أ) | MuPDF | poppler |
|---|---|---|---|---|
| name (سطر، 14) | منفصلة/عالٍ | **متصلة** | مشوَّشة | مربعات |
| note (متعدد، 9) | منفصلة/عالٍ | **متصلة** | مشوَّخة | مربعات |

**القيم في `values-second.json` اصطناعية للقياس** (اسم/جهة/عنوان/رقم ضريبي/جملة وهمية)؛ لا نصّ مالك فيها.

**مراجعة الكود:** `docs/checker-v0/reviews/2026-12-03-pr15b-code-review.md` (ثلاثة مقاعد؛ كل P1 مغلق أو مصعَّد
إلى قرار المالك). `scripts/pr15b_equivalence.py` يقارن الآن أداة المرحلة أ **المجمَّدة عند `04d318b`**
(عبر `git show`) لا الغلاف الحالي — لأن نقل المنطق إلى الحزمة جعل مقارنة المدقق بغلافه مقارنةً بالذات.

مظهر الملف المحفوظ `/Arial_B2` (Arial غير مضمَّن) و`code_verdict=unshaped`؛ PDFium في
الرسم الحيّ يعيد التخطيط بخط النظام فيُظهره متصلًا، بينما MuPDF وpoppler يرسمان المظهر
المحفوظ نفسه فيُخرجانه مشوَّخًا/مربعات. الشرح والقرار في `STOP.md`.

## الأوامر

```bash
# الاصطناعي (القواعد فقط، قبل أي قياس)
env -u PYTHONPATH .venv/bin/python arabic_pdf_check/tests/test_form_fields.py

# التكافؤ على العشرة → equivalence.json
env -u PYTHONPATH .venv/bin/python scripts/pr15b_equivalence.py

# العيّنة الجديدة: النموذج الثاني (قائمة المنتِجين أعلاه) وحصاده البصري
env -u PYTHONPATH .venv/bin/python docs/checker-v0/measurements/pr15b/scripts/build_second_form.py
env -u PYTHONPATH .venv/bin/python docs/checker-v0/measurements/pr15/scripts/fill_pdfium.py \
  --in docs/checker-v0/measurements/pr15b/fixtures/second-form-empty.pdf \
  --out docs/checker-v0/measurements/pr15b/fixtures/second-form-filled.pdf \
  --values docs/checker-v0/measurements/pr15b/values-second.json
env -u PYTHONPATH .venv/bin/python docs/checker-v0/measurements/pr15b/scripts/render_crops.py
```

**ما لم يُبنَ:** Firefox/pdf.js · pypdf+خط عربي · qpdf (غير مثبت) — التوقّف عند الشرط C،
ولا يُعدّ أي منها نجاحًا.
