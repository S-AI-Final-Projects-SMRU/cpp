#!/usr/bin/env python3
"""R20-T009 check: the isolated high-scores runner (tools/course_checks/r20-t009.py).

Runs the runner in five scenarios and, independently of the runner, hashes the
learner files (config `solution` + `test`) before and after every run:

  real reference      -> exit 0, all 12 cases run and pass (named cases included)
  failing reference   -> exit 1 (a reference whose latest_score returns the first
                         score; "Latest score" fails)
  empty selection     -> exit 2 (test spec matches nothing, 0 cases)
  learner stub        -> exit 1 (the stub is still unsolved)
  interrupted run     -> SIGINT while building: exit 130
For every scenario: learner hashes identical, the runner's temporary directory
removed, and the reported case count equals an independent count.

Base ref: $R20_BASE_REF, else `git merge-base HEAD origin/main`, then
origin/main, then main; if none resolves the check fails with a clear message.
The working tree is never modified. Exit status is non-zero on any failure.
"""

import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises" / "practice" / "high-scores"
META = EXERCISE / ".meta"
OUT = Path(__file__).resolve().parent
RUNNER = ROOT / "tools" / "course_checks" / "r20-t009.py"
MAINT = ROOT / "docs" / "maintenance" / "high-scores.md"
BASE_ENV = "R20_BASE_REF"
BASE_CANDIDATES = ["merge-base:origin/main", "origin/main", "main"]
NAMED_CASES = ["List of scores", "Latest score", "Personal best"]
FAILING_MUTATION = ("int HighScores::latest_score() { return scores.back(); }",
                    "int HighScores::latest_score() { return scores.front(); }")

failures = []
results = {"assertions": [], "scenarios": {}}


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


def hashes(files):
    return {p: hashlib.sha256((EXERCISE / p).read_bytes()).hexdigest()
            for p in files["solution"] + files["test"]}


def scenario(label, args, expected_exit, files, expected_cases=None):
    before = hashes(files)
    report_path = OUT / f"runner-{label}.json"
    rc, out, err = run([sys.executable, str(RUNNER), *args, "--json", str(report_path)])
    after = hashes(files)
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    workdir = report.get("workdir") or (re.search(r"workdir: (\S+)", out) or [None, None])[1]
    check(f"{label}: runner exit status", expected_exit, rc)
    check(f"{label}: learner hashes identical before/after", before, after)
    check(f"{label}: temporary directory removed", False, bool(workdir and Path(workdir).exists()))
    if expected_cases is not None:
        check(f"{label}: executed case count", expected_cases, report.get("executed"))
    report_path.write_text(json.dumps(_portable(report), indent=2) + "\n")
    results["scenarios"][label] = {"args": _portable(args), "exit": rc, "stdout": _portable(out),
                                   "executed": report.get("executed"),
                                   "failed": report.get("failed")}
    return rc, report


def _portable(obj):
    """Strip machine-specific temp paths from evidence."""
    text = json.dumps(obj)
    text = re.sub(r"/(?:private/)?(?:var|tmp)/[^\"\s]*?r20-t009-[A-Za-z0-9_-]+", "<tmp>/r20-t009-XXXX", text)
    return json.loads(text)


def main():
    config = json.loads((META / "config.json").read_text())
    files = config["files"]
    solution = [EXERCISE / p for p in files["solution"]]
    test_src = (EXERCISE / files["test"][0]).read_text()
    toml = tomllib.loads((META / "tests.toml").read_text())
    included = [u for u, v in toml.items() if v.get("include", True)]
    independent_count = test_src.count("TEST_CASE(")
    results["inputs"] = {
        "config": str((META / "config.json").relative_to(ROOT)), "files": files,
        "runner": str(RUNNER.relative_to(ROOT)), "failing_mutation": FAILING_MUTATION,
        "test_cases_in_file": independent_count, "tests_toml_included": len(included),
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
    check("TEST_CASE count == included tests.toml cases", len(included), independent_count)

    # 1. real reference
    _, rep = scenario("real-reference", [], 0, files, independent_count)
    names = {c["name"]: c["pass"] for c in rep.get("cases", [])}
    check("real-reference: non-zero test run", True, len(names) > 0)
    check("real-reference: all cases pass", [], sorted(n for n, ok in names.items() if not ok))
    for name in NAMED_CASES:
        check(f"real-reference: named case passes: {name}", True, names.get(name))

    with tempfile.TemporaryDirectory(prefix="r20-t009-check-") as tmp:
        # 2. deliberately failing reference
        bad = Path(tmp) / "failing-reference"
        bad.mkdir()
        for rel in files["example"]:
            (bad / Path(rel).name).write_text((EXERCISE / rel).read_text())
        src = (bad / "example.cpp").read_text()
        check("failing reference: mutation applies once", 1, src.count(FAILING_MUTATION[0]))
        (bad / "example.cpp").write_text(src.replace(*FAILING_MUTATION))
        _, rep = scenario("failing-reference", ["--reference-dir", str(bad)], 1, files,
                          independent_count)
        check("failing-reference: 'Latest score' is among the failures", True,
              "Latest score" in (rep.get("failed") or []))

    # 3. empty selection
    scenario("empty-selection", ["--filter", "[no-such-tag]"], 2, files, 0)

    # 4. learner stub: still unsolved
    _, rep = scenario("learner-stub", ["--stub"], 1, files, independent_count)
    check("learner-stub: some cases fail (unsolved)", True, len(rep.get("failed") or []) > 0)

    # 5. interrupted run: SIGINT while the build is running
    before = hashes(files)
    report_path = OUT / "runner-interrupted.json"
    proc = subprocess.Popen([sys.executable, str(RUNNER), "--json", str(report_path)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    first = proc.stdout.readline()
    m = re.search(r"workdir: (\S+)", first)
    workdir = Path(m.group(1)) if m else None
    cache = workdir / EXERCISE.name / "build" / "CMakeCache.txt" if workdir else None
    deadline = time.time() + 120
    while cache and not cache.exists() and proc.poll() is None and time.time() < deadline:
        time.sleep(0.05)
    interrupted_during_run = proc.poll() is None
    check("interrupted: signal sent while the runner was still working", True, interrupted_during_run)
    proc.send_signal(signal.SIGINT)
    rest, _ = proc.communicate(timeout=120)
    after = hashes(files)
    check("interrupted: runner exit status", 130, proc.returncode)
    check("interrupted: learner hashes identical before/after", before, after)
    check("interrupted: temporary directory removed", False, bool(workdir and workdir.exists()))
    if report_path.exists():
        report_path.write_text(json.dumps(_portable(json.loads(report_path.read_text())), indent=2) + "\n")
    results["scenarios"]["interrupted"] = {"exit": proc.returncode,
                                           "stdout": _portable(first + rest)}

    maint = MAINT.read_text() if MAINT.exists() else ""
    check("maintenance page documents the command and requirements", True,
          all(k in maint for k in ("python3 tools/course_checks/r20-t009.py", "CMake",
                                   "Exit status", "C++17")))
    return finish()


def finish():
    results["status"] = "fail" if failures else "pass"
    results["failures"] = failures
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n{len(results['assertions'])} assertions, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
