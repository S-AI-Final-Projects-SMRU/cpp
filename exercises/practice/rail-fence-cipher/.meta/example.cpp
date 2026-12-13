#include "rail_fence_cipher.h"

namespace rail_fence_cipher {

std::string encode(const std::string& plaintext, int num_rails) {
    if (num_rails <= 1) return plaintext;

    // The zigzag repeats every `cycle` letters: down through all rails, then
    // back up through the middle rails. Within one cycle, rail `rail` holds the
    // letter at offset `rail` (down-stroke) and, on a middle rail, the letter
    // at offset `cycle - rail` (up-stroke). The top and bottom rails have only
    // the down-stroke. Emitting both cycle by cycle reads each rail left to
    // right.
    const auto cycle = num_rails * 2 - 2;
    const auto length = plaintext.size();

    std::string result(length, ' ');
    auto out = result.begin();

    for (int rail = 0; rail < num_rails; ++rail) {
        const bool is_middle_rail = 0 < rail && rail < num_rails - 1;
        for (size_t down_pos = rail; down_pos < length; down_pos += cycle) {
            *out++ = plaintext[down_pos];
            if (is_middle_rail) {
                const size_t up_pos = down_pos + cycle - rail * 2;
                if (up_pos < length) *out++ = plaintext[up_pos];
            }
        }
    }

    return result;
}

std::string decode(const std::string& ciphertext, int num_rails) {
    if (num_rails <= 1) return ciphertext;

    const auto stride = num_rails * 2 - 2;
    const auto length = ciphertext.size();

    std::string result(length, ' ');
    auto src = ciphertext.cbegin();

    for (int rail = 0; rail < num_rails; ++rail) {
        for (size_t pos = rail; pos < length; pos += stride) {
            result[pos] = *src++;
            if (0 < rail && rail < num_rails - 1) {
                size_t next_pos = pos + stride - rail * 2;
                if (next_pos < length) result[next_pos] = *src++;
            }
        }
    }

    return result;
}

}  // namespace rail_fence_cipher
