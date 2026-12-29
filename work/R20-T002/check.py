#!/usr/bin/env python3
"""R20-T002 check: leap tests.toml -> leap_test.cpp round trip.

1. Builds a temporary copy of the exercise with the maintained reference
   substituted for the learner stub, runs every enabled test, and checks exit
   codes, test counts and the named cases.
2. Runs tools/course_checks/r20-t002.py (two configlet regenerations compared,
   case-to-canonical mapping) and requires it to pass.
3. Records before/after test counts against a base ref, and checks the learner
   stub is unchanged and unsolved.

Base ref: $R20_BASE_REF if set, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
The working tree is never modified; evidence is written to work/R20-T002/.
Exit status is non-zero if any assertion fails.
"""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises" / "practice" / "leap"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
TOOL = ROOT / "tools" / "course_checks" / "r20-t002.py"
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = [
    "not_divisible_by_4",
    "divisible_by_2_not_divisible_by_4",
    "divisible_by_4_not_divisible_by_100",
]
EXPECTED_TESTS = 9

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


def count_cases(text):
    return {
        "test_cases": len(re.findall(r"\bTEST_CASE\(", text)),
        "uuid_tagged": len(re.findall(r'TEST_CASE\([^)]*"\[[0-9a-f-]{36}\]"', text)),
    }


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    tests = [EXERCISE / p for p in files["test"]]
    examples = [EXERCISE / p for p in files["example"]]
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)),
        "solution": files["solution"], "test": files["test"], "example": files["example"],
    }
    results["tools"] = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cmake": first_line(["cmake", "--version"]),
        "cxx": first_line(["c++", "--version"]),
        "git": first_line(["git", "--version"]),
    }

    base, base_label = resolve_base()
    results["inputs"].update(base_ref=base_label, base_commit=base)
    print(f"base: {base_label} -> {base}")
    if not check("base ref resolved", True, base is not None):
        return finish()

    # --- before/after test counts ---
    test_rel = tests[0].relative_to(ROOT).as_posix()
    rc, before, err = run(["git", "show", f"{base}:{test_rel}"], cwd=ROOT)
    if not check("git show base test file exit code", 0, rc):
        print(err.strip())
        return finish()
    after = tests[0].read_text()
    results["counts"] = {"before": count_cases(before), "after": count_cases(after)}
    print("counts:", json.dumps(results["counts"]))
    check("after: TEST_CASE count", EXPECTED_TESTS, results["counts"]["after"]["test_cases"])
    check("after: every TEST_CASE tagged with a UUID", EXPECTED_TESTS,
          results["counts"]["after"]["uuid_tagged"])

    # --- learner stub unchanged and unsolved ---
    rels = [p.relative_to(ROOT).as_posix() for p in solution]
    rc, _, _ = run(["git", "diff", "--quiet", base, "--", *rels], cwd=ROOT)
    check("learner stub unchanged vs base", 0, rc)
    stub = "\n".join(p.read_text() for p in solution)
    check("learner stub still unsolved", False, "is_leap_year" in stub)

    # --- regeneration round trip (reusable tool) ---
    tool_json = OUT / "regeneration.json"
    rc, out, err = run([sys.executable, str(TOOL), "--json", str(tool_json)], cwd=ROOT)
    (OUT / "regeneration-output.txt").write_text(out + err)
    if not check("tools/course_checks/r20-t002.py exit code", 0, rc):
        print("---- tool stdout ----\n" + out + "---- tool stderr ----\n" + err)
    if tool_json.exists():
        regen = json.loads(tool_json.read_text())
        results["regeneration"] = {
            k: regen.get(k) for k in ("status", "mode", "fallback_reason", "counts", "configlet",
                                      "problem_specifications", "timestamp_lines_normalised")
        }
        check("regeneration: no case dropped", EXPECTED_TESTS,
              (regen.get("counts") or {}).get("test_cases"))

    # --- build and run the reference in a temporary copy ---
    with tempfile.TemporaryDirectory(prefix="r20-t002-") as tmp:
        work = Path(tmp) / EXERCISE.name
        shutil.copytree(EXERCISE, work)  # copytree includes dotfiles
        substituted = []
        for src in examples:
            # Map each example file to the solution file with the same extension.
            dst = next(p for p in solution if p.suffix == src.suffix)
            shutil.copyfile(src, work / dst.relative_to(EXERCISE))
            substituted.append(f"{src.relative_to(EXERCISE)} -> {dst.relative_to(EXERCISE)}")
        results["inputs"]["substituted"] = substituted
        check("dotfiles copied", True, (work / ".meta" / "tests.toml").exists())

        rc, out, err = run(["cmake", "-S", ".", "-B", "build",
                            "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
        if not check("cmake configure exit code", 0, rc):
            print(out, err)
        # The exercise CMakeLists also runs the tests as part of the build.
        rc, out, err = run(["cmake", "--build", "build"], cwd=work)
        if not check("cmake build exit code", 0, rc):
            print(out, err)

        exe = work / "build" / EXERCISE.name
        executed = {}
        if check("test executable exists", True, exe.exists()):
            rc, out, err = run([str(exe), "-r", "xml"], cwd=work)
            check("test executable exit code", 0, rc)
            (OUT / "catch-report.xml").write_text(out.replace(tmp, "<tmp>"))
            try:
                for tc in ET.fromstring(out).iter("TestCase"):
                    res = tc.find("OverallResult")
                    executed[tc.get("name")] = res is not None and res.get("success") == "true"
            except ET.ParseError as exc:
                check("catch XML parses", "ok", str(exc))

    results["executed"] = executed
    print(f"executed cases: {len(executed)}")
    check("non-zero test run", True, len(executed) > 0)
    check("executed count == expected", EXPECTED_TESTS, len(executed))
    check("all executed cases pass", [], sorted(n for n, ok in executed.items() if not ok))
    for name in NAMED_CASES:
        check(f"named case passes: {name}", True, executed.get(name))
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
