# فاحص النسخ العربي `checker-v0.2.0`

أداة سطر أوامر تقرأ أي PDF من أي منتِج وتقول أين ينكسر نسخ العربية، **ولكل قارئ على حدة**: PDFium
(Chrome/Edge) · PDFKit (Preview على macOS) · MuPDF · poppler · pdfminer · pdf.js (Node، Apache-2.0).

## ما الجديد في 0.2.0

- **`arabic-pdf-check validate CERT PDF [--recheck] [--truth FILE] [--furniture-truth FILE]`:** الأمر
  الجديد ينفّذ المنطق نفسه الذي ينفّذه `python -m conformance validate`، فيعمل بعد `pipx install` وبعد
  عزل الحزمة حيث لا يوجد `conformance` على مسار بايثون. رموز الخروج كما هي: `0` صالحة، `1` غير صالحة أو
  ملف ناقص، `2` خطأ استعمال.
- **على PyPI:** `pipx install arabic-pdf-check` من الإصدار 0.2.0 (و`pipx install --python python3.12
  arabic-pdf-check` إن كان بايثون الافتراضي أقدم من 3.11).
- **تثبيت معزول:** `pipx` هو الطريقة الأولى، ومعه بديل `venv` خاصة؛ لا تُثبَّت الحزمة في بيئة المستخدم
  العامة لأنها تثبّت نسخ `pypdfium2` و`rapidfuzz` و`fonttools` المحددة للقياس وقد تغيّر نسخًا تحتاجها أدوات
  أخرى.
- **رسالة MuPDF تذكر الطريقتين:** `pipx uninstall arabic-pdf-check && pipx install 'arabic-pdf-check[mupdf]'`
  لـ`pipx`، و`pip install 'arabic-pdf-check[mupdf]'` لـ`venv`؛ وللإزالة الخطوتان نفسهما بلا `[mupdf]`،
  و`pip uninstall pymupdf` في `venv`.
- **`Project-URL` في METADATA:** صفحة PyPI تعرض روابط المستودع والقضايا والملاحظات.

## التثبيت

```bash
pipx install arabic-pdf-check
arabic-pdf-check install-pdfjs
arabic-pdf-check controls --refresh
```

أو من إصدار GitHub بملف الـwheel نفسه:

```bash
pipx install https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/checker-v0.2.0/arabic_pdf_check-0.2.0-py3-none-any.whl
arabic-pdf-check install-pdfjs
arabic-pdf-check controls --refresh
```

## الأوامر

| الأمر | ما يعطيه |
|---|---|
| `arabic-pdf-check check FILE.pdf` | إشارات مسمّاة ومستوى خطر وثقة، **بلا نسبة مئوية وبلا PASS**. حكم الملف يحتاج أربعة قرّاء؛ بدونهم يعرض الإشارات ويقول «لا حكم». |
| `arabic-pdf-check verify FILE.pdf --truth TEXT.txt` | شهادة `certificate/3`: كل خطأ بنوعه وموضعه (صفحة وسطر في نص القارئ) وعدّه بالأحرف، لكل قارئ. `--furniture-truth` للرأس/التذييل الموسوم `/Artifact /Pagination`. |
| `arabic-pdf-check validate CERT PDF [--recheck] [--truth FILE] [--furniture-truth FILE]` | يتحقق من الشهادة مقابل الملف؛ و`--recheck` يعيد القياس. |
| `arabic-pdf-check words FILE.pdf --truth TEXT.txt` | الكلمات الملتصقة والمقطوعة لكل قارئ. |

## المتطلبات

- **Python 3.11 فأعلى.** بايثون 3.9 المشحون مع macOS لا يكفي.
- **حكم `check` على الملف يحتاج أربعة قرّاء.** لينكس: `pdfium` و`pdfminer` ومعهما `poppler` و`pdf.js`.
  ماك: `pdfium` و`pdfminer` و`PDFKit` (يحتاج `swift`، وتكفي أدوات سطر الأوامر من Xcode) ومعها
  `poppler` أو `pdf.js`. ومن دون الأربعة يعرض الإشارات ويقول «لا حكم». أما `verify` فيعمل بأقل من ذلك.
- **`pdf.js` يحتاج Node.js 22.13 فأعلى** كما في `package-lock.json` المشحون.
- **ماك بمعالج Apple وmacOS 15 فأعلى:** `pikepdf==10.18.1` لا ينشر ملفًا جاهزًا لغيرهما من ماك.
  ويندوز لم يُختبر.
- **MuPDF اختياري:** PyMuPDF بترخيص AGPLv3 أو تجاري، ليس جزءًا من التبعيات المشحونة؛ يُضاف بالطريقة
  المذكورة في رسالة غيابه.

`arabic-pdf-check install-pdfjs` يعمل على macOS/Linux؛ على Windows يُرفض بسبب واضح لغياب `fcntl.flock`.

## الحدود

- شهادة `verify` قد تحوي نصًّا كثيرًا من المستند (`expected` و`got` و`line_text`) — لا تُرسل إلا لمن يحق
  له قراءة المستند نفسه.
- `arabic-pdf-check validate cert.json file.pdf --recheck --truth text.txt` يعيد فحص أخطاء PDFium
  وPDFKit و`furniture_chars_match`؛ **أخطاء القرّاء الأربعة الآخرين لا يعيد فحصها**.
- ويندوز لم يُختبر.
- الأداة ليست حكم PDF/UA ولا PDF/A، ولا تُصلح الملف، ولا تتعرّف على النص في الصور، وليس لها واجهة ويب.
