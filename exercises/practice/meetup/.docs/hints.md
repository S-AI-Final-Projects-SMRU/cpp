# Hints

## General

- The tests use the [Boost.Date_Time][boost-date-time] library, so you need
  Boost installed (for example `brew install boost` or
  `sudo apt-get install libboost-date-time-dev`). CMake finds it for you.
- A teenth weekday always exists and is unique. The "teenth" days are the
  seven consecutive days 13 to 19, and any seven consecutive days contain each
  weekday exactly once.

## The C++ interface

The tests build a `meetup::scheduler` from a month and a year, call one member
function per question and compare the result with a `boost::gregorian::date`:

```cpp
const meetup::scheduler meetup{boost::gregorian::Aug, 2013};
REQUIRE(boost::gregorian::date{2013, boost::gregorian::Aug, 19} == meetup.monteenth());
```

- The constructor takes the month first and then the year:
  `scheduler(boost::gregorian::date::month_type, boost::gregorian::date::year_type)`.
  Its member functions are called on a `const` object, so declare them `const`.
- There is one function per week and weekday: `monteenth()` ... `sunteenth()`,
  `first_monday()` ... `first_sunday()`, and likewise `second_`, `third_`,
  `fourth_` and `last_`. Each returns a `boost::gregorian::date`, compared with
  `==`, so the year, month and day must all match.

## Walkthrough: `monteenth()`

The teenth Monday is the Monday whose day of the month is between 13 and 19.
Equivalently, it is the first Monday after the 12th. Look up the weekday of the
13th and move forward to the next Monday.

| Test case | Weekday of the 13th | Mondays that month | Day in 13..19 | Expected |
|---|---|---|---|---|
| `monteenth_of_May_2013` | Monday | 6, 13, 20, 27 | 13 | `date{2013, May, 13}` |
| `monteenth_of_August_2013` | Tuesday | 5, 12, 19, 26 | 19 | `date{2013, Aug, 19}` |
| `monteenth_of_September_2013` | Friday | 2, 9, 16, 23, 30 | 16 | `date{2013, Sep, 16}` |

- **May 2013:** the 13th is itself a Monday, so the answer is the 13th. A
  search that starts *after* the 13th returns the 20th, which is wrong.
- **August 2013:** the 12th is a Monday but is not a teenth day, so the answer
  is the following Monday, the 19th. A search that starts *at* the 12th returns
  the 12th, which is wrong.
- **September 2013:** the 13th is a Friday, so the Monday in the range is three
  days later, the 16th.

The three cases cover the edges of the range: the first teenth day (13), the
last (19) and one in between (16).

Boost can do the "first Monday after the 12th" step for you:
`boost::gregorian::first_day_of_the_week_after(boost::date_time::Monday).get_date(date{year, month, 12})`
returns the first Monday strictly after the 12th.

## What the exercise does not specify

The tests only use valid months of real years (2012 to 2015). Anything else is
outside the exercise contract, and your solution does not need to handle it in
any particular way:

- An invalid month or year. `boost::gregorian` itself throws (for example
  `boost::gregorian::bad_month`) when you build a date from one, but no test
  requires an exception, a particular exception type, or a fallback value.
- A "fifth" weekday. It is not part of the interface, because not every month
  has one.
- How you compute the date. The tests only compare the returned
  `boost::gregorian::date`; any correct method passes.

[boost-date-time]: https://www.boost.org/doc/libs/release/doc/html/date_time.html
