# `invisible-format` — يُحكم على النصّ كما يُقرأ (22 ديسمبر 2026)

## القاعدة

`invisible-format` يعدّ محارف U+200B/U+200C/U+200D/U+2060 في **النصّ كما يُقرأ** لا في الطبقة المرسومة:

- نطاق marked-content مغلق يحمل `/ActualText` في خصائصه (`BDC /Span <</ActualText (…)>> … EMC`) يُقرأ
  **بقيمته**، ونصّ الـglyph المرسوم داخله مُستبدَل — كما في PDF 32000-1 §14.9.4 وفي القرّاء (استُبدل في
  `conformance/checks/mcid_text.py` داخل المشية نفسها: `text_read` + `actualtext`، لا قراءة ثانية للنصّ).
- خارج كل نطاق: نصّ الـglyph من ToUnicode كما كان.

`page_text.read_pages` في جذر المستودع يقرأ ActualText أيضًا لكنه يستورد `fix_text_layer.FontState` من
المنتِج، فالفاحص المستقلّ (wheel) لا يعتمد عليه؛ استُعملت المشية الواحدة `mcid_text._walk`.

## ما يبقى راسبًا (باسمه في سبب الفحص)

1. **حرف خفيّ خارج أي نطاق `/ActualText`** — `… outside any /ActualText scope`.
2. **حرف خفيّ داخل قيمة `/ActualText` نفسها** — `… inside an /ActualText value`.
3. **نطاق `/ActualText` لا يُغلق عند نهاية المحتوى** (لا EMC) — `… not closed when the content ends — it
   covers only part of the drawn text`.
4. كذلك: نطاق يغطّي بعض النصّ المرسوم فقط ويترك البقية خارجه — البقية تُعدّ «خارج أي نطاق» (1) فترسب.

## الحساب في `scan` (نفس المشية)

`scan["actualtext"] = {"scopes", "hidden_replaced", "hidden_in_values", "unclosed"}`، و`scan["text_read"]`
={ (page, mcid): str } بالترتيب نفسه لمفاتيح `text`. الفحوص الأخرى تقرأ `scan["text"]` كما قبل — لم يتغيّر
فحص آخر.

## قياس 2026-12-22 — الدليل والتقرير

| الملف | خفيّ في المرسوم | نطاقات | مستبدَل | داخل القيم | غير مغلق | خفيّ كما يُقرأ |
|---|---:|---:|---:|---:|---:|---:|
| `report.pdf` | 161 | 87 (منها 81 `/ActualText <FEFF0009>`) | 161 | 0 | 0 | **0** |
| `guide-v3-ar.pdf` | 27 | 41 (منها 13 تبويبًا) | 27 | 0 | 0 | **0** |

- الشهادة قبل → بعد: **`invisible-format` fail → pass** وحده؛ لا فحص آخر تغيّر في الملفين (الحكم العام يبقى
  FAIL بسبب `pagination-text` — المتن المكسور — و`model-boundary` na).
- PDFKit (محرّك Preview ، `PDFDocument.string`/`PDFPage.string` — مسار النسخ): 16 صفحة في التقرير و6 في
  الدليل تحمل U+200B في الطبقة المرسومة، وناتج النسخ فيها **0** حرف خفيّ.
- `validate --recheck` للشهادة الجديدة: `CERTIFICATE VALID`.

## الرأس في Form XObject داخل نطاق `/ActualText` (جولة 6، 22 ديسمبر — بعد دمج PR #101 `de358bf`)

- **القراءة واحدة كما هي، وتشمل الرأس:** نطاق `/ActualText` يُقرأ بقيمته في `text_read`، ويُحسب بقيمته في
  **قراءة الرأس/التذييل** (`pagination` و`artifact_blocks`) — لا بنصّ الـglyph. عند إغلاق النطاق يُضاف
  `fr[4]` إلى باغ `/Artifact /Pagination` وإلى مخزن كتلة `/Artifact` في نفس الموضع الذي كانت الـshows
  ستُضيف فيه، ويشمل ذلك رأسًا داخل Form XObject (النوع يعبر `Do` في `ctx["pagination"]`) أو نطاقًا على
  الصفحة يلفّ `Do` (قيمته تعبر إلى الـXObject في `ctx["actual"]`). و`/Artifact` نفسه لو حمل `/ActualText`
  فكتلته قيمته.
- **الضوابط على الحكم العام (6 في الحارس، `xobject:actualtext-{inside-form,around-do}-*`):**
  رأس مرسوم في Form XObject — تارة داخل الـXObject وتارة في نطاق على الصفحة حول `Do` — تحت
  `/Artifact /Type /Pagination`، ونصّ glyph فيه `U+200B` داخل `/Span /ActualText` قيمته الرأس:
  `reads-value` (النصّ المقروء = القيمة، 0 خفيّ، 2 مستبدَلان لكل صفحة، `invisible-format` pass) ·
  `counts-in-header` (باغ `/Pagination` = القيمة، أحرفه = أحرف مرجع الرأس، صفحتان) ·
  `verdict-fails-on-readers` (حدّ **مقيس**: `pdfium` و`pdfkit` لا يطبّقان `/ActualText` داخل Form XObject —
  pdfium يُسقط السطر الملفوف، pdfkit يقرأ الـglyphs — فالحكم العام FAIL ولا ينجح تلقائيًّا على نصّ لا يقرؤه
  القارئ؛ CHK-2).
- **الحارس 15 فحصًا:** 9 من جولة 5 (الطفرات وضابطها) + 6 لوضعي XObject (ثلاثة لكل موضع).

## الحارس

`conformance/tests/test_invisible_actualtext.py` (في `build-conformance`): 9 فحوص على الحكم العام — أربع
طفرات (خارج النطاق FAIL · داخل القيمة FAIL · داخل نطاق صحيح PASS والحاكمان exact=1 · تغطية جزئية FAIL ·
نطاق غير مغلق FAIL) وضابط: القاعدة القديمة (المرسوم) ترسب الثلاث كلها، والجديدة تتفق على الأولى والثانية
وتخالف على الثالثة فقط.
