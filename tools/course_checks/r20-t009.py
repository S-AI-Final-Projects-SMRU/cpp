#!/usr/bin/env python3
"""Isolated test runner for exercises/practice/high-scores (R20-T009).

Runs the exercise tests against the maintained reference in a temporary copy, so
the unsolved learner files are never touched:

  1. hash the learner files (config `solution` + `test`);
  2. copy the exercise (including dotfiles) to a fresh temporary directory;
  3. substitute the reference (config `example`) over the stub in the copy only;
  4. cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON, then build only the test
     executable (so a compile error is not confused with a test failure);
  5. run the executable with the Catch2 XML reporter (optionally with a test
     spec), and count executed, passed and failed cases;
  6. remove the temporary directory (also on failure, Ctrl-C or SIGTERM) and
     re-hash the learner files.

Exit status:
  0   every selected case passed (at least one ran)
  1   at least one assertion failed
  2   zero test cases ran (e.g. the selection matched nothing)
  3   setup, configure or compile error
  4   learner files changed during the run
  130 interrupted (SIGINT/SIGTERM); the temporary copy is still removed

Usage:
  python3 tools/course_checks/r20-t009.py [--filter SPEC] [--reference-dir DIR]
                                          [--stub] [--json OUT]
"""

import argparse
import hashlib
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises" / "practice" / "high-scores"

EXIT_OK, EXIT_FAILED, EXIT_NO_TESTS, EXIT_SETUP, EXIT_LEARNER_CHANGED = 0, 1, 2, 3, 4
EXIT_INTERRUPTED = 130


class Interrupted(Exception):
    pass


def _on_signal(signum, _frame):
    raise Interrupted(signal.Signals(signum).name)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def learner_hashes(exercise, files):
    return {p: sha256(exercise / p) for p in files["solution"] + files["test"]}


def run(cmd, cwd):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def execute(args, report):
    config = json.loads((EXERCISE / ".meta" / "config.json").read_text())
    files = config["files"]
    report["files"] = files
    before = learner_hashes(EXERCISE, files)
    report["learner_hashes_before"] = before

    tmp = Path(tempfile.mkdtemp(prefix="r20-t009-"))
    report["workdir"] = str(tmp)
    print(f"workdir: {tmp}", flush=True)
    try:
        work = tmp / EXERCISE.name
        shutil.copytree(EXERCISE, work)  # copytree includes dotfiles
        if not args.stub:
            ref_dir = Path(args.reference_dir) if args.reference_dir else EXERCISE
            for rel in files["example"]:
                src = ref_dir / Path(rel).name if args.reference_dir else EXERCISE / rel
                dst = next(s for s in files["solution"] if Path(s).suffix == Path(rel).suffix)
                if not src.is_file():
                    report["error"] = f"reference file not found: {src}"
                    return EXIT_SETUP
                shutil.copyfile(src, work / dst)
                report.setdefault("substituted", []).append(f"{src.name} -> {dst}")

        rc, out = run(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], work)
        report["configure_exit"] = rc
        if rc:
            report["error"] = "cmake configure failed:\n" + out[-2000:]
            return EXIT_SETUP
        # Build only the test executable. The default ALL target would also run
        # every test as part of the build, which ignores --filter and hides the
        # difference between a compile error and a failing test.
        rc, out = run(["cmake", "--build", "build", "--target", EXERCISE.name], work)
        report["build_exit"] = rc
        if rc:
            report["error"] = "build failed:\n" + out[-2000:]
            return EXIT_SETUP

        cmd = [str(work / "build" / EXERCISE.name), "-r", "xml"]
        if args.filter:
            cmd.append(args.filter)
        proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
        report["test_executable_exit"] = proc.returncode
        cases = []
        try:
            for tc in ET.fromstring(proc.stdout).iter("TestCase"):
                res = tc.find("OverallResult")
                cases.append({"name": tc.get("name"), "tags": tc.get("tags"),
                              "pass": res is not None and res.get("success") == "true"})
        except ET.ParseError as exc:
            report["error"] = f"could not parse Catch2 XML: {exc}"
            return EXIT_SETUP
        report["cases"] = cases
        executed = len(cases)
        failed = [c["name"] for c in cases if not c["pass"]]
        report["executed"], report["failed"] = executed, failed
        print(f"executed {executed} case(s), passed {executed - len(failed)}, failed {len(failed)}")
        for name in failed:
            print(f"  FAILED: {name}")
        if executed == 0:
            print("no test cases ran")
            return EXIT_NO_TESTS
        if failed or proc.returncode != 0:
            return EXIT_FAILED
        return EXIT_OK
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        report["workdir_removed"] = not tmp.exists()
        after = learner_hashes(EXERCISE, files)
        report["learner_hashes_after"] = after
        report["learner_unchanged"] = after == before


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--filter", help="Catch2 test spec, e.g. '[latest]' or 'Personal best'")
    ap.add_argument("--reference-dir",
                    help="directory holding replacement example.cpp/example.h (default: .meta)")
    ap.add_argument("--stub", action="store_true",
                    help="run the learner stub as-is instead of the reference")
    ap.add_argument("--json", help="write a JSON report to this file")
    args = ap.parse_args(argv)

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    report = {"exercise": str(EXERCISE.relative_to(ROOT)), "filter": args.filter,
              "reference_dir": args.reference_dir, "stub": args.stub}
    try:
        code = execute(args, report)
    except Interrupted as exc:
        print(f"interrupted by {exc}", flush=True)
        report["interrupted"] = str(exc)
        code = EXIT_INTERRUPTED
    if not report.get("learner_unchanged", True):
        print("ERROR: learner files changed during the run")
        code = EXIT_LEARNER_CHANGED
    if report.get("error"):
        print(report["error"])
    report["exit_status"] = code
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
