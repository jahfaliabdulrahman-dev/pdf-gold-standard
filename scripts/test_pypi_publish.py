#!/usr/bin/env python3
"""PyPI publication guard: the manual-only workflow contract and the read-only release verifier.

The workflow file is pinned and checked statically (manual dispatch only, id-token only in publish,
environment pypi, no secrets, publish needs verify, action pinned to a 40-hex SHA). The verifier
`scripts/pypi_verify.py` runs against a fake `gh` and a fake `twine`: a failing case for every check,
the happy path, and a source mutation proving that deleting each check is detected.
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import ci_test_list  # noqa: E402
import test_release_checker as T  # noqa: E402

WORKFLOW = os.path.join(REPO, ".github", "workflows", "publish-pypi.yml")
SCRIPT = os.path.join(REPO, "scripts", "pypi_verify.py")
TAG = "checker-v0.1.0"
VERSION = "0.1.0"
WHEEL = "arabic_pdf_check-0.1.0-py3-none-any.whl"
GH_REPO = "jahfaliabdulrahman-dev/pdf-gold-standard"
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_wheel(metadata_name: str = "arabic-pdf-check", metadata_version: str = VERSION) -> bytes:
    buf = io.BytesIO()
    dist_info = f"arabic_pdf_check-{VERSION}.dist-info"
    metadata = (f"Metadata-Version: 2.1\nName: {metadata_name}\n"
                f"Version: {metadata_version}\n").encode("utf-8")
    wheel_meta = ("Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n"
                  "Tag: py3-none-any\n").encode("utf-8")
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"{dist_info}/METADATA", metadata)
        zf.writestr(f"{dist_info}/WHEEL", wheel_meta)
        zf.writestr("arabic_pdf_check/__init__.py", "")
    return buf.getvalue()


GOOD_WHEEL = make_wheel()


def asset(name: str, data: bytes, *, state: str = "uploaded", digest_present: bool = True,
          digest: str | None = None) -> dict:
    entry = {"name": name, "state": state,
             "content_b64": base64.b64encode(data).decode("ascii")}
    if digest_present:
        entry["digest"] = digest if digest is not None else "sha256:" + sha256_bytes(data)
    return entry


def good_state(*, tag: str = TAG, wheel_name: str = WHEEL, wheel_bytes: bytes = GOOD_WHEEL,
               asset_state: str = "uploaded", digest_present: bool = True,
               digest: str | None = None, extra_assets: list | None = None,
               draft: bool = False, prerelease: bool = False, exists: bool = True) -> dict:
    assets = [asset(wheel_name, wheel_bytes, state=asset_state,
                    digest_present=digest_present, digest=digest)]
    assets.extend(extra_assets or [])
    releases = [] if not exists else [{
        "tag_name": tag, "draft": draft, "prerelease": prerelease, "assets": assets,
    }]
    return {"releases": releases, "latest": {"tag_name": "v3.2.1"},
            "fail_first": {}, "counters": {}, "log": [], "twine_calls": []}


FAKE_TWINE = r'''#!/usr/bin/env python3
import json, os, sys

STATE = os.environ["FAKE_GH_STATE"]
with open(STATE, encoding="utf-8") as fh:
    st = json.load(fh)
st.setdefault("twine_calls", []).append(sys.argv[1:])
with open(STATE, "w", encoding="utf-8") as fh:
    json.dump(st, fh)
if st.get("twine_fail"):
    sys.stderr.write("twine: check failed: long_description\n")
    sys.exit(1)
sys.exit(0)
'''


def run_verify(state: dict, *, tag: str = TAG, mutated: str | None = None) -> tuple[int, str, str, dict, str]:
    tmp = tempfile.mkdtemp(prefix="pypi-verify-")
    try:
        fakebin = os.path.join(tmp, "fakebin")
        os.makedirs(fakebin)
        for name, body in (("gh", T.FAKE_GH), ("twine", FAKE_TWINE)):
            path = os.path.join(fakebin, name)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        state_path = os.path.join(tmp, "fake-state.json")
        with open(state_path, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        script = SCRIPT
        if mutated is not None:
            script = os.path.join(tmp, "pypi_verify_mutated.py")
            with open(script, "w", encoding="utf-8") as fh:
                fh.write(mutated)
        out_dir = os.path.join(tmp, "dist")
        env = dict(os.environ)
        env["PATH"] = fakebin + os.pathsep + env.get("PATH", "")
        env["FAKE_GH_STATE"] = state_path
        env["PYTHONPATH"] = HERE
        env["TAG"] = tag
        env["GH_REPO"] = GH_REPO
        env["GH_TOKEN"] = "fake-token"
        env["WHEEL_DIR"] = out_dir
        proc = subprocess.run([sys.executable, script], cwd=tmp, env=env, capture_output=True, text=True,
                              timeout=60)
        with open(state_path, encoding="utf-8") as fh:
            final_state = json.load(fh)
        out_files = {}
        if os.path.isdir(out_dir):
            for name in sorted(os.listdir(out_dir)):
                with open(os.path.join(out_dir, name), "rb") as fh:
                    out_files[name] = base64.b64encode(fh.read()).decode("ascii")
        final_state["out_files"] = out_files
        return proc.returncode, proc.stdout, proc.stderr, final_state, out_dir
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def writes(state: dict) -> list[list[str]]:
    return [e["args"] for e in state.get("log", [])
            if e["args"][:2] in (["release", "create"], ["release", "edit"], ["release", "upload"])]


def mutate_script(old: str, new: str) -> str:
    text = open(SCRIPT, encoding="utf-8").read()
    mutated = text.replace(old, new)
    assert mutated != text, f"mutation target not found: {old!r}"
    return mutated


def workflow_problems(text: str) -> list[str]:
    out: list[str] = []

    # on: workflow_dispatch only, with a required string input `tag`
    on_lines: list[str] = []
    in_on = False
    for line in text.splitlines():
        if line.startswith("on:"):
            in_on = True
            if line.strip() != "on:":
                out.append("on: must be a block with workflow_dispatch only")
            continue
        if in_on:
            if line and not line[0].isspace():
                break
            on_lines.append(line)
    on_text = "\n".join(on_lines)
    triggers = [m.group(1) for line in on_lines
                if (m := re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line))]
    if triggers != ["workflow_dispatch"]:
        out.append(f"publish-pypi triggers must be workflow_dispatch only, got {triggers!r}")
    if not ("workflow_dispatch:" in on_text and re.search(r"^\s+inputs:\s*$", on_text, re.M)
            and re.search(r"^\s+tag:\s*$", on_text, re.M)
            and re.search(r"^\s+required:\s*true\s*$", on_text, re.M)
            and re.search(r"^\s+type:\s*string\s*$", on_text, re.M)):
        out.append("workflow_dispatch input tag is missing or not required string")

    top = text.split("\njobs:\n", 1)[0]
    if not re.search(r"^permissions:\s*\{\s*\}\s*$", top, re.M):
        out.append("top-level permissions must be {} (no implicit write)")

    jobs_text = text.split("\njobs:\n", 1)[1] if "\njobs:\n" in text else text
    jobs = re.findall(r"^  ([A-Za-z0-9_-]+):\s*$", jobs_text, re.M)
    if jobs != ["verify", "publish"]:
        out.append(f"jobs must be exactly verify and publish, got {jobs!r}")
    verify = "\n".join(ci_test_list.job_block(text, "verify"))
    publish = "\n".join(ci_test_list.job_block(text, "publish"))
    if not verify.strip():
        out.append("verify job is missing")
    if not publish.strip():
        out.append("publish job is missing")

    if len(re.findall(r"^\s+id-token:\s*write\s*$", text, re.M)) != 1:
        out.append("id-token: write must appear only once, in publish")
    if not re.search(r"^    permissions:\s*\n      contents:\s*read\s*$", verify, re.M) \
            or re.search(r"^\s+id-token:", verify, re.M):
        out.append("verify must have permissions contents: read only, no id-token")
    if not re.search(r"^    permissions:\s*\n      id-token:\s*write\s*$", publish, re.M) \
            or re.search(r"^\s+contents:", publish, re.M):
        out.append("publish must have permissions id-token: write only (no contents)")
    if not re.search(r"^    environment:\s*pypi\s*$", publish, re.M):
        out.append("publish must set environment: pypi")
    if "secrets." in text:
        out.append("workflow must not reference secrets.")
    if re.search(r"^\s+password\s*:", text, re.M):
        out.append("workflow must not set a password input")

    m = re.search(r"^    needs:\s*(.+?)\s*$", publish, re.M)
    needs = []
    if m:
        raw = m.group(1).strip()
        if raw.startswith("[") and raw.endswith("]"):
            needs = [x.strip().strip("'\"") for x in raw[1:-1].split(",") if x.strip()]
        else:
            needs = [x.strip().strip("'\"") for x in raw.split(",") if x.strip()]
    if needs != ["verify"]:
        out.append(f"publish must need verify, got {needs!r}")

    if "python3 scripts/pypi_verify.py" not in verify:
        out.append("verify does not run python3 scripts/pypi_verify.py")
    if "TAG: ${{ inputs.tag }}" not in verify:
        out.append("verify does not pass TAG via env from inputs.tag")
    step = re.search(r"- name: Verify the published release asset.*?\n(.*?)(?=\n      - |\Z)", verify, re.S)
    if not step:
        out.append("verify release-asset step is missing")
    else:
        segment = step.group(1)
        run_part = segment.split("run:", 1)[1] if "run:" in segment else ""
        if "${{" in run_part:
            out.append("verify run body interpolates ${{ }} instead of passing TAG via env")
        if "TAG: ${{ inputs.tag }}" not in segment:
            out.append("verify step does not pass TAG: ${{ inputs.tag }} through env")
    if "name: pypi-wheel" not in verify or "path: dist/*.whl" not in verify:
        out.append("verify does not upload the pypi-wheel artifact from dist/*.whl")
    if "name: pypi-wheel" not in publish or "path: dist" not in publish:
        out.append("publish does not download the pypi-wheel artifact to dist")

    action_lines = [line for line in publish.splitlines() if "pypa/gh-action-pypi-publish@" in line]
    if len(action_lines) != 1:
        out.append("publish must use the official pypa/gh-action-pypi-publish action exactly once")
    elif not re.search(r"uses:\s*pypa/gh-action-pypi-publish@[0-9a-f]{40}\s+#\s*v\d+\.\d+\.\d+",
                       action_lines[0]):
        out.append("pypa action must be pinned to a 40-hex commit SHA with its version in a comment")
    if "packages-dir: dist" not in publish:
        out.append("pypa action must upload packages-dir: dist")
    for line in text.splitlines():
        if "uses:" in line and not re.search(r"@[0-9a-f]{40}(?:\s+#.*)?\s*$", line.strip()):
            out.append(f"every uses: action must be pinned to a 40-hex SHA: {line.strip()!r}")
    return out


def workflow_mutation(old: str, new: str, expected: str) -> tuple[str, bool, list[str]]:
    text = open(WORKFLOW, encoding="utf-8").read()
    mutated = text.replace(old, new, 1)
    assert mutated != text, f"workflow mutation target not found: {old!r}"
    problems = workflow_problems(mutated)
    return mutated, any(expected in p for p in problems), problems


def verdict(rc: int, err: str, expected: str) -> bool:
    return rc != 0 and expected in err


def main() -> int:
    text = open(WORKFLOW, encoding="utf-8").read()
    problems = workflow_problems(text)
    check("workflow satisfies the PyPI publication contract", not problems, "; ".join(problems))

    # --- workflow contract mutations: deleting each rule must fail the contract ------------------
    # 1. manual dispatch only
    _, ok, _ = workflow_mutation(
        "on:\n  workflow_dispatch:",
        "on:\n  push:\n    branches: [main]\n  workflow_dispatch:", "workflow_dispatch only")
    check("workflow mutation (push trigger added): contract fails", ok)
    # 2. id-token only in publish
    _, ok, _ = workflow_mutation(
        "    permissions:\n      contents: read\n",
        "    permissions:\n      contents: read\n      id-token: write\n", "verify must have permissions")
    check("workflow mutation (id-token moved to verify): contract fails", ok)
    _, ok, _ = workflow_mutation("      id-token: write\n", "", "id-token")
    check("workflow mutation (id-token removed from publish): contract fails", ok)
    # 3. environment pypi
    _, ok, _ = workflow_mutation("    environment: pypi\n", "", "environment: pypi")
    check("workflow mutation (environment removed): contract fails", ok)
    # 4. no secrets.
    _, ok, _ = workflow_mutation(
        "          packages-dir: dist\n",
        "          packages-dir: dist\n          password: ${{ secrets.PYPI_TOKEN }}\n", "secrets.")
    check("workflow mutation (secrets./password added): contract fails", ok)
    # 5. publish needs verify
    _, ok, _ = workflow_mutation("    needs: verify\n", "", "must need verify")
    check("workflow mutation (needs removed): contract fails", ok)
    # 6. official action pinned to a 40-hex SHA with version comment
    sha = re.search(r"pypa/gh-action-pypi-publish@([0-9a-f]{40})", text).group(1)
    _, ok, _ = workflow_mutation(
        f"pypa/gh-action-pypi-publish@{sha} # v1.14.3",
        "pypa/gh-action-pypi-publish@v1.14.3", "40-hex")
    check("workflow mutation (action tag instead of SHA): contract fails", ok)
    _, ok, _ = workflow_mutation(
        f"pypa/gh-action-pypi-publish@{sha} # v1.14.3",
        f"pypa/gh-action-pypi-publish@{sha}", "version in a comment")
    check("workflow mutation (version comment removed): contract fails", ok)
    # tag through env, not interpolated in run
    _, ok, _ = workflow_mutation(
        "          python3 scripts/pypi_verify.py",
        "          python3 scripts/pypi_verify.py --tag ${{ inputs.tag }}", "interpolates")
    check("workflow mutation (inputs.tag interpolated in run): contract fails", ok)

    # --- verifier: happy path -------------------------------------------------------------------
    rc, out, err, state, out_dir = run_verify(good_state())
    saved = {name: base64.b64decode(data) for name, data in state.get("out_files", {}).items()}
    twine_calls = state.get("twine_calls", [])
    check("happy path: published release verifies and keeps the wheel in WHEEL_DIR",
          rc == 0 and "is published and verified for PyPI" in out and list(saved) == [WHEEL]
          and saved[WHEEL] == GOOD_WHEEL
          and sha256_bytes(saved[WHEEL]) == sha256_bytes(GOOD_WHEEL)
          and not writes(state),
          f"rc={rc} saved={list(saved)} err={err[-300:]}")
    check("happy path: twine check --strict is invoked on the downloaded wheel",
          len(twine_calls) == 1 and twine_calls[0][:2] == ["check", "--strict"]
          and os.path.basename(twine_calls[0][2]) == WHEEL,
          f"twine_calls={twine_calls!r}")

    # --- item 1: tag exactly checker-vX.Y.Z ------------------------------------------------------
    bad_tag = "checker-v0.1.0rc1"
    bad_wheel = "arabic_pdf_check-0.1.0rc1-py3-none-any.whl"
    bad_version_wheel = make_wheel(metadata_version="0.1.0rc1")
    rc, out, err, state, _ = run_verify(
        good_state(tag=bad_tag, wheel_name=bad_wheel, wheel_bytes=bad_version_wheel), tag=bad_tag)
    check("item 1: tag not checker-vX.Y.Z fails named",
          verdict(rc, err, "is not exactly checker-vX.Y.Z") and not writes(state),
          f"rc={rc} err={err[-200:]}")
    mutated = mutate_script(r'TAG_RE = re.compile(r"^checker-v(\d+\.\d+\.\d+)$")',
                            r'TAG_RE = re.compile(r"^checker-v(.+)$")')
    rc, out, err, state, _ = run_verify(
        good_state(tag=bad_tag, wheel_name=bad_wheel, wheel_bytes=bad_version_wheel), tag=bad_tag,
        mutated=mutated)
    check("item 1 mutation (exact tag check removed): bad tag now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")

    # --- item 2: release exists, published, not draft, not prerelease ---------------------------
    rc, out, err, state, _ = run_verify(good_state(exists=False))
    check("item 2: missing release fails named",
          verdict(rc, err, "does not exist") and not writes(state), f"rc={rc} err={err[-200:]}")
    rc, out, err, state, _ = run_verify(good_state(draft=True))
    check("item 2: draft release fails named",
          verdict(rc, err, "is a draft, not published") and not writes(state),
          f"rc={rc} err={err[-200:]}")
    mutated = mutate_script('if release.get("draft"):', "if False:")
    rc, out, err, state, _ = run_verify(good_state(draft=True), mutated=mutated)
    check("item 2 mutation (draft check removed): draft now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")
    rc, out, err, state, _ = run_verify(good_state(prerelease=True))
    check("item 2: prerelease fails named",
          verdict(rc, err, "is a prerelease, not a final release") and not writes(state),
          f"rc={rc} err={err[-200:]}")
    mutated = mutate_script('if release.get("prerelease"):', "if False:")
    rc, out, err, state, _ = run_verify(good_state(prerelease=True), mutated=mutated)
    check("item 2 mutation (prerelease check removed): prerelease now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")

    # --- item 3: exactly one uploaded wheel with the expected name ------------------------------
    rc, out, err, state, _ = run_verify(good_state(
        wheel_name="arabic_pdf_check-0.1.0-py3-none-any.tar.gz"))
    check("item 3: wrong asset name fails named",
          verdict(rc, err, "expected only") and not writes(state), f"rc={rc} err={err[-200:]}")
    extra = asset("notes.txt", b"extra")
    rc, out, err, state, _ = run_verify(good_state(extra_assets=[extra]))
    check("item 3: extra release file fails named",
          verdict(rc, err, "expected only") and not writes(state), f"rc={rc} err={err[-200:]}")
    mutated = mutate_script('    RC._check_single_wheel(release, wheel_name, "published")\n', "")
    rc, out, err, state, _ = run_verify(good_state(extra_assets=[extra]), mutated=mutated)
    check("item 3 mutation (single-wheel check removed): extra file now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")
    rc, out, err, state, _ = run_verify(good_state(asset_state="pending"))
    check("item 3: asset state other than uploaded fails named",
          verdict(rc, err, "not 'uploaded'") and not writes(state), f"rc={rc} err={err[-200:]}")
    rc, out, err, state, _ = run_verify(good_state(asset_state="pending"), mutated=mutated)
    check("item 3 mutation (uploaded state check removed): pending state now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")

    # --- item 4: declared digest present and equal to downloaded bytes ---------------------------
    rc, out, err, state, _ = run_verify(good_state(digest_present=False))
    check("item 4: missing GitHub digest fails named (never skipped)",
          verdict(rc, err, "has no digest") and not writes(state), f"rc={rc} err={err[-200:]}")
    mutated = mutate_script("    if not raw:\n", "    if False:\n")
    rc, out, err, state, _ = run_verify(good_state(digest_present=False), mutated=mutated)
    check("item 4 mutation (missing-digest check removed): named failure disappears",
          rc != 0 and "has no digest" not in err, f"rc={rc} err={err[-200:]}")
    rc, out, err, state, _ = run_verify(good_state(digest="md5:abc"))
    check("item 4: malformed digest fails named",
          verdict(rc, err, "is not sha256:<64 lowercase hex>") and not writes(state),
          f"rc={rc} err={err[-200:]}")
    wrong = "sha256:" + "0" * 64
    rc, out, err, state, _ = run_verify(good_state(digest=wrong))
    check("item 4: declared digest mismatch with downloaded bytes fails named",
          verdict(rc, err, "differs from the build digest") and not writes(state),
          f"rc={rc} err={err[-200:]}")
    mutated = mutate_script(
        "    wheel_path = RC.verify_asset_digest(tag, wheel_name, expected_digest, dest_dir=out_dir)\n",
        "    wheel_path = RC.download_release_asset(tag, wheel_name, out_dir)\n")
    rc, out, err, state, _ = run_verify(good_state(digest=wrong), mutated=mutated)
    check("item 4 mutation (digest comparison removed): wrong digest now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")

    # --- item 5: METADATA Name and Version match the project and tag ----------------------------
    bad_name_wheel = make_wheel(metadata_name="not-arabic-pdf-check")
    rc, out, err, state, _ = run_verify(good_state(wheel_bytes=bad_name_wheel))
    check("item 5: METADATA Name mismatch fails named",
          verdict(rc, err, "METADATA Name is") and not writes(state), f"rc={rc} err={err[-200:]}")
    mutated = mutate_script("    if name != PROJECT_NAME:\n", "    if False:\n")
    rc, out, err, state, _ = run_verify(good_state(wheel_bytes=bad_name_wheel), mutated=mutated)
    check("item 5 mutation (Name check removed): wrong Name now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")
    bad_version = make_wheel(metadata_version="9.9.9")
    rc, out, err, state, _ = run_verify(good_state(wheel_bytes=bad_version))
    check("item 5: METADATA Version mismatch fails named",
          verdict(rc, err, "METADATA Version is") and not writes(state), f"rc={rc} err={err[-200:]}")
    mutated = mutate_script("    if got_version != version:\n", "    if False:\n")
    rc, out, err, state, _ = run_verify(good_state(wheel_bytes=bad_version), mutated=mutated)
    check("item 5 mutation (Version check removed): wrong Version now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")

    # --- item 6: twine check --strict ------------------------------------------------------------
    twine_fail_state = good_state()
    twine_fail_state["twine_fail"] = True
    rc, out, err, state, _ = run_verify(twine_fail_state)
    check("item 6: twine check --strict failure fails named",
          verdict(rc, err, "twine check --strict failed") and not writes(state),
          f"rc={rc} err={err[-200:]}")
    mutated = mutate_script("    run_twine_check(wheel_path)\n", "")
    rc, out, err, state, _ = run_verify(twine_fail_state, mutated=mutated)
    check("item 6 mutation (twine call removed): failing wheel now passes", rc == 0,
          f"rc={rc} err={err[-200:]}")

    print()
    if FAILS:
        print(f"PYPI PUBLISH GUARD FAILED — {len(FAILS)} failing check(s): {', '.join(FAILS)}")
        return 1
    print("PYPI PUBLISH GUARD PASSED — workflow contract, six verifier checks, mutations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
