# largest-series-product: canonical-case decisions

Decisions for the excluded canonical cases in
`exercises/practice/largest-series-product/.meta/tests.toml` that were
reviewed in R20-T001. The same reasons are stored as `comment` keys in
`tests.toml`, because `configlet sync` removes `#` comments.

Counts: 18 canonical cases, 13 included and 5 excluded, unchanged by this review.

| UUID | Test name | Decision | Reason |
|---|---|---|---|
| `5d81aaf7-4f67-4125-bf33-11493cc7eab7` | No generated test. Replaced by `0ae1ce53` → `rejects_span_longer_than_string_length` | Exclude (superseded) | The replacement calls `largest_product("123", 4)` and expects `std::domain_error` from the `digits.size() < span` check. `REQUIRE_THROWS_AS` checks only the exception type, so the upstream error-message change has no C++ equivalent. |
| `06bc8b90-0c51-4c54-ac22-3ec3893a079e` | No generated test | Exclude (track choice) | Not a language limitation: the reference returns 1 for `largest_product("", 0)` via `if (span == 0) return 1;`. Excluded since the exercise was added (commit `4fc0e52`), and `instructions.md` only describes spans of 1 or more. |
| `3ec0d92e-f2e2-4090-a380-70afee02f4c0` | No generated test | Exclude (track choice) | Same contract decision as `06bc8b90`, for `largest_product("123", 0)`. The early return runs before any length or digit validation. |

To include either 0-span case, add the generated test, remove `include = false`,
and update `instructions.md` so the learner contract covers a span of 0.

Verify with `python3 work/R20-T001/check.py`. Set `R20_BASE_REF=<ref>` if neither
`origin/main` nor `main` exists in the checkout.
