# مراجعة P-1 المستقلة — F1…F14

**النطاق:** `0408092` (P-1 الأول) → `d63f197` (الحالة النهائية) على `feat/screen-reader-layers`.
**المقعد:** وكيل مستقل للقراءة فقط، 80 استدعاءً، 482 ثانية. **الحكم:** `APPROVE WITH FIXES`، ثم أُغلقت الملاحظة الوحيدة الباقية بتضييق الصياغة. **لا finding مفتوح.**

## ما أُغلق

| # | الحكم السابق | الإصلاح في `3a863ce`/`7d3a630` | الدليل |
| :-- | :-- | :-- | :-- |
| F1 (P1) | اختبار القاعدة غير موصول بـCI؛ `test_ci_wiring` 79/80 | `test_reversed_merge.py` و`test_postprocess_reversed.py` في `.github/workflows/build-pdf.yml:324-325` | `test_ci_wiring.py`: **81/81** (`evidence/ci-wiring.txt`) |
| F2 (P2) | اختبار لا يحرس MCID/الأساس | `can_merge()` مفصولة، وخمس حالات مباشرة (MCID، أساس، `Tj`، مشغّل آمن) | `test_reversed_merge.py`: **15/15** (`evidence/test-reversed-merge.txt`) |
| F3 (P2) | وثيقة الوحدة تنسب الاستدعاء إلى `fix_text_layer` | الوثيقة تقول `postprocess.merge_reversed_regions`، والوحدة تُقرأ من `postprocess.py:904` | قراءة الكود |
| F4 (P2) | التقرير يمنح نفسه سلطة إعادة التثبيت | في الجولة الأولى بقيت الأساسات كما هي؛ ثم **قرار المالك** في مراجعة 2026-12-12 ثبّتها على P-1 (`2540/1759`، `order_moved 16/15`) | `docs/layers/acrobat-baseline*.json`؛ `acrobat_gate` PASS |
| F5 (P2) | الضابط `--report` مبتذل | `--verify` هو الدليل: **123/142/142** حدًّا، **0 مختلف**؛ `--report 0` مسمّى «نقطة ثبات فقط» | `evidence/verify-marker-edit.txt`، R8 |
| F6 (P2) | فرع `/Contents` مصفوفة غير مختبر ويخالف التجربة | `postprocess.merge_reversed_regions` يتخطى المصفوفة بالاسم؛ الاختبار يؤكد عدم مساسها | `test_postprocess_reversed.py` 4/4 |
| F7 (P2) | لا اختبار لموضع الاستدعاء | `apply_merges()` يشغّل `postprocess.apply()` نفسه (مع تعطيل مراحل 5 غير ذات الصلة)؛ حذف موضع الاستدعاء يفشل الفحص | mutation في `7d3a630`؛ `PASS postprocess.apply() itself merges the page` |
| F8 (P3) | حذف المقاطع على الثقة | `merge_page` يؤكد أن كل مقطع يُرمَّز إلى `EMC` أو `ReversedChars/BMC` فقط | `scripts/reversed_merge.py`، فحص الترميز |
| F9/F9-R (P3) | تخطيات صامتة/غير معلنة؛ ثم ادعاء «غير معدودة» غير دقيق للمصفوفة و`BI` | R8 يعلن `BI`، المصفوفة، `BDC`، بلا MCID، غير مغلقة؛ والصياغة النهائية تقول إن `--report` **ليس جردًا**: المصفوفة قد تُعدّ، و`BI` تُجهض، والباقي يُقرأ كصفحة بلا كتل | `CONTRACT.md` R8، `REPORT.md` §4 |
| F10 (P3) | نسبة قاعدة MCID/الأساس إلى ISO | R8 يفصل: ISO يعرّف `/ReversedChars` وترتيب السلاسل؛ MCID/الأساس/`SAFE_BETWEEN` قيود سلوك Acrobat المقاسة | `CONTRACT.md:330` |
| F11 (P3) | لا قيد x | معلن: الدمج على `dy` فقط، فجوة العمودين `مجهول` | R8، `REPORT.md` §4 |
| F12 (P3) | جدول Acrobat بلا وسم | عمود «الوسم» في جدول §3 | `REPORT.md` §3 |
| F13 (P3) | اعتماد على ملف خارج المستودع | `0492f37` على #77 يحمل `diff_words.py` و`REPORT.md`؛ أمر `--verify` مسبوق بمسار #77 | `git -C pdf-gold-standard-l2 show 0492f37 --stat` |
| F14 (P3) | بصمات `screen_reader` الأساسية غير مضمّنة | `screen-reader-{guide,report,print}-base.json` في `evidence/` | `evidence/screen-reader-*-base.json` |

## F7-H (معلوماتي)

ادعاء `3a863ce` أن F7 مُغلق كان سابقًا لأوانه: الاختبار كان يستدعي `merge_reversed_regions` مباشرة. `7d3a630` أضاف `apply_merges()` وأثبت الـmutation أنه يفشل عند حذف موضع الاستدعاء. `d63f197` توثيقي بعده، فلا يتغيّر السلوك.

## ما لم يُثبت

- **Acrobat:** لم يُقَد في مقعد التحقق؛ أرقام 2542/2540 و1760/1759 و19/16 و17/15 مقروءة من الأدلة الملتزمة، لا معاد قياسها. البوابة على الأساس المثبّت **FAIL بقصد** (تحسّن)، والمقترح في `evidence/proposed/` **بانتظار المالك**.
- **R2:** استماع المالك على بناء P-1 لم يُجرَ؛ شرط قبل أي دمج.
- **pdf.js:** سجل الأدلة الملتزم يظهره مفقودًا (`no-ctrl` أحمر)؛ إعادة تشغيل محلية بـ6.5.438 تُمرّر الصف وتطابق الباقي، لكن الأحمر الملتزم بيئي.
- **CI الكامل:** لم يُشغَّل؛ شُغّل `test_ci_wiring` والاختبارات المطلوبة محليًا.
- **الفاتورة:** `test_invoice_layer_seal` و`layer_sha 5fce361e…` لم يُعاد تشغيلهما في المقعد (Chrome غير مضبوط)؛ سُجّلا في P-1 سابقًا.
- **إعادة التثبيت:** قرار المالك، لا المراجع (R5/R7).

## الحكم النهائي

`APPROVE WITH FIXES` من المقعد المستقل **للجولة الأولى**. **المراجعة الثانية (Claude، `6ac9bd7..cc55760`) رفضت الجولة** بسبب CI أحمر: طفرة `split_text_objects` هربت بعد تغيير عدد الكتل، و`layer-identical` لم يُعد تثبيته، وتقرير «CI لم يُشغَّل/parity PASS» كان غير صحيح. الإصلاحات ونتائجها في `REPAIR.md`؛ **لا دمج:** القرار للمالك بعد استماعه (R7).
