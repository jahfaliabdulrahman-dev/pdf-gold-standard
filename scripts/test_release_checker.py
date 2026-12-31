#!/usr/bin/env python3
"""The checker release job: static workflow contract AND the real validation/publish script with a fake gh.

The release job is the one place a wrong tag, a stale link or a mismatched digest would ship a checker wheel
without anyone seeing it on a pull request. This check reads `.github/workflows/build-pdf.yml`, asserts the
contract of `build-checker-wheel`, `checker-wheel` and `release-checker`, then runs `scripts/release_checker.py`
against temporary git repositories with a fake `gh` that records every invocation and simulates the state
machine (no release / draft / published, server errors, retries, releases/latest failures).
"""
import base64
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import ci_test_list  # noqa: E402

WORKFLOW = os.path.join(REPO, ".github", "workflows", "build-pdf.yml")
SCRIPT = os.path.join(REPO, "scripts", "release_checker.py")
TAG = "checker-v0.1.0"
WHEEL = "arabic_pdf_check-0.1.0-py3-none-any.whl"
GH_REPO = "jahfaliabdulrahman-dev/pdf-gold-standard"
RELEASE_URL = f"https://github.com/{GH_REPO}/releases/download/{TAG}/{WHEEL}"
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def block(text: str, job: str) -> str:
    return "\n".join(ci_test_list.job_block(text, job))


def workflow_problems(text: str) -> list[str]:
    out = []
    # 1. Both tag families trigger CI.
    on_block = text.split("\njobs:\n", 1)[0]
    tags_line = next((l.strip() for l in on_block.splitlines() if l.strip().startswith("tags:")), "")
    if "'v*'" not in tags_line or "'checker-v*'" not in tags_line:
        out.append(f"on.push.tags does not carry both 'v*' and 'checker-v*': {tags_line!r}")

    wheel_build = block(text, "build-checker-wheel")
    if not wheel_build.strip():
        out.append("build-checker-wheel job is missing")
    else:
        for needle, why in (("fetch-depth: 0", "build-checker-wheel does not fetch the full history"),
                            ("SOURCE_DATE_EPOCH", "build-checker-wheel does not set SOURCE_DATE_EPOCH"),
                            ("git log -1 --format=%ct", "SOURCE_DATE_EPOCH is not taken from the commit time"),
                            ("sha256=$SHA", "build-checker-wheel does not output the wheel sha256"),
                            ("name: checker-wheel-dist", "build-checker-wheel does not upload checker-wheel-dist")):
            if needle not in wheel_build:
                out.append(why)
        if "outputs:" not in wheel_build or "steps.build.outputs.sha256" not in wheel_build:
            out.append("build-checker-wheel does not declare the sha256 job output from its build step")

    wheel_job = block(text, "checker-wheel")
    if not wheel_job.strip():
        out.append("checker-wheel job is missing")
    else:
        needs_line = next((l.strip() for l in wheel_job.splitlines() if l.strip().startswith("needs:")), "")
        if "build-checker-wheel" not in needs_line:
            out.append("checker-wheel does not need build-checker-wheel")
        if "pip wheel ." in wheel_job:
            out.append("checker-wheel builds a second wheel instead of downloading the one built")
        if "name: checker-wheel-dist" not in wheel_job:
            out.append("checker-wheel does not download checker-wheel-dist")
        if "needs.build-checker-wheel.outputs.sha256" not in wheel_job:
            out.append("checker-wheel does not compare its wheel against the build digest")
        for needle, why in (("verify_standalone_wheel.py", "checker-wheel lost its standalone check"),
                            ("--require-readers", "checker-wheel lost its required-readers check"),
                            ("--forbid-readers", "checker-wheel lost its forbidden-readers check")):
            if needle not in wheel_job:
                out.append(why)

    rc = block(text, "release-checker")
    if not rc.strip():
        out.append("release-checker job is missing")
    else:
        needs_line = next((l.strip() for l in rc.splitlines() if l.strip().startswith("needs:")), "")
        if "build" not in needs_line or "build-checker-wheel" not in needs_line:
            out.append("release-checker must need [build, build-checker-wheel]")
        if_line = next((l.strip() for l in rc.splitlines() if l.strip().startswith("if:")), "")
        expected_if = ("if: startsWith(github.ref, 'refs/tags/checker-v') && "
                       "needs.build.result == 'success'")
        if if_line != expected_if:
            out.append(f"release-checker if condition is {if_line!r}, expected {expected_if!r}")
        if not re.search(r"^\s+permissions:\s*$\n\s+contents:\s*write\s*$", rc, re.M):
            out.append("release-checker must have contents: write")
        if "fetch-depth: 0" not in rc:
            out.append("release-checker checkout does not fetch full history (fetch-depth: 0 is needed "
                       "for origin/main ancestry)")
        if "name: checker-wheel-dist" not in rc:
            out.append("release-checker does not download checker-wheel-dist")
        for needle, why in (("TAG: ${{ github.ref_name }}", "release-checker does not pass TAG via env"),
                            ("GH_REPO: ${{ github.repository }}", "release-checker does not pass GH_REPO"),
                            ("GH_TOKEN: ${{ github.token }}", "release-checker does not pass GH_TOKEN"),
                            ("WHEEL_SHA256: ${{ needs.build-checker-wheel.outputs.sha256 }}",
                             "release-checker does not pass the build digest via env"),
                            ("python3 scripts/release_checker.py", "release-checker does not run the script")):
            if needle not in rc:
                out.append(why)
        # The tag must reach the script via env, never interpolated into its command.
        m = re.search(r"- name: Validate the release inputs.*?\n(.*?)(?=\n\s+- |\Z)", rc, re.S)
        if not m:
            out.append("release-checker validation step is missing")
        else:
            segment = m.group(1)
            run_part = segment.split("run:", 1)[1] if "run:" in segment else ""
            if "${{" in run_part:
                out.append("release-checker run body interpolates ${{ }} instead of passing env")

    # Only the two release jobs may write.
    jobs = re.findall(r"^  ([A-Za-z0-9_-]+):\s*$", text, re.M)
    writers = []
    for job in jobs:
        jb = block(text, job)
        if re.search(r"^\s+permissions:\s*$\n(?:\s+.*\n)*?\s+contents:\s*write\s*$", jb, re.M):
            writers.append(job)
    if sorted(writers) != ["release", "release-checker"]:
        out.append(f"jobs with contents: write must be exactly release and release-checker, got {writers}")
    top = text.split("\njobs:\n", 1)[0]
    if not re.search(r"^permissions:\s*$\n\s+contents:\s*read\s*$", top, re.M):
        out.append("workflow top-level permissions must stay contents: read")

    build = block(text, "build")
    if "build-checker-wheel" not in next((l for l in build.splitlines() if "needs:" in l), "") \
            and not re.search(r"^\s+- build-checker-wheel\s*$", build, re.M):
        out.append("build job does not need build-checker-wheel")
    if '"build-checker-wheel=$BUILD_CHECKER_WHEEL_RESULT"' not in build:
        out.append("build job verification loop does not include build-checker-wheel")

    release_job = block(text, "release")
    v_if = next((l.strip() for l in release_job.splitlines() if l.strip().startswith("if:")), "")
    if v_if != "if: startsWith(github.ref, 'refs/tags/v') && needs.build.result == 'success'":
        out.append(f"release job if condition changed: {v_if!r}")
    return out


FAKE_GH = r'''#!/usr/bin/env python3
import base64, json, os, sys

STATE = os.environ["FAKE_GH_STATE"]


def load():
    with open(STATE, encoding="utf-8") as fh:
        return json.load(fh)


def save(st):
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(st, fh)


def fail(msg):
    sys.stderr.write(msg + "\n")
    sys.exit(1)


def bump(st, op):
    st.setdefault("counters", {})
    st["counters"][op] = st["counters"].get(op, 0) + 1
    return st["counters"][op] <= int(st.get("fail_first", {}).get(op, 0))


def find_release(st, tag):
    rels = [r for r in st.get("releases", []) if r.get("tag_name") == tag]
    if len(rels) != 1:
        return None
    return rels[0]


argv = sys.argv[1:]
st = load()
st.setdefault("log", []).append({"args": argv})
save(st)

if argv[:1] == ["api"] and len(argv) >= 2:
    arg = argv[-1]
    if arg.endswith("/releases/latest"):
        latest = st.get("latest", {"tag_name": "v3.2.1"})
        if isinstance(latest, dict) and "mode" in latest:
            mode = latest["mode"]
            if mode == "404":
                fail("HTTP 404: Not Found")
            if mode == "500":
                fail("HTTP 500: Internal Server Error")
            if mode == "empty":
                sys.exit(0)
        print(json.dumps(latest))
        sys.exit(0)
    if "/releases?per_page=100" in arg:
        if bump(st, "releases"):
            save(st)
            fail("HTTP 500: Internal Server Error")
        save(st)
        print(json.dumps(st.get("releases", [])))
        sys.exit(0)
    fail("fake gh: unknown api argument " + arg)

if argv[:2] == ["release", "create"]:
    if len(argv) < 4:
        fail("fake gh: release create needs TAG WHEEL")
    tag, wheel = argv[2], argv[3]
    if bump(st, "create"):
        save(st)
        fail("HTTP 500: Internal Server Error")
    if any(r.get("tag_name") == tag for r in st.get("releases", [])):
        save(st)
        fail("HTTP 422: Validation Failed (already_exists)")
    data = ""
    if os.path.isfile(wheel):
        data = base64.b64encode(open(wheel, "rb").read()).decode()
    st.setdefault("releases", []).append({
        "tag_name": tag, "draft": True, "prerelease": False,
        "assets": [{"name": os.path.basename(wheel), "state": "uploaded", "content_b64": data}]})
    if "--latest=false" not in argv:
        st["latest"] = {"tag_name": tag}
    save(st)
    sys.exit(0)

if argv[:2] == ["release", "upload"]:
    if len(argv) < 4:
        fail("fake gh: release upload needs TAG WHEEL")
    tag, wheel = argv[2], argv[3]
    if bump(st, "upload"):
        save(st)
        fail("HTTP 500: Internal Server Error")
    rel = find_release(st, tag)
    if rel is None:
        save(st)
        fail("HTTP 404: Not Found")
    data = base64.b64encode(open(wheel, "rb").read()).decode()
    name = os.path.basename(wheel)
    rel["assets"] = [a for a in rel.get("assets", []) if a.get("name") != name]
    rel["assets"].append({"name": name, "state": "uploaded", "content_b64": data})
    save(st)
    sys.exit(0)

if argv[:2] == ["release", "edit"]:
    if len(argv) < 3:
        fail("fake gh: release edit needs TAG")
    tag = argv[2]
    if bump(st, "edit"):
        save(st)
        fail("HTTP 500: Internal Server Error")
    rel = find_release(st, tag)
    if rel is None:
        save(st)
        fail("HTTP 404: Not Found")
    if "--draft=false" in argv and not st.get("edit_noop"):
        rel["draft"] = False
    if "--prerelease=false" in argv:
        rel["prerelease"] = False
    if "--latest=false" not in argv:
        st["latest"] = {"tag_name": tag}
    save(st)
    sys.exit(0)

if argv[:2] == ["release", "download"]:
    if len(argv) < 3:
        fail("fake gh: release download needs TAG")
    tag = argv[2]
    pattern = argv[argv.index("--pattern") + 1] if "--pattern" in argv else None
    dest = argv[argv.index("--dir") + 1] if "--dir" in argv else "."
    if bump(st, "download"):
        save(st)
        fail("HTTP 500: Internal Server Error")
    rel = find_release(st, tag)
    if rel is None:
        save(st)
        fail("HTTP 404: Not Found")
    asset = next((a for a in rel.get("assets", []) if a.get("name") == pattern), None)
    if asset is None:
        save(st)
        fail("HTTP 404: asset not found")
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, asset["name"]), "wb") as fh:
        fh.write(base64.b64decode(asset.get("content_b64", "")))
    save(st)
    sys.exit(0)

fail("fake gh: unknown command: " + " ".join(argv))
'''


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo: str, *args: str):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)


def make_repo(tmp: str, *, tag: str = TAG, wheel_name: str | None = None,
              wheel_bytes: bytes = b"wheel-bytes-0123456789", create_notes: bool = True,
              notes_text: str | None = None, readme_extra: str = "", outside_main: bool = False,
              link_tag: str | None = None, link_wheel: str | None = None) -> tuple[str, str]:
    """A temporary git repository with the release inputs; returns (repo_dir, wheel_sha256)."""
    repo = os.path.join(tmp, "repo")
    wheel_name = wheel_name or f"arabic_pdf_check-{tag[len('checker-v'):]}-py3-none-any.whl"
    link_tag = link_tag or tag
    link_wheel = link_wheel or wheel_name
    os.makedirs(os.path.join(repo, "wheel"))
    os.makedirs(os.path.join(repo, "docs", "releases"))
    os.makedirs(os.path.join(repo, "arabic_pdf_check"))
    with open(os.path.join(repo, "wheel", wheel_name), "wb") as fh:
        fh.write(wheel_bytes)
    with open(os.path.join(repo, "arabic_pdf_check", "README.md"), "w", encoding="utf-8") as fh:
        fh.write("# checker\n\n```bash\npython -m pip install "
                 f"https://github.com/{GH_REPO}/releases/download/{link_tag}/{link_wheel}\n```\n"
                 + readme_extra)
    if create_notes:
        body = notes_text if notes_text is not None else (
            f"# {tag}\n\n```bash\npython -m pip install "
            f"https://github.com/{GH_REPO}/releases/download/{link_tag}/{link_wheel}\n```\n")
        with open(os.path.join(repo, "docs", "releases", f"{tag}.md"), "w", encoding="utf-8") as fh:
            fh.write(body)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "release inputs")
    if outside_main:
        git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        with open(os.path.join(repo, "extra.txt"), "w", encoding="utf-8") as fh:
            fh.write("a commit outside main\n")
        git(repo, "add", "-A")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "outside main")
    git(repo, "tag", tag)
    if not outside_main:
        git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo, sha256_bytes(wheel_bytes)


def run_checker(repo: str, state: dict, *, wheel_sha: str | None = None,
                script: str = SCRIPT, env_extra: dict | None = None):
    tmp = os.path.dirname(repo)
    state_path = os.path.join(tmp, "fake-gh-state.json")
    with open(state_path, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    fakebin = os.path.join(tmp, "fakebin")
    os.makedirs(fakebin, exist_ok=True)
    gh_path = os.path.join(fakebin, "gh")
    with open(gh_path, "w", encoding="utf-8") as fh:
        fh.write(FAKE_GH)
    os.chmod(gh_path, os.stat(gh_path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    env = dict(os.environ)
    env["PATH"] = fakebin + os.pathsep + env.get("PATH", "")
    env["FAKE_GH_STATE"] = state_path
    env["TAG"] = TAG
    env["GH_REPO"] = GH_REPO
    env["GH_TOKEN"] = "fake-token"
    env["WHEEL_DIR"] = "wheel"
    if wheel_sha is None:
        wheel = os.path.join(repo, "wheel", WHEEL)
        env["WHEEL_SHA256"] = sha256_bytes(open(wheel, "rb").read()) if os.path.isfile(wheel) \
            else "0" * 64
    else:
        env["WHEEL_SHA256"] = wheel_sha
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run([sys.executable, script], cwd=repo, env=env, capture_output=True, text=True,
                          timeout=60)
    with open(state_path, encoding="utf-8") as fh:
        final_state = json.load(fh)
    return proc.returncode, proc.stdout, proc.stderr, final_state


def good_state() -> dict:
    return {
        "releases": [],
        "latest": {"tag_name": "v3.2.1"},
        "fail_first": {},
        "counters": {},
        "log": [],
    }


def release_tag(state: dict, tag: str = TAG) -> dict | None:
    rels = [r for r in state.get("releases", []) if r.get("tag_name") == tag]
    return rels[0] if len(rels) == 1 else None


def publication_invariant_problems(state: dict) -> list[str]:
    probs = []
    log = [e["args"] for e in state.get("log", [])]
    saw_state = saw_latest = False
    for args in log:
        if args[:2] == ["release", "create"]:
            for flag in ("--draft", "--verify-tag", "--latest=false", "--notes-file"):
                if flag not in args:
                    probs.append(f"release create lacks {flag}")
        elif args[:2] == ["release", "edit"]:
            for flag in ("--draft=false", "--latest=false", "--prerelease=false", "--notes-file"):
                if flag not in args:
                    probs.append(f"release edit lacks {flag}")
        elif args[:2] == ["release", "upload"]:
            if "--clobber" not in args:
                probs.append("release upload lacks --clobber")
        elif args[:1] == ["api"]:
            if args[-1] == f"repos/{GH_REPO}/releases/latest":
                saw_latest = True
            if args[-1].endswith("/releases?per_page=100"):
                saw_state = True
    if not saw_state:
        probs.append("releases were not read through gh api --paginate")
    if not saw_latest:
        probs.append("releases/latest was not read")
    return probs


def run_case(initial_state: dict, *, script_mutation=None, **repo_kwargs):
    tmp = tempfile.mkdtemp(prefix="release-checker-")
    try:
        repo, digest = make_repo(tmp, **repo_kwargs)
        script = SCRIPT
        if script_mutation is not None:
            text = open(SCRIPT, encoding="utf-8").read()
            mutated = script_mutation(text)
            assert mutated != text, "script mutation changed nothing"
            script = os.path.join(tmp, "release_checker_mutated.py")
            with open(script, "w", encoding="utf-8") as fh:
                fh.write(mutated)
        rc, out, err, state = run_checker(repo, initial_state, wheel_sha=digest, script=script)
        return rc, out, err, state
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    text = open(WORKFLOW, encoding="utf-8").read()
    problems = workflow_problems(text)
    check("workflow satisfies the checker release contract", not problems, "; ".join(problems))

    # --- static workflow mutations -------------------------------------------------------------
    rc_block = block(text, "release-checker")
    no_depth = rc_block.replace("fetch-depth: 0", "fetch-depth: 1", 1)
    mutated = text.replace(rc_block, no_depth, 1)
    check("control applies: fetch-depth 0 removed from release-checker",
          mutated != text)
    check("control bites: fetch-depth 0 removed from release-checker",
          any("fetch-depth: 0" in p for p in workflow_problems(mutated)),
          str(workflow_problems(mutated)[:3]))

    # --- runtime: no release -> create draft, upload, verify, publish, latest --------------------
    rc, out, err, state = run_case(good_state())
    rel = release_tag(state)
    check("no release: creates and publishes the release",
          rc == 0 and rel is not None and rel.get("draft") is False, f"rc={rc} err={err[-300:]}")
    check("no release: single wheel asset with the build bytes",
          rel is not None and [a["name"] for a in rel.get("assets", [])] == [WHEEL]
          and base64.b64decode(rel["assets"][0]["content_b64"]) == b"wheel-bytes-0123456789",
          str(rel))
    probs = publication_invariant_problems(state)
    check("no release: create/edit carry --draft/--verify-tag/--latest=false/--notes-file",
          not probs, "; ".join(probs))
    log = [e["args"] for e in state.get("log", [])]
    check("no release: uploaded with --clobber on the draft only",
          any(a[:2] == ["release", "upload"] and "--clobber" in a for a in log))
    check("no release: releases/latest is read and succeeded", rc == 0)

    # --- published release, same wheel and digest: success with no change ------------------------
    good_published = {
        "releases": [{"tag_name": TAG, "draft": False, "prerelease": False,
                      "assets": [{"name": WHEEL, "state": "uploaded",
                                  "content_b64": base64.b64encode(b"wheel-bytes-0123456789").decode()}]}],
        "latest": {"tag_name": "v3.2.1"}, "fail_first": {}, "counters": {}, "log": []}
    rc, out, err, state = run_case(good_published)
    mutations = [e["args"] for e in state.get("log", [])
                 if e["args"][:2] in (["release", "create"], ["release", "upload"], ["release", "edit"])]
    check("published same digest: succeeds without any change",
          rc == 0 and not mutations and publication_invariant_problems(state) == [],
          f"rc={rc} mutations={mutations} err={err[-200:]}")

    # --- draft with the correct file but never published ----------------------------------------
    draft_ok = {
        "releases": [{"tag_name": TAG, "draft": True, "prerelease": False,
                      "assets": [{"name": WHEEL, "state": "uploaded",
                                  "content_b64": base64.b64encode(b"wheel-bytes-0123456789").decode()}]}],
        "latest": {"tag_name": "v3.2.1"}, "fail_first": {}, "counters": {}, "log": [],
        "edit_noop": True}
    rc, out, err, state = run_case(draft_ok)
    check("draft not published: fails named, stays a draft",
          rc != 0 and "still a draft" in err and release_tag(state)["draft"] is True,
          f"rc={rc} err={err[-200:]}")

    # --- draft with another file: fail named and do not delete ----------------------------------
    draft_extra = {
        "releases": [{"tag_name": TAG, "draft": True, "prerelease": False,
                      "assets": [{"name": WHEEL, "state": "uploaded", "content_b64": ""},
                                 {"name": "other.txt", "state": "uploaded", "content_b64": ""}]}],
        "latest": {"tag_name": "v3.2.1"}, "fail_first": {}, "counters": {}, "log": []}
    rc, out, err, state = run_case(draft_extra)
    log = [e["args"] for e in state.get("log", [])]
    check("draft with another file: fails named and does not delete",
          rc != 0 and "another file" in err and "other.txt" in str(state)
          and not any(a[:2] in (["release", "upload"], ["release", "edit"]) for a in log),
          f"rc={rc} err={err[-200:]} log={log}")

    # --- two releases for the same tag -----------------------------------------------------------
    two = {
        "releases": [{"tag_name": TAG, "draft": False, "assets": []},
                     {"tag_name": TAG, "draft": False, "assets": []}],
        "latest": {"tag_name": "v3.2.1"}, "fail_first": {}, "counters": {}, "log": []}
    rc, out, err, state = run_case(two)
    check("two releases for the tag: fails named before any change",
          rc != 0 and "more than one release" in err
          and not any(e["args"][:2] in (["release", "create"], ["release", "upload"], ["release", "edit"])
                      for e in state.get("log", [])), f"rc={rc} err={err[-200:]}")

    # --- server error reading state, then a published release -----------------------------------
    transient = json.loads(json.dumps(good_published))
    transient["fail_first"] = {"releases": 1}
    rc, out, err, state = run_case(transient)
    reads = [e["args"] for e in state.get("log", []) if e["args"][:1] == ["api"]
             and e["args"][-1].endswith("/releases?per_page=100")]
    check("server error on state read then published release: retries and succeeds",
          rc == 0 and len(reads) >= 2 and len(state.get("releases", [])) == 1,
          f"rc={rc} reads={len(reads)} err={err[-200:]}")

    # --- releases/latest 404 and server error: fail after three attempts -------------------------
    for mode in ("404", "500", "empty"):
        st = json.loads(json.dumps(good_published))
        st["latest"] = {"mode": mode}
        rc, out, err, state = run_case(st)
        latest_calls = [e for e in state.get("log", []) if e["args"][:1] == ["api"]
                        and e["args"][-1].endswith("/releases/latest")]
        check(f"releases/latest {mode}: fails named after three attempts",
              rc != 0 and "releases/latest" in err and len(latest_calls) == 3,
              f"rc={rc} calls={len(latest_calls)} err={err[-200:]}")

    # --- upload fails once, succeeds on next attempt --------------------------------------------
    draft_empty = {"releases": [{"tag_name": TAG, "draft": True, "prerelease": False, "assets": []}],
                   "latest": {"tag_name": "v3.2.1"}, "fail_first": {"upload": 1}, "counters": {}, "log": []}
    rc, out, err, state = run_case(draft_empty)
    uploads = [e for e in state.get("log", []) if e["args"][:2] == ["release", "upload"]]
    rel = release_tag(state)
    check("upload fails once then succeeds on the next attempt",
          rc == 0 and len(uploads) == 2 and rel is not None and rel.get("draft") is False,
          f"rc={rc} uploads={len(uploads)} err={err[-200:]}")

    # --- validation failures: fail named before any gh call -------------------------------------
    validation_cases = [
        ("tag differs from the wheel name", dict(wheel_name="arabic_pdf_check-0.1.1-py3-none-any.whl"),
         "must contain only"),
        ("tag on a commit outside main", dict(outside_main=True), "not on origin/main"),
        ("notes missing", dict(create_notes=False), "notes file"),
        ("notes empty", dict(notes_text="   \n"), "is empty"),
        ("second link with another version",
         dict(readme_extra="\nhttps://github.com/x/y/releases/download/checker-v0.0.9/"
                           "arabic_pdf_check-0.0.9-py3-none-any.whl\n"), "does not carry"),
        ("notes link carries another tag", dict(link_tag="checker-v0.0.9",
                                                 link_wheel="arabic_pdf_check-0.0.9-py3-none-any.whl"),
         "does not carry"),
    ]
    for name, kwargs, reason in validation_cases:
        rc, out, err, state = run_case(good_state(), **kwargs)
        check(f"validation: {name} fails named with no gh call",
              rc != 0 and reason in err and not state.get("log"), f"rc={rc} err={err[-250:]}")

    tmp = tempfile.mkdtemp(prefix="release-checker-digest-")
    try:
        repo, digest = make_repo(tmp)
        rc, out, err, state = run_checker(repo, good_state(), wheel_sha="0" * 64)
        check("validation: wheel digest differs from build digest fails named",
              rc != 0 and "does not match the build digest" in err and not state.get("log"),
              f"rc={rc} err={err[-250:]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # --- script mutations: removing a rule must make this test's own invariant fail --------------
    def no_latest_create(t: str) -> str:
        return t.replace('"--draft", "--verify-tag",\n                    "--latest=false"',
                         '"--draft", "--verify-tag"')

    # The literal in the script may sit on one line; support both spellings of the line break.
    def drop_create_latest(t: str) -> str:
        return t.replace('"--draft", "--verify-tag", "--latest=false"', '"--draft", "--verify-tag"') \
                .replace('"--draft", "--verify-tag",\n                    "--latest=false"',
                         '"--draft", "--verify-tag"')

    def drop_edit_latest(t: str) -> str:
        return t.replace('"--draft=false", "--latest=false", "--prerelease=false"',
                         '"--draft=false", "--prerelease=false"')

    def drop_latest_check(t: str) -> str:
        return t.replace('            verify_latest(ctx["gh_repo"])', "            pass")

    for name, mut, expect in (
            ("removed --latest=false from release create", drop_create_latest, "release create lacks --latest=false"),
            ("removed --latest=false from release edit", drop_edit_latest, "release edit lacks --latest=false"),
            ("removed releases/latest check", drop_latest_check, "releases/latest was not read")):
        tmp = tempfile.mkdtemp(prefix="release-checker-mut-")
        try:
            repo, digest = make_repo(tmp)
            text = open(SCRIPT, encoding="utf-8").read()
            mutated = mut(text)
            check(f"control applies: {name}", mutated != text)
            path = os.path.join(tmp, "release_checker_mutated.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(mutated)
            rc, out, err, state = run_checker(repo, good_state(), wheel_sha=digest, script=path)
            probs = publication_invariant_problems(state)
            check(f"control bites: {name}", any(expect in p for p in probs), str(probs[:4]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    print()
    if FAILS:
        print(f"RELEASE CHECKER FAILED — {FAILS}")
        return 1
    print("RELEASE CHECKER PASSED — one wheel, validated tag, draft-first publish, retries, releases/latest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
