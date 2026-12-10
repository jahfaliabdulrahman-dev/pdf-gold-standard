# experiments/acrobat-p0 — الأدوات التي أثبتت عطل Acrobat وحدّدت شرطه

هذه مسابر تشخيص، **لا يستوردها المنتج ولا البوابة**. كل ملف يجيب سؤالًا واحدًا، والأمر في أعلاه.
كلها تقرأ نسخة مبنية من `feat/screen-reader-layers` عند `b662392` (قبل الإصلاح) أو النسخة المُصلَحة.

| الملف | السؤال |
| :-- | :-- |
| `acrobat_words.py` | قياس `getPageNumWords`/`getPageNthWord` عبر AppleScript؛ الكلمات تُنقل hex لأن جسر AppleScript يفسد العربية. |
| `probe_content.py` | أي كتل marked-content تحمل `/ActualText` وأيها `/ReversedChars`، وصفحة بصفحة. |
| `probe_content_at.py` | عدّ `/ActualText` و`/ReversedChars` في التدفّق الخام لكل صفحة (قيمة كل بديل). |
| `list_mcids.py` | MCIDs الحاملة للنص لكل صفحة (لاختيار هدف صالح للطفرة). |
| `probe_raw.py` | عدّ `/ActualText` و`/ReversedChars` في التدفّق الخام مع سياق البايتات. |
| `probe_spans.py` | كل Span بنيوي: الصفحة/MCID، عدّ `ReversedChars` و`Tj` و`BT`، والنص المرسوم مقابل `/ActualText`. |
| `probe_similarity.py` | هل النص المرسوم هو عكس `/ActualText` حرفًا؟ (يفصل «فجوة سطر» عن «قلب»). |
| `probe_keys.py` | مفاتيح كل Span وقيمها وأنواعها (لإثبات أن البناء متطابق الشكل بين الصفحات). |
| `probe_streams.py` | عدد XObjects لكل صفحة و`Do` و`Tj`/`BT` — كشف أن ص2 وص10 وحدهما بلا XObject. |
| `probe_fonts.py` | خطوط كل MCID، ووجود `/ToUnicode` (نفي فرضية «خط بلا خريطة»). |
| `probe_parenttree.py` / `probe_pt_exact.py` | هل ParentTree يسمّي Span نفسه؟ (نعم في 65/65؛ نُفي كسبب). |
| `probe_siblings.py` | هل Span وحيد تحت أبيه؟ (لا يفسّر الفرق). |
| `add_xobject.py` | إضافة Form XObject فارغ إلى الصفحة — نفي فرضية «XObject يغيّر مسار الاستخراج». |
| `block.py` | طباعة كتلة MCID كاملة (رأس/ذيل) من تدفّق المحتوى. |
| `strip_spans.py` | إزالة Span واحد/صفحة/الكل وإصلاح ParentTree — قياس أثر كل Span منفردًا. |
| `mutate_span.py` | تغيير خاصية واحدة في Span (حذف ActualText، نص خام، int عارٍ، حذف /Pg، نقل للأب). |
| `add_span.py` | لفّ MCID جديد بـSpan و`ActualText=ZZZ` — هل يحترم Acrobat البنية على هذه الصفحة؟ |
| `content_actualtext.py` | لفّ المحتوى نفسه بـ`/Span /ActualText` (مستوى المحتوى) — أثبت أن Acrobat يقرأه سليمًا. |
| `pt_to_parent.py` | إبقاء Span في الشجرة وتحويل ParentTree إلى أبيه — أثبت أن رابط ParentTree هو ما يفعّل التكرار. |
| `nest_child_span.py` / `nest_all.py` | البناء المعتمد: Span خارجي يحمل ActualText وSpan داخلي يملك MCR — أثبت النظافة (76/232). |
| `check_mutation.py` | تأكيد أن الطفرة كُتبت فعلًا (لا قياس على ملف لم يتغيّر). |
| `align.py` | مطابقة كلمات Acrobat بنوافذ المصدر (كشف أن التكرار ليس من المصدر). |
| `explain_joins.py` | شرح فروق عدّ كلمات الوصل (ترويسات متكررة، ودمج «منخمسين»). |

**الخلاصة المقيسة:** Acrobat يطبّق `/ActualText` البنيوي مرة لكل `Tj` حين يحمله المالك المباشر للـMCID؛
نقل الملكية إلى Span داخلي عادي (والبديل على الخارجي) يوقف التكرار ويُبقي `at-read` و`actualtext-exact`
و`parent-tree` كما هي. التفاصيل والأرقام في `reports/acrobat-p0-2026-12-11/REPORT.md`.
