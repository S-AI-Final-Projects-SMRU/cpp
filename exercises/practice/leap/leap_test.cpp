#include "leap.h"
#ifdef EXERCISM_TEST_SUITE
#include <catch2/catch.hpp>
#else
#include "test/catch.hpp"
#endif

TEST_CASE("not_divisible_by_4", "[6466b30d-519c-438e-935d-388224ab5223]") {
    REQUIRE(!leap::is_leap_year(2015));
}

#if defined(EXERCISM_RUN_ALL_TESTS)
TEST_CASE("divisible_by_2_not_divisible_by_4",
          "[ac227e82-ee82-4a09-9eb6-4f84331ffdb0]") {
    REQUIRE(!leap::is_leap_year(1970));
}

TEST_CASE("divisible_by_4_not_divisible_by_100",
          "[4fe9b84c-8e65-489e-970b-856d60b8b78e]") {
    REQUIRE(leap::is_leap_year(1996));
}

TEST_CASE("divisible_by_4_and_5_is_still_a_leap_year",
          "[7fc6aed7-e63c-48f5-ae05-5fe182f60a5d]") {
    REQUIRE(leap::is_leap_year(1960));
}

TEST_CASE("divisible_by_100_not_divisible_by_400",
          "[78a7848f-9667-4192-ae53-87b30c9a02dd]") {
    REQUIRE(!leap::is_leap_year(2100));
}

TEST_CASE("divisible_by_100_but_not_by_3_is_still_not_a_leap_year",
          "[9d70f938-537c-40a6-ba19-f50739ce8bac]") {
    REQUIRE(!leap::is_leap_year(1900));
}

TEST_CASE("divisible_by_400", "[42ee56ad-d3e6-48f1-8e3f-c84078d916fc]") {
    REQUIRE(leap::is_leap_year(2000));
}

TEST_CASE("divisible_by_400_but_not_by_125_is_still_a_leap_year",
          "[57902c77-6fe9-40de-8302-587b5c27121e]") {
    REQUIRE(leap::is_leap_year(2400));
}

TEST_CASE("divisible_by_200_not_divisible_by_400",
          "[c30331f6-f9f6-4881-ad38-8ca8c12520c1]") {
    REQUIRE(!leap::is_leap_year(1800));
}
#endif
