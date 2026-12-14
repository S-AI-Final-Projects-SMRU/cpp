# hello-world: mutation check

## Contract

`hello_world::hello()` takes no arguments and returns a `std::string` that must
equal `"Hello, World!"` exactly (13 characters). There is one canonical case:

| UUID | Description | Test | Assertion |
|---|---|---|---|
| `af9ffe10-dc13-42d8-a742-e7bdafac449d` | Say Hi! | `test_hello` | `REQUIRE(hello_world::hello() == "Hello, World!")` |

## Mutant M1-trailing-newline

| | |
|---|---|
| File | `.meta/example.cpp`, in a temporary copy only |
| Change | `return "Hello, World!";` → `return "Hello, World!\n";` |
| Kind | Output construction: a line terminator is appended to the returned string. This mirrors the mistaken assumption that `hello()` prints a line. |
| Smallest input | `hello_world::hello()`: the function takes no arguments, so no smaller input exists |
| Original output | 13 bytes, `72 101 108 108 111 44 32 87 111 114 108 100 33` |
| Mutant output | 14 bytes, the same plus `10` (newline) |
| Rejecting test | `test_hello` (UUID `af9ffe10`): its `REQUIRE` fails because `"Hello, World!\n" == "Hello, World!"` is false |
| Expected behaviour | The original passes; the mutant fails `test_hello`, and the test executable exits non-zero |

The existing suite already rejects this mutant, so no new case is proposed. The
current reference is not buggy; the mutant exists only in the check's temporary
copy.

### Not a valid mutation: formatting

Reflowing the reference over several lines
(`string hello()\n{\n    return "Hello, World!";\n}`) changes only whitespace.
It still passes `test_hello` and produces identical output, so the check uses it
as a control rather than as a mutant.

## Learner hint

`exercises/practice/hello-world/.docs/hints.md` explains the contract (the
function returns the string, and the match is exact) and gives a diagnostic: print
`hello().size()` and compare it with 13. The hint does not include the
reference implementation.

## Check

```bash
python3 work/R20-T003/check.py
```

It builds the original, the formatting variant, the mutant and the unchanged
learner stub, each in its own temporary copy with `EXERCISM_RUN_ALL_TESTS=ON`. It
runs a small driver on the original and the mutant, then asserts the results
above.
