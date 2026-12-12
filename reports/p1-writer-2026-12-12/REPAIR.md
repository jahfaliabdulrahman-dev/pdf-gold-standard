# إصلاح جولة P-1 الثانية (2026-12-12)

**النطاق:** `6ac9bd7..cc55760` — المراجعة الثانية (Claude) رفضت الجولة. **لا دمج.**
**الحالة:** الإصلاحات مدفوعة في `feat/screen-reader-layers`؛ **CI الوظيفي `48905752190` على `cbe8d39` success**، و**CI النهائي للتوثيق `48909042446` على `b30ffaa` success**.

## المصادر (قبل الإصلاح)

| المصدر | البند/الموضع | ما يقوله، وأثره |
| :-- | :-- | :-- |
| MuPDF `include/mupdf/fitz/structured-text.h` — https://github.com/ArtifexSoftware/mupdf/blob/master/include/mupdf/fitz/structured-text.h | `fz_stext_page`, `fz_stext_block` | «The reading order is taken from the order the text is drawn in» — لذلك كسر كائن النصّ يغيّر ترتيب السطور المقروء. |
| MuPDF `source/fitz/stext-device.c` — https://github.com/ArtifexSoftware/mupdf/blob/master/source/fitz/stext-device.c | `fz_stext_extract`, `fz_stext_fill_text` | بناء السطر يعتمد على `bidi`/`lastbidi` و`trm`؛ كل `BT` يبدأ كائنًا نصّيًا جديدًا. الطفرة القديمة كانت تربط نقطة القطع بعدد كتل `/ReversedChars`، وهو العدد الذي خفّضه P-1. |
| PDF 32000-1 §9.4 (BT/ET, Tm/Td) — https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/PDF32000_2008.pdf | §9.4.1–9.4.2 | `BT` يهيّئ مصفوفة النص ومصفوفة السطر إلى الوحدة؛ `Tm` يضبط الاثنتين؛ لذلك تُعاد `Tm` المطلقة قبل كل `show` بعد القطع ليبقى الموضع بايتًا. |
| PDF Operators Cheat Sheet — https://pdfa.org/wp-content/uploads/2023/08/PDF-Operators-CheatSheet.pdf | Text Object / Text Positioning | نفس الدلالة: `Td` نسبي إلى بداية السطر، و`Tm` مطلق. |

## F-1 — الطفرة صارت مستقلة عن عدد الكتل

- القديم: `s.replace(b"/ReversedChars BMC", b"ET\nBT\n/ReversedChars BMC")` — نقطة قطع واحدة لكل كتلة. P-1 خفّض الكتل 588→465، فهبط أثر الطفرة من 0.0719 إلى 0.0108 وسقط تحت أرضية 0.904.
- الجديد: `_split_shows()` في `scripts/gate_selftest.py` يقطّع **عند كل `show`** (`Tj`/`TJ`/`'`/`"`) داخل `/ReversedChars`، ويعيد إصدار `Tf` و`Tr` و`Tm` المطلقة من مصفوفة السطر المتتبَّعة، فلا يتحرك أي جليف. لا يعتمد على عدد `/ReversedChars`.
- القياس (`evidence/mutation-independent.txt`):

| المستند | `6ac9bd7` خط الترتيب قبل→بعد | P-1 قبل→بعد | line-order |
| :-- | :-- | :-- | :-- |
| الدليل | 0.9248→**0.2328** | 0.9248→**0.2436** | CAUGHT |
| التقرير | 0.7536→**0.2242** | 0.7536→**0.2242** | CAUGHT |
| الطبعة | 0.7510→**0.2243** | 0.7510→**0.2243** | CAUGHT |

- `gate_selftest` كامل: الدليل **65/65**، التقرير **65/65**، الطبعة **57/57** (ثمانية `GATE_NA` المعلنة) — `evidence/gate-selftest-*.txt`.
- **لم تُخفَّض أي أرضية:** `LINE_ORDER_MIN` الدليل 0.904، التقرير/الطبعة 0.750 كما هي.

## F-2 — إعادة تثبيت `GOLDEN`

| المستند | المرور 2 (الجديد) | المرور 3 | idempotent | render |
| :-- | :-- | :-- | :-- | :-- |
| guide-v2-ar | `23cbefd1f73e37c49a4d13496dd9744b684c4812b2d20b33a1ec8cef4b271535` | مطابق | ✔ | SAME 17/17 |
| report | `84b253bf4ac5f4fc23a34794c94790a51b16d5e24132835d81583a3c0dba4985` | مطابق | ✔ | SAME 17/17 |
| report-print | `af38e53de323e6471dee085e61a30c0d3747482968b6a5efd17a0346a27d1bc7` | مطابق | ✔ | SAME 17/17 |

- `test_fix_text_layer_parity.py` PASS على مدخلات P-1 (`evidence/parity-test.txt`).
- `najd` لم يُبنَ ويبقى على بصمته `3bf33c1c8df96a140253b6d2b735a9293848e87a02916182fb31947b4f096f00`.
- **البصمات من CI:** تأكدت في التشغيل الكامل **`48905752190`** (نجاح): إعادة تشغيل `fix_text_layer` على ملفات CI أعطت البصمات نفسها، وتدفقات المحتوى في ملفات CI مطابقة بايتًا لبناء P-1 المحلي 17/17 للثلاثة (`evidence/ci-run.txt`).

## F-3 — التقرير لا يدّعي ما لم يحدث

- أُزيل «CI لم يُشغَّل» و«parity PASS» من `REPORT.md`.
- الجولة السابقة موثقة حمراء: `48900229599` (`d63f197`) و`48901099650` (`cc55760`).
- **CI النهائي:** `48905752190` على `cbe8d39` — **success** كاملًا (البناء والبصمات)؛ و`48909042446` على `b30ffaa` (التوثيق) — **success**. لا يُعلن جاهزية بدونهما؛ التقرير يحمل الرقمين.

## F-4 — حدّ `#XX` في tokenizer

- `scripts/reversed_merge.py`: `k + 2 < len(raw)` → `k + 2 <= len(raw)`.
- فحص جديد: `/A#20` في نهاية الاسم يُفكّ إلى `b"A "`؛ `test_reversed_merge` **15/15**.

## Acrobat — تثبيت قرار المالك

- `docs/layers/acrobat-baseline{,-report,-print}.json` مثبتة على P-1:
  - الدليل: **2540** كلمة، `order_moved` **16**، تشكيل 0/11.
  - التقرير: **1759**، `order_moved` **15**، تشكيل 0/97.
  - الطبعة: **1759**، `order_moved` **15**، تشكيل 0/98.
- `acrobat_gate` على الأساس الجديد: **PASS** للثلاثة (`evidence/acrobat-gate-*-pinned.txt`).
- تفريغات: `evidence/acrobat-*-pinned-words.txt` و`acrobat-words-*-p1-cc55760-local.pdf.txt`. النسخ السابقة في `evidence/acrobat-baseline-*-before.json`.

## ما لم يُثبت
- **R2 (استماع المالك)** لم يُجرَ؛ شرط قبل أي دمج.
- **najd** لم يُبنَ؛ استثناء `GATE_NA` القديم للطفرة يحتاج إعادة قياس عند بنائه — لم يُدَّع أنه سليم.
- **Acrobat** قيس على ماك المالك فقط، لا في CI.
- **pdf.js** على P-1 غير مقيس في الأدلة الملتزمة.
- **بقية corpus الفواتير** لم تُبنَ.
