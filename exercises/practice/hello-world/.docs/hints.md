# Hints

## General

- `hello()` **returns** a `std::string`; it does not print anything.
  The test compares the returned value with the expected text using `==`.
- The comparison is **exact**: every character counts, including capital
  letters, the comma, the space, the `!`, and anything you add at the end.

## If the test still fails

- A common mistake is to treat the result like a printed line and end it with
  a newline (`"\n"` or `std::endl`). A newline is an extra character, so the
  strings are no longer equal.
- Catch's failure message shows both strings, but an invisible character such
  as a trailing newline is easy to miss there. Check the length instead:

  ```cpp
  #include <iostream>
  #include "hello_world.h"

  int main() {
      std::cout << hello_world::hello().size() << '\n';
  }
  ```

  The expected text, "Hello, World!", is 13 characters long. If this prints 14,
  you have one extra character, most likely a newline at the end.
