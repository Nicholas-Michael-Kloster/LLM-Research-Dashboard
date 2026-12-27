#include "dri_access_btree.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_insert_search_duplicates_and_range_scan(void) {
    dri_am_store_t s;
    dri_am_stats_t st;
    uint16_t rids[64];
    uint16_t scan_out[64];
    uint32_t cnt = 0u;
    uint32_t i;

    assert(dri_am_init(&s, 2u) == DRI_OK);
    assert(dri_am_verify_invariants(&s) == DRI_OK);

    /* Insert 40 records with intentional duplicate primary keys and reverse secondary keys */
    for (i = 0u; i < 40u; ++i) {
        char k0[32];
        char k1[32];
        const char *ks[2];
        snprintf(k0, sizeof(k0), "group_%02u", i / 4u); /* 4 duplicates per group_00..group_09 */
        snprintf(k1, sizeof(k1), "seq_%04u", 100u - i);
        ks[0] = k0;
        ks[1] = k1;
        assert(dri_am_insert(&s, ks, 2u, (uint64_t)i * 10u, (uint64_t)i, &rids[i]) == DRI_OK);
        assert(dri_am_verify_invariants(&s) == DRI_OK);
    }

    /* Search duplicate group_03 -> must return exactly 4 records in ascending rec_id order */
    assert(dri_am_search(&s, 0u, "group_03", scan_out, 64u, &cnt) == DRI_OK);
    assert(cnt == 4u);
    for (i = 1u; i < cnt; ++i) {
        assert(scan_out[i - 1u] < scan_out[i]);
    }

    /* Missing key returns DRI_ERR_BTREE_NOT_FOUND */
    assert(dri_am_search(&s, 0u, "group_99", scan_out, 64u, &cnt) == DRI_ERR_BTREE_NOT_FOUND);
    assert(cnt == 0u);

    /* Ascending vs descending range scan on index 0 [group_02 .. group_04] -> 12 records */
    {
        uint16_t asc[64];
        uint16_t desc[64];
        uint32_t asc_n = 0u;
        uint32_t desc_n = 0u;
        assert(dri_am_range_scan(&s, 0u, "group_02", "group_04", 0u, asc, 64u, &asc_n) == DRI_OK);
        assert(dri_am_range_scan(&s, 0u, "group_02", "group_04", 1u, desc, 64u, &desc_n) == DRI_OK);
        assert(asc_n == 12u && desc_n == 12u);
        for (i = 0u; i < asc_n; ++i) {
            assert(asc[i] == desc[desc_n - 1u - i]);
        }
    }

    /* Enforce duplicate limit on index 0 -> 5th record for group_00 rejected with DRI_ERR_BTREE_DUP_LIMIT */
    assert(dri_am_set_dup_limit(&s, 0u, 4u) == DRI_OK);
    {
        const char *ks[2] = {"group_00", "seq_9999"};
        uint16_t tmp = 0u;
        assert(dri_am_insert(&s, ks, 2u, 999u, 0u, &tmp) == DRI_ERR_BTREE_DUP_LIMIT);
        assert(dri_am_verify_invariants(&s) == DRI_OK);
    }

    assert(dri_am_stats(&s, &st) == DRI_OK);
    assert(st.active_records == 40u);
    assert(st.heights[0] >= 2u && st.heights[1] >= 2u);
}

static void test_locks_delete_rebalance_and_o1_reclamation(void) {
    dri_am_store_t s;
    dri_am_stats_t st;
    uint16_t rids[60];
    uint32_t i;

    assert(dri_am_init(&s, 4u) == DRI_OK);

    /* Insert 48 records across all 4 indexes */
    for (i = 0u; i < 48u; ++i) {
        char k0[32], k1[32], k2[32], k3[32];
        const char *ks[4] = {k0, k1, k2, k3};
        snprintf(k0, sizeof(k0), "p_%03u", i);
        snprintf(k1, sizeof(k1), "m_%03u", (i * 17u) % 48u);
        snprintf(k2, sizeof(k2), "b_%02u", i % 6u);
        snprintf(k3, sizeof(k3), "t_%06u", 5000u - i);
        assert(dri_am_insert(&s, ks, 4u, i, i + 100u, &rids[i]) == DRI_OK);
        assert(dri_am_verify_invariants(&s) == DRI_OK);
    }

    /* Multi-process shared & exclusive record lock matrix */
    assert(dri_am_lock_record(&s, rids[0], 10u, DRI_BTLOCK_SHARED_VAL) == DRI_OK);
    assert(dri_am_lock_record(&s, rids[0], 20u, DRI_BTLOCK_SHARED_VAL) == DRI_OK);
    /* PID 10 cannot upgrade while PID 20 also holds shared */
    assert(dri_am_lock_record(&s, rids[0], 10u, DRI_BTLOCK_EXCLUSIVE_VAL) == DRI_ERR_BTREE_LOCKED);
    /* Delete by PID 10 refused because PID 20 holds shared */
    assert(dri_am_delete(&s, rids[0], 10u) == DRI_ERR_BTREE_LOCKED);
    /* Unlock PID 20 -> PID 10 can now upgrade to EXCLUSIVE */
    assert(dri_am_unlock_record(&s, rids[0], 20u) == DRI_OK);
    assert(dri_am_lock_record(&s, rids[0], 10u, DRI_BTLOCK_EXCLUSIVE_VAL) == DRI_OK);
    /* PID 30 blocked on shared, exclusive, unlock, and delete */
    assert(dri_am_lock_record(&s, rids[0], 30u, DRI_BTLOCK_SHARED_VAL) == DRI_ERR_BTREE_LOCKED);
    assert(dri_am_unlock_record(&s, rids[0], 30u) == DRI_ERR_BTREE_LOCKED);
    assert(dri_am_delete(&s, rids[0], 30u) == DRI_ERR_BTREE_LOCKED);
    /* Owner PID 10 deletes cleanly */
    assert(dri_am_delete(&s, rids[0], 10u) == DRI_OK);
    assert(dri_am_verify_invariants(&s) == DRI_OK);

    /* Delete all remaining records in scrambled order to exercise borrow + merge + root shrink */
    for (i = 1u; i < 48u; ++i) {
        uint32_t idx = ((i * 29u) % 47u) + 1u;
        assert(dri_am_delete(&s, rids[idx], 1u) == DRI_OK);
        assert(dri_am_verify_invariants(&s) == DRI_OK);
    }

    assert(dri_am_stats(&s, &st) == DRI_OK);
    assert(st.active_records == 0u);
    assert(st.used_nodes == 0u);
    assert(st.free_nodes == DRI_BTREE_MAX_NODES);
    assert(st.free_records == DRI_BTREE_MAX_RECORDS);
    assert(st.reclaimed_records == 48u);
    assert(st.reclaimed_nodes > 0u);

    /* Re-insert 40 records reusing reclaimed pool slots without index reorganization */
    for (i = 0u; i < 40u; ++i) {
        char k0[32], k1[32], k2[32], k3[32];
        const char *ks[4] = {k0, k1, k2, k3};
        uint16_t rid = 0u;
        snprintf(k0, sizeof(k0), "re_%03u", i);
        snprintf(k1, sizeof(k1), "rk_%03u", 40u - i);
        snprintf(k2, sizeof(k2), "dup_%02u", i % 5u);
        snprintf(k3, sizeof(k3), "ts_%05u", i * 3u);
        assert(dri_am_insert(&s, ks, 4u, i, 0u, &rid) == DRI_OK);
        assert(dri_am_verify_invariants(&s) == DRI_OK);
    }
    assert(dri_am_stats(&s, &st) == DRI_OK);
    assert(st.active_records == 40u);
}

static void test_pool_exhaustion_is_atomic(void) {
    dri_am_store_t s;
    uint32_t i;
    int saw_full = 0;

    assert(dri_am_init(&s, 1u) == DRI_OK);
    for (i = 0u; i < DRI_BTREE_MAX_RECORDS + 10u; ++i) {
        char k0[32];
        const char *ks[1] = {k0};
        uint16_t rid = 0u;
        int32_t rc;
        snprintf(k0, sizeof(k0), "cap_%04u", i);
        rc = dri_am_insert(&s, ks, 1u, i, 0u, &rid);
        if (rc == DRI_ERR_BTREE_FULL) {
            saw_full = 1;
            assert(dri_am_verify_invariants(&s) == DRI_OK);
            break;
        }
        assert(rc == DRI_OK);
        assert(dri_am_verify_invariants(&s) == DRI_OK);
    }
    assert(saw_full == 1);
    assert(s.active_records == DRI_BTREE_MAX_RECORDS);
}

int main(void) {
    test_insert_search_duplicates_and_range_scan();
    test_locks_delete_rebalance_and_o1_reclamation();
    test_pool_exhaustion_is_atomic();
    printf("test_dri_access_btree: ALL PILLAR-11A ACCESS MANAGER ZERO-HEAP C99 CHECKS PASSED (abi=%s)\n",
           DRI_ABI_VERSION_STR);
    return 0;
}
