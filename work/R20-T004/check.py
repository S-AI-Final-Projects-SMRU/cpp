#!/usr/bin/env python3
"""R20-T004 check: readability refactor of rail-fence-cipher encode.

* Builds the refactored reference in a temporary copy with all tests enabled and
  checks exit codes, test counts and the named encode cases.
* Before/after differential: compiles the base and the refactored
  .meta/example.cpp into the same driver and compares encode/decode outputs on
  every enabled test input plus a sweep of lengths 0..40 and 1..12 rails.
* No public API change or new dependency: example.h unchanged, same #include set,
  same function signatures; only .meta/example.cpp changed in the exercise.
* The learner stub is unchanged and still unsolved (its build fails).
* Writes a trace of encode for the named cases (work/R20-T004/trace.md).

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
The working tree is never modified. Exit status is non-zero on any failure.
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
EXERCISE = ROOT / "exercises" / "practice" / "rail-fence-cipher"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = {
    "encode with two rails": ("XOXOXOXOXOXOXOXOXO", 2, "XXXXXXXXXOOOOOOOOO"),
    "encode with three rails": ("WEAREDISCOVEREDFLEEATONCE", 3, "WECRLTEERDSOEEFEAOCAIVDEN"),
    "encode with ending in the middle": ("EXERCISES", 4, "ESXIEECSR"),
}
EXPECTED_TESTS = 6
DRIVER = r"""
#include <iostream>
#include <string>
#include "rail_fence_cipher.h"
int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        auto tab = line.find('\t');
        int rails = std::stoi(line.substr(0, tab));
        std::string text = line.substr(tab + 1);
        std::cout << rail_fence_cipher::encode(text, rails) << '\t'
                  << rail_fence_cipher::decode(text, rails) << '\n';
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
    shown = lambda v: v if not isinstance(v, (list, dict)) or len(str(v)) < 300 else f"<{len(v)} items>"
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


def git_show(base, path):
    rc, out, _ = run(["git", "show", f"{base}:{path.relative_to(ROOT).as_posix()}"], cwd=ROOT)
    return out if rc == 0 else None


def signatures(src):
    return sorted(re.findall(r"^std::string\s+\w+\([^)]*\)", src, re.MULTILINE))


def includes(src):
    return sorted(re.findall(r"^#include\s+\S+", src, re.MULTILINE))


def trace_encode(text, rails):
    """Python model of the refactored encode loop, recording the local state."""
    cycle = rails * 2 - 2
    rows, out = [], []
    for rail in range(rails):
        middle = 0 < rail < rails - 1
        picks = []
        down = rail
        while down < len(text):
            picks.append(("down", down, text[down]))
            if middle:
                up = down + cycle - rail * 2
                if up < len(text):
                    picks.append(("up", up, text[up]))
            down += cycle
        rows.append({"rail": rail, "is_middle_rail": middle, "picks": picks})
        out.extend(c for _, _, c in picks)
    return cycle, rows, "".join(out)


def sweep_inputs():
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdefghijklmn"
    lines = []
    for length in range(0, 41):
        for rails in range(1, 13):
            lines.append(f"{rails}\t{alphabet[:length]}")
    return lines


def compile_driver(tmp, label, example_src, header_src):
    d = Path(tmp) / f"driver-{label}"
    d.mkdir()
    (d / "rail_fence_cipher.h").write_text(header_src)
    (d / "rail_fence_cipher.cpp").write_text(example_src)
    (d / "driver.cpp").write_text(DRIVER)
    rc, _, err = run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I.",
                      "driver.cpp", "rail_fence_cipher.cpp", "-o", "driver"], cwd=d)
    check(f"{label}: driver compiles", 0, rc)
    if rc:
        print(err)
    return d / "driver"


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
        "python": sys.version.split()[0], "platform": platform.platform(),
        "cmake": first_line(["cmake", "--version"]), "cxx": first_line(["c++", "--version"]),
        "git": first_line(["git", "--version"]),
    }
    base, base_label = resolve_base()
    results["inputs"].update(base_ref=base_label, base_commit=base)
    print(f"base: {base_label} -> {base}")
    if not check("base ref resolved", True, base is not None):
        return finish()

    example_cpp = next(p for p in examples if p.suffix == ".cpp")
    example_h = next(p for p in examples if p.suffix == ".h")
    before_cpp, after_cpp = git_show(base, example_cpp), example_cpp.read_text()
    check("base example.cpp readable", True, before_cpp is not None)
    if before_cpp is None:
        return finish()

    # --- scope: one file, no API or dependency change ---
    rc, changed, _ = run(["git", "diff", "--name-only", base, "--",
                          EXERCISE.relative_to(ROOT).as_posix()], cwd=ROOT)
    check("only .meta/example.cpp changed in the exercise",
          [example_cpp.relative_to(ROOT).as_posix()], changed.split())
    check("example.h unchanged (public API)", git_show(base, example_h), example_h.read_text())
    check("same #include set (no new dependency)", includes(before_cpp), includes(after_cpp))
    check("same function signatures", signatures(before_cpp), signatures(after_cpp))
    check("refactor touches encode only (decode body identical)",
          before_cpp.split("std::string decode", 1)[1], after_cpp.split("std::string decode", 1)[1])
    check("invariant comment present in encode", True,
          "zigzag repeats every `cycle` letters" in after_cpp.split("std::string decode", 1)[0])

    rels = [p.relative_to(ROOT).as_posix() for p in solution]
    rc, _, _ = run(["git", "diff", "--quiet", base, "--", *rels], cwd=ROOT)
    check("learner stub unchanged vs base", 0, rc)

    # --- trace of the named cases (Python model of the refactored loop) ---
    trace_md = ["# encode trace for the named cases", "",
                "`cycle = 2 * num_rails - 2`; each rail emits its down-stroke letter at "
                "`down_pos` and, on a middle rail, its up-stroke letter at "
                "`up_pos = down_pos + cycle - 2 * rail`.", ""]
    results["trace"] = {}
    for name, (text, rails, expected) in NAMED_CASES.items():
        cycle, rows, model = trace_encode(text, rails)
        check(f"trace model reproduces '{name}'", expected, model)
        results["trace"][name] = {"input": text, "rails": rails, "cycle": cycle,
                                  "expected": expected, "rows": rows}
        trace_md += [f"## {name}: encode(\"{text}\", {rails}) == \"{expected}\"", "",
                     f"cycle = {cycle}", "", "| rail | middle? | picks (stroke:pos=char) | emitted |",
                     "|---|---|---|---|"]
        for r in rows:
            picks = ", ".join(f"{s}:{p}={c}" for s, p, c in r["picks"])
            trace_md.append(f"| {r['rail']} | {'yes' if r['is_middle_rail'] else 'no'} | {picks} | "
                            f"`{''.join(c for _, _, c in r['picks'])}` |")
        trace_md.append("")
    (OUT / "trace.md").write_text("\n".join(trace_md))

    with tempfile.TemporaryDirectory(prefix="r20-t004-") as tmp:
        # --- before/after differential ---
        header = example_h.read_text()
        drv_before = compile_driver(tmp, "before", before_cpp, header)
        drv_after = compile_driver(tmp, "after", after_cpp, header)
        test_inputs = [f"{r}\t{t}" for t, r, _ in NAMED_CASES.values()]
        test_src = tests[0].read_text()
        for m in re.finditer(r'(encode|decode)\(\s*"([^"]+)",\s*(\d+)\s*\)', test_src):
            test_inputs.append(f"{m.group(3)}\t{m.group(2)}")
        inputs = sorted(set(test_inputs)) + sweep_inputs()
        stdin = "\n".join(inputs) + "\n"
        if drv_before.exists() and drv_after.exists():
            rc_b, out_b, _ = run([str(drv_before)], stdin=stdin)
            rc_a, out_a, _ = run([str(drv_after)], stdin=stdin)
            check("before driver exit code", 0, rc_b)
            check("after driver exit code", 0, rc_a)
            lb, la = out_b.splitlines(), out_a.splitlines()
            check("differential: one output per input (before)", len(inputs), len(lb))
            mismatches = [(i, b, a) for i, b, a in zip(inputs, lb, la) if b != a]
            check("differential: before == after on every input", [], mismatches[:5])
            results["differential"] = {
                "inputs": len(inputs), "test_inputs": sorted(set(test_inputs)),
                "sweep": "lengths 0..40 x rails 1..12", "mismatches": len(mismatches),
                "test_input_outputs": [
                    {"input": i, "before": b, "after": a}
                    for i, b, a in zip(inputs, lb, la) if i in set(test_inputs)
                ],
            }
            print(f"differential: {len(inputs)} inputs, {len(mismatches)} mismatches")

        # --- build and run the refactored reference ---
        work = Path(tmp) / EXERCISE.name
        shutil.copytree(EXERCISE, work)
        for ex in examples:
            dst = next(p for p in solution if p.suffix == ex.suffix)
            shutil.copyfile(ex, work / dst.relative_to(EXERCISE))
        check("dotfiles copied", True, (work / ".meta" / "tests.toml").exists())
        rc, out, err = run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=work)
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

        # --- learner stub still unsolved: it must not build and pass ---
        stub = Path(tmp) / "stub" / EXERCISE.name
        shutil.copytree(EXERCISE, stub)
        run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=stub)
        rc, _, _ = run(["cmake", "--build", "build"], cwd=stub)
        check("learner stub still unsolved (build+tests fail)", True, rc != 0)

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
