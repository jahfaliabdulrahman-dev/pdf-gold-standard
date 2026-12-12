# تجربة فاصل الجدول — P2-1

- **التاريخ:** 2026-12-12.
- **الفرع:** `experiment/table-separator` من `cfcd287`.
- **الحالة:** تجربة فقط؛ **لا دمج** (#75 يبقى بلا تغيير).
- **CI:** `48987041392` على `22c3e2e` — **success كاملًا** (الدليل، التقرير، الطبعة، artifacts).

---

## المصادر

| المصدر | ما يقوله، وأثره |
| :-- | :-- |
| ISO 32000-1 §9.3.6، Table 106 — https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/PDF32000_2008.pdf | وضع عرض النص **3** = «Neither fill nor stroke text (invisible)». لذلك يمكن إضافة الفاصل بلا حبر. |
| Deque، *Screen Readers: A Guide to Punctuation* — https://www.deque.com/blog/dont-screen-readers-read-whats-screen-part-1-punctuation-typographic-symbols/ | القارئات تتوقف عند الفاصلة بدل نطق اسمها؛ الفاصلة وقفة قصيرة. |
| WebAIM، *Designing for Screen Reader Compatibility* — https://webaim.org/techniques/screenreader/ | «Screen readers pause for: commas» (وغيرها من علامات الترقيم). |
| Eleven Ways، *How screen readers read special characters* — https://www.elevenways.be/en/articles/screenreaders-special-characters | الفاصلة في السياق: JAWS/NVDA/VoiceOver تتوقف وقفة قصيرة ولا تنطق «comma». |
| Unicode U+2028 — https://www.compart.com/en/unicode/U+2028 | LINE SEPARATOR؛ فاصل سطر لا محرف رسم. لم يُستعمل لأن خطوط المستند لا تضمن له glyph. |
| PDF Association، Tagged PDF BP §4.2.6 | الجدول موسوم `Table/TR/TH/TD` و`Scope`؛ لا تغيير في الوسوم في هذه التجربة. |

**ما لم يُثبت:** أن @Voice يتوقف عند كل فاصل فعليًا؛ هذا يحتاج استماع المالك. المصادر تثبت سلوك القارئات عمومًا لا @Voice بعينه.

---

## المرشّحان

| المرشّح | المحرف | لماذا |
| :-- | :-- | :-- |
| **A** | `،` U+060C | فاصلة عربية؛ وقفة قصيرة، ولا تغيّر معنى الخانة. |
| **B** | `؛` U+061B | فاصلة منقوطة عربية؛ وقفة أقوى قليلًا، بديل إذا لم تكفِ الفاصلة. |

**المستبعد:** `.` — فشل `ltr-runs` لأن الاستخراج صار `.PDFKit` فلم يعد المعرّف اللاتيني كاملًا. `U+2028` لم يُستعمل لأن الخطوط لا تضمن له glyph؛ إضافته عبر ActualText كانت ستغيّر تعريف البوابات.

---

## الطريقة

`experiments/table-separator/add_separator.py` يقرأ ملف PDF **بعد البناء**، لا المصدر:

1. يجد كل `/TH` و`/TD` في شجرة الوسوم، ويأخذ آخر MCID لكل خلية (الخلية قد تتفتت إلى عدة MCID).
2. يُدرج قبل `EMC` للخلية:
   ```
   q /Fxx 1 Tf 3 Tr <code> Tj Q
   ```
   حيث `code` رمز الفاصل في خط Type0 موجود على الصفحة.
3. لا يلمس المصدر ولا HTML ولا CSS؛ ولا يرسم حبرًا (`3 Tr`).
4. **ثلاث خلايا في الدليل** تقع تحت `/Span /ActualText` (MCID 25، 30، 35) ولا تُلمس، لأن الفاصل داخلها يغيّر `actualtext-exact`. لذلك 25/28 خلية في الدليل، و34/34 في التقرير والطبعة.

الفاصل يظهر في الاستخراج **قبل** نص الخانة (`،المحرك / القارئ`) لأن الترتيب البصري RTL والموضع في نهاية الخانة؛ هذا مقصود ومُعلن، لا خطأ ترتيب.

---

## القياس

### البكسل

| الوثيقة | الفاصل | النتيجة |
| :-- | :-- | :-- |
| الدليل | `،` | **SAME 17/17** |
| الدليل | `؛` | **SAME 17/17** |
| التقرير | `،` / `؛` | **SAME 17/17** لكلٍّ |
| طبعة التقرير | `،` / `؛` | **SAME 17/17** لكلٍّ |

### البوابات

`verify_pdf` و`screen_reader` على **الستة**:
- `copy-fidelity` الدليل `0.988/0.949`.
- `line-order` الدليل `0.925` (الحد 0.904).
- `page-words` الدليل `2398`؛ التقرير/الطبعة كما هي.
- `ltr-runs` `24` كاملة.
- `actualtext-exact`، `roles`، `parent-tree`، `draw-order`، `header-artifact`: PASS.
- **لا عتبة خُفِّضت.**

### Acrobat

| الوثيقة | قبل | بعد (`،` و`؛`) |
| :-- | :-- | :-- |
| الدليل | 2540 كلمة · `order_moved` 16 | **2540 · 16** |
| التقرير | 1759 · 15 | **1759 · 15** |
| الطبعة | 1759 · 15 | **1759 · 15** |

`order_moved` صفحة 10 في الدليل = **13** قبل وبعد، لم يتحسن ولم يتراجع. أي أن Acrobat لا يرى الفاصل أصلًا في ترتيبه؛ التجربة تخص قارئ ترتيب الرسم.

### النسخ

الفاصل يظهر في PDFium وMuPDF وpoppler وpdf.js؛ `page-words` لا يتغير لأن الفاصل ترقيم لا كلمة. لا يُدّعى أن @Voice يتوقف — هذا ما سيسمعه المالك.

---

## الملفات للاستماع

- `listening/guide-table-comma.pdf` · `listening/report-table-comma.pdf`
- `listening/guide-table-semicolon.pdf` · `listening/report-table-semicolon.pdf`

كلها مبنية من `cfcd287` نفسه؛ لا فرق بكسل. المالك يستمع ويقرر هل يُنقل أحد الفاصلين إلى #75.

---

## ما لم يُثبت / حدود

- @Voice أو أي TTS بعينه: **لم يُسمع**؛ الحكم له.
- الخلايا الثلاث ذات `ActualText` في الدليل: بلا فاصل؛ إصلاحها يحتاج `Span` موسومًا جديدًا أو إعادة بناء ActualText، خارج هذه التجربة.
- الفاصل يظهر قبل الخانة لا بعدها في الاستخراج؛ إن أراد المالك وقفة بعدها فذلك تعديل موضع لا تعديل محرف.
- Acrobat لا يتحسن (`order_moved` 13)؛ التجربة لا تدّعي إصلاحه.
- pdf.js محلي/CI عبر `pdfjs-dist 6.5.438`؛ لا يُدّعى سلوك متصفح آخر.
- **لا دمج**؛ لا تغيير في #75.
