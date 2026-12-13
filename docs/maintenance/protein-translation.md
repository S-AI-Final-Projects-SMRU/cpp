# protein-translation: file roles and metadata

## File-role map

`exercises/practice/protein-translation/.meta/config.json` declares these
files. All paths are relative to the exercise directory.

| Role | Path | Maintained by | Purpose |
|---|---|---|---|
| `solution` | `protein_translation.h` | hand | Learner stub header (unsolved). |
| `solution` | `protein_translation.cpp` | hand | Learner stub source (unsolved). |
| `test` | `protein_translation_test.cpp` | hand | Catch2 tests; one `TEST_CASE` per included `tests.toml` UUID (27). |
| `example` | `.meta/example.h` | hand | Reference header: `std::vector<std::string> proteins(std::string rna)`. |
| `example` | `.meta/example.cpp` | hand | Reference implementation. |
| `editor` | none | | No read-only editor files are declared. |

Other files in the exercise:

| Path | Kind |
|---|---|
| `.meta/tests.toml` | **Generated** by `bin/configlet sync --tests` from problem-specifications. |
| `.docs/instructions.md` | Synced from problem-specifications by configlet. |
| `CMakeLists.txt` | Hand-maintained (shared template). |
| `test/catch.hpp`, `test/tests-main.cpp` | Vendored Catch2 single header and `main`, identical across exercises. |
| `build/`, `build_exercises/` | **Generated** by CMake (git-ignored); never edit or commit. |

## How the build and the runner find the files

`config.json` is **not** read by CMake. The build finds files by naming
convention. With `file` = the directory name with `-` replaced by `_`
(`protein_translation`):

1. **Exercise build** (`exercises/practice/protein-translation/CMakeLists.txt`)
   compiles `${file}_test.cpp` (= `protein_translation_test.cpp`),
   `${file}.cpp` if it exists, `${file}.h` and `test/tests-main.cpp`. This is
   what a learner builds with `cmake` and `make`.
2. **Track build / CI** (root `CMakeLists.txt`, `add_exercises("practice" "example")`)
   copies the exercise to `build_exercises/practice/protein-translation/`.
   It then **renames** `.meta/example.h` → `protein_translation.h` and
   `.meta/example.cpp` → `protein_translation.cpp`, so the same test file is
   compiled against the reference.
3. **Exercism tooling** (configlet, the CLI download, the website and the test
   runner) uses the `files` object in `config.json`. It delivers the `solution`
   and `test` files to the learner and the runner, and uses `example` for the
   reference.

Because (1)–(2) and (3) are independent, `config.json` must name exactly the
files the CMake convention uses. `tools/course_checks/r20-t008.py` checks both.

## Validation

```bash
python3 tools/course_checks/r20-t008.py                                   # this exercise
python3 tools/course_checks/r20-t008.py exercises/practice/* exercises/concept/*   # whole track
python3 work/R20-T008/check.py                                            # fixtures, plus building and running the reference
```

The checker parses the `files` object; it does not search for file names. For
every declared path it rejects:

| Code | Meaning |
|---|---|
| `ROLE_MISSING` | `solution`, `test` or the reference role (`example` for practice, `exemplar` for concept exercises) is absent. |
| `PATH_ABSOLUTE` | the path is absolute. |
| `PATH_PARENT_TRAVERSAL` | the path contains `..`. |
| `PATH_OUTSIDE_EXERCISE` | the path resolves (after following symlinks) outside the exercise directory. |
| `FILE_MISSING` / `NOT_A_FILE` | the declared file does not exist, or is not a regular file. |
| `PATH_IN_TWO_ROLES` | the same file is listed under two roles. |
| `CMAKE_CONVENTION_MISMATCH` | the config disagrees with the files CMake builds or substitutes. A file may be declared as `solution` or `editor`. |

Result for protein-translation: **no errors**, so `config.json` is unchanged.
The same checker passes all 101 exercises in the track.

The invalid fixtures in `work/R20-T008/check.py` each fail with exactly one
error, the intended one:

| Fixture | Change | Expected error |
|---|---|---|
| missing-reference | delete `.meta/example.cpp` | `FILE_MISSING` (example) |
| missing-test | delete `protein_translation_test.cpp` | `FILE_MISSING` (test) |
| outside-exercise | `example` also lists `../leap/.meta/example.h` (which exists) | `PATH_PARENT_TRAVERSAL` |
| symlink-escape | `.meta/example.h` is a symlink into `../leap` | `PATH_OUTSIDE_EXERCISE` |
