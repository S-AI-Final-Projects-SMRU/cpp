#!/usr/bin/env python3
"""R20-T001 check: canonical-case decisions for largest-series-product.

Builds a temporary copy of the exercise with the maintained reference
substituted for the learner stub, runs every enabled test, and checks the
tests.toml rationales. The working tree is never modified; only evidence
files in work/R20-T001/ are written.

Exit status is non-zero if any assertion fails.
"""

import json
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises" / "practice" / "largest-series-product"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
BASE_REF = "main"

SELECTED = {
    "5d81aaf7-4f67-4125-bf33-11493cc7eab7": "rejects_span_longer_than_string_length",
    "06bc8b90-0c51-4c54-ac22-3ec3893a079e": None,
    "3ec0d92e-f2e2-4090-a380-70afee02f4c0": None,
}
NAMED_CASES = [
    "finds_the_largest_product_if_span_equals_length",
    "can_find_the_largest_product_of_2_with_numbers_in_order",
    "can_find_the_largest_product_of_2",
]
RATIONALE_WORDS = ("test", "language limitation", "track choice", "superseded")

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


def toml_counts(text):
    data = tomllib.loads(text)
    included = sorted(k for k, v in data.items() if v.get("include", True))
    excluded = sorted(k for k, v in data.items() if not v.get("include", True))
    return data, included, excluded


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    tests = [EXERCISE / p for p in files["test"]]
    examples = [EXERCISE / p for p in files["example"]]
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)),
        "solution": files["solution"],
        "test": files["test"],
        "example": files["example"],
        "base_ref": BASE_REF,
    }
    results["tools"] = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cmake": first_line(["cmake", "--version"]),
        "cxx": first_line(["c++", "--version"]),
        "git": first_line(["git", "--version"]),
    }

    # --- tests.toml: parse before (base ref) and after (working tree) ---
    toml_rel = (META / "tests.toml").relative_to(ROOT).as_posix()
    rc, before_text, _ = run(["git", "show", f"{BASE_REF}:{toml_rel}"], cwd=ROOT)
    check("git show base tests.toml exit code", 0, rc)
    _, inc_before, exc_before = toml_counts(before_text)
    after, inc_after, exc_after = toml_counts((META / "tests.toml").read_text())
    results["counts"] = {
        "before": {"total": len(inc_before) + len(exc_before),
                   "included": len(inc_before), "excluded": len(exc_before)},
        "after": {"total": len(inc_after) + len(exc_after),
                  "included": len(inc_after), "excluded": len(exc_after)},
    }
    print("counts:", json.dumps(results["counts"]))
    check("canonical entries", 18, len(after))
    check("excluded entries", 5, len(exc_after))
    check("include values unchanged vs base", (inc_before, exc_before), (inc_after, exc_after))

    # --- rationale per selected UUID ---
    test_src = "\n".join(t.read_text() for t in tests)
    tagged = dict(
        (uuid, name)
        for name, uuid in re.findall(r'TEST_CASE\(\s*"([^"]+)",\s*"\[([0-9a-f-]+)\]"', test_src)
    )
    for uuid, replacement_test in SELECTED.items():
        entry = after.get(uuid, {})
        comment = entry.get("comment", "")
        check(f"{uuid} still excluded", False, entry.get("include", True))
        check(f"{uuid} rationale present", True, bool(comment.strip()))
        check(f"{uuid} rationale names test or limitation", True,
              any(w in comment.lower() for w in RATIONALE_WORDS))
        check(f"{uuid} has no generated test", False, uuid in tagged)
        if replacement_test:
            repl = [k for k, v in after.items() if v.get("reimplements") == uuid]
            check(f"{uuid} replacement case exists", 1, len(repl))
            if repl:
                check(f"{uuid} replacement test name", replacement_test, tagged.get(repl[0]))
                check(f"{uuid} rationale cites replacement", True,
                      repl[0][:8] in comment and replacement_test in comment)

    # every included UUID has exactly one generated test and vice versa
    check("included UUIDs == tagged test UUIDs", inc_after, sorted(tagged))

    # --- learner stub still unsolved and unchanged ---
    rels = [p.relative_to(ROOT).as_posix() for p in solution]
    rc, _, _ = run(["git", "diff", "--quiet", BASE_REF, "--", *rels], cwd=ROOT)
    check("learner stub unchanged vs base", 0, rc)
    stub = "\n".join(p.read_text() for p in solution)
    check("learner stub still unsolved", False, "largest_product" in stub)

    # --- build and run the reference in a temporary copy ---
    with tempfile.TemporaryDirectory(prefix="r20-t001-") as tmp:
        work = Path(tmp) / EXERCISE.name
        shutil.copytree(EXERCISE, work)  # copytree includes dotfiles
        for src, dst in zip(examples, solution):
            shutil.copyfile(src, work / dst.relative_to(EXERCISE))
        check("dotfiles copied", True, (work / ".meta" / "tests.toml").exists())

        rc, out, err = run(["cmake", "-S", ".", "-B", "build",
                            "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
        check("cmake configure exit code", 0, rc)
        if rc != 0:
            print(out, err)
        rc, out, err = run(["cmake", "--build", "build"], cwd=work)
        check("cmake build exit code", 0, rc)
        if rc != 0:
            print(out, err)

        exe = work / "build" / EXERCISE.name
        executed = {}
        if exe.exists():
            rc, out, err = run([str(exe), "-r", "xml"], cwd=work)
            check("test executable exit code", 0, rc)
            (OUT / "catch-report.xml").write_text(out)
            try:
                root = ET.fromstring(out)
                for tc in root.iter("TestCase"):
                    res = tc.find("OverallResult")
                    executed[tc.get("name")] = res is not None and res.get("success") == "true"
            except ET.ParseError as exc:
                check("catch XML parses", "ok", str(exc))
        else:
            check("test executable exists", True, False)

        results["executed"] = executed
        print(f"executed cases: {len(executed)}")
        check("non-zero test run", True, len(executed) > 0)
        check("executed count == included count", len(inc_after), len(executed))
        check("all executed cases pass", [], sorted(n for n, ok in executed.items() if not ok))
        for name in NAMED_CASES:
            check(f"named case passes: {name}", True, executed.get(name))

    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
