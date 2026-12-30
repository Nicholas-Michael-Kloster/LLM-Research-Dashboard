/*
 * gem_token_flip.h - Freestanding C99 Token Flip Discrete State Machine
 *
 * Implements the exact Halbwachs pre-guarded multi-face state transition:
 *
 *   S_{t+1} = F(S_t, LeftClick)      = (S_t + 1) mod k
 *           = F_i(S_t, RadialMenu)   = i               if 0 <= i < k
 *           = 0                                        if RESET
 *           = S_t                                      otherwise
 *
 * Strict freestanding C99 contract:
 *   - Zero libc / zero libm (nm -u == 0)
 *   - Zero heap / zero static .bss (bss == 0)
 *   - Immutable root_tag invariant across all state transitions
 *
 * Constitutional invariants:
 *   advisory_only=True, clinical_action_authorized=False, cure_claim=False,
 *   wet_lab_validation_required=True, sentience_claimed=False,
 *   zoe_clone_claimed=False, l5_agi_qualified=False.
 */
#ifndef GEM_TOKEN_FLIP_H
#define GEM_TOKEN_FLIP_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GEM_TF_MAX_FACES 16u

typedef enum gem_tf_event {
    GEM_TF_EV_NONE          = 0,
    GEM_TF_EV_LEFT_CLICK    = 1,
    GEM_TF_EV_RADIAL_SELECT = 2,
    GEM_TF_EV_RESET         = 3
} gem_tf_event_t;

typedef struct gem_tf_state {
    uint32_t face_count;   /* k in [1, GEM_TF_MAX_FACES] */
    uint32_t active_face;  /* S_t in [0, k - 1] */
    uint32_t prev_face;    /* Halbwachs pre(S_t) */
    uint32_t step_count;   /* monotonic transition counter t */
    uint64_t root_tag;     /* immutable [ TOKEN ROOT ] fingerprint */
} gem_tf_state_t;

/* Initialize state with k faces (clamped to [1, GEM_TF_MAX_FACES]) and immutable root_tag. */
int32_t  gem_tf_init(gem_tf_state_t *st, uint32_t face_count, uint32_t initial_face, uint64_t root_tag);

/* Execute one O(1) transition S_{t+1} and return the new active face index. */
uint32_t gem_tf_step(gem_tf_state_t *st, gem_tf_event_t ev, int32_t radial_index);

/* Exact freestanding integer polar hit-test for k radial wedges centered at 12 o'clock.
 * Returns sector index i in [0, k - 1], or -1 if inside dead-zone (r < r_inner),
 * outside (r > r_outer), or k == 0. */
int32_t  gem_tf_radial_hit(int32_t dx, int32_t dy, int32_t r_inner, int32_t r_outer, uint32_t k);

/* Verify runtime invariants (0 <= active_face < face_count <= GEM_TF_MAX_FACES). Returns 1 if valid. */
int32_t  gem_tf_verify_invariants(const gem_tf_state_t *st, uint64_t expected_root_tag);

#ifdef __cplusplus
}
#endif

#endif /* GEM_TOKEN_FLIP_H */
