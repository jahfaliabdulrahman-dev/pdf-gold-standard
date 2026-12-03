# PR-15 stage B — إشارتا خانات النماذج (٣ ديسمبر ٢٠٢٦)

**القاعدتان والمستوى وغير المحكوم معلنة في `docs/checker-v0/SPEC.md` وفي docstring
`arabic_pdf_check/form_field_signals.py` قبل أي قياس، ولا تُعدَّل بعده.**

## المنتِجون — القائمة كُتبت **قبل** بناء أي منهم

1. **Firefox / pdf.js على macOS**: تعبئة `pr15/fixtures/form-empty.pdf` بالقيم الوهمية
   داخل عارض Firefox، ثم حفظ نسخة معبَّأة. **يُبنى.**
2. **Chrome / PDFium على نموذج ثانٍ مختلف الشكل**: نموذج جديد بخانتين — متعددة الأسطر
   وحجم خط مختلف — يُعبَّأ بـ`scripts/fill_pdfium.py` (المحرك نفسه، شكل جديد). **يُبنى.**
3. **pypdf مع خط عربي كامل مضمَّن في `/DR`**: تعبئة النموذج بإعادة توليد المظهر مع
   خط عربي في موارد النموذج (لا Helvetica). **يُبنى إن أمكن.**
4. **qpdf `--generate-appearances`**: **لم يُبنَ ولم يُعدّ نجاحًا** — `command -v qpdf`
   فارغ (غير مثبت في هذه البيئة)؛ السبب معلن هنا قبل البناء.

الشرط: منتِجان على الأقل لم يدخلا المرحلة أ؛ القائمة أعلاه ثلاثة مرشحين، ويُسجَّل كل
منتِج لم يُبنَ وسببه.

## شروط القبول أ–ط

| # | الشرط | الدليل (يُملأ بعد القياس) |
|---|---|---|
| أ | القاعدتان والمستوى وغير المحكوم في docstring وSPEC في أول commit + اختبارات اصطناعية لكل بند | `arabic_pdf_check/tests/test_form_fields.py` |
| ب | التكافؤ على `pr15/fixtures` العشرة، خانة بخانة مع `pr15_fields --guarded`، والجدول المتوقع | — |
| ج | العيّنة الجديدة: 100% اتفاق مع العين؛ خانة تختلف ⇒ توقّف واعرض | — |
| د | صفر إشارة على Preview واللاتيني والمفرغ وC-ours-flat وكل خانة غير عربية في الـ155 | — |
| هـ | الحياد بأداة PR-12 على الـ155: صفر تغيّر مستوى/إشارة | — |
| و | ثبات mac6 وlinux4 بقياس جديد على fixtures والعيّنة | — |
| ز | `checker-linux` في `git clone` نظيف وكل اختبار جديد مسجّل | — |
| ح | صفر نص مالك ومسار جهاز؛ حارس `measurements/` بلا استثناء | — |
| ط | التقرير المطبوع: صورتا A-chrome-filled وpypdf-false، والجملتان سليمتا الاتجاه | — |

## الأوامر

```bash
# الاصطناعي (القواعد فقط، قبل أي قياس)
env -u PYTHONPATH .venv/bin/python arabic_pdf_check/tests/test_form_fields.py

# التكافؤ على العشرة
env -u PYTHONPATH .venv/bin/python scripts/pr15b_equivalence.py

# العيّنة الجديدة (بعد بناء المنتِجين)
bash docs/checker-v0/measurements/pr15b/scripts/build_samples.sh
env -u PYTHONPATH .venv/bin/python scripts/pr15b_sample.py
```

**ما لم يُبنَ:** qpdf (غير مثبت) — لا يُعدّ نجاحًا.
