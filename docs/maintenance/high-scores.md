# high-scores: isolated test runner

`tools/course_checks/r20-t009.py` runs the high-scores tests against the
maintained reference without touching the unsolved learner files.

## Command

```bash
python3 tools/course_checks/r20-t009.py                    # reference, all 12 cases
python3 tools/course_checks/r20-t009.py --filter '[latest]'   # Catch2 test spec (tag or name)
python3 tools/course_checks/r20-t009.py --stub             # the learner stub as-is (expected to fail)
python3 tools/course_checks/r20-t009.py --reference-dir DIR    # use DIR/example.cpp and DIR/example.h instead
python3 tools/course_checks/r20-t009.py --json report.json # also write a JSON report
```

Output: the temporary directory it used, then
`executed N case(s), passed P, failed F`, plus the name of each failing case.

## What it does

1. Reads `exercises/practice/high-scores/.meta/config.json`: `solution`
   (`high_scores.cpp`, `high_scores.h`), `test` (`high_scores_test.cpp`) and
   `example` (`.meta/example.cpp`, `.meta/example.h`).
2. Records SHA-256 hashes of the learner files (`solution` + `test`).
3. Copies the exercise, dotfiles included, into a new temporary directory, and
   copies each `example` file over the `solution` file with the same extension,
   **in the copy only**.
4. Runs `cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON`, then
   `cmake --build build --target high-scores`. It builds only the test
   executable, because the default target also runs every test during the
   build. That would ignore `--filter` and blur a compile error with a failing
   test.
5. Runs `build/high-scores -r xml [filter]` and counts the `<TestCase>` results.
6. Removes the temporary directory in a `finally` block. SIGINT and SIGTERM are
   turned into an exception, so cleanup also runs on Ctrl-C. It then re-hashes
   the learner files.

## Exit status

| Code | Meaning |
|---|---|
| 0 | at least one case ran, and every selected case passed |
| 1 | at least one assertion failed (or the test executable exited non-zero) |
| 2 | zero test cases ran, for example a filter that matches nothing |
| 3 | setup, configure or compile error (the message includes the build output) |
| 4 | learner files changed during the run |
| 130 | interrupted by SIGINT/SIGTERM; the temporary copy is still removed |

## Requirements

- Python 3.11 or newer (standard library only).
- CMake 3.5.1 or newer, the minimum in the exercise `CMakeLists.txt`.
  Tested with CMake 4.5.1.
- A C++17 compiler; the exercise builds with `-Wall -Wextra -Wpedantic -Werror`.
  Tested with Apple clang 21.0.0.
- No network access, and no configlet: the runner only builds and runs the
  existing tests.

## Verification

`python3 work/R20-T009/check.py` runs the runner on the real reference (exit 0,
12/12), a deliberately failing reference (exit 1), an empty selection (exit 2),
the learner stub (exit 1, still unsolved) and a run interrupted with SIGINT
during the build (exit 130). Around every run it hashes the learner files
itself and confirms the temporary directory was removed.
