/*
 * gem_token_flip.c - Freestanding C99 Token Flip Discrete State Machine
 *
 * Strictly zero-libc, zero-libm, zero-heap, zero-.bss implementation.
 * Build freestanding check:
 *   gcc -O2 -std=c99 -Wall -Wextra -Werror -ffreestanding -nostdlib \
 *       -fno-builtin -fno-tree-loop-distribute-patterns -c gem_token_flip.c
 */
#include "gem_token_flip.h"

/* Freestanding integer atan2(y, x) in [0, 65536), where:
 *   (+1,  0) ->     0  (3 o'clock)
 *   ( 0, +1) -> 16384  (6 o'clock, screen +Y down)
 *   (-1,  0) -> 32768  (9 o'clock)
 *   ( 0, -1) -> 49152  (12 o'clock, screen -Y up)
 * Computes first-octant atan(t) for t = minor/major in [0, 1] via minimax
 * polynomial in Q16/Q20 (max error < 2e-5 rad, < 0.25 ULP in 16-bit circle). */
static uint16_t tf_atan_octant(uint32_t minor, uint32_t major) {
    uint64_t t;
    uint64_t t2;
    int64_t  p;
    int64_t  rad_q20;
    uint32_t scaled;

    if (major == 0u || minor == 0u) {
        return 0u;
    }
    if (minor >= major) {
        return 8192u;
    }

    /* t in Q16: [0, 65536] */
    t  = ((uint64_t)minor << 16) / (uint64_t)major;
    t2 = (t * t) >> 16; /* Q16 */

    /* Horner evaluation in Q20 (1.0 == 1048576):
     * c0 = 1048436, c1 = -346344, c2 = 188891, c3 = -89268, c4 = 21847 */
    p = 21847;
    p = ((p * (int64_t)t2) >> 16) - 89268;
    p = ((p * (int64_t)t2) >> 16) + 188891;
    p = ((p * (int64_t)t2) >> 16) - 346344;
    p = ((p * (int64_t)t2) >> 16) + 1048436;

    /* rad_q20 = (t * p) >> 16; convert rad -> u16 full-circle via * (32768 / pi):
     * 32768 / pi = 10430.37835047 -> in Q12: 42722830 / 4096 = 10430.378418 */
    rad_q20 = ((int64_t)t * p) >> 16;
    if (rad_q20 < 0) {
        return 0u;
    }
    scaled = (uint32_t)((((uint64_t)rad_q20 * 42722830ull) + (1ull << 31)) >> 32);
    if (scaled > 8192u) {
        scaled = 8192u;
    }
    return (uint16_t)scaled;
}

static uint16_t tf_atan2_u16(int32_t dy, int32_t dx) {
    uint32_t ax = (dx < 0) ? (uint32_t)(-(int64_t)dx) : (uint32_t)dx;
    uint32_t ay = (dy < 0) ? (uint32_t)(-(int64_t)dy) : (uint32_t)dy;
    uint16_t a;
    uint16_t q1;

    if (ax == 0u && ay == 0u) {
        return 0u;
    }
    if (ax >= ay) {
        a = tf_atan_octant(ay, ax);
        q1 = a;
    } else {
        a = tf_atan_octant(ax, ay);
        q1 = (uint16_t)(16384u - a);
    }

    if (dx >= 0 && dy >= 0) {
        return q1;
    }
    if (dx < 0 && dy >= 0) {
        return (uint16_t)(32768u - q1);
    }
    if (dx < 0 && dy < 0) {
        return (uint16_t)(32768u + q1);
    }
    return (uint16_t)((65536u - (uint32_t)q1) & 0xFFFFu);
}

int32_t gem_tf_init(gem_tf_state_t *st, uint32_t face_count, uint32_t initial_face, uint64_t root_tag) {
    uint32_t k;
    uint32_t s0;

    if (st == (gem_tf_state_t *)0) {
        return -1;
    }
    k = face_count;
    if (k < 1u) {
        k = 1u;
    } else if (k > GEM_TF_MAX_FACES) {
        k = GEM_TF_MAX_FACES;
    }
    s0 = (initial_face < k) ? initial_face : 0u;

    st->face_count  = k;
    st->active_face = s0;
    st->prev_face   = s0;
    st->step_count  = 0u;
    st->root_tag    = root_tag;
    return 0;
}

uint32_t gem_tf_step(gem_tf_state_t *st, gem_tf_event_t ev, int32_t radial_index) {
    uint32_t k;
    uint32_t cur;
    uint32_t nxt;

    if (st == (gem_tf_state_t *)0) {
        return 0u;
    }
    k = st->face_count;
    if (k < 1u) {
        k = 1u;
        st->face_count = 1u;
    } else if (k > GEM_TF_MAX_FACES) {
        k = GEM_TF_MAX_FACES;
        st->face_count = GEM_TF_MAX_FACES;
    }
    cur = (st->active_face < k) ? st->active_face : 0u;
    nxt = cur;

    if (ev == GEM_TF_EV_LEFT_CLICK) {
        /* F(S_t, LeftClick) = (S_t + 1) mod k */
        nxt = (cur + 1u) % k;
    } else if (ev == GEM_TF_EV_RADIAL_SELECT) {
        /* F_i(S_t, RadialMenu) = i if 0 <= i < k else S_t */
        if (radial_index >= 0 && (uint32_t)radial_index < k) {
            nxt = (uint32_t)radial_index;
        }
    } else if (ev == GEM_TF_EV_RESET) {
        nxt = 0u;
    }

    st->prev_face   = cur;
    st->active_face = nxt;
    st->step_count += 1u;
    /* st->root_tag is strictly untouched across all transitions. */
    return nxt;
}

int32_t gem_tf_radial_hit(int32_t dx, int32_t dy, int32_t r_inner, int32_t r_outer, uint32_t k) {
    int64_t r2;
    int64_t ri2;
    int64_t ro2;
    uint32_t ang_from_top;
    uint32_t half_sector;
    uint32_t shifted;
    uint32_t sector;

    if (k < 1u || k > GEM_TF_MAX_FACES || r_inner < 0 || r_outer <= r_inner) {
        return -1;
    }
    r2  = (int64_t)dx * (int64_t)dx + (int64_t)dy * (int64_t)dy;
    ri2 = (int64_t)r_inner * (int64_t)r_inner;
    ro2 = (int64_t)r_outer * (int64_t)r_outer;
    if (r2 < ri2 || r2 > ro2) {
        return -1;
    }
    if (k == 1u) {
        return 0;
    }

    /* Rotate so 12 o'clock (dx=0, dy<0 -> atan2=49152) maps to 0, clockwise. */
    ang_from_top = ((uint32_t)tf_atan2_u16(dy, dx) + 16384u) & 0xFFFFu;
    /* Center sector 0 symmetrically around 12 o'clock. */
    half_sector  = 32768u / k;
    shifted      = (ang_from_top + half_sector) & 0xFFFFu;
    sector       = (uint32_t)(((uint64_t)shifted * (uint64_t)k) >> 16);
    if (sector >= k) {
        sector = k - 1u;
    }
    return (int32_t)sector;
}

int32_t gem_tf_verify_invariants(const gem_tf_state_t *st, uint64_t expected_root_tag) {
    if (st == (const gem_tf_state_t *)0) {
        return 0;
    }
    if (st->face_count < 1u || st->face_count > GEM_TF_MAX_FACES) {
        return 0;
    }
    if (st->active_face >= st->face_count || st->prev_face >= st->face_count) {
        return 0;
    }
    if (st->root_tag != expected_root_tag) {
        return 0;
    }
    return 1;
}
