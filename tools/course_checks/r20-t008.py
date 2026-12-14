#!/usr/bin/env python3
"""Validate the `files` object of an exercise's .meta/config.json (R20-T008).

For each role in `files` (required: solution, test, and the reference role:
`example` for practice exercises, `exemplar` for concept exercises; optional:
editor, invalidator) every entry must be:
  * a non-empty string holding a relative path (not absolute);
  * free of parent traversal (no `..` component);
  * inside the exercise directory after resolving symlinks;
  * an existing regular file;
  * listed in only one role.

For the C++ track it also checks that the declared files agree with the CMake
convention the build actually uses (the build does not read config.json):
  * the exercise CMakeLists.txt compiles  <file>_test.cpp, <file>.cpp if present,
    and <file>.h when it names `${file}.h` (practice exercises), where <file> is
    the directory name with '-' replaced by '_';
  * the root CMakeLists.txt substitutes the reference by renaming
    .meta/example.cpp / .meta/example.h  (practice) or  .meta/exemplar.*  (concept).

Usage:
    python3 tools/course_checks/r20-t008.py [EXERCISE_DIR ...] [--json OUT]
Default EXERCISE_DIR: exercises/practice/protein-translation.
Exits 1 if any error is found; each error carries a machine-readable code.
"""

import argparse
import json
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "exercises" / "practice" / "protein-translation"
# Practice exercises declare their reference as `example`, concept exercises as
# `exemplar`; `editor` and `invalidator` are optional for both.
KNOWN_ROLES = ("solution", "test", "example", "exemplar", "editor", "invalidator")


def reference_role(exercise_dir):
    return "exemplar" if Path(exercise_dir).parent.name == "concept" else "example"


def err(code, role, path, detail):
    return {"code": code, "role": role, "path": path, "detail": detail}


def validate(exercise_dir):
    exercise_dir = Path(exercise_dir)
    base = exercise_dir.resolve()
    errors, resolved = [], {}
    config_path = exercise_dir / ".meta" / "config.json"
    if not config_path.is_file():
        return {"exercise": str(exercise_dir), "errors": [
            err("CONFIG_MISSING", None, ".meta/config.json", "file not found")], "files": {}}
    try:
        config = json.loads(config_path.read_text())
    except json.JSONDecodeError as exc:
        return {"exercise": str(exercise_dir), "errors": [
            err("CONFIG_INVALID_JSON", None, ".meta/config.json", str(exc))], "files": {}}
    files = config.get("files")
    if not isinstance(files, dict):
        return {"exercise": str(exercise_dir), "errors": [
            err("FILES_NOT_OBJECT", None, None, "`files` must be an object")], "files": {}}

    ref_role = reference_role(exercise_dir)
    for role in ("solution", "test", ref_role):
        if not files.get(role):
            errors.append(err("ROLE_MISSING", role, None, "required role is absent or empty"))
    for role in files:
        if role not in KNOWN_ROLES:
            errors.append(err("ROLE_UNKNOWN", role, None, "not an Exercism file role"))

    seen = {}
    for role, entries in files.items():
        if not isinstance(entries, list):
            errors.append(err("ROLE_NOT_LIST", role, None, "role must be a list of paths"))
            continue
        for entry in entries:
            if not isinstance(entry, str) or not entry.strip():
                errors.append(err("PATH_NOT_STRING", role, repr(entry), "path must be a non-empty string"))
                continue
            pure = PurePosixPath(entry.replace("\\", "/"))
            if pure.is_absolute() or (len(entry) > 1 and entry[1] == ":"):
                errors.append(err("PATH_ABSOLUTE", role, entry, "path must be relative to the exercise"))
                continue
            if ".." in pure.parts:
                errors.append(err("PATH_PARENT_TRAVERSAL", role, entry, "`..` is not allowed"))
                continue
            target = (exercise_dir / pure).resolve()
            if not target.is_relative_to(base):
                errors.append(err("PATH_OUTSIDE_EXERCISE", role, entry,
                                  f"resolves to {target}, outside {base}"))
                continue
            if not target.exists():
                errors.append(err("FILE_MISSING", role, entry, "declared file does not exist"))
                continue
            if not target.is_file():
                errors.append(err("NOT_A_FILE", role, entry, "declared path is not a regular file"))
                continue
            key = target.relative_to(base).as_posix()
            if key in seen and seen[key] != role:
                errors.append(err("PATH_IN_TWO_ROLES", role, entry, f"also listed as {seen[key]}"))
            seen.setdefault(key, role)
            resolved.setdefault(role, []).append(key)

    rejected = {e["path"] for e in errors if e["path"]}
    errors += convention_errors(exercise_dir, files, rejected)
    return {"exercise": str(exercise_dir), "errors": errors, "files": resolved}


def convention_errors(exercise_dir, files, rejected=frozenset()):
    """C++ track: config must name the files CMake actually builds and substitutes.

    The exercise CMakeLists.txt compiles <file>_test.cpp, <file>.cpp if it exists,
    and <file>.h only if `${file}.h` appears in it (practice exercises; concept
    tests #include the .cpp instead). The root CMakeLists.txt renames
    .meta/<example|exemplar>.{h,cpp} over those names to build the reference.
    """
    errors = []
    stem = exercise_dir.name.replace("-", "_")
    role = reference_role(exercise_dir)
    ref_stem = role  # file stem matches the role name: example.* / exemplar.*
    cmake = exercise_dir / "CMakeLists.txt"
    builds_header = cmake.is_file() and "${file}.h" in cmake.read_text()
    main_ext = ".h" if builds_header else ".cpp"

    def check_role(role_name, allowed, required, also=()):
        # `also`: roles that may hold the file instead (an `editor` file is a
        # read-only learner file, e.g. a provided header).
        declared = set(files.get(role_name) or [])
        for extra_role in also:
            declared |= set(files.get(extra_role) or [])
        missing = sorted(p for p in required if p not in declared)
        if missing:
            errors.append(err("CMAKE_CONVENTION_MISMATCH", role_name, ", ".join(missing),
                              f"CMake builds this file; config declares {sorted(declared)}"))
        # Entries already rejected by path validation are reported once, there.
        extra = sorted(declared - set(allowed) - set(rejected))
        if extra:
            errors.append(err("CMAKE_CONVENTION_MISMATCH", role_name, ", ".join(extra),
                              f"not used by CMake, which expects only {sorted(allowed)}"))

    check_role("test", {f"{stem}_test.cpp"}, {f"{stem}_test.cpp"})
    check_role("solution", {f"{stem}.h", f"{stem}.cpp"}, {f"{stem}{main_ext}"}, also=("editor",))
    check_role(role, {f".meta/{ref_stem}.h", f".meta/{ref_stem}.cpp"},
               {f".meta/{ref_stem}{main_ext}"})
    return errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("exercise", nargs="*", default=[str(DEFAULT)])
    ap.add_argument("--json", help="write the report to this file")
    args = ap.parse_args(argv)
    reports = [validate(Path(e)) for e in args.exercise]
    for r in reports:
        status = "OK" if not r["errors"] else f"{len(r['errors'])} error(s)"
        print(f"{r['exercise']}: {status}")
        for role, paths in r["files"].items():
            print(f"  {role}: {', '.join(paths)}")
        for e in r["errors"]:
            print(f"  [{e['code']}] role={e['role']} path={e['path']}: {e['detail']}")
    if args.json:
        Path(args.json).write_text(json.dumps(reports, indent=2) + "\n")
    return 1 if any(r["errors"] for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
