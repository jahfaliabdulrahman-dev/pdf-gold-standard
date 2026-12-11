# P2-6 — كلمات الشدة والتشكيل: المصادر

**التاريخ:** 2026-12-11 · **الفرع:** `feat/screen-reader-layers` · **المدخل:** `report_v1.html` و`guide-v2.html`
(والملفان المبنيان `report.pdf` و`guide-v2-ar.pdf`) · **الشكوى:** Acrobat يقرأ «تغيّر» → «تغي ر»
(تقرير ص11)، و«وَلَلْءَاخِرَةُ» → «ولَلَءْاَخرِةَ» (آيات «إصلاح ٣ — التشكيل»)، وعنده أعطاب تشكيل مبعثرة.

## 1. المواصفات

| المصدر | ما يقوله | ما يلزم منه |
| :-- | :-- | :-- |
| ISO 32000-1:2008 §14.8.2.5 = PDF Reference 1.7 §10.7 «Identifying Word Breaks» | المستهلك يستخرج الكلمات من تسلسل Unicode، وعلى المنتج أن يضع محارف المسافة للمسافات الحقيقية. | الكلمة الواحدة لا تحمل مسافة داخلية؛ والعلامة (شدة/فتحة) ليست مسافة. |
| ISO 32000-1:2008 §9.6.6.4 (ToUnicode CMap) | لكل code → سلسلة Unicode؛ وهي بديل النص المقروء حين لا يمكن استخراج المحرف من الخط. | أي خطأ في مدخل ToUnicode يُقرأ حرفًا/علامةً خاطئة في كل قارئ يثق بالخريطة. |
| **ISO 32000-1:2008 §14.9.4 «Replacement Text»** (النص الحرفي في `PDF32000_2008.pdf` سطر 40786): «Replacement text may be specified for the following items: • A structure element … by means of the optional ActualText entry (PDF 1.4) … • (PDF 1.5) A marked-content sequence … through an ActualText entry in a property list attached to the marked-content sequence with a Span tag.» والمثال: `/Span << /ActualText (c) >> BDC (k-) Tj EMC` — جزء من كلمة «Druk-» يُقرأ «Drucker». وقاعدة: «If each of two (or more) consecutive structure or marked-content sequences has an ActualText entry, they shall be treated as if no word break is present between them.» | **المكان الثاني (قائمة خصائص Span) هو تجربة (د2)**، وهو المثال نفسه لتصحيح رسم كلمة؛ وقاعدة «التسلسلات المتتالية بلا فاصل كلمة» تُفسّر اندماج البسملة (كلماتها بلا محارف مسافة بينها). |
| **ISO 32000-1:2008 §14.6.1** «Marked Content»: «Marked-content operators may appear only between graphics objects … Marked-content sequences may be nested one within another, but each sequence shall be entirely contained within a single content stream.» (+ errata 32000-2 Issue #335 تسمح بها «within a text object») | التسلسل الداخلي (Span بلا MCID داخل تسلسل له MCID) مسموح ومتداخل، كما في مثال BPG. |
| **Tagged PDF Best Practice Guide: Syntax 1.0.1 (PDF Association 2023) §5.5.3 «ActualText»**: «While it is technically acceptable to use ActualText as a property of any structure element, it is recommended to only use the ActualText property on structure elements of type <Span>, or for Span marked content sequences.» ومثالها: `/P <</MCID 0>> BDC /Span <</ActualText (T)>> BDC /Im1 Do EMC … (he PDF format) Tj EMC` — **Span بلا MCID داخل تسلسل يحمل MCID**؛ و«a Span marked content sequence is an acceptable substitute». | الشكل المعتمد في (د2) هو شكل الوثيقة المرجعية نفسها؛ ولا يُشترط MCID للسبان. |
| **Matterhorn Protocol 1.02** (PDF/UA-1): لا شرط يمنع Span بلا MCID؛ الشرط الوحيد المتعلق بـActualText هو **11-002** («Natural language for text in Alt, ActualText and E attributes cannot be determined» — UA1:7.2-3). | اللغة (`/Lang`) تكفي؛ لا مانع من الشكل. |
| ISO 32000-1:2008 §9.4.4 (نص Type 0: المحارف والرموز) | الرموز في سلسلة العرض بترتيبها المنطقي، والموضع من مصفوفة النص؛ والعلامات تُرسم بموضعها من الخط. | لا شيء في الـPDF يفرض أن العلامة تأخذ خانة أفقية خاصة بها؛ علامة GPOS قد تُرسم بلا تقدّم. |
| Unicode Standard Annex #29 (Text Segmentation، الإصدار المرافق لـUnicode 15) | حدود الكلمة: حروف/أرقام وعلاماتها (Mn/Mc/Me) كلمة واحدة؛ المسافة حدّ. | «تغيّر» كلمة واحدة: ت غ ي (شدة) ر؛ لا حدّ بين الياء والشدة. |
| Unicode Standard Annex #9 (Bidi، §3.3.2 NSM) | NSM (العلامات غير المتباعدة) تأخذ اتجاه المحرف السابق، وتُرسم فوق قاعدتها في الترتيب المنطقي. | في سلسلة بترتيب بصري (كما يكتب Chrome)، العلامة تتبع قاعدتها وتبقى جزءًا منها. |
| Unicode Standard §2.11 (Combining Marks) | العلامة تُطبَّق على القاعدة السابقة؛ والخط يرسمها بموضعها. | علامة بلا قاعدة قبلها عيب نصّ، لا عيب عرض. |
| OpenType `GPOS` (mark-to-base / mark-to-mark) | الخط يضع العلامة عند القاعدة بإزاحة (XPlacement/Anchor)، وقد يكون تقدّمها صفرًا. | مواضع العلامات بيانات خط، لا محارف مستقلة في التدفّق. |
| Adobe Acrobat JavaScript API — `getPageNthWord` / `getPageNumWords` | تقسيم الكلمات من Acrobat نفسه؛ المرجع لا يحدّد خوارزميته. | الحكم النهائي على نسخ/بحث Acrobat؛ لا يُقلَّد بغيره. |
| `scripts/acrobat_gate.py` (هذا المستودع) | البوابة تقيس `getPageNthWord` مباشرة: العدد/الصفحة، الكلمات المقلوبة، تكرار الجمل، والـ26 كلمة الموصولة. | أي إصلاح يُقاس بها قبل/بعد؛ والزلّة المقيسة سابقًا: Acrobat يدمج كلمتين بمسافة («منخمسين»)، وكسر الكلمة عيب مستقل. |

## 2. وقائع المستودع المقيسة (سياق P2-6)

- **P0 (2026-12-11):** Acrobat قرأ ص2 وص10 من الدليل مضاعفتين/مقلوبتين (341 بديل `ActualText` × 365 `Tj`)
  بينما القراء الخمسة سليمون؛ أُصلح بـ`Span` خارجي/داخلي — PR #75.
- **C1 (2026-12-10):** 26 كلمة كان يفصلها `U+2060`؛ أُزيل المسار وأُضيف جليف مكرر للكيرن.
- **P2-5/P1-6 (2026-12-11):** مسافة كسر السطر — لا علاقة لها بمسافة *داخل* الكلمة.
- **عيّنات الشكوى:** التقرير ص11 «تغيّر» (المصدر: `<span>صفر بكسل تغيّر</span>` في غلاف التقرير)،
  وآيات سورة الضحى في قسم «إصلاح ٣ — التشكيل»: «وَٱلَّيْلِ إِذَا سَجَىٰ» · «مَا وَدَّعَكَ رَبُّكَ وَمَا قَلَىٰ» ·
  «وَلَلْءَاخِرَةُ خَيْرٌۭ لَّكَ مِنَ ٱلْأُولَىٰ» · «وَلَسَوْفَ يُعْطِيكَ رَبُّكَ فَتَرْضَىٰ».

## 3. الأسئلة التي يجيبها القياس (قبل أي إصلاح)

1. هل القراء الستة يقرؤون الكلمات الخمس (تنخفض/هيئة/التدرّج/برمجيات/المجرّبة) صحيحة الآن؟ — **قيس مبدئي: نعم، الستة تُقرأ موصولة** (P2-6 القديم تغيّر حاله؛ يبقى Acrobat).
2. ماذا يقرأ Acrobat في التقرير عند «تغيّر» والآيات؟ (تفريغ `--dump` لكل صفحة.)
3. أين موضع الشدة في التدفّق: هل العلامة تُرسم بتقدّم صفر ومصفوفة قاعدة، أم لها `Tm`/تقدّم مستقل؟ وهل بين
   القاعدة والعلامة فراغ أفقي (يقرؤه Acrobat حدًّا)؟
4. هل الفرق في ToUnicode أم في المواضع أم في ActualText؟ — يُفصل بثلاث مقارنات: `ToUnicode` لرموز
   الكلمة، مواضع الرموز (x/y/adv)، و`ActualText` للـSpan المالك.

## 4. الحدود

- Acrobat على ماك المالك فقط؛ لا CI.
- `getPageNthWord` ليس Read Out Loud؛ الاستماع (Falcon) بند مستقل (المرحلة 3).
- لا يُعاد قياس ما قيس: كلمات P2-6 الخمس موصولة في الستة منذ C1/P2-5 — العيب الباقي Acrobat.

## 5. ملحق بعد القياس (2026-12-11) — ما أضافه قياس (د2) من مصادر

| المصدر | ما يثبته |
| :-- | :-- |
| PDFium [593748671](https://issues.chromium.org/issues/593748671) | تكرار `/ActualText` وعكسه في السطر المختلط — العيب المنسوب إلى المحرك، ويظهر في (د2) نصًّا مقلوبًا ومكررًا. |
| PDFium [582704055](https://issues.chromium.org/issues/582704055) | `/ActualText` عند بداية مقطع RTL — يُعكس مع السطر بعد الاستبدال. |
| Microsoft، [Azure AI voices in Arabic — improved pronunciation](https://techcommunity.microsoft.com/blog/azure-ai-foundry-blog/azure-ai-voices-in-arabic-improved-pronunciation/4360306) · [ReadSpeaker، Arabic TTS](https://readspeaker.com/blog/arabic-text-to-speech) | محركات النطق العربية تضيف التشكيل بنفسها (نموذج تشكيل خاص)، فالضرر المسموع المتوقع من تقطيع الكلمة لا من موضع الحركة — ولهذا يحكمه الاستماع (R2) لا `getPageNthWord`. |
| Abuali وKurdy (2022)، *Full Diacritization of the Arabic Text to Improve Screen Readers for the Visually Impaired*، Advances in Human-Computer Interaction | التشكيل الكامل يحسّن قراءة الشاشة للعربية — يبرّر أن العيب ذو أثر، لا أنه يظهر في Read Out Loud نفسه. |
