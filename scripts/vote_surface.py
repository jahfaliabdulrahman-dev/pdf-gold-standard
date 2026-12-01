#!/usr/bin/env python3
"""Who reaches the retired majority rule — ONE predicate, shared by the guards that ask.

Why this module exists: there were two answers. `test_segment_order.py` walked the imports of `scripts/` after
PR-12 replaced a text scan (the scan missed `pr9_house_drops`, which reaches the vote through
`pr8_measure.measure` and never spells its name), while `pr8_verify.py` still ran `git grep retired_segment_order`
over the two packages. Two definitions of the same question, one of them the very string scan the other replaced —
and a caller that reaches the rule by a NAME (`from pr8_measure import measure`) is invisible to a grep.

The predicate: a file reaches the vote when it imports `retired_segment_order` or the NAME `majority_rule`,
transitively over the imports that resolve inside the scanned directories. Tests are not producers and are
skipped: they inherit their subject's surface, and counting them would make the declared set depend on how many
test files happen to import a producer.

Not modelled (declared): a dynamic import (`importlib.import_module("pr8_" + "measure")`), a subprocess call to a
script by path, and a module reached through `conformance.*` from `scripts/` (the resolution is per-directory set).
None exists in this repository today; a grep for `import_module` under `scripts/` returns nothing.
"""
import ast
import os

SEEDS = ("retired_segment_order", "majority_rule")


def _imports(path: str) -> set[str]:
    """Every module and imported name a file names — `ast`, because a text scan cannot see `import pr8_measure`."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
            names |= {alias.name for alias in node.names}
    return names


def _resolve(root: str, name: str, dirs: tuple[str, ...]) -> str | None:
    """The file a bare import name resolves to inside the scanned directories (or a package under the root)."""
    for candidate in (os.path.join(root, f"{name}.py"),
                      os.path.join(root, name, "__init__.py"),
                      *(os.path.join(root, d, f"{name}.py") for d in dirs),
                      *(os.path.join(root, d, name, "__init__.py") for d in dirs)):
        if os.path.exists(candidate):
            return os.path.normpath(candidate)
    return None


def vote_surface(root: str, dirs: tuple[str, ...] = ("scripts",)) -> list[str]:
    """The files under `dirs` that reach the retired rule, transitively — sorted, repo-relative."""
    root = os.path.abspath(root)
    files: dict[str, set[str]] = {}
    for directory in dirs:
        base = os.path.join(root, directory)
        for folder, _subdirs, names in os.walk(base):
            for name in names:
                if not name.endswith(".py") or name.startswith("test_"):
                    continue
                path = os.path.normpath(os.path.join(folder, name))
                files[path] = _imports(path)
    edges = {path: {r for imp in imports if (r := _resolve(root, imp, dirs))} for path, imports in files.items()}
    reach = {path for path, imports in files.items() if any(seed in imports for seed in SEEDS)}
    grew = True
    while grew:
        grew = False
        for path, targets in edges.items():
            if path not in reach and targets & reach:
                reach.add(path)
                grew = True
    return sorted(os.path.relpath(p, root).replace(os.sep, "/") for p in reach)
