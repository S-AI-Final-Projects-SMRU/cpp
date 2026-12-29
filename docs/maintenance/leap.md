# leap: test generation route

## Which files are generated and which are maintained

The C++ track has **no test-code generator** (no Jinja or other templates, no
`generate` script in `bin/` or in CI). The route from canonical data to the C++
tests has one generated step and one hand-maintained step:

| File | How it is produced |
|---|---|
| `problem-specifications/exercises/leap/canonical-data.json` | Upstream source of the cases (input year, expected result, UUID). |
| `exercises/practice/leap/.meta/tests.toml` | **Generated** by `configlet sync --tests` from the canonical data. Lists every case UUID and whether it is included. |
| `exercises/practice/leap/leap_test.cpp` | **Maintained by hand.** One `TEST_CASE("<name>", "[<uuid>]")` per included UUID. |
| `exercises/practice/leap/.meta/example.h` | **Maintained by hand.** The reference solution the tests run against. |
| `exercises/practice/leap/leap.h`, `leap.cpp` | **Maintained by hand.** The learner stub; stays unsolved. |

CI (`.github/workflows/ci.yml`) only builds and runs the tests (`cmake .`, then
`cmake --build .`). `run-configlet-sync.yml` runs the shared Exercism
`configlet-sync` workflow monthly to keep `tests.toml` in sync.

## Reproduce the generation

```bash
bin/fetch-configlet                                         # downloads bin/configlet (git-ignored)
bin/configlet sync --tests -e leap                          # refreshes the problem-specifications cache and reports sync status
bin/configlet sync --tests include --update --yes --offline -e leap   # regenerates tests.toml from the cached snapshot
```

`configlet sync` writes no timestamp into `tests.toml`, so two regenerations
from the same problem-specifications snapshot are byte-identical. The check below
still strips a `generated at/on <date>` line, in case a future configlet adds one;
that is the only difference it tolerates.

After a sync that adds or changes a case, update `leap_test.cpp` by hand: add a
`TEST_CASE` tagged with the new UUID, using the canonical input and expected
value.

### Setup in a fresh checkout

`bin/configlet` is git-ignored, and the problem-specifications cache lives
outside the repository. `tools/course_checks/r20-t002.py` therefore:

1. uses `$CONFIGLET`, `bin/configlet` or a `configlet` on `PATH`. If none is
   found, it runs `bin/fetch-configlet` (set `R20_NO_FETCH=1` to skip this).
   On a GitHub API rate limit (HTTP 403), export `GITHUB_TOKEN`;
   `fetch-configlet` sends it;
2. lets configlet clone or refresh the cache, which needs network access the
   first time;
3. if configlet or the cache still cannot be obtained, prints
   `REGENERATION SKIPPED: <reason>` and **falls back** to validating the
   committed `tests.toml` against `leap_test.cpp`. Every included UUID must
   have exactly one tagged `TEST_CASE`, and every expected value must match
   the leap rule. The report's `mode` field (`regeneration` or `fallback`)
   records which path ran. A dropped case fails in both modes.

## Case-to-output mapping

Source: problem-specifications commit `81954f9` (2026-12-02). All 9 cases are
included in `tests.toml`.

| UUID | Canonical description | `leap_test.cpp` test | Year | Expected |
|---|---|---|---|---|
| `6466b30d-519c-438e-935d-388224ab5223` | year not divisible by 4 in common year | `not_divisible_by_4` | 2015 | false |
| `ac227e82-ee82-4a09-9eb6-4f84331ffdb0` | year divisible by 2, not divisible by 4 in common year | `divisible_by_2_not_divisible_by_4` | 1970 | false |
| `4fe9b84c-8e65-489e-970b-856d60b8b78e` | year divisible by 4, not divisible by 100 in leap year | `divisible_by_4_not_divisible_by_100` | 1996 | true |
| `7fc6aed7-e63c-48f5-ae05-5fe182f60a5d` | year divisible by 4 and 5 is still a leap year | `divisible_by_4_and_5_is_still_a_leap_year` | 1960 | true |
| `78a7848f-9667-4192-ae53-87b30c9a02dd` | year divisible by 100, not divisible by 400 in common year | `divisible_by_100_not_divisible_by_400` | 2100 | false |
| `9d70f938-537c-40a6-ba19-f50739ce8bac` | year divisible by 100 but not by 3 is still not a leap year | `divisible_by_100_but_not_by_3_is_still_not_a_leap_year` | 1900 | false |
| `42ee56ad-d3e6-48f1-8e3f-c84078d916fc` | year divisible by 400 is leap year | `divisible_by_400` | 2000 | true |
| `57902c77-6fe9-40de-8302-587b5c27121e` | year divisible by 400 but not by 125 is still a leap year | `divisible_by_400_but_not_by_125_is_still_a_leap_year` | 2400 | true |
| `c30331f6-f9f6-4881-ad38-8ca8c12520c1` | year divisible by 200, not divisible by 400 in common year | `divisible_by_200_not_divisible_by_400` | 1800 | false |

The three anchor cases, `not_divisible_by_4`,
`divisible_by_2_not_divisible_by_4` and `divisible_by_4_not_divisible_by_100`,
come from canonical UUIDs `6466b30d`, `ac227e82` and `4fe9b84c`.

### Fixed in R20-T002

Before this change, `leap_test.cpp` had 6 untagged tests while `tests.toml`
included all 9 cases. `7fc6aed7` (1960), `9d70f938` (1900) and `57902c77` (2400)
were silently dropped. They are now added, and every test carries its UUID tag,
so the mapping can be checked automatically.

## Checks

```bash
python3 tools/course_checks/r20-t002.py    # two regenerations compared + UUID/canonical mapping
python3 work/R20-T002/check.py             # also builds and runs the reference with all tests enabled
```

The regeneration check fails if `configlet` is missing (run `bin/fetch-configlet`),
if the two generations differ, if a regenerated file differs from the committed
one, or if any included UUID lacks exactly one matching test with the canonical
year and expected value.
