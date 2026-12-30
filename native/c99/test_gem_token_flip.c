/*
 * test_gem_token_flip.c - ASan+UBSan -Werror verification for gem_token_flip.c
 */
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>

#include "gem_token_flip.h"

int main(void) {
    const uint64_t ROOT_TAG = 0x5A4F455F524F4F54ull; /* "ZOE_ROOT" */
    gem_tf_state_t st;

    /* 1. 2-face Actor Token (Face A: Standard Human Form <-> Face B: Transformed Werebear) */
    assert(gem_tf_init(&st, 2u, 0u, ROOT_TAG) == 0);
    assert(gem_tf_verify_invariants(&st, ROOT_TAG) == 1);
    assert(st.active_face == 0u && st.prev_face == 0u && st.step_count == 0u);

    /* Left-Click cycles 0 -> 1 -> 0 */
    assert(gem_tf_step(&st, GEM_TF_EV_LEFT_CLICK, 0) == 1u);
    assert(st.prev_face == 0u && st.active_face == 1u && st.step_count == 1u);
    assert(gem_tf_step(&st, GEM_TF_EV_LEFT_CLICK, 0) == 0u);
    assert(st.prev_face == 1u && st.active_face == 0u && st.step_count == 2u);

    /* Radial direct index selection & idempotence */
    assert(gem_tf_step(&st, GEM_TF_EV_RADIAL_SELECT, 1) == 1u);
    assert(gem_tf_step(&st, GEM_TF_EV_RADIAL_SELECT, 1) == 1u); /* idempotent */
    assert(st.prev_face == 1u && st.active_face == 1u);

    /* Out-of-bounds radial selection & NONE preserve S_t (identity branch) */
    assert(gem_tf_step(&st, GEM_TF_EV_RADIAL_SELECT, -1) == 1u);
    assert(gem_tf_step(&st, GEM_TF_EV_RADIAL_SELECT, 2) == 1u);
    assert(gem_tf_step(&st, GEM_TF_EV_RADIAL_SELECT, 999) == 1u);
    assert(gem_tf_step(&st, GEM_TF_EV_NONE, 0) == 1u);
    assert(gem_tf_verify_invariants(&st, ROOT_TAG) == 1);

    /* 2. 4-face GEM Discordance Token cyclic periodicity F^4(S_0) == S_0 */
    assert(gem_tf_init(&st, 4u, 0u, ROOT_TAG) == 0);
    for (uint32_t i = 0u; i < 4u; ++i) {
        uint32_t expected = (i + 1u) % 4u;
        assert(gem_tf_step(&st, GEM_TF_EV_LEFT_CLICK, 0) == expected);
        assert(gem_tf_verify_invariants(&st, ROOT_TAG) == 1);
    }
    assert(st.active_face == 0u);

    /* 3. 10,000 randomized transitions checking strict bounds and root immutability */
    uint32_t rng = 0x12345678u;
    for (uint32_t k = 1u; k <= GEM_TF_MAX_FACES; ++k) {
        assert(gem_tf_init(&st, k, 0u, ROOT_TAG ^ (uint64_t)k) == 0);
        for (uint32_t step = 0u; step < 625u; ++step) {
            rng = rng * 1664525u + 1013904223u;
            uint32_t kind = rng & 3u;
            int32_t idx = (int32_t)((rng >> 8) % (k + 4u)) - 2;
            uint32_t before = st.active_face;
            uint32_t after = gem_tf_step(&st, (gem_tf_event_t)kind, idx);
            if (kind == GEM_TF_EV_LEFT_CLICK) {
                assert(after == (before + 1u) % k);
            } else if (kind == GEM_TF_EV_RADIAL_SELECT) {
                if (idx >= 0 && (uint32_t)idx < k) {
                    assert(after == (uint32_t)idx);
                } else {
                    assert(after == before);
                }
            } else if (kind == GEM_TF_EV_RESET) {
                assert(after == 0u);
            } else {
                assert(after == before);
            }
            assert(gem_tf_verify_invariants(&st, ROOT_TAG ^ (uint64_t)k) == 1);
        }
    }

    /* 4. Exact radial polar hit-test across dead-zone, outer clip, and 360-deg coverage */
    assert(gem_tf_radial_hit(0, 0, 24, 96, 4u) == -1);
    assert(gem_tf_radial_hit(10, -10, 24, 96, 4u) == -1); /* inside r_inner=24 */
    assert(gem_tf_radial_hit(100, 0, 24, 96, 4u) == -1);  /* outside r_outer=96 */
    /* Cardinal axes for k=4: 0=Top, 1=Right, 2=Bottom, 3=Left */
    assert(gem_tf_radial_hit(0, -60, 24, 96, 4u) == 0);
    assert(gem_tf_radial_hit(60, 0, 24, 96, 4u) == 1);
    assert(gem_tf_radial_hit(0, 60, 24, 96, 4u) == 2);
    assert(gem_tf_radial_hit(-60, 0, 24, 96, 4u) == 3);
    /* Cardinal axes for k=2: 0=Top, 1=Bottom */
    assert(gem_tf_radial_hit(0, -60, 24, 96, 2u) == 0);
    assert(gem_tf_radial_hit(0, 60, 24, 96, 2u) == 1);

    /* Full 360-degree sweep for k=2..8 verifying exact coverage and zero dead cracks */
    for (uint32_t k = 2u; k <= 8u; ++k) {
        uint32_t seen_mask = 0u;
        for (int deg = 0; deg < 360; ++deg) {
            double rad = ((double)deg) * 3.14159265358979323846 / 180.0;
            int32_t dx = (int32_t)llround(60.0 * cos(rad));
            int32_t dy = (int32_t)llround(60.0 * sin(rad));
            int32_t sec = gem_tf_radial_hit(dx, dy, 24, 96, k);
            assert(sec >= 0 && (uint32_t)sec < k);
            seen_mask |= (1u << (uint32_t)sec);
        }
        assert(seen_mask == ((1u << k) - 1u));
    }

    printf("PASS: gem_token_flip freestanding C99 suite (10,000 FSM steps + 360-deg radial proofs)\n");
    return 0;
}
