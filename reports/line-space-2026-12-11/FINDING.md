# P2-5 — «منخمسين»: لماذا يدمج Acrobat كلمتين عند كسر السطر؟

**التاريخ:** 2026-12-11 · **الوثيقة:** `guide-v2-ar.pdf` · **المرجع:** مراجعة PR #75 (2026-12-11)

## 1. الظاهرة

- في `reports/roles-2026-12-11/acrobat-words-roles.txt` كان Acrobat 26.003 يقرأ في ص10:
  `منخمسين` (سطر 1422)، بينما المصدر يقول `من خمسين` (سطر 835 في `guide-v2.html`).
- MuPDF/فيتز يجد `من` في سطر و`خمسين` في السطر التالي (y مختلف)، أي أن الكلمتين على سطرين.
- إذن العيب ليس في التخطيط ولا في الصورة، بل في **حدود الكلمة** التي يبنيها Acrobat من طبقة النص.

## 2. المصادر (قبل التجربة)

| المصدر | ما يقوله في مسألتنا |
| :-- | :-- |
| [Chromium issue 375668842 — Need to emit collapsible space into PDFs](https://issues.chromium.org/issues/375668842) | عند الطباعة إلى PDF تُنقل الحروف بلا المسافة القابلة للطي؛ «when a line wraps there is often no space character between the end of one line and the beginning of the next … some PDF viewers have heuristics to add an implicit space but not all do and the heuristic can sometimes fail». وتذكر أن هذا مطلوب لـPDF/A-3a «6.7.3.2 Word boundaries». |
| [Adobe Community — getPageNthWord combines pairs of words](https://community.adobe.com/questions-18/getpagenthword-combines-pairs-of-words-instead-of-reporting-each-word-individually-609859) | مستخدم Acrobat: كل جملة تلتفّ يجمع Acrobat فيها زوج الكلمات الملتفت. وردّ الخبير: «A word can be split into multiple areas, which is why the quads property is a 2D array … useful when a word is split at the end of a line». أي أن Acrobat يتعامل مع الكلمتين ككلمة واحدة بمنطقتين. |
| [Stack Overflow — How Adobe Acrobat does break words](https://stackoverflow.com/questions/73327026/how-adobe-acrobat-does-break-words-in-pdf-documents-when-copying-text) | «PDF documents don't require space characters to be present in the page content streams to visually break words … a glyph for the space character may be missing». حدود الكلمات استنتاج من المواضع، لا خاصية في PDF. |
| [IDR Solutions — How are Text spaces created in a PDF file?](https://blog.idrsolutions.com/how-are-text-spaces-created-in-a-pdf-file/) | ثلاث حالات: مسافة ASCII، محرف فارغ، أو **لا مسافة** مع فجوة؛ والمستخرِج يخمّن. |
| ISO 32000-1:2008 §9.3.3 (Word Spacing) و§14.8.2.3 (Content Order) | `Tw` معامل حالة نص، وترتيب المحتوى لا يفرض محرف مسافة عند كسر السطر؛ لا يوجد في PDF «حد كلمة» صريح. |
| PDF/A-3a §6.7.3.2 (Word boundaries) — كما ذكرها Chromium | المطلوب حدود كلمات صحيحة؛ غياب المسافة عند الالتفاف يخالف الغرض. |

**الخلاصة المصدرية:** المشكلة في مُنتِج PDF (Chrome/Skia) الذي لا يرسم المسافة القابلة للطي عند الالتفاف، لا في Acrobat وحده. والحل الصحيح هو **إعادة المسافة إلى طبقة النص** عند حد السطر، لا تغيير التخطيط أو تحويل الجملة إلى صورة.

## 3. التجربة (بلا بكسل)

على نسخة من الملف:

| المحاولة | النتيجة |
| :-- | :-- |
| إضافة `<0003>` (جليف فارغ بلا `ToUnicode`) في نهاية السطر | Acrobat: 2543 كلمة؛ **ينقسم** لكن veraPDF/UA يفشل `7.21.7-1` (الجليف بلا خريطة Unicode) |
| إضافة `<0505>` (مسافة موجودة لكن جليفها غير فارغ) | ينقسم النص، لكن الجليف ليس فارغًا في برنامج الخط؛ لم أعتمده، والحل النهائي يستعمل CID فارغًا مربوطًا إلى U+0020 |
| **ربط CID فارغ موجود إلى U+0020 وإدراجه عند حد السطر** | **2542 كلمة · البكسل SAME 17/17 · veraPDF/UA PASS · roles PASS** |

السبب: إضافة مسافة **حقيقية** تجعل Acrobat يرى كلمتين؛ ولا بد أن يكون الجليف فارغًا ومربوطًا إلى U+0020 حتى لا يتغيّر البكسل ولا تفشل PDF/UA.

## 4. ما لم يُثبت

- أن كل كسر سطر في كل مستندات المشروع يحتاج المسافة نفسها — قيس هذا الموضع وحده.
- أن Acrobat Read Out Loud ينطق الكلمتين منفصلتين — البوابة تقيس `getPageNthWord` لا الاستماع.
- أن المسافة تُصلح كل الكلمات القصيرة في نهاية السطر — القاعدة الحالية تسمّي `من` صراحةً، لا كل الكلمات.
