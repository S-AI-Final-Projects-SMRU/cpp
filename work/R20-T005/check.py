#!/usr/bin/env python3
"""R20-T005 check: cost of matching_brackets::check (reference complexity study).

Input size n = number of characters in `expression` (the exercise domain is any
string; brackets are checked and every other character is ignored).

1. Builds the reference in a temporary copy with all tests enabled and checks
   exit codes, test counts and the named cases. The learner stub is unchanged
   and unsolved.
2. Operation counts (deterministic): for each measured input, a Python model of
   the loop counts characters scanned, pushes, pops and the maximum stack depth.
   These are asserted to be linear in n.
3. Timing: a driver compiled with -O2 against .meta/example.cpp first asserts the
   result of check() on every input, then times only the check() call with
   std::chrono::steady_clock: 7 repetitions per size, median reported, with a
   warm-up call. Process startup (driver on an empty input) and compilation are
   timed separately and reported, never mixed into the algorithm time.
4. Checks the complexity comment in example.cpp and the maintenance page.

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
The working tree is never modified. Exit status is non-zero on any failure.
"""

import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises" / "practice" / "matching-brackets"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
MAINT = ROOT / "docs" / "maintenance" / "matching-brackets.md"
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = ["paired_square_brackets", "empty_string", "unpaired_brackets"]
EXPECTED_TESTS = 20
SIZES = [10_000, 100_000, 1_000_000]
REPETITIONS = 7
# Loose linearity bound on median ns/char between the largest and smallest size.
# Ideal is 1.0; caches and timer noise move it, so only a gross departure fails.
MAX_NS_PER_CHAR_RATIO = 4.0

DRIVER = r"""
#include <chrono>
#include <cstdio>
#include <iostream>
#include <string>
#include "matching_brackets.h"
// stdin: one case per line: <expected 0|1> <repetitions> <expression>
// stdout: one line per case: <result> <ns> <ns> ...  (time of check() only)
int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty()) continue;
        const bool expected = line[0] == '1';
        const auto sp = line.find(' ', 2);
        const int reps = std::stoi(line.substr(2, sp - 2));
        const std::string expr = line.substr(sp + 1);
        const bool result = matching_brackets::check(expr);  // correctness first
        if (result != expected) { std::cout << "WRONG\n"; return 2; }
        volatile bool sink = matching_brackets::check(expr);  // warm-up
        std::cout << result;
        for (int r = 0; r < reps; ++r) {
            const auto t0 = std::chrono::steady_clock::now();
            sink = matching_brackets::check(expr);
            const auto t1 = std::chrono::steady_clock::now();
            std::cout << ' '
                      << std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count();
        }
        (void)sink;
        std::cout << '\n';
    }
}
"""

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


# --- input shapes (all valid strings; expected result known by construction) ---
def flat(n):        # "()[]{}()..." depth 1, balanced
    unit = "()[]{}"
    return (unit * (n // len(unit) + 1))[:n - n % 2]


def nested(n):      # "(((...)))" depth n/2, balanced: the stack grows to n/2
    half = n // 2
    return "(" * half + ")" * half


def text(n):        # mostly ignored characters with brackets mixed in, balanced
    unit = "{x = (a + b) * [c - d];} "
    body = (unit * (n // len(unit) + 1))[:n]
    # trim to the last complete unit so the brackets stay balanced
    cut = len(body) - len(body) % len(unit)
    return body[:cut] + " " * (n - cut)


def late_mismatch(n):  # balanced except the last character: full scan, then False
    return nested(n - 2) + "(]"


SHAPES = {"flat": (flat, True), "nested": (nested, True), "text": (text, True),
          "late_mismatch": (late_mismatch, False)}


def model(expr):
    """Count the reference loop's work for one input."""
    pairs = {")": "(", "]": "[", "}": "{"}
    st, ops = [], {"chars_scanned": 0, "pushes": 0, "pops": 0, "max_depth": 0, "ignored": 0}
    for c in expr:
        ops["chars_scanned"] += 1
        if c in "([{":
            st.append(c)
            ops["pushes"] += 1
            ops["max_depth"] = max(ops["max_depth"], len(st))
        elif c in pairs:
            if not st or st[-1] != pairs[c]:
                return False, ops
            st.pop()
            ops["pops"] += 1
        else:
            ops["ignored"] += 1
    return not st, ops


def stub_unsolved(solution):
    return "check" not in "\n".join(p.read_text() for p in solution)


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    examples = [EXERCISE / p for p in files["example"]]
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)),
        "solution": files["solution"], "test": files["test"], "example": files["example"],
        "size_definition": "n = number of characters in `expression`",
        "sizes": SIZES, "repetitions": REPETITIONS, "shapes": list(SHAPES),
    }
    results["tools"] = {
        "python": sys.version.split()[0], "platform": platform.platform(),
        "machine": platform.machine(), "cmake": first_line(["cmake", "--version"]),
        "cxx": first_line(["c++", "--version"]), "git": first_line(["git", "--version"]),
    }
    base, base_label = resolve_base()
    results["inputs"].update(base_ref=base_label, base_commit=base)
    print(f"base: {base_label} -> {base}")
    if not check("base ref resolved", True, base is not None):
        return finish()

    rels = [p.relative_to(ROOT).as_posix() for p in solution]
    rc, _, _ = run(["git", "diff", "--quiet", base, "--", *rels], cwd=ROOT)
    check("learner stub unchanged vs base", 0, rc)
    check("learner stub still unsolved", True, stub_unsolved(solution))

    example_cpp = next(p for p in examples if p.suffix == ".cpp")
    src = example_cpp.read_text()
    head = src.split("bool check(", 1)[0]
    check("complexity comment adjacent to check", True,
          all(k in head for k in ("O(n)", "O(d)", "Invariant")))
    rc, diff, _ = run(["git", "diff", "-U0", base, "--", example_cpp.relative_to(ROOT).as_posix()], cwd=ROOT)
    code_changes = [l for l in diff.splitlines()
                    if l[:1] in "+-" and not l.startswith(("+++", "---"))
                    and not l[1:].strip().startswith("//") and l[1:].strip()]
    check("example.cpp change is comment-only", [], code_changes)

    # --- deterministic operation counts ---
    inputs, ops_table = [], []
    for size in SIZES:
        for shape, (make, expected) in SHAPES.items():
            expr = make(size)
            check(f"{shape}/{size}: length == n", size, len(expr))
            result, ops = model(expr)
            check(f"{shape}/{size}: model result matches construction", expected, result)
            inputs.append((shape, size, expected, expr))
            ops_table.append({"shape": shape, "n": size, "expected": expected, **ops})
    results["operation_counts"] = ops_table
    for row in ops_table:
        check(f"{row['shape']}/{row['n']}: every character scanned once (linear)",
              row["n"], row["chars_scanned"])
        check(f"{row['shape']}/{row['n']}: pushes + pops + ignored <= n", True,
              row["pushes"] + row["pops"] + row["ignored"] <= row["n"])

    with tempfile.TemporaryDirectory(prefix="r20-t005-") as tmp:
        # --- tests against the reference ---
        work = Path(tmp) / EXERCISE.name
        shutil.copytree(EXERCISE, work)
        for ex in examples:
            dst = next(p for p in solution if p.suffix == ex.suffix)
            shutil.copyfile(ex, work / dst.relative_to(EXERCISE))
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
        results["executed"] = executed
        print(f"executed cases: {len(executed)}")
        check("non-zero test run", True, len(executed) > 0)
        check("executed count == expected", EXPECTED_TESTS, len(executed))
        check("all executed cases pass", [], sorted(n for n, ok in executed.items() if not ok))
        for name in NAMED_CASES:
            check(f"named case passes: {name}", True, executed.get(name))

        # --- timing driver: compile (timed separately), startup, then check() only ---
        bench = Path(tmp) / "bench"
        bench.mkdir()
        shutil.copyfile(next(p for p in examples if p.suffix == ".h"), bench / "matching_brackets.h")
        shutil.copyfile(example_cpp, bench / "matching_brackets.cpp")
        (bench / "driver.cpp").write_text(DRIVER)
        t0 = time.perf_counter()
        rc, _, err = run(["c++", "-std=c++17", "-O2", "-I.", "driver.cpp",
                          "matching_brackets.cpp", "-o", "driver"], cwd=bench)
        compile_s = time.perf_counter() - t0
        if not check("benchmark driver compiles (-O2)", 0, rc):
            print(err)
            return finish()
        startup = []
        for _ in range(REPETITIONS):
            t0 = time.perf_counter()
            rc, _, _ = run([str(bench / "driver")], stdin="")
            startup.append(time.perf_counter() - t0)
        check("driver exit code on empty input", 0, rc)
        results["non_algorithm_time"] = {
            "compile_seconds": round(compile_s, 3),
            "process_startup_median_ms": round(statistics.median(startup) * 1e3, 3),
        }

        stdin = "".join(f"{int(exp)} {REPETITIONS} {expr}\n" for _, _, exp, expr in inputs)
        rc, out, err = run([str(bench / "driver")], stdin=stdin)
        check("benchmark driver exit code (results asserted before timing)", 0, rc)
        lines = out.splitlines()
        check("one timing line per input", len(inputs), len(lines))
        timings = []
        for (shape, size, expected, _), line in zip(inputs, lines):
            parts = line.split()
            check(f"{shape}/{size}: check() result", str(int(expected)), parts[0])
            ns = [int(x) for x in parts[1:]]
            check(f"{shape}/{size}: {REPETITIONS} repetitions", REPETITIONS, len(ns))
            med = statistics.median(ns)
            timings.append({"shape": shape, "n": size, "repetitions_ns": ns,
                            "median_ns": med, "median_ns_per_char": round(med / size, 3)})
        results["timings"] = timings

    print("\nshape          n        median_us   ns/char")
    for t in timings:
        print(f"{t['shape']:<14} {t['n']:<8} {t['median_ns'] / 1e3:>10.1f}   {t['median_ns_per_char']:>7.3f}")
    print(f"compile {results['non_algorithm_time']['compile_seconds']} s, "
          f"process startup median {results['non_algorithm_time']['process_startup_median_ms']} ms")

    for shape in SHAPES:
        rows = [t for t in timings if t["shape"] == shape]
        per_char = [t["median_ns_per_char"] for t in rows]
        ratio = max(per_char) / max(min(per_char), 1e-9)
        check(f"{shape}: ns/char stays within {MAX_NS_PER_CHAR_RATIO}x across sizes (linear)",
              True, ratio <= MAX_NS_PER_CHAR_RATIO)

    maint = MAINT.read_text() if MAINT.exists() else ""
    check("maintenance page covers sizes, operations, timings and limits", True,
          all(k in maint for k in ("Input size", "Operation counts", "Timings", "Limits")))
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
