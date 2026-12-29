#!/usr/bin/env python3
"""R20-T010 check: meetup contract examples (monteenth May/August/September 2013).

1. Builds the reference in a temporary copy (paths from .meta/config.json; the
   reference substituted in the copy only) with all tests enabled, runs the test
   executable, and checks exit codes, the executed count and the named cases.
2. Reproduces the three selected cases against the reference with a small probe
   program, and computes them independently from the specification ("the
   weekday whose day of month is 13..19") using Python's datetime.
3. Checks that the decision table in .docs/hints.md matches the exact test
   inputs and outcomes (the month, year and expected date parsed from
   meetup_test.cpp), the weekday of the 13th, the list of Mondays, and the two
   off-by-one pitfalls it describes.
4. Builds two mutants of the reference (searching after the 13th, and after the
   11th) and confirms the tests reject each one through the named cases.
5. Checks that the hints state what is unspecified and impose no extra
   exception rule, that the learner stub is unchanged and unsolved, and that
   the generated instructions are untouched.

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
The working tree is never modified. Exit status is non-zero on any failure.
"""

import calendar
import datetime as dt
import json
import os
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
EXERCISE = ROOT / "exercises" / "practice" / "meetup"
META = EXERCISE / ".meta"
HINTS = EXERCISE / ".docs" / "hints.md"
OUT = Path(__file__).resolve().parent
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = ["monteenth_of_May_2013", "monteenth_of_August_2013",
               "monteenth_of_September_2013"]
MONTHS = {m: i for i, m in enumerate(calendar.month_abbr) if m}  # Jan -> 1
TEENTH_CALL = "{year_, month_, 12}"
MUTANTS = {  # name -> replacement for the reference's teenth search start
    "search-after-13th": "{year_, month_, 13}",
    "search-after-11th": "{year_, month_, 11}",
}
PROBE = """#include <iostream>
#include "meetup.h"
int main() {
    using namespace boost::gregorian;
    for (auto m : {May, Aug, Sep})
        std::cout << to_iso_extended_string(meetup::scheduler{m, 2013}.monteenth()) << "\\n";
}
"""
PROBE_CMAKE = """cmake_minimum_required(VERSION 3.5.1)
project(probe CXX)
set(Boost_USE_MULTITHREADED ON)
find_package(Boost 1.58 REQUIRED COMPONENTS date_time)
add_executable(probe probe.cpp)
set_target_properties(probe PROPERTIES CXX_STANDARD 17)
target_link_libraries(probe PRIVATE Boost::date_time)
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


def build_and_test(work, label):
    """Configure, build and run the exercise in `work`; return (rc, {case: pass})."""
    rc, _, err = run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
    if not check(f"{label}: cmake configure exit code", 0, rc):
        print(err[-2000:])
        return None, {}, ""
    # The ALL target also runs the tests; build the executable only, then run it.
    rc, out, err = run(["cmake", "--build", "build", "--target", "meetup"], cwd=work)
    if not check(f"{label}: build exit code", 0, rc):
        print(out[-2000:], err[-2000:])
        return None, {}, ""
    rc, out, _ = run([str(work / "build" / "meetup"), "-r", "xml"], cwd=work)
    cases = {}
    try:
        for tc in ET.fromstring(out).iter("TestCase"):
            res = tc.find("OverallResult")
            cases[tc.get("name")] = res is not None and res.get("success") == "true"
    except ET.ParseError as exc:
        check(f"{label}: catch XML parses", "ok", str(exc))
    return rc, cases, out


def teenth(year, month, weekday):
    """Specification: the day in 13..19 of the month that falls on `weekday`."""
    days = [d for d in range(13, 20) if dt.date(year, month, d).weekday() == weekday]
    assert len(days) == 1
    return dt.date(year, month, days[0])


def parse_test_inputs(src):
    """name -> (month number, year, expected date) for the named cases."""
    out = {}
    for name in NAMED_CASES:
        m = re.search(
            r'TEST_CASE\("' + name + r'"\)\s*\{\s*const meetup::scheduler meetup\{'
            r'boost::gregorian::(\w+), (\d+)\};\s*const boost::gregorian::date expected\{'
            r'(\d+), boost::gregorian::(\w+), (\d+)\};\s*REQUIRE\(expected == meetup\.(\w+)\(\)\);',
            src)
        if not m:
            out[name] = None
            continue
        month, year, ey, em, ed, fn = m.groups()
        out[name] = {"month": MONTHS[month], "year": int(year), "function": fn,
                     "expected": dt.date(int(ey), MONTHS[em], int(ed)).isoformat()}
    return out


def parse_hints_table(text):
    """Rows of the walkthrough table, keyed by test-case name."""
    rows = {}
    for line in text.splitlines():
        m = re.match(r"\|\s*`(monteenth_of_\w+)`\s*\|(.+)\|\s*$", line)
        if m:
            cells = [c.strip() for c in m.group(2).split("|")]
            rows[m.group(1)] = cells
    return rows


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    examples = [EXERCISE / p for p in files["example"]]
    test_src = (EXERCISE / files["test"][0]).read_text()
    hints = HINTS.read_text()
    flat = " ".join(hints.split())  # prose with line wraps collapsed
    results["inputs"] = {"config": str((META / "config.json").relative_to(ROOT)),
                         "files": files, "named_cases": NAMED_CASES,
                         "hints": str(HINTS.relative_to(ROOT))}
    results["tools"] = {
        "python": sys.version.split()[0], "platform": platform.platform(),
        "cmake": first_line(["cmake", "--version"]), "cxx": first_line(["c++", "--version"]),
        "git": first_line(["git", "--version"]),
        "boost": first_line(["brew", "list", "--versions", "boost"]),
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
          "monteenth" in "\n".join(p.read_text() for p in solution))
    for generated in (".docs/instructions.md", ".docs/introduction.md", ".meta/tests.toml",
                      files["test"][0]):
        rc, _, _ = run(["git", "diff", "--quiet", base, "--",
                        (EXERCISE / generated).relative_to(ROOT).as_posix()], cwd=ROOT)
        check(f"unchanged: {generated}", 0, rc)

    # --- the selected inputs, straight from the test file ---
    inputs = parse_test_inputs(test_src)
    results["selected_inputs"] = inputs
    for name in NAMED_CASES:
        check(f"test inputs found: {name}", True, inputs[name] is not None)
    if any(v is None for v in inputs.values()):
        return finish()

    # --- independent computation from the specification ---
    spec = {}
    for name, inp in inputs.items():
        y, m = inp["year"], inp["month"]
        d13 = dt.date(y, m, 13)
        mondays = [d for d in range(1, calendar.monthrange(y, m)[1] + 1)
                   if dt.date(y, m, d).weekday() == 0]
        after = lambda start: next(dt.date(y, m, d) for d in range(start + 1, 32)
                                   if dt.date(y, m, d).weekday() == 0)
        spec[name] = {"weekday_of_13th": d13.strftime("%A"), "mondays": mondays,
                      "teenth_monday": teenth(y, m, 0).isoformat(),
                      "search_after_13th": after(13).isoformat(),
                      "search_from_12th": next(dt.date(y, m, d) for d in range(12, 32)
                                               if dt.date(y, m, d).weekday() == 0).isoformat()}
        check(f"{name}: test expectation == specification", spec[name]["teenth_monday"],
              inp["expected"])
        check(f"{name}: calls monteenth()", "monteenth", inp["function"])
    results["specification"] = spec

    # --- decision table in hints.md ---
    rows = parse_hints_table(hints)
    results["hints_table"] = rows
    check("hints table has exactly the three selected cases", sorted(NAMED_CASES), sorted(rows))
    for name in NAMED_CASES:
        cells = rows.get(name, ["", "", "", ""])
        inp, sp = inputs[name], spec[name]
        exp = dt.date.fromisoformat(inp["expected"])
        check(f"{name}: hints weekday of the 13th", sp["weekday_of_13th"], cells[0])
        check(f"{name}: hints Mondays", sp["mondays"], [int(x) for x in re.findall(r"\d+", cells[1])])
        check(f"{name}: hints day in 13..19", str(exp.day), cells[2])
        check(f"{name}: hints expected date literal",
              f"`date{{{exp.year}, {calendar.month_name[exp.month] if exp.month == 5 else calendar.month_abbr[exp.month]}, {exp.day}}}`",
              cells[3])
    # pitfalls stated in the walkthrough
    check("pitfall: starting after the 13th gives the 20th for May 2013", "2013-05-20",
          spec["monteenth_of_May_2013"]["search_after_13th"])
    check("hints state the May pitfall result (20th)", True, "returns the 20th" in flat)
    check("pitfall: starting at the 12th gives the 12th for August 2013", "2013-08-12",
          spec["monteenth_of_August_2013"]["search_from_12th"])
    check("hints state the August pitfall result (12th)", True, "returns the 12th" in flat)
    snippet = re.search(r"date\{(\d+), boost::gregorian::(\w+), (\d+)\} == meetup\.(\w+)\(\)", hints)
    check("hints C++ snippet matches the August 2013 test", inputs["monteenth_of_August_2013"]["expected"],
          dt.date(int(snippet[1]), MONTHS[snippet[2]], int(snippet[3])).isoformat() if snippet else None)

    # --- unspecified behaviour is stated, and no extra rule is imposed ---
    check("hints have an 'unspecified' section", True, "What the exercise does not specify" in flat)
    check("hints say no test requires an exception", True, "no test requires an exception" in flat)
    imposed = re.findall(r"\b(must|should|has to|have to|needs? to)\s+(throw|raise|return an error)", flat, re.I)
    check("hints impose no exception/error rule", [], imposed)
    check("test file has no exception assertions (REQUIRE_THROWS)", 0, test_src.count("REQUIRE_THROWS"))

    toml = tomllib.loads((META / "tests.toml").read_text())
    included = [u for u, v in toml.items() if v.get("include", True)]
    norm = lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_").replace("_aug_", "_august_")
    toml_names = {norm(v["description"]) for v in toml.values()}
    test_names = re.findall(r'TEST_CASE\("([^"]+)"', test_src)
    check("every test case has a tests.toml entry", [], [n for n in test_names if norm(n) not in toml_names])
    results["observation_tests_toml_without_test"] = sorted(toml_names - {norm(n) for n in test_names})

    with tempfile.TemporaryDirectory(prefix="r20-t010-") as tmp:
        def fresh_copy(label):
            work = Path(tmp) / label / EXERCISE.name  # directory name = target name
            shutil.copytree(EXERCISE, work)  # includes dotfiles
            for ex_file in examples:
                dst = next(p for p in solution if p.suffix == ex_file.suffix)
                shutil.copyfile(ex_file, work / dst.relative_to(EXERCISE))
            return work

        # --- reference: all enabled cases ---
        work = fresh_copy("reference")
        check("dotfiles copied", True, (work / ".meta" / "tests.toml").exists())
        rc, cases, xml = build_and_test(work, "reference")
        (OUT / "catch-report.xml").write_text((xml if rc is not None else "").replace(tmp, "<tmp>"))
        results["executed"] = len(cases)
        print(f"executed cases: {len(cases)}")
        check("reference: test executable exit code", 0, rc)
        check("non-zero test run", True, len(cases) > 0)
        check("executed count == TEST_CASEs in test file", len(test_names), len(cases))
        check("all executed cases pass", [], sorted(n for n, ok in cases.items() if not ok))
        for name in NAMED_CASES:
            check(f"named case passes: {name}", True, cases.get(name))
        results["tests_toml"] = {"entries": len(toml), "included": len(included),
                                 "with_test_case": len(cases)}

        # --- reproduce the three cases against the reference ---
        probe = Path(tmp) / "probe"
        probe.mkdir()
        shutil.copyfile(work / "meetup.h", probe / "meetup.h")
        (probe / "probe.cpp").write_text(PROBE)
        (probe / "CMakeLists.txt").write_text(PROBE_CMAKE)
        rc1, _, _ = run(["cmake", "-S", ".", "-B", "build"], cwd=probe)
        rc2, _, err = run(["cmake", "--build", "build"], cwd=probe)
        check("probe builds", [0, 0], [rc1, rc2])
        exe = probe / "build" / "probe"
        rc, out, _ = run([str(exe)]) if exe.exists() else (None, "", "")
        check("probe exit code", 0, rc)
        reproduced = dict(zip(NAMED_CASES, out.split()))
        results["reproduced_with_reference"] = reproduced
        for name in NAMED_CASES:
            check(f"reference reproduces {name}", inputs[name]["expected"], reproduced.get(name))

        # --- mutants: the tests must reject off-by-one search starts ---
        results["mutants"] = {}
        for label, replacement in MUTANTS.items():
            work = fresh_copy(label)
            src = (work / "meetup.h").read_text()
            check(f"mutant {label}: applies once", 1, src.count(TEENTH_CALL))
            (work / "meetup.h").write_text(src.replace(TEENTH_CALL, replacement))
            rc, cases, _ = build_and_test(work, f"mutant {label}")
            failed = sorted(n for n, ok in cases.items() if not ok)
            check(f"mutant {label}: test executable exits non-zero", True, rc not in (0, None))
            check(f"mutant {label}: a named case fails", True, bool(set(failed) & set(NAMED_CASES)))
            results["mutants"][label] = {"replacement": replacement, "exit": rc,
                                         "failed_named": sorted(set(failed) & set(NAMED_CASES)),
                                         "failed_total": len(failed)}
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


def safe_main():
    """Any unexpected error is recorded as a failure and results.json is still written."""
    try:
        return main()
    except Exception as exc:  # noqa: BLE001 - report, never crash without evidence
        import traceback
        traceback.print_exc()
        check("check ran to completion", "no exception", f"{type(exc).__name__}: {exc}")
        return finish()


if __name__ == "__main__":
    sys.exit(safe_main())
