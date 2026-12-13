#!/usr/bin/env python3
"""R20-T007 check: C++-specific hint for nth-prime (integer range from std::sqrt).

* Builds the reference in a temporary copy with all tests enabled and checks
  exit codes, test counts and the named cases (first, second, sixth).
* Checks that the construct the hint explains is really in the reference:
  `static_cast<int>(std::sqrt(n))` as the inclusive upper bound of the probes.
* Extracts both micro-examples (```cpp blocks with main) from
  .docs/hints.md, compiles and runs each, and asserts that the output equals
  (a) the "Expected output" block published right after it and (b) an output
  computed independently in Python.
* Shows the pitfall matters for this exercise: the reference with an exclusive
  bound (start probing at root - 1) fails `sixth` and returns 7.
* The learner stub is unchanged and unsolved; the snippets do not solve the
  exercise.

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
The working tree is never modified. Exit status is non-zero on any failure.
"""

import json
import math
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
EXERCISE = ROOT / "exercises" / "practice" / "nth-prime"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
HINTS = EXERCISE / ".docs" / "hints.md"
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = ["first", "second", "sixth"]
EXPECTED_TESTS = 5
CONSTRUCT = "static_cast<int>(std::sqrt(n))"
PITFALL_MUTATION = (CONSTRUCT + ";", CONSTRUCT + " - 1;")


def expected_example_1():
    lines = []
    for n in (48, 49, 50):
        root = math.isqrt(n)
        lines.append(f"{n}: root={root} probes=" + ",".join(str(p) for p in range(root, 1, -1)))
    return lines


def expected_example_2():
    lines = []
    for n in (4, 6, 9, 49):
        root = math.isqrt(n)
        inc = any(n % p == 0 for p in range(2, root + 1))
        exc = any(n % p == 0 for p in range(2, root))
        lines.append(f"{n}: p <= root finds a divisor: {str(inc).lower()}, "
                     f"p < root finds a divisor: {str(exc).lower()}")
    return lines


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


def run(cmd, cwd=None, stdin=None):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, input=stdin)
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


def micro_examples(md):
    """Pairs of (cpp program, published expected output) in document order."""
    blocks = re.findall(r"```(\w+)\n(.*?)```", md, re.S)
    pairs = []
    for i, (lang, body) in enumerate(blocks):
        if lang == "cpp" and "int main" in body:
            nxt = blocks[i + 1] if i + 1 < len(blocks) else ("", "")
            pairs.append((body, nxt[1].strip().splitlines() if nxt[0] == "text" else None))
    return pairs


def build_and_test(work, label):
    rc, _, _ = run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
    check(f"{label}: cmake configure exit code", 0, rc)
    build_rc, out, err = run(["cmake", "--build", "build"], cwd=work)
    exe = work / "build" / EXERCISE.name
    executed, rc = {}, None
    if check(f"{label}: test executable exists", True, exe.exists()):
        rc, out, _ = run([str(exe), "-r", "xml"], cwd=work)
        (OUT / f"catch-{label}.xml").write_text(out)
        try:
            for tc in ET.fromstring(out).iter("TestCase"):
                res = tc.find("OverallResult")
                executed[tc.get("name")] = res is not None and res.get("success") == "true"
        except ET.ParseError as exc:
            check(f"{label}: catch XML parses", "ok", str(exc))
    return build_rc, rc, executed


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    examples = [EXERCISE / p for p in files["example"]]
    example_cpp = next(p for p in examples if p.suffix == ".cpp")
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)),
        "solution": files["solution"], "test": files["test"], "example": files["example"],
        "construct": CONSTRUCT, "pitfall_mutation": PITFALL_MUTATION,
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
    check("learner stub still unsolved", False, "nth" in "\n".join(p.read_text() for p in solution).replace("nth_prime", ""))

    # --- the construct is really in the reference, in is_prime ---
    ref = example_cpp.read_text()
    is_prime_body = ref.split("bool is_prime", 1)[1].split("int nth_prime::nth", 1)[0]
    check("construct present in is_prime", True, CONSTRUCT in is_prime_body)
    check("probes run down to 2 (inclusive root)", True, "probe > 1" in is_prime_body)
    check("is_prime takes int by value (no const reference)", True, "bool is_prime(int n)" in ref)

    hints = HINTS.read_text() if HINTS.exists() else ""
    check("hints.md exists", True, HINTS.exists())
    check("hint names the construct", True, CONSTRUCT.replace("(n))", "(n));") in hints or CONSTRUCT in hints)
    check("hint links the language reference", True,
          "en.cppreference.com/w/cpp/numeric/math/sqrt" in hints
          and "en.cppreference.com/w/cpp/language/static_cast" in hints)
    pairs = micro_examples(hints)
    check("hint has two micro-examples with published output", [True, True],
          [p[1] is not None for p in pairs])

    with tempfile.TemporaryDirectory(prefix="r20-t007-") as tmp:
        # --- micro-examples ---
        independent = [expected_example_1(), expected_example_2()]
        results["micro_examples"] = []
        for i, (src, published) in enumerate(pairs[:2], 1):
            d = Path(tmp) / f"example{i}"
            d.mkdir()
            (d / "main.cpp").write_text(src)
            check(f"example {i}: does not solve the exercise", False,
                  bool(re.search(r"\bnth\b|nth_prime", src)))
            rc, _, err = run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                              "main.cpp", "-o", "main"], cwd=d)
            if not check(f"example {i}: compiles (-Wall -Wextra -Werror)", 0, rc):
                print(err)
                continue
            rc, out, _ = run([str(d / "main")])
            check(f"example {i}: exit code", 0, rc)
            actual = out.strip().splitlines()
            check(f"example {i}: output == published hint output", published, actual)
            check(f"example {i}: output == independent computation", independent[i - 1], actual)
            results["micro_examples"].append({"source": src, "published": published, "actual": actual})

        # --- reference: all tests ---
        work = Path(tmp) / "reference" / EXERCISE.name
        shutil.copytree(EXERCISE, work)  # copytree includes dotfiles
        for ex in examples:
            dst = next(p for p in solution if p.suffix == ex.suffix)
            shutil.copyfile(ex, work / dst.relative_to(EXERCISE))
        check("dotfiles copied", True, (work / ".meta" / "tests.toml").exists())
        build_rc, exe_rc, executed = build_and_test(work, "reference")
        check("reference: cmake build exit code (also runs tests)", 0, build_rc)
        check("reference: test executable exit code", 0, exe_rc)
        results["executed"] = executed
        print(f"executed cases: {len(executed)}")
        check("non-zero test run", True, len(executed) > 0)
        check("executed count == expected", EXPECTED_TESTS, len(executed))
        check("all executed cases pass", [], sorted(n for n, ok in executed.items() if not ok))
        for name in NAMED_CASES:
            check(f"named case passes: {name}", True, executed.get(name))

        # --- the pitfall in the reference: exclusive bound ---
        pit = Path(tmp) / "pitfall" / EXERCISE.name
        shutil.copytree(work, pit, ignore=shutil.ignore_patterns("build"))
        cpp = pit / next(p for p in solution if p.suffix == ".cpp").name
        src = cpp.read_text()
        check("pitfall mutation applies once", 1, src.count(PITFALL_MUTATION[0]))
        cpp.write_text(src.replace(*PITFALL_MUTATION))
        _, pit_rc, pit_cases = build_and_test(pit, "pitfall")
        check("pitfall: test executable fails", True, (pit_rc or 0) != 0)
        check("pitfall: sixth fails", False, pit_cases.get("sixth"))
        drv = pit / "nth6.cpp"
        drv.write_text('#include <iostream>\n#include "nth_prime.h"\n'
                       'int main() { std::cout << nth_prime::nth(6) << "\\n"; }\n')
        rc, _, _ = run(["c++", "-std=c++17", "-I.", "nth6.cpp", cpp.name, "-o", "nth6"], cwd=pit)
        if check("pitfall: nth(6) driver compiles", 0, rc):
            _, out, _ = run([str(pit / "nth6")])
            check("pitfall: nth(6) returns 7 (as the hint says)", "7", out.strip())
            check("hint states the pitfall result", True, "would be 7 instead of 13" in hints)
        results["pitfall"] = {"cases": pit_cases, "test_executable_exit": pit_rc}
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
