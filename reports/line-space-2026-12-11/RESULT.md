# نتيجة P2-5 — «منخمسين» ومسافة كسر السطر

> **تحديث (2026-12-11، P1-6):** قائمة الكلمات `{"من"}` أُزيلت واستُبدلت بقاعدة عامة — كل كسر سطر داخل
> عنصر نصي واحد يحمل مصدره مسافة. القياس الكامل في `reports/line-space-rule-2026-12-11/RESULT.md`.

**التاريخ:** 2026-12-11 · **الفرع:** `feat/screen-reader-layers`
**المدخل:** `guide-v2-ar.pdf` المبني من `guide-v2.html` (Chrome 157.0.8103.78)
**المرجع:** مراجعة PR #75 (2026-12-11)، البند P2-5

## 1. ما تغيّر

| الملف | التغيير |
| :-- | :-- |
| `scripts/fix_text_layer.py` | `space_line_end_words()`: إذا كانت أول كلمة في تشكيل RTL (آخر كلمة منطقية للسطر) هي `من` ولا مسافة قبلها، يُدرج `Tj` لمسافة **مربوطة إلى U+0020** قبل `Tm` السطر، ثم يُعاد `Tm` الأصلي. الجليف فارغ (CID موجود في `st.empty`)، فلا حبر ولا حركة. |
| `scripts/acrobat_gate.py` | `find_split_joins` يطابق التوكن الكامل بدل substring (كان يقبل `منخمسين`). `count_problems` يرفض زيادة العدد **ونقصانه** (كلمة اختفت ليست PASS). |
| `scripts/test_acrobat_gate.py` | طفرات: كلمة مدمجة تُرفض، كلمة كاملة تُقبل، زيادة/نقص العدد تُرفض. |
| `docs/layers/acrobat-baseline.json` | أُعيد قياسه بعد الإصلاح: **2542** كلمة (كان 2541 وفيها `منخمسين` مدمجة). |
| `scripts/test_fix_text_layer_parity.py` | `GOLDEN` الدليل = `e849d598…` · `report` = `ac56b2ae…` · `report-print` = `60b9d03d…` (المرور الثاني = الأول، SAME 17/17 للثلاثة). |
| `docs/layers/CONTRACT.md` و`reports/roles-2026-12-11/RESULT.md` | تحديث عدد Acrobat 2541→2542، ووصف البوابة. |

## 2. الأدلة

| الفحص | النتيجة |
| :-- | :-- |
| `build.py` | **PASS** — 42 فحصًا / 65 طفرة / 64 رابطًا |
| `screen_reader.py` | `roles` **PASS** (p 74 = /P 74، 73 فقرة نصها مطابق) · `draw-order` **PASS** (51/51، hard 0، unplaced 0) · `actualtext-exact` PASS · `parent-tree` PASS · `annot-shared` PASS · `header-artifact` PASS |
| `at-read` / `no-ctrl-in-word` | 334/335 · poppler 1 — **عيبان سابقان** لم يمسّهما هذا التغيير |
| `verapdf_gate.py` | **3b PASS · ua1 PASS** (0 قاعدة فاشلة) |
| `gate_selftest.py` | **65/65** |
| `test_acrobat_gate.py` | كل الطفرات PASS، ومنها الكلمة المدمجة والعدد الناقص |
| `test_fix_text_layer_parity.py` | **PASS** — `guide-v2-ar` و`report` و`report-print`: `layer-identical` بعد إعادة تثبيت البصمات الثلاث (`e849d598…` · `ac56b2ae…` · `60b9d03d…`)؛ المرور الثاني = الأول |
| البكسل | **SAME · 17/17** عند 150 dpi مقابل البناء المقبول `/tmp/guide-fix1.pdf`؛ و`report`/`report-print` **SAME 17/17** مقابل آرتيفاكتات CI السابقة |
| **Acrobat 26.003** | **PASS — 17 صفحة · 2542 كلمة · reversed 0 · repeated sentences 0 · join words broken 0**؛ لا `منخمسين`، بل `من` ثم `خمسين` |

**البصمات:** `sha256 = 6990dc38186e3a1d1e603b53d7fa24deef86d5349601b488b59b17bd81b649f2` ·
`layer_sha = e849d598ea92b167f41cd118d8d59f6176a284cd3755357a4fe709654dcf5b63`.

**الفرق في العدد:** 2541 → 2542. ليس كلمة جديدة في المصدر: Acrobat كان يعدّ `من` و`خمسين` كلمة واحدة؛ صار يعدّهما كلمتين. لا توكن فارغ إضافي (الـ12 الفارغة في ص10 بقيت 12). البوابة ترفض الآن أي زيادة أو نقصان في أي صفحة.

## 3. المصادر

| المصدر | ما يقوله |
| :-- | :-- |
| [Chromium issue 375668842](https://issues.chromium.org/issues/375668842) | Chrome/Skia لا يرسم المسافة القابلة للطي عند الالتفاف؛ «when a line wraps there is often no space character between the end of one line and the beginning of the next … some PDF viewers have heuristics … but not all do and the heuristic can sometimes fail». ويذكر PDF/A-3a «6.7.3.2 Word boundaries». |
| [Adobe Community — getPageNthWord combines pairs](https://community.adobe.com/questions-18/getpagenthword-combines-pairs-of-words-instead-of-reporting-each-word-individually-609859) | Acrobat يجمع زوج الكلمات الملتفت، و`getPageNthWordQuads` يعطي مناطق متعددة للكلمة الواحدة؛ الظاهرة سلوك حدود كلمات لا عيب عرض. |
| [Stack Overflow — How Adobe Acrobat breaks words](https://stackoverflow.com/questions/73327026/how-adobe-acrobat-does-break-words-in-pdf-documents-when-copying-text) | PDF لا يلزمه محرف مسافة ليفصل الكلمات بصريًا؛ حدود الكلمة استنتاج من المواضع. |
| [IDR Solutions — Text spaces in PDF](https://blog.idrsolutions.com/how-are-text-spaces-created-in-a-pdf-file/) | المسافة قد تكون محرفًا، أو محرفًا فارغًا، أو **فجوة بلا محرف**؛ المستخرج يخمّن. |
| ISO 32000-1:2008 §9.3.3 (Word Spacing) · §14.8.2.3 (Content Order) | لا «حد كلمة» صريح في PDF، و`Tw` معامل حالة نص لا شرط عند كسر السطر. |
| PDF/A-3a §6.7.3.2 (كما ذكرها Chromium) | حدود الكلمات مطلوبة؛ غياب المسافة عند الالتفاف يخالف الغرض. |

## 4. CI

- **48800724867 — success** على `eab9e75` · **11 pass · 1 skipping** (الدليل والتقرير والطبعة).
- التشغيل الأول `48798082842` فشل في `build-reports`/`build-report-print` **عند اختبار parity فقط**:
  البصمتان القديمتان للتقرير والطبعة لم تكونا قد أُعيد تثبيتهما. أُعيد بناء التقريرين، وأُثبت
  `pass1 = pass2` وSAME 17/17 مقابل آرتيفاكتات CI السابقة، ثم أُعيد تثبيت البصمتين.

## 5. ما لم يُثبت

- **التعميم:** القاعدة الحالية تسمّي `من` فقط (المقيس في هذا الموضع). لم يُثبت أن كل كلمة قصيرة في نهاية سطر تحتاج المسافة، ولا أن كل مستند يعاني العدد نفسه.
- **الاستماع:** `getPageNthWord` ليس Read Out Loud؛ لم يُسجَّل نطق `من` و`خمسين` منفصلتين في Acrobat أو Falcon (المرحلة 3).
- **التقارير:** `report.pdf` و`report-print.pdf` لم يُعاد بناؤهما في هذه الدفعة، وسقف `draw-order` 69 و`roles` 201 باقيان.
- **P2-6:** كلمات الشدة الخمس («ت نخفض»، «هـ يئة»، «التد رّج» ×2، «برم جيات»، «المجر ّبة») لم تُمسّ.
