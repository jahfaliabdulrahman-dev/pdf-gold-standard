"""Explain the join-word count mismatches: source vs Acrobat occurrences with context."""
import os
import sys

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "scripts"))

import acrobat_gate as ag

pdf = sys.argv[1]
dom, dom_words = ag.source_dom()
pages = ag.acrobat_pages(pdf)
for target in ["البصرية", "الضريبية", "الهوية", "خمسين", "والهوية"]:
    key = ag.word_only(target)
    src = [i for i, w in enumerate(dom_words) if ag.word_only(w) == key]
    acro = [(p, i, w) for p, words in enumerate(pages, 1) for i, w in enumerate(words) if ag.word_only(w) == key]
    print(f"== {target}: source={len(src)} acrobat={len(acro)}")
    for i in src[:6]:
        print("   src:", " ".join(dom_words[max(0, i - 3):i + 4]))
    for p, i, w in acro[:6]:
        print(f"   acro p{p}:", " ".join(pages[p - 1][max(0, i - 3):i + 4]))
