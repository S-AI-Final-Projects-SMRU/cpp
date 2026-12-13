#!/usr/bin/env python3
"""R20-T008 check: protein-translation metadata and file roles.

1. Builds the reference in a temporary copy (paths from .meta/config.json, the
   reference substituted by the same renaming rule the root CMakeLists.txt uses)
   with all tests enabled; checks exit codes, test counts and the named cases.
2. Runs tools/course_checks/r20-t008.py on the real exercise: it must pass.
3. Runs it on deliberately invalid fixtures, built in temporary copies; each must
   fail with exactly the intended error code:
     missing-reference : .meta/example.cpp deleted           -> FILE_MISSING (example)
     missing-test      : protein_translation_test.cpp deleted -> FILE_MISSING (test)
     outside-exercise  : example adds ../leap/.meta/example.h -> PATH_PARENT_TRAVERSAL
     symlink-escape    : .meta/example.h is a symlink to leap  -> PATH_OUTSIDE_EXERCISE
4. Checks the learner stub is unchanged and unsolved, config.json is unchanged,
   and the maintenance page names the real paths.

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
The working tree is never modified. Exit status is non-zero on any failure.
"""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises" / "practice" / "protein-translation"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
TOOL = ROOT / "tools" / "course_checks" / "r20-t008.py"
MAINT = ROOT / "docs" / "maintenance" / "protein-translation.md"
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = ["Methionine RNA sequence", "Phenylalanine RNA sequence 1",
               "Phenylalanine RNA sequence 2"]

failures = []
results = {"assertions": []}


def check(name, expected, actual):
    ok = expected == actual
    results["assertions"].append(
        {"name": name, "expected": expected, "actual": actual, "pass": ok}
    )
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: expected={expected!r} actual={actual!r}")
    if not ok:
        failures.append(name)
    return ok


def run(cmd, cwd=None):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def first_line(cmd):
    try:
        return run(cmd)[1].splitlines()[0]
    except (OSError, IndexError):
        return "unavailable"


def resolve_base():
    tried = []
    env = os.environ.get(BASE_ENV, "").strip()
    for cand in [env] if env else BASE_CANDIDATES:
        if cand.startswith("merge-base:"):
            ref = cand.split(":", 1)[1]
            rc, out, _ = run(["git", "merge-base", "HEAD", ref], cwd=ROOT)
            label = f"git merge-base HEAD {ref}"
        else:
            rc, out, _ = run(["git", "rev-parse", "--verify", "--quiet",
                              f"{cand}^{{commit}}"], cwd=ROOT)
            label = cand
        tried.append(label)
        if rc == 0 and out.strip():
            return out.strip(), label
    source = f"${BASE_ENV}" if env else "defaults"
    return None, (f"no base ref found (tried {', '.join(tried)} from {source}); "
                  f"fetch origin/main or set {BASE_ENV}=<ref>")


def run_tool(exercise_dir, label):
    out_json = OUT / f"metadata-{label}.json"
    rc, out, err = run([sys.executable, str(TOOL), str(exercise_dir), "--json", str(out_json)])
    report = json.loads(out_json.read_text())[0] if out_json.exists() else {"errors": []}
    # Keep evidence portable: record paths relative to the fixture root.
    for e in report["errors"]:
        e["detail"] = e["detail"].replace(str(exercise_dir.parent.parent.parent), "<fixture>")
    report["exercise"] = label
    out_json.write_text(json.dumps(report, indent=2) + "\n")
    return rc, report


def make_fixture(tmp, label):
    """A minimal track layout: exercises/practice/{protein-translation,leap}."""
    root = Path(tmp) / label
    ex = root / "exercises" / "practice" / EXERCISE.name
    shutil.copytree(EXERCISE, ex)
    leap_meta = root / "exercises" / "practice" / "leap" / ".meta"
    leap_meta.mkdir(parents=True)
    (leap_meta / "example.h").write_text("#pragma once\n")  # exists, so only the location is wrong
    return ex


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    tests = [EXERCISE / p for p in files["test"]]
    examples = [EXERCISE / p for p in files["example"]]
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)),
        "solution": files["solution"], "test": files["test"], "example": files["example"],
        "editor": files.get("editor", []), "tool": str(TOOL.relative_to(ROOT)),
    }
    results["tools"] = {
        "python": sys.version.split()[0], "platform": platform.platform(),
        "cmake": first_line(["cmake", "--version"]), "cxx": first_line(["c++", "--version"]),
        "git": first_line(["git", "--version"]),
    }
    base, base_label = resolve_base()
    results["inputs"].update(base_ref=base_label, base_commit=base)
    print(f"base: {base_label} -> {base}")
    if not check("base ref resolved", True, base is not None):
        return finish()

    rels = [p.relative_to(ROOT).as_posix() for p in solution]
    rc, _, _ = run(["git", "diff", "--quiet", base, "--", *rels], cwd=ROOT)
    check("learner stub unchanged vs base", 0, rc)
    check("learner stub still unsolved", False,
          "proteins" in "\n".join(p.read_text() for p in solution))
    rc, _, _ = run(["git", "diff", "--quiet", base, "--", str((META / "config.json").relative_to(ROOT))], cwd=ROOT)
    check("config.json unchanged (no mismatch found)", 0, rc)

    # --- the real metadata must pass ---
    rc, report = run_tool(EXERCISE, "real")
    check("real config: checker exit code", 0, rc)
    check("real config: no errors", [], report["errors"])
    check("real config: resolved roles", {
        "solution": ["protein_translation.cpp", "protein_translation.h"],
        "test": ["protein_translation_test.cpp"],
        "example": [".meta/example.cpp", ".meta/example.h"],
    }, report["files"])
    check("real config: declares no editor files", [], files.get("editor", []))

    with tempfile.TemporaryDirectory(prefix="r20-t008-") as tmp:
        # --- invalid fixtures, each must fail for its intended reason ---
        fixtures = {}

        ex = make_fixture(tmp, "missing-reference")
        (ex / ".meta" / "example.cpp").unlink()
        fixtures["missing-reference"] = (ex, [("FILE_MISSING", "example", ".meta/example.cpp")])

        ex = make_fixture(tmp, "missing-test")
        (ex / "protein_translation_test.cpp").unlink()
        fixtures["missing-test"] = (ex, [("FILE_MISSING", "test", "protein_translation_test.cpp")])

        ex = make_fixture(tmp, "outside-exercise")
        cfg = json.loads((ex / ".meta" / "config.json").read_text())
        cfg["files"]["example"].append("../leap/.meta/example.h")  # target exists
        (ex / ".meta" / "config.json").write_text(json.dumps(cfg, indent=2))
        fixtures["outside-exercise"] = (ex, [("PATH_PARENT_TRAVERSAL", "example", "../leap/.meta/example.h")])

        ex = make_fixture(tmp, "symlink-escape")
        (ex / ".meta" / "example.h").unlink()
        (ex / ".meta" / "example.h").symlink_to(Path("..") / ".." / "leap" / ".meta" / "example.h")
        fixtures["symlink-escape"] = (ex, [("PATH_OUTSIDE_EXERCISE", "example", ".meta/example.h")])

        results["fixtures"] = {}
        for label, (ex, expected) in fixtures.items():
            rc, report = run_tool(ex, label)
            got = sorted((e["code"], e["role"], e["path"]) for e in report["errors"])
            check(f"fixture {label}: checker exits 1", 1, rc)
            check(f"fixture {label}: fails for the intended reason", sorted(expected), got)
            results["fixtures"][label] = {"expected": expected, "errors": report["errors"]}

        # --- build and run the reference (same renaming rule as the root CMakeLists) ---
        work = Path(tmp) / "build-copy" / EXERCISE.name
        shutil.copytree(EXERCISE, work)  # copytree includes dotfiles
        for ex_file in examples:
            dst = next(p for p in solution if p.suffix == ex_file.suffix)
            shutil.copyfile(ex_file, work / dst.relative_to(EXERCISE))
        check("dotfiles copied", True, (work / ".meta" / "tests.toml").exists())
        rc, _, _ = run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
        check("cmake configure exit code", 0, rc)
        rc, out, err = run(["cmake", "--build", "build"], cwd=work)
        if not check("cmake build exit code (also runs tests)", 0, rc):
            print(out[-2000:], err[-2000:])
        exe = work / "build" / EXERCISE.name
        executed = {}
        if check("test executable exists", True, exe.exists()):
            rc, out, _ = run([str(exe), "-r", "xml"], cwd=work)
            check("test executable exit code", 0, rc)
            (OUT / "catch-report.xml").write_text(out)
            try:
                for tc in ET.fromstring(out).iter("TestCase"):
                    res = tc.find("OverallResult")
                    executed[tc.get("name")] = res is not None and res.get("success") == "true"
            except ET.ParseError as exc:
                check("catch XML parses", "ok", str(exc))

    import tomllib
    toml = tomllib.loads((META / "tests.toml").read_text())
    included = [u for u, v in toml.items() if v.get("include", True)]
    test_src = tests[0].read_text()
    results["executed"] = executed
    print(f"executed cases: {len(executed)}")
    check("non-zero test run", True, len(executed) > 0)
    check("executed count == TEST_CASEs in test file", test_src.count("TEST_CASE("), len(executed))
    check("executed count == included tests.toml cases", len(included), len(executed))
    check("all executed cases pass", [], sorted(n for n, ok in executed.items() if not ok))
    for name in NAMED_CASES:
        check(f"named case passes: {name}", True, executed.get(name))

    maint = MAINT.read_text() if MAINT.exists() else ""
    check("maintenance page names the real stub, reference and test paths", True, all(
        p in maint for p in ("protein_translation.cpp", "protein_translation.h",
                             "protein_translation_test.cpp", ".meta/example.cpp",
                             ".meta/example.h")))
    check("maintenance page distinguishes generated artifacts", True,
          "Generated" in maint and "build_exercises/" in maint and "tests.toml" in maint)
    check("maintenance page gives the validation command", True,
          "python3 tools/course_checks/r20-t008.py" in maint)
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
