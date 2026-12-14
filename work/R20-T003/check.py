#!/usr/bin/env python3
"""R20-T003 check: a mutant of the hello-world reference and the test that rejects it.

In temporary copies of the exercise (the working tree is never modified):
  * original  : .meta/example.cpp substituted for the stub -> every test must pass;
  * formatting: the same reference reflowed (whitespace only) -> must still pass,
                showing a formatting change is not a valid mutation;
  * mutant    : one change to the output construction (a trailing "\\n" appended)
                -> test_hello must fail on its REQUIRE;
  * stub      : the unchanged learner stub -> must still fail (stays unsolved).
A small driver calls hello() on the original and the mutant (the smallest input
the spec allows: no arguments) and records both outputs.
Also checks the new hint and maintenance page.

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
Evidence is written to work/R20-T003/. Exit status is non-zero on any failure.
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
EXERCISE = ROOT / "exercises" / "practice" / "hello-world"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
HINTS = EXERCISE / ".docs" / "hints.md"
MAINT = ROOT / "docs" / "maintenance" / "hello-world.md"
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASE = "test_hello"
EXPECTED = "Hello, World!"

MUTANT = {
    "id": "M1-trailing-newline",
    "file": ".meta/example.cpp",
    "find": 'return "Hello, World!";',
    "replace": 'return "Hello, World!\\n";',
    "kind": "output construction: append a line terminator to the returned string",
}
FORMATTING = {
    "find": 'string hello() { return "Hello, World!"; }',
    "replace": 'string hello()\n{\n    return "Hello, World!";\n}',
}
DRIVER = r"""
#include <iostream>
#include "hello_world.h"
int main() {
    const std::string s = hello_world::hello();
    std::cout << "length=" << s.size() << " bytes=";
    for (unsigned char c : s) std::cout << int(c) << ' ';
    std::cout << '\n';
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


def squash(text):
    return re.sub(r"\s+", "", text)


def prepare(tmp, label, solution, examples, edit=None):
    """Copy the exercise (with dotfiles); optionally edit an example file; substitute."""
    work = Path(tmp) / label / EXERCISE.name
    shutil.copytree(EXERCISE, work)
    if edit:
        path = work / edit["file"]
        src = path.read_text()
        check(f"{label}: edit applies exactly once", 1, src.count(edit["find"]))
        path.write_text(src.replace(edit["find"], edit["replace"]))
    if examples is not None:
        for ex in examples:
            dst = next(p for p in solution if p.suffix == ex.suffix)
            shutil.copyfile(work / ex.relative_to(EXERCISE), work / dst.relative_to(EXERCISE))
    return work


def build_and_test(work, label):
    """Configure, build and run; return (executable_rc, {case: (ok, failed_exprs)})."""
    rc, out, err = run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
    check(f"{label}: cmake configure exit code", 0, rc)
    # The exercise CMakeLists runs the tests as part of the build, so a failing
    # suite also fails the build; record it rather than assert it here.
    build_rc, _, _ = run(["cmake", "--build", "build"], cwd=work)
    exe = work / "build" / EXERCISE.name
    if not check(f"{label}: test executable built", True, exe.exists()):
        return None, build_rc, {}
    rc, out, _ = run([str(exe), "-r", "xml"], cwd=work)
    cases = {}
    try:
        for tc in ET.fromstring(out).iter("TestCase"):
            res = tc.find("OverallResult")
            exprs = [
                {"original": (e.findtext("Original") or "").strip(),
                 "expanded": (e.findtext("Expanded") or "").strip()}
                for e in tc.iter("Expression") if e.get("success") == "false"
            ]
            cases[tc.get("name")] = (res is not None and res.get("success") == "true", exprs)
    except ET.ParseError as exc:
        check(f"{label}: catch XML parses", "ok", str(exc))
    (OUT / f"catch-{label}.xml").write_text(out)
    return rc, build_rc, cases


def drive(work, label):
    """Call hello() with the smallest allowed input (no arguments) and describe the result."""
    (work / "driver.cpp").write_text(DRIVER)
    exe = work / "driver"
    rc, _, err = run(["c++", "-std=c++17", "-I.", "driver.cpp", "hello_world.cpp",
                      "-o", str(exe)], cwd=work)
    check(f"{label}: driver compiles", 0, rc)
    if rc != 0:
        print(err)
        return None
    rc, out, _ = run([str(exe)], cwd=work)
    check(f"{label}: driver exit code", 0, rc)
    return out.strip()


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    examples = [EXERCISE / p for p in files["example"]]
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)),
        "solution": files["solution"], "test": files["test"], "example": files["example"],
        "mutant": MUTANT, "formatting_variant": FORMATTING, "driver_input": "hello_world::hello() (no arguments)",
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
    check("learner stub still unsolved (source)", False,
          EXPECTED in "\n".join(p.read_text() for p in solution))

    # A formatting-only change must not count as a mutation.
    check("mutant differs beyond whitespace", True,
          squash(MUTANT["find"]) != squash(MUTANT["replace"]))
    check("formatting variant differs only in whitespace", True,
          squash(FORMATTING["find"]) == squash(FORMATTING["replace"]))

    runs = {}
    with tempfile.TemporaryDirectory(prefix="r20-t003-") as tmp:
        variants = {
            "original": dict(examples=examples, edit=None),
            "formatting": dict(examples=examples, edit={**FORMATTING, "file": ".meta/example.cpp"}),
            "mutant": dict(examples=examples, edit=MUTANT),
            "stub": dict(examples=None, edit=None),
        }
        for label, v in variants.items():
            work = prepare(tmp, label, solution, v["examples"], v["edit"])
            exe_rc, build_rc, cases = build_and_test(work, label)
            out = drive(work, label) if label != "stub" else None
            runs[label] = {
                "test_executable_exit": exe_rc, "build_exit": build_rc,
                "cases": {k: {"pass": ok, "failed_expressions": ex} for k, (ok, ex) in cases.items()},
                "driver_output": out,
            }
            print(f"{label}: executed {len(cases)} case(s), exe rc={exe_rc}, driver: {out}")
    results["runs"] = runs

    orig, fmt, mut, stub = (runs[k] for k in ("original", "formatting", "mutant", "stub"))
    # Original reference: every enabled case passes.
    check("original: non-zero test run", True, len(orig["cases"]) > 0)
    check("original: executed case count", 1, len(orig["cases"]))
    check("original: test executable exit code", 0, orig["test_executable_exit"])
    check("original: build (which runs the tests) exit code", 0, orig["build_exit"])
    check(f"original: {NAMED_CASE} passes", True, orig["cases"].get(NAMED_CASE, {}).get("pass"))
    check("original: driver output", "length=13 bytes=72 101 108 108 111 44 32 87 111 114 108 100 33",
          orig["driver_output"])
    # Formatting-only variant is equivalent.
    check("formatting: test executable exit code", 0, fmt["test_executable_exit"])
    check(f"formatting: {NAMED_CASE} passes", True, fmt["cases"].get(NAMED_CASE, {}).get("pass"))
    check("formatting: driver output identical to original", orig["driver_output"], fmt["driver_output"])
    # Mutant is rejected by the named assertion.
    check("mutant: test executable exit code is non-zero", True, (mut["test_executable_exit"] or 0) != 0)
    check(f"mutant: {NAMED_CASE} fails", False, mut["cases"].get(NAMED_CASE, {}).get("pass"))
    failed = mut["cases"].get(NAMED_CASE, {}).get("failed_expressions", [])
    check("mutant: failing assertion is the REQUIRE in test_hello", True,
          any("hello_world::hello() == \"Hello, World!\"" in e["original"] for e in failed))
    check("mutant: driver output differs from original", True,
          mut["driver_output"] is not None and mut["driver_output"] != orig["driver_output"])
    check("mutant: driver shows one extra byte (10 = newline)",
          "length=14 bytes=72 101 108 108 111 44 32 87 111 114 108 100 33 10", mut["driver_output"])
    # The learner stub stays unsolved.
    check(f"stub: {NAMED_CASE} fails", False, stub["cases"].get(NAMED_CASE, {}).get("pass"))

    # Hint: explains the contract, gives a diagnostic, does not publish the solution.
    hints = HINTS.read_text() if HINTS.exists() else ""
    check("hints.md exists", True, HINTS.exists())
    check("hints.md explains the exact-match contract", True,
          all(w in hints.lower() for w in ("returns", "exact", "newline")))
    check("hints.md gives a diagnostic", True, ".size()" in hints)
    check("hints.md does not publish the reference body", False,
          'return "Hello, World!"' in hints or "string hello() {" in hints)
    maint = MAINT.read_text() if MAINT.exists() else ""
    check("maintenance page records mutant and rejecting test", True,
          MUTANT["id"] in maint and NAMED_CASE in maint and "af9ffe10" in maint)
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
