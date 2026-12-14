#include <stack>

#include "matching_brackets.h"

using namespace std;

namespace matching_brackets {

// Invariant: after each character, `st` holds the opening brackets that are
// not yet closed, innermost on top. A closing bracket must match the top or
// the expression is unbalanced; any other character is ignored.
//
// Cost, for n = expression.size(): one pass over the characters, and each one
// costs O(1) (at most two lookups in the 3-character `open`/`close` strings
// plus at most one push or pop). Time O(n), returning early at the first
// mismatched closer. Extra space O(d), where d <= n is the maximum nesting
// depth, because only unmatched openers are stored.
bool check(string const& expression) {
    const string open("({[");
    const string close(")}]");
    stack<char> st;
    for (const char c : expression) {
        if (open.find(c) != string::npos) {
            st.push(c);
        } else if (close.find(c) != string::npos) {
            if (st.empty() || st.top() != open[close.find(c)]) {
                return false;
            }
            st.pop();
        }
    }
    return st.empty();
}

}  // namespace matching_brackets
