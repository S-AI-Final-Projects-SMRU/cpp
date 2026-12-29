#!/usr/bin/env python3
"""Focused regeneration check for the leap exercise (R20-T002).

The C++ track has no test-code generator. The generation path is:

    problem-specifications/exercises/leap/canonical-data.json
        --(bin/configlet sync --tests)-->  exercises/practice/leap/.meta/tests.toml   (generated)
        --(maintainer, by hand)-------->   exercises/practice/leap/leap_test.cpp      (maintained)

This script:
  1. runs `configlet sync --tests include --update --yes --offline -e leap` in two
     fresh temporary copies of the track and compares the resulting tests.toml and
     leap_test.cpp (after timestamp normalisation, see TIMESTAMP_RE);
  2. checks the regenerated files are identical to the committed ones;
  3. maps every included tests.toml UUID to exactly one tagged TEST_CASE in
     leap_test.cpp and checks its year and expected value against canonical-data.json,
     so no case can be silently dropped.

If configlet is missing it runs bin/fetch-configlet (set R20_NO_FETCH=1 to skip).
If configlet or the problem-specifications cache still cannot be obtained (e.g.
no network), steps 1-2 are skipped with a clear message and the tool falls back
to step 3 alone, checking expected values against the leap rule instead of
canonical-data.json. The report's "mode" says which path ran.

Usage: python3 tools/course_checks/r20-t002.py [--json OUT] [--offline]
Exit status is non-zero on any failure.
"""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SLUG = "leap"
EX_REL = Path("exercises") / "practice" / SLUG
COMPARED = [EX_REL / ".meta" / "tests.toml", EX_REL / "leap_test.cpp"]
# configlet writes no timestamp today; this strips one if a future version adds
# a "generated at/on <date>" line, so only that difference is tolerated.
TIMESTAMP_RE = re.compile(
    r"^.*\b(?:re)?generated\s+(?:at|on)\b.*\d{4}-\d{2}-\d{2}.*$",
    re.IGNORECASE | re.MULTILINE,
)
TEST_RE = re.compile(
    r'TEST_CASE\(\s*"([^"]+)"\s*,\s*"\[([0-9a-f-]{36})\]"\s*\)\s*\{\s*'
    r"REQUIRE\(\s*(!?)\s*leap::is_leap_year\(\s*(-?\d+)\s*\)\s*\)\s*;",
)
COPY_IGNORE = shutil.ignore_patterns(
    ".git", "build", "build_*", "work", "CMakeFiles", "CMakeCache.txt", "*.swp"
)


class Report:
    def __init__(self):
        self.assertions = []
        self.data = {}

    def check(self, name, expected, actual):
        ok = expected == actual
        self.assertions.append(
            {"name": name, "expected": expected, "actual": actual, "pass": ok}
        )
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: expected={expected!r} actual={actual!r}")
        return ok

    @property
    def failures(self):
        return [a["name"] for a in self.assertions if not a["pass"]]


def run(cmd, cwd=None):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def find_configlet():
    for cand in (os.environ.get("CONFIGLET"), ROOT / "bin" / "configlet",
                 shutil.which("configlet")):
        if cand and Path(cand).is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


def cache_dir():
    """configlet's problem-specifications cache (nim getCacheDir)."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "exercism" / "configlet" / "problem-specifications"


def normalise(text):
    stripped, n = TIMESTAMP_RE.subn("", text)
    return stripped, n


def regenerate(configlet, label, report):
    with tempfile.TemporaryDirectory(prefix=f"r20-t002-{label}-") as tmp:
        copy = Path(tmp) / "track"
        shutil.copytree(ROOT, copy, ignore=COPY_IGNORE)
        cmd = [configlet, "sync", "--tests", "include", "--update", "--yes",
               "--offline", "-e", SLUG]
        rc, out, err = run(cmd, cwd=copy)
        report.check(f"{label}: configlet sync --update exit code", 0, rc)
        rc2, out2, _ = run([configlet, "sync", "--tests", "--offline", "-e", SLUG], cwd=copy)
        report.check(f"{label}: configlet reports tests up to date", True,
                     rc2 == 0 and "up-to-date" in out2)
        files = {}
        for rel in COMPARED:
            files[rel.as_posix()] = (copy / rel).read_text()
        return {"command": " ".join(cmd[1:]), "stdout": (out + err).strip(), "files": files}


def parse_tests(text):
    return [
        {"name": n, "uuid": u, "year": int(y), "expected": neg != "!"}
        for n, u, neg, y in TEST_RE.findall(text)
    ]


def ensure_configlet(report):
    """Find configlet; if missing, fetch it with the track script (unless R20_NO_FETCH=1)."""
    configlet = find_configlet()
    if configlet:
        report.data["configlet_source"] = "found"
        return configlet
    if os.environ.get("R20_NO_FETCH") == "1":
        report.data["configlet_source"] = "missing (R20_NO_FETCH=1)"
        return None
    print("configlet not found; running bin/fetch-configlet ...", flush=True)
    rc, out, err = run(["bash", str(ROOT / "bin" / "fetch-configlet")], cwd=ROOT)
    if rc != 0:
        print(f"bin/fetch-configlet failed (exit {rc}):\n{out}{err}", flush=True)
    configlet = find_configlet()
    report.data["configlet_source"] = "fetched" if configlet else f"fetch failed (exit {rc})"
    return configlet


def portable(path):
    path = Path(path)
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return f"<configlet cache>/{path.name}" if "configlet" in path.parts else path.name


def leap_rule(year):
    """Independent restatement of the specification, used for the fallback."""
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", help="write the report to this file")
    ap.add_argument("--offline", action="store_true",
                    help="do not refresh the problem-specifications cache first")
    args = ap.parse_args()
    report = Report()

    # --- 1. regeneration round trip, when configlet and its cache are available ---
    canonical, fallback_reason = None, None
    configlet = ensure_configlet(report)
    if configlet is None:
        fallback_reason = f"configlet unavailable ({report.data['configlet_source']})"
    else:
        rc, ver, _ = run([configlet, "--version"])
        report.data["configlet"] = {"path": portable(configlet), "version": ver.strip()}
        # Refresh (or first clone) the cache once; both generations then read it offline.
        if not args.offline:
            rc, out, err = run([configlet, "sync", "--tests", "-e", SLUG], cwd=ROOT)
            report.data["cache_refresh_exit"] = rc
            if rc not in (0, 1):  # 1 = "not in sync" is fine; the cache was still updated
                print(f"configlet cache refresh failed (exit {rc}):\n{out}{err}", flush=True)
        specs = cache_dir()
        rc, head, _ = run(["git", "-C", str(specs), "rev-parse", "HEAD"])
        if rc != 0:
            fallback_reason = "problem-specifications cache not available (no network?)"
        else:
            report.data["problem_specifications"] = {"path": portable(specs), "commit": head.strip()}
            gens = [regenerate(configlet, f"gen{i}", report) for i in (1, 2)]
            report.data["generations"] = [{k: v for k, v in g.items() if k != "files"} for g in gens]
            norm_counts = {}
            for rel in COMPARED:
                key = rel.as_posix()
                a, na = normalise(gens[0]["files"][key])
                b, nb = normalise(gens[1]["files"][key])
                committed, nc = normalise((ROOT / rel).read_text())
                norm_counts[key] = {"gen1": na, "gen2": nb, "committed": nc}
                report.check(f"gen1 == gen2: {key}", True, a == b)
                report.check(f"generated == committed: {key}", True, a == committed)
            report.data["timestamp_lines_normalised"] = norm_counts
            canonical = {
                c["uuid"]: c
                for c in json.loads((specs / "exercises" / SLUG / "canonical-data.json").read_text())["cases"]
            }
    report.data["mode"] = "regeneration" if fallback_reason is None else "fallback"
    if fallback_reason:
        print(f"REGENERATION SKIPPED: {fallback_reason}.\n"
              "Falling back to validating the committed tests.toml against leap_test.cpp "
              "(and expected values against the leap rule). Run bin/fetch-configlet with "
              "network access for the full regeneration check.", flush=True)
        report.data["fallback_reason"] = fallback_reason

    # --- 2. case-to-output mapping: tests.toml (included) -> TEST_CASE -> expected ---
    toml = tomllib.loads((ROOT / COMPARED[0]).read_text())
    included = [u for u, v in toml.items() if v.get("include", True)]
    tests = parse_tests((ROOT / COMPARED[1]).read_text())
    by_uuid = {}
    for t in tests:
        by_uuid.setdefault(t["uuid"], []).append(t)
    raw_cases = len(re.findall(r"\bTEST_CASE\(", (ROOT / COMPARED[1]).read_text()))
    report.check("every TEST_CASE parsed (tagged, one REQUIRE)", raw_cases, len(tests))
    report.check("tagged UUIDs == included tests.toml UUIDs", sorted(included), sorted(by_uuid))

    mapping = []
    for uuid in included:
        found = by_uuid.get(uuid, [])
        row = {"uuid": uuid, "description": toml[uuid]["description"],
               "test": found[0]["name"] if found else None}
        report.check(f"{uuid[:8]} has exactly one test", 1, len(found))
        if found:
            row.update(year=found[0]["year"], expected=found[0]["expected"])
            report.check(f"{uuid[:8]} expected matches the leap rule",
                         leap_rule(found[0]["year"]), found[0]["expected"])
        if canonical is not None:
            canon = canonical.get(uuid)
            report.check(f"{uuid[:8]} present in canonical data", True, canon is not None)
            if canon and found:
                report.check(f"{uuid[:8]} year matches canonical",
                             canon["input"]["year"], found[0]["year"])
                report.check(f"{uuid[:8]} expected matches canonical",
                             canon["expected"], found[0]["expected"])
        mapping.append(row)
    report.data["mapping"] = mapping
    report.data["counts"] = {"tests_toml_included": len(included),
                             "tests_toml_total": len(toml), "test_cases": len(tests)}
    print(f"mode: {report.data['mode']}; cases: {len(included)} included in tests.toml, "
          f"{len(tests)} TEST_CASEs")
    return finish(report, args)


def finish(report, args):
    report.data.update(
        tool=Path(__file__).relative_to(ROOT).as_posix(),
        python=sys.version.split()[0],
        platform=platform.platform(),
        assertions=report.assertions,
        failures=report.failures,
        status="fail" if report.failures else "pass",
    )
    if args.json:
        Path(args.json).write_text(json.dumps(report.data, indent=2) + "\n")
    print(f"{len(report.assertions)} assertions, {len(report.failures)} failed")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
