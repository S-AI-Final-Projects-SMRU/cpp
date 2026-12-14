# Hints

## General

- The value comes from the **first two** colours only; ignore any others.
- The first colour gives the tens digit and the second gives the ones digit:
  `value = 10 * first + second`.

## Worked example

`{"yellow", "violet", "grey"}`:

1. Only `yellow` and `violet` matter; `grey` is ignored.
2. `yellow` → 4 and `violet` → 7.
3. `10 * 4 + 7 = 47`.

`{"black", "brown"}` gives `10 * 0 + 1 = 1`. A leading black band makes a
one-digit result, not `"01"`.

## Choosing how to represent the colours

You need some way to turn a colour name into its digit. Two common
representations work well:

- **An ordered list**, such as a `std::vector<std::string>` or a
  `std::array` in band order. The digit is the colour's **position**, so the
  order of the list *is* the colour code. Finding a colour means searching the
  list (for example, a loop or `std::find`), which takes up to 10 string
  comparisons. That cost is negligible for 10 colours.
- **A name-to-digit table**, such as a `std::map` or
  `std::unordered_map<std::string, int>`. Each digit is written next to its
  name, and one lookup (`.at(name)`) returns it, with no loop and no index
  arithmetic.

**Trade-off:** the list is the smallest representation (10 strings and nothing
else), and it cannot pair a name with the wrong number, because the numbers
are implied by the order. The table makes each mapping explicit and the lookup
code shorter. However, a hash map allocates a node for each entry and hashes
the name on every lookup, and a typo in a number goes unnoticed until a test
fails. With only 10 colours, choose whichever reads more clearly to you;
performance is not a reason to prefer either.

If you reuse your code from the earlier `resistor-color` exercise, its list
representation already gives you the digit for each colour.
