# Hints

## General

- You only need to test divisors up to the square root of a number: if
  `n = a * b` and `a <= b`, then `a * a <= n`.
- 2 is the first prime, and asking for the 0th prime is an error
  (`std::domain_error`).

## C++: an integer range from `std::sqrt`

A common way to get the largest divisor worth testing is

```cpp
int root = static_cast<int>(std::sqrt(n));
```

`std::sqrt` returns a `double`, and `static_cast<int>` drops the fractional
part (it truncates toward zero). So `root` is the largest integer whose square
is at most `n`. The divisors to test are the **inclusive** range
`2 … root`.

This example prints that range for three neighbouring numbers:

```cpp
#include <cmath>
#include <iostream>

int main() {
    for (int n : {48, 49, 50}) {
        int root = static_cast<int>(std::sqrt(n));
        std::cout << n << ": root=" << root << " probes=";
        for (int p = root; p > 1; --p) std::cout << p << (p > 2 ? "," : "\n");
    }
}
```

Expected output:

```text
48: root=6 probes=6,5,4,3,2
49: root=7 probes=7,6,5,4,3,2
50: root=7 probes=7,6,5,4,3,2
```

The square root of 48 is about 6.93, but the cast gives 6, not 7. For 49 the
range includes 7, which is exactly the divisor that shows 49 is not prime.

### Pitfall: an exclusive bound misses divisors equal to the root

If the range stops *before* `root` (`p < root` instead of `p <= root`), any
number whose smallest divisor *is* `root` has no divisor in range. That covers
squares of primes such as 49, and also 6 and 8, where `root` is 2:

```cpp
#include <cmath>
#include <iostream>

int main() {
    std::cout << std::boolalpha;
    for (int n : {4, 6, 9, 49}) {
        int root = static_cast<int>(std::sqrt(n));
        bool inclusive = false, exclusive = false;
        for (int p = 2; p <= root; ++p) inclusive = inclusive || n % p == 0;
        for (int p = 2; p < root; ++p) exclusive = exclusive || n % p == 0;
        std::cout << n << ": p <= root finds a divisor: " << inclusive
                  << ", p < root finds a divisor: " << exclusive << '\n';
    }
}
```

Expected output:

```text
4: p <= root finds a divisor: true, p < root finds a divisor: false
6: p <= root finds a divisor: true, p < root finds a divisor: false
9: p <= root finds a divisor: true, p < root finds a divisor: false
49: p <= root finds a divisor: true, p < root finds a divisor: false
```

With the exclusive bound, every number from 2 to 9 passes as "prime", so the
list would start 2, 3, 4, 5, 6, 7, … and the 6th "prime" would be 7 instead of 13.

The same range is empty for `n = 1` (`root` is 1), so a check built only on this
loop would call 1 prime. Start counting candidates at 2.

References: [`std::sqrt`](https://en.cppreference.com/w/cpp/numeric/math/sqrt),
[`static_cast`](https://en.cppreference.com/w/cpp/language/static_cast) and
[floating-integral conversions](https://en.cppreference.com/w/cpp/language/implicit_conversion#Floating.E2.80.93integral_conversions).
