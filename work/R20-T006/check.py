#!/usr/bin/env python3
"""R20-T006 check: two approaches to resistor-color-duo.

* reference   : .meta/example.cpp (ordered list, linear search, digit = position)
* alternative : work/R20-T006/alternative.cpp (name -> digit hash map, one lookup)

In temporary copies (the working tree is never modified):
  1. both are built against the same test file with all tests enabled; each must
     pass every enabled case, including the three named cases;
  2. the alternative must be a genuinely different approach, not a rename
     (identifier-normalised token similarity below a threshold, no loop, a
     different container);
  3. a differential driver compares both on all 100 two-colour inputs, 100
     three-colour inputs and the error inputs (unknown colour, one colour);
  4. an instrumented driver counts heap allocations (table construction and per
     value() call) and a model counts string comparisons per lookup;
  5. the learner stub is unchanged and unsolved, and the hint is checked.

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
Exit status is non-zero on any failure.
"""

import difflib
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
EXERCISE = ROOT / "exercises" / "practice" / "resistor-color-duo"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
ALTERNATIVE = OUT / "alternative.cpp"
HINTS = EXERCISE / ".docs" / "hints.md"
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = ["Brown and black", "Blue and grey", "Yellow and violet"]
EXPECTED_TESTS = 7
# A pure rename scores ~1.0 (0.98 measured); the shared signature, namespace
# and includes required by the contract keep any valid alternative well above 0.
MAX_TOKEN_SIMILARITY = 0.8
COLORS = ["black", "brown", "red", "orange", "yellow",
          "green", "blue", "violet", "grey", "white"]

DIFF_DRIVER = r"""
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include "resistor_color_duo.h"
// stdin: one input per line, colours separated by spaces (may be empty)
int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream in(line);
        std::vector<std::string> colors;
        for (std::string c; in >> c;) colors.push_back(c);
        try {
            std::cout << resistor_color_duo::value(colors) << '\n';
        } catch (const std::out_of_range&) {
            std::cout << "throws std::out_of_range\n";
        } catch (const std::exception& e) {
            std::cout << "throws other: " << e.what() << '\n';
        }
    }
}
"""

ALLOC_DRIVER = r"""
#include <cstdio>
#include <cstdlib>
#include <new>
#include <string>
#include <vector>
#include "resistor_color_duo.h"
// Zero-initialised before any dynamic initialisation, so static-init
// allocations (the colour table) are counted too.
static unsigned long g_allocs = 0, g_bytes = 0;
void* operator new(std::size_t n) {
    ++g_allocs;
    g_bytes += n;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
int main() {
    const unsigned long static_allocs = g_allocs, static_bytes = g_bytes;
    const std::vector<std::string> colors{"blue", "grey"};
    const unsigned long before = g_allocs;
    volatile int sink = 0;
    for (int i = 0; i < 1000; ++i) sink = resistor_color_duo::value(colors);
    std::printf("%lu %lu %lu %d\n", static_allocs, static_bytes, g_allocs - before, sink);
}
"""

failures = []
results = {"assertions": []}


def check(name, expected, actual):
    ok = expected == actual
    results["assertions"].append(
        {"name": name, "expected": expected, "actual": actual, "pass": ok}
    )
    shown = lambda v: v if len(str(v)) < 300 else f"<{type(v).__name__} len {len(v)}>"
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: expected={shown(expected)!r} actual={shown(actual)!r}")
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


KEYWORDS = {"for", "while", "do", "if", "return", "const", "int", "size_t", "auto",
            "namespace", "std", "string", "vector", "map", "unordered_map", "array",
            "find", "at", "size", "include"}


def code_tokens(src):
    """Token stream with comments and literals removed and identifiers anonymised,
    so a pure rename yields an identical stream."""
    src = re.sub(r"//[^\n]*|/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r'"[^"]*"', '"S"', src)
    # Collapse brace-initialised data tables (string literals, optionally paired
    # with digits) to one token: the shared colour data is not the approach.
    src = re.sub(r'\{(?:\s*\{?\s*"S"\s*(?:,\s*\d+\s*)?\}?\s*,?)+\s*\}', " TABLE ", src)
    toks = re.findall(r"[A-Za-z_]\w*|\d+|\S", src)
    return [t if (t in KEYWORDS or not re.match(r"[A-Za-z_]", t)) else "ID" for t in toks]


def build_and_test(tmp, label, solution, header_src, impl_src):
    work = Path(tmp) / label / EXERCISE.name
    shutil.copytree(EXERCISE, work)  # copytree includes dotfiles
    (work / next(p for p in solution if p.suffix == ".h").name).write_text(header_src)
    (work / next(p for p in solution if p.suffix == ".cpp").name).write_text(impl_src)
    check(f"{label}: dotfiles copied", True, (work / ".meta" / "tests.toml").exists())
    rc, _, _ = run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
    check(f"{label}: cmake configure exit code", 0, rc)
    rc, out, err = run(["cmake", "--build", "build"], cwd=work)
    if not check(f"{label}: cmake build exit code (also runs tests)", 0, rc):
        print(out[-2000:], err[-2000:])
    exe = work / "build" / EXERCISE.name
    executed = {}
    if check(f"{label}: test executable exists", True, exe.exists()):
        rc, out, _ = run([str(exe), "-r", "xml"], cwd=work)
        check(f"{label}: test executable exit code", 0, rc)
        (OUT / f"catch-{label}.xml").write_text(out)
        try:
            for tc in ET.fromstring(out).iter("TestCase"):
                res = tc.find("OverallResult")
                executed[tc.get("name")] = res is not None and res.get("success") == "true"
        except ET.ParseError as exc:
            check(f"{label}: catch XML parses", "ok", str(exc))
    print(f"{label}: executed cases: {len(executed)}")
    check(f"{label}: non-zero test run", True, len(executed) > 0)
    check(f"{label}: executed count == expected", EXPECTED_TESTS, len(executed))
    check(f"{label}: all executed cases pass", [], sorted(n for n, ok in executed.items() if not ok))
    for name in NAMED_CASES:
        check(f"{label}: named case passes: {name}", True, executed.get(name))
    return executed


def compile_driver(tmp, label, driver_name, driver_src, header_src, impl_src):
    d = Path(tmp) / f"{driver_name}-{label}"
    d.mkdir()
    (d / "resistor_color_duo.h").write_text(header_src)
    (d / "impl.cpp").write_text(impl_src)
    (d / "driver.cpp").write_text(driver_src)
    rc, _, err = run(["c++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-I.",
                      "driver.cpp", "impl.cpp", "-o", "driver"], cwd=d)
    if not check(f"{label}: {driver_name} driver compiles", 0, rc):
        print(err)
        return None
    return d / "driver"


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    examples = [EXERCISE / p for p in files["example"]]
    header_src = next(p for p in examples if p.suffix == ".h").read_text()
    ref_src = next(p for p in examples if p.suffix == ".cpp").read_text()
    alt_src = ALTERNATIVE.read_text()
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)),
        "solution": files["solution"], "test": files["test"], "example": files["example"],
        "alternative": str(ALTERNATIVE.relative_to(ROOT)),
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
          "value" in "\n".join(p.read_text() for p in solution))
    rc, _, _ = run(["git", "diff", "--quiet", base, "--", str(META.relative_to(ROOT))], cwd=ROOT)
    check("reference (.meta) unchanged", 0, rc)

    # --- genuinely different approach, not a rename ---
    ref_toks, alt_toks = code_tokens(ref_src), code_tokens(alt_src)
    similarity = difflib.SequenceMatcher(None, ref_toks, alt_toks, autojunk=False).ratio()
    results["approach_difference"] = {
        "token_similarity": round(similarity, 3), "threshold": MAX_TOKEN_SIMILARITY,
        "reference": "std::vector<std::string> in band order; linear search; digit = index",
        "alternative": "std::unordered_map<std::string, int>; one hashed .at() lookup; digit stored",
    }
    check(f"token similarity (identifiers anonymised) < {MAX_TOKEN_SIMILARITY}", True,
          similarity < MAX_TOKEN_SIMILARITY)
    check("reference searches with a loop", True, bool(re.search(r"\bfor\s*\(", ref_src)))
    check("alternative has no loop", False,
          bool(re.search(r"\b(for|while)\s*\(", re.sub(r"//[^\n]*", "", alt_src))))
    check("different container (vector vs unordered_map)", (True, True),
          ("std::vector<std::string> resistor_colors" in ref_src, "std::unordered_map" in alt_src))

    with tempfile.TemporaryDirectory(prefix="r20-t006-") as tmp:
        ref_cases = build_and_test(tmp, "reference", solution, header_src, ref_src)
        alt_cases = build_and_test(tmp, "alternative", solution, header_src, alt_src)
        check("same enabled cases executed by both", sorted(ref_cases), sorted(alt_cases))
        check("same per-case outcome", ref_cases, alt_cases)

        # --- differential over the whole input domain plus error inputs ---
        inputs = [f"{a} {b}" for a in COLORS for b in COLORS]
        inputs += [f"{a} {b} grey" for a in COLORS for b in COLORS]
        errors = ["pink black", "black pink", "brown", ""]
        drivers = {lbl: compile_driver(tmp, lbl, "diff", DIFF_DRIVER, header_src, src)
                   for lbl, src in (("reference", ref_src), ("alternative", alt_src))}
        outs = {}
        for lbl, exe in drivers.items():
            if exe:
                rc, out, _ = run([str(exe)], stdin="\n".join(inputs + errors) + "\n")
                check(f"{lbl}: diff driver exit code", 0, rc)
                outs[lbl] = out.splitlines()
        if len(outs) == 2:
            expected = [str(10 * COLORS.index(i.split()[0]) + COLORS.index(i.split()[1]))
                        for i in inputs]
            check("reference: all 200 valid inputs correct", expected, outs["reference"][:len(inputs)])
            check("alternative: all 200 valid inputs correct", expected, outs["alternative"][:len(inputs)])
            err_ref, err_alt = outs["reference"][len(inputs):], outs["alternative"][len(inputs):]
            check("error inputs: same behaviour", err_ref, err_alt)
            check("error inputs: std::out_of_range", ["throws std::out_of_range"] * len(errors), err_ref)
            results["differential"] = {
                "valid_inputs": len(inputs), "mismatches": sum(a != b for a, b in zip(outs["reference"], outs["alternative"])),
                "error_inputs": dict(zip(errors, err_ref)),
                "named": {i: {"reference": r, "alternative": a}
                          for i, r, a in zip(inputs, outs["reference"], outs["alternative"])
                          if i in ("brown black", "blue grey", "yellow violet")},
            }

        # --- extra memory / work ---
        res = {}
        for lbl, src in (("reference", ref_src), ("alternative", alt_src)):
            exe = compile_driver(tmp, lbl, "alloc", ALLOC_DRIVER, header_src, src)
            if exe:
                rc, out, _ = run([str(exe)])
                check(f"{lbl}: alloc driver exit code", 0, rc)
                s_allocs, s_bytes, call_allocs, sink = (int(x) for x in out.split())
                check(f"{lbl}: alloc driver computed blue-grey", 68, sink)
                res[lbl] = {"table_allocations": s_allocs, "table_bytes": s_bytes,
                            "allocations_per_1000_value_calls": call_allocs}
        for lbl in res:
            check(f"{lbl}: value() does not allocate", 0, res[lbl]["allocations_per_1000_value_calls"])
        if len(res) == 2:
            check("alternative table uses more heap than reference", True,
                  res["alternative"]["table_bytes"] > res["reference"]["table_bytes"])
        # String comparisons per value() call: reference compares against the
        # list until it finds the colour (index + 1); the map hashes the name
        # and compares with the entries in one bucket (1 for these inputs).
        work_rows = []
        for a, b in (("brown", "black"), ("blue", "grey"), ("yellow", "violet")):
            work_rows.append({"input": f"{a}-{b}",
                              "value": 10 * COLORS.index(a) + COLORS.index(b),
                              "reference_string_compares": COLORS.index(a) + 1 + COLORS.index(b) + 1,
                              "alternative_hash_lookups": 2})
        res["work_per_named_case"] = work_rows
        results["resources"] = res
        print("resources:", json.dumps(res))

    # --- hint ---
    hints = HINTS.read_text() if HINTS.exists() else ""
    check("hints.md exists", True, HINTS.exists())
    check("hint has an exercise-specific worked example", True,
          "10 * 4 + 7 = 47" in hints and "yellow" in hints)
    check("hint covers representation and trade-off", True,
          all(k in hints for k in ("ordered list", "name-to-digit table", "Trade-off")))
    # A solution listing would define value(), contain a return statement, or
    # spell out the colour table (all 10 names in one brace list, or name/digit
    # pairs such as {"black", 0}). Short example inputs are fine.
    brace_lists = re.findall(r"\{[^{}]*\}", hints)
    full_table = any(sum(f'"{c}"' in b for c in COLORS) == len(COLORS) for b in brace_lists)
    pairs = bool(re.search(r'\{\s*"[a-z]+"\s*,\s*\d\s*\}', hints))
    check("hint avoids a full solution listing", False,
          bool(re.search(r"\bint\s+value\s*\(|\breturn\s+\w", hints)) or full_table or pairs)
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
