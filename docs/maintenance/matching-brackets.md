# matching-brackets: cost of `check`

## Input size

The domain is any string. Brackets `()[]{}` are checked and every other
character is ignored, so the domain is not fixed-size. Input size is
**n = number of characters in `expression`**. The exercise tests use n from 0
to 63; the study uses n = 10⁴, 10⁵ and 10⁶. Every measured input is a valid
string with a result known by construction, and the result is asserted before
any timing.

| Shape | Example | Result | Why it was chosen |
|---|---|---|---|
| `flat` | `()[]{}()[]{}…` | true | many brackets, stack depth 1 |
| `nested` | `((((…))))` | true | the stack grows to n/2 (worst case for space) |
| `text` | `{x = (a + b) * [c - d];} …` | true | mostly ignored characters, like the tests' math and LaTeX cases |
| `late_mismatch` | `((((…))))(]` | false | full scan, then rejection at the last character |

## Cost statement

`check` makes one pass over the characters. Each character costs O(1): at most
two lookups in the 3-character `open`/`close` strings, plus at most one push or
pop. **Time is O(n)**, with an early return at the first mismatched closer.
**Extra space is O(d)**, where d ≤ n is the maximum nesting depth. The same
statement is in the comment above `check` in `.meta/example.cpp`.

## Operation counts

These are deterministic, counted by a model of the reference loop in
`work/R20-T005/check.py`, and do not depend on the machine.

| Shape | n | Characters scanned | Pushes | Pops | Ignored | Max depth |
|---|---|---|---|---|---|---|
| flat | 10⁴ | 10,000 | 5,000 | 5,000 | 0 | 1 |
| flat | 10⁵ | 100,000 | 50,000 | 50,000 | 0 | 1 |
| flat | 10⁶ | 1,000,000 | 500,000 | 500,000 | 0 | 1 |
| nested | 10⁴ | 10,000 | 5,000 | 5,000 | 0 | 5,000 |
| nested | 10⁵ | 100,000 | 50,000 | 50,000 | 0 | 50,000 |
| nested | 10⁶ | 1,000,000 | 500,000 | 500,000 | 0 | 500,000 |
| text | 10⁴ | 10,000 | 1,200 | 1,200 | 7,600 | 2 |
| text | 10⁵ | 100,000 | 12,000 | 12,000 | 76,000 | 2 |
| text | 10⁶ | 1,000,000 | 120,000 | 120,000 | 760,000 | 2 |
| late_mismatch | 10⁴ | 10,000 | 5,000 | 4,999 | 0 | 4,999 |
| late_mismatch | 10⁵ | 100,000 | 50,000 | 49,999 | 0 | 49,999 |
| late_mismatch | 10⁶ | 1,000,000 | 500,000 | 499,999 | 0 | 499,999 |

Every character is scanned exactly once, and pushes + pops + ignored ≤ n, so the
work grows linearly with n. Only the maximum depth, and so the memory, depends
on the shape.

## Timings

The algorithm time is **`check()` only**. A driver compiled with `-O2` against
`.meta/example.cpp` builds each input in memory, asserts the result, makes one
warm-up call, then times 7 calls with `std::chrono::steady_clock`. The table
gives the median.

Machine: Apple M5 (arm64), macOS 27.2.1, Apple clang 21.0.0, measured on
2026-12-13. Absolute numbers depend on the machine; see Limits.

| Shape | n = 10⁴ | n = 10⁵ | n = 10⁶ | ns/char at 10⁴ / 10⁵ / 10⁶ |
|---|---|---|---|---|
| flat | 29.6 µs | 236.5 µs | 2,300.3 µs | 2.96 / 2.37 / 2.30 |
| nested | 25.0 µs | 240.9 µs | 2,181.6 µs | 2.50 / 2.41 / 2.18 |
| text | 26.4 µs | 235.6 µs | 2,288.6 µs | 2.64 / 2.36 / 2.29 |
| late_mismatch | 25.1 µs | 219.3 µs | 2,221.6 µs | 2.51 / 2.19 / 2.22 |

Each tenfold increase in n multiplies the median time by about 8.0–10.1, so the
time per character stays roughly constant at about 2.2–3.0 ns. That is
consistent with O(n). The slightly higher ns/char at 10⁴ reflects fixed per-call
overhead (allocation, `stack` setup and timer resolution) spread over fewer
characters. These numbers are from the run saved in
`work/R20-T005/results.json`.

### Not algorithm work (reported separately)

| What | Time |
|---|---|
| Compiling the benchmark driver (`-O2`) | ~0.42 s |
| Process startup (driver run on an empty input), median of 7 | ~2.3 ms |

A single test run is dominated by these costs. At n = 10⁴, `check()` takes about
27 µs, roughly 88 times less than starting the process. Timing the test
executable, or a loop around the program, would therefore measure startup and
not the algorithm.

## Limits

- The timings come from one machine and one compiler at `-O2`. They show the
  **shape** of growth (linear), not portable absolute numbers. The automated
  check asserts only that ns/char stays within 4× across sizes, and that the
  deterministic operation counts are linear.
- Timings vary between runs on the same machine. An earlier run measured
  37–42 µs at n = 10⁴ (3.7–4.2 ns/char) and ~2.1–2.3 ms at 10⁶, with startup
  ~4.5 ms. The growth shape was the same, but absolute values at small n are
  the noisiest.
- No speedup is claimed: the reference was measured, not changed. The only
  edit to `example.cpp` is the comment.
- Inputs up to 10⁶ characters were measured. The O(d) stack for deeply nested
  input (500,000 entries at n = 10⁶) fits comfortably in memory here, but very
  large nested inputs are bounded by available memory, not by time.
- Only ASCII strings were measured. `check` works byte by byte, so multi-byte
  UTF-8 characters count as several units of n, and their bytes never match a
  bracket.

## Reproduce

```bash
python3 work/R20-T005/check.py
```
