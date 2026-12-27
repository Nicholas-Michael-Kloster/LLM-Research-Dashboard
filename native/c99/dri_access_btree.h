#ifndef ZOE_DRI_ACCESS_BTREE_H
#define ZOE_DRI_ACCESS_BTREE_H

/*
 * Pillar 11A: Zero-Heap C99 Digital Research Access Manager Height-Balanced B-Tree.
 *
 * Clean-room C99 synthesis providing:
 *   - Static node pool [DRI_BTREE_MAX_NODES=128] and record pool [DRI_BTREE_MAX_RECORDS=256]
 *     with O(1) free-list space reclamation (zero malloc/free, zero index reorganization)
 *   - Up to DRI_BTREE_MAX_INDEXES (4) independent height-balanced B-Tree indexes (order t=4:
 *     3..7 keys per non-root node, 4..8 children)
 *   - Composite (key, rec_id) total ordering supporting deterministic duplicate keys and
 *     optional per-index duplicate ceilings (DRI_ERR_BTREE_DUP_LIMIT)
 *   - Ascending and descending range scans with duplicate-safe branch pruning
 *   - Multi-process shared/exclusive record locking with conflict detection (DRI_ERR_BTREE_LOCKED)
 *   - Full structural invariant verifier (uniform leaf depth, sorted composite keys,
 *     min/max separator bounds, free-list integrity, and node/record parity)
 *
 * Constitutional invariants enforced via dri_kernel_abi.h:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include "dri_kernel_abi.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_AM_MAX_SHARED_PIDS 8u

/* Compile-time ABI geometry verification against dri_kernel_abi.h */
typedef char dri_bt_order_check[(DRI_BTREE_ORDER == 4u) ? 1 : -1];
typedef char dri_bt_maxkeys_check[(DRI_BTREE_MAX_KEYS == (2u * DRI_BTREE_ORDER - 1u)) ? 1 : -1];
typedef char dri_bt_maxchild_check[(DRI_BTREE_MAX_CHILDREN == (2u * DRI_BTREE_ORDER)) ? 1 : -1];

typedef struct {
    char     key[DRI_BTREE_KEY_LEN];
    uint16_t rec_id;
    uint16_t reserved;
} dri_bt_entry_t;

typedef struct {
    uint8_t        active;
    uint8_t        is_leaf;
    uint8_t        num_keys;
    uint8_t        reserved;
    int16_t        next_free;
    int16_t        children[DRI_BTREE_MAX_CHILDREN];
    dri_bt_entry_t entries[DRI_BTREE_MAX_KEYS];
} dri_bt_node_t;

typedef struct {
    uint8_t  active;
    uint8_t  lock_mode;                        /* dri_btree_lock_t */
    uint8_t  shared_count;
    uint8_t  reserved;
    int16_t  next_free;
    uint16_t pad0;
    uint32_t lock_owner_pid;
    uint32_t shared_pids[DRI_AM_MAX_SHARED_PIDS];
    uint64_t payload_val;
    uint64_t aux_tag;
    char     keys[DRI_BTREE_MAX_INDEXES][DRI_BTREE_KEY_LEN];
} dri_am_record_t;

typedef struct {
    uint32_t num_indexes;
    uint32_t active_records;
    uint32_t free_records;
    uint32_t used_nodes;
    uint32_t free_nodes;
    uint32_t reclaimed_records;
    uint32_t reclaimed_nodes;
    uint32_t total_inserts;
    uint32_t total_deletes;
    uint32_t lock_conflicts;
    uint32_t heights[DRI_BTREE_MAX_INDEXES];
} dri_am_stats_t;

typedef struct {
    uint32_t        num_indexes;
    int16_t         roots[DRI_BTREE_MAX_INDEXES];
    uint16_t        dup_limits[DRI_BTREE_MAX_INDEXES]; /* 0 = unlimited */
    int16_t         free_node_head;
    int16_t         free_rec_head;
    uint32_t        free_node_count;
    uint32_t        free_rec_count;
    uint32_t        active_records;
    uint32_t        reclaimed_records;
    uint32_t        reclaimed_nodes;
    uint32_t        total_inserts;
    uint32_t        total_deletes;
    uint32_t        lock_conflicts;
    dri_bt_node_t   nodes[DRI_BTREE_MAX_NODES];
    dri_am_record_t records[DRI_BTREE_MAX_RECORDS];
} dri_am_store_t;

/* Lifecycle & configuration */
int32_t dri_am_init(dri_am_store_t *s, uint32_t num_indexes);
int32_t dri_am_set_dup_limit(dri_am_store_t *s, uint32_t index_id, uint16_t max_dups);

/* Core B-Tree operations */
int32_t dri_am_insert(dri_am_store_t *s, const char *const *keys, uint32_t num_keys,
                      uint64_t payload_val, uint64_t aux_tag, uint16_t *out_rec_id);
int32_t dri_am_search(const dri_am_store_t *s, uint32_t index_id, const char *key,
                      uint16_t *out_rec_ids, uint32_t max_out, uint32_t *out_count);
int32_t dri_am_range_scan(const dri_am_store_t *s, uint32_t index_id,
                          const char *min_key, const char *max_key,
                          uint8_t descending, uint16_t *out_rec_ids,
                          uint32_t max_out, uint32_t *out_count);

/* Multi-process shared/exclusive record locks & O(1) reclaiming delete */
int32_t dri_am_lock_record(dri_am_store_t *s, uint16_t rec_id, uint32_t pid, uint8_t lock_mode);
int32_t dri_am_unlock_record(dri_am_store_t *s, uint16_t rec_id, uint32_t pid);
int32_t dri_am_delete(dri_am_store_t *s, uint16_t rec_id, uint32_t caller_pid);

/* Inspection, invariant audit & telemetry */
int32_t dri_am_get_record(const dri_am_store_t *s, uint16_t rec_id,
                          uint64_t *out_payload, uint64_t *out_aux,
                          uint8_t *out_lock_mode);
int32_t dri_am_verify_invariants(const dri_am_store_t *s);
int32_t dri_am_stats(const dri_am_store_t *s, dri_am_stats_t *out);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_ACCESS_BTREE_H */
