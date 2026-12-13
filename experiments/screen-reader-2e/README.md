# Stage 2e probes (2026-12-10)

Each script re-derives one number that STAGE2-ROLES.md publishes. Run them from the repository root with
the project venv and `env -u PYTHONPATH` (Python 3.14 on PYTHONPATH breaks numpy):

| Script | What it measures | Number it produced |
| :-- | :-- | :-- |
| `annot-dedup-probe.py` | PyMuPDF `save(garbage=3)` vs `garbage=2` on two pages with two identical links | garbage=3 → 2 objects shared between pages; garbage=2 → 4 objects, 0 shared. Chrome's raw file has 0 annots, so the sharing is ours. |
| `actualtext_multiset.py` | matches every non-contiguous at-read block to a DOM window by character multiset (letters, digits and marks only); run it on the 2d build | 54 non-contiguous · 52 unique · 1 ambiguous · 1 none. The producer wraps the 52 + the ambiguous one (cursor decides) = 53 of 54, plus the 12 round-trip and 14 control-only blocks = 79. |
| `classify_actualtext.py` | classifies the final 79 wrapped blocks (non-contiguous / round-trip / control-only) | 61 non-contiguous (8 also round-trip) · 4 round-trip-only · 14 control-only. |
| `probe_annot_identity.py` | lists annotation objects by page reference, `/P` and `/StructParent` | 2d: 43 distinct / 67 references / 2 shared / 40 without `/P`; 2e: 67 / 67 / 0 / 0. |
| `header_edges.py` | re-derives the page-edge rule that both the header producer and the gate's furniture detector use | all 10 header MCIDs are in the first-three/last-two text MCIDs of their page. |
| `span_parents.py` | lists every `/Span` with `/ActualText` and its immediate parent role | 79: 68 under a semantic role, 7 under a roleless container inside a semantic element, 4 under their `/P` fallback. |
| `compare_readers.py` | freezes the 6383d62 producer decoder and compares it with `page_text.read_pages` | 17 differing MCIDs, the gap the shared reader closed. |
| `draw_order_diff.py` | the draw-order pair sets of the 2d build (`/tmp/sr-2d/guide-v2-ar.partial.pdf`) and the 2e build | text/all = 61/82 → 51/82; the all-MCID pair set is identical; the 10 removed text pairs are exactly the running-header MCIDs. |

`actualtext_multiset.py` and `draw_order_diff.py` need the 2d build beside them; build it with:

```bash
git worktree add --detach /tmp/sr-2d c0f48f3
ln -s "$PWD/.venv" /tmp/sr-2d/.venv
cd /tmp/sr-2d && CHROME_PATH="$CHROME_PATH" env -u PYTHONPATH .venv/bin/python build.py guide-v2.html guide-v2-ar.pdf
```

The build fails its gate by design (stage-1 `no-ctrl-in-word` / `page-words`); the `.partial.pdf` is the
measured artifact.
