// R20-T006 alternative implementation (experiment only, never a learner file).
//
// Reference (.meta/example.cpp): the colours are an ordered list and a colour's
// digit is its *position*, found by a linear search (up to 10 string compares).
//
// Alternative: the colours are an explicit name -> digit table in a hash map,
// and a colour's digit is found with one hashed lookup. There is no loop and
// no index arithmetic; the digit is written next to its name.
//
// Error behaviour matches the reference: an unknown colour throws
// std::out_of_range (from unordered_map::at), and fewer than two colours throws
// std::out_of_range (from vector::at).
#include <string>
#include <unordered_map>
#include <vector>

#include "resistor_color_duo.h"

namespace resistor_color_duo {

namespace {
const std::unordered_map<std::string, int> band_digit{
    {"black", 0}, {"brown", 1}, {"red", 2},    {"orange", 3}, {"yellow", 4},
    {"green", 5}, {"blue", 6},  {"violet", 7}, {"grey", 8},   {"white", 9}};
}  // namespace

int value(const std::vector<std::string>& colors) {
    return band_digit.at(colors.at(0)) * 10 + band_digit.at(colors.at(1));
}

}  // namespace resistor_color_duo
