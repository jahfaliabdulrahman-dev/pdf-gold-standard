# فاحص النسخ العربي `checker-v0.1.0`

أداة سطر أوامر تقرأ أي PDF من أي منتِج وتقول أين ينكسر نسخ العربية، **ولكل قارئ على حدة**: PDFium
(Chrome/Edge) · PDFKit (Preview على macOS) · MuPDF · poppler · pdfminer · pdf.js.

## الأوامر

| الأمر | ما يعطيه |
|---|---|
| `arabic-pdf-check check FILE.pdf` | إشارات مسمّاة ومستوى خطر وثقة، **بلا نسبة مئوية وبلا PASS**. حكم الملف يحتاج أربعة قرّاء؛ بدونهم يعرض الإشارات ويقول «لا حكم». |
| `arabic-pdf-check verify FILE.pdf --truth TEXT.txt` | شهادة `certificate/3`: كل خطأ بنوعه وموضعه (صفحة وسطر في نص القارئ) وعدّه بالأحرف، لكل قارئ. `--furniture-truth` للرأس/التذييل الموسوم `/Artifact /Pagination`. |
| `arabic-pdf-check words FILE.pdf --truth TEXT.txt` | الكلمات الملتصقة والمقطوعة لكل قارئ. |

## التثبيت

```bash
python3.12 -m venv .venv    # أو أي بايثون 3.11 فأعلى
source .venv/bin/activate
python -m pip install https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/checker-v0.1.0/arabic_pdf_check-0.1.0-py3-none-any.whl
arabic-pdf-check install-pdfjs
arabic-pdf-check controls --refresh
```

`arabic-pdf-check install-pdfjs` يعمل على macOS/Linux؛ على Windows يُرفض بسبب واضح لغياب `fcntl.flock`.

## المتطلبات

- **Python 3.11 فأعلى.** بايثون 3.9 المشحون مع macOS لا يكفي.
- **حكم `check` على الملف يحتاج أربعة قرّاء.** لينكس: `pdfium` و`pdfminer` ومعهما `poppler` و`pdf.js`.
  ماك: `pdfium` و`pdfminer` و`PDFKit` (يحتاج `swift`، وتكفي أدوات سطر الأوامر من Xcode) ومعها
  `poppler` أو `pdf.js`. ومن دون الأربعة يعرض الإشارات ويقول «لا حكم». أما `verify` فيعمل بأقل من ذلك.
- **`pdf.js` يحتاج Node.js 22.13 فأعلى** كما في `package-lock.json` المشحون.
- **ماك بمعالج Apple وmacOS 15 فأعلى:** `pikepdf==10.18.1` لا ينشر ملفًا جاهزًا لغيرهما من ماك.
  ويندوز لم يُختبر.
- **الحزمة ليست على PyPI.**

## الحدود

- شهادة `verify` قد تحوي نصًّا كثيرًا من المستند (`expected` و`got` و`line_text`) — لا تُرسل إلا لمن يحق
  له قراءة المستند نفسه.
- `python -m conformance validate cert.json file.pdf --recheck --truth text.txt` يعيد فحص أخطاء PDFium
  وPDFKit و`furniture_chars_match`؛ **أخطاء القرّاء الأربعة الآخرين لا يعيد فحصها**.
- ويندوز لم يُختبر.
- الأداة ليست حكم PDF/UA ولا PDF/A، ولا تُصلح الملف، ولا تتعرّف على النص في الصور، وليس لها واجهة ويب.
