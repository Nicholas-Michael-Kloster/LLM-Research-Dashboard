#include "dri_access_btree.h"

#include <string.h>

static void _norm_key(const char *src, char dst[DRI_BTREE_KEY_LEN]) {
    size_t i = 0u;
    memset(dst, 0, DRI_BTREE_KEY_LEN);
    if (!src) return;
    while (i + 1u < DRI_BTREE_KEY_LEN && src[i] != '\0') {
        dst[i] = src[i];
        i += 1u;
    }
}

static int _key_cmp(const char a[DRI_BTREE_KEY_LEN], const char b[DRI_BTREE_KEY_LEN]) {
    return memcmp(a, b, DRI_BTREE_KEY_LEN);
}

static int _entry_cmp(const dri_bt_entry_t *a, const dri_bt_entry_t *b) {
    int c = memcmp(a->key, b->key, DRI_BTREE_KEY_LEN);
    if (c != 0) return c;
    if (a->rec_id < b->rec_id) return -1;
    if (a->rec_id > b->rec_id) return 1;
    return 0;
}

static int16_t _node_alloc(dri_am_store_t *s, uint8_t is_leaf) {
    int16_t nid;
    uint32_t i;
    dri_bt_node_t *n;
    if (s->free_node_head < 0) return -1;
    nid = s->free_node_head;
    n = &s->nodes[nid];
    s->free_node_head = n->next_free;
    s->free_node_count -= 1u;

    memset(n, 0, sizeof(*n));
    n->active = 1u;
    n->is_leaf = is_leaf ? 1u : 0u;
    n->num_keys = 0u;
    n->next_free = -1;
    for (i = 0u; i < DRI_BTREE_MAX_CHILDREN; ++i) {
        n->children[i] = -1;
    }
    return nid;
}

static void _node_free(dri_am_store_t *s, int16_t nid) {
    dri_bt_node_t *n;
    if (nid < 0 || (uint32_t)nid >= DRI_BTREE_MAX_NODES) return;
    n = &s->nodes[nid];
    memset(n, 0, sizeof(*n));
    n->active = 0u;
    n->next_free = s->free_node_head;
    s->free_node_head = nid;
    s->free_node_count += 1u;
    s->reclaimed_nodes += 1u;
}

static int16_t _rec_alloc(dri_am_store_t *s) {
    int16_t rid;
    dri_am_record_t *r;
    if (s->free_rec_head < 0) return -1;
    rid = s->free_rec_head;
    r = &s->records[rid];
    s->free_rec_head = r->next_free;
    s->free_rec_count -= 1u;

    memset(r, 0, sizeof(*r));
    r->active = 1u;
    r->lock_mode = (uint8_t)DRI_BTLOCK_NONE_VAL;
    r->next_free = -1;
    s->active_records += 1u;
    return rid;
}

static void _rec_free(dri_am_store_t *s, uint16_t rid) {
    dri_am_record_t *r;
    if ((uint32_t)rid >= DRI_BTREE_MAX_RECORDS) return;
    r = &s->records[rid];
    memset(r, 0, sizeof(*r));
    r->active = 0u;
    r->next_free = s->free_rec_head;
    s->free_rec_head = (int16_t)rid;
    s->free_rec_count += 1u;
    s->active_records -= 1u;
    s->reclaimed_records += 1u;
}

int32_t dri_am_init(dri_am_store_t *s, uint32_t num_indexes) {
    uint32_t i;
    if (!s || num_indexes == 0u || num_indexes > DRI_BTREE_MAX_INDEXES) {
        return DRI_ERR_INVALID;
    }
    memset(s, 0, sizeof(*s));
    s->num_indexes = num_indexes;
    for (i = 0u; i < DRI_BTREE_MAX_INDEXES; ++i) {
        s->roots[i] = -1;
        s->dup_limits[i] = 0u;
    }
    for (i = 0u; i < DRI_BTREE_MAX_NODES; ++i) {
        s->nodes[i].active = 0u;
        s->nodes[i].next_free = (i + 1u < DRI_BTREE_MAX_NODES) ? (int16_t)(i + 1u) : -1;
    }
    s->free_node_head = 0;
    s->free_node_count = DRI_BTREE_MAX_NODES;

    for (i = 0u; i < DRI_BTREE_MAX_RECORDS; ++i) {
        s->records[i].active = 0u;
        s->records[i].next_free = (i + 1u < DRI_BTREE_MAX_RECORDS) ? (int16_t)(i + 1u) : -1;
    }
    s->free_rec_head = 0;
    s->free_rec_count = DRI_BTREE_MAX_RECORDS;
    return DRI_OK;
}

int32_t dri_am_set_dup_limit(dri_am_store_t *s, uint32_t index_id, uint16_t max_dups) {
    if (!s || index_id >= s->num_indexes) return DRI_ERR_INVALID;
    s->dup_limits[index_id] = max_dups;
    return DRI_OK;
}

/* Exact read-only node-allocation predictor for top-down CLRS insertion */
static uint32_t _predict_nodes_for_index(const dri_am_store_t *s, uint32_t idx,
                                         const dri_bt_entry_t *entry) {
    int16_t cur = s->roots[idx];
    uint32_t needed = 0u;
    uint8_t lo;
    uint8_t hi;

    if (cur < 0) return 1u;

    if (s->nodes[cur].num_keys == (uint8_t)DRI_BTREE_MAX_KEYS) {
        needed += 2u;
        if (_entry_cmp(entry, &s->nodes[cur].entries[DRI_BTREE_ORDER - 1u]) < 0) {
            lo = 0u;
            hi = (uint8_t)(DRI_BTREE_ORDER - 1u);
        } else {
            lo = (uint8_t)DRI_BTREE_ORDER;
            hi = (uint8_t)DRI_BTREE_MAX_KEYS;
        }
    } else {
        lo = 0u;
        hi = s->nodes[cur].num_keys;
    }

    while (!s->nodes[cur].is_leaf) {
        uint8_t k = lo;
        int16_t child;
        while (k < hi && _entry_cmp(entry, &s->nodes[cur].entries[k]) > 0) {
            k += 1u;
        }
        child = s->nodes[cur].children[k];
        if (s->nodes[child].num_keys == (uint8_t)DRI_BTREE_MAX_KEYS) {
            needed += 1u;
            if (_entry_cmp(entry, &s->nodes[child].entries[DRI_BTREE_ORDER - 1u]) < 0) {
                lo = 0u;
                hi = (uint8_t)(DRI_BTREE_ORDER - 1u);
            } else {
                lo = (uint8_t)DRI_BTREE_ORDER;
                hi = (uint8_t)DRI_BTREE_MAX_KEYS;
            }
            cur = child;
        } else {
            cur = child;
            lo = 0u;
            hi = s->nodes[cur].num_keys;
        }
    }
    return needed;
}

static uint32_t _count_key_in_node(const dri_am_store_t *s, int16_t nid,
                                   const char key[DRI_BTREE_KEY_LEN]) {
    const dri_bt_node_t *n;
    uint32_t cnt = 0u;
    uint8_t i;
    if (nid < 0) return 0u;
    n = &s->nodes[nid];
    for (i = 0u; i <= n->num_keys; ++i) {
        if (!n->is_leaf) {
            int skip = 0;
            if (i < n->num_keys && _key_cmp(n->entries[i].key, key) < 0) skip = 1;
            if (i > 0u && _key_cmp(n->entries[i - 1u].key, key) > 0) skip = 1;
            if (!skip) {
                cnt += _count_key_in_node(s, n->children[i], key);
            }
        }
        if (i < n->num_keys) {
            int c = _key_cmp(n->entries[i].key, key);
            if (c == 0) {
                cnt += 1u;
            } else if (c > 0) {
                break;
            }
        }
    }
    return cnt;
}

static void _split_child(dri_am_store_t *s, int16_t parent_id, uint8_t child_pos) {
    dri_bt_node_t *parent = &s->nodes[parent_id];
    int16_t y_id = parent->children[child_pos];
    dri_bt_node_t *y = &s->nodes[y_id];
    int16_t z_id = _node_alloc(s, y->is_leaf);
    dri_bt_node_t *z = &s->nodes[z_id];
    uint8_t j;
    const uint8_t t = (uint8_t)DRI_BTREE_ORDER;

    z->num_keys = (uint8_t)(t - 1u);
    for (j = 0u; j < (uint8_t)(t - 1u); ++j) {
        z->entries[j] = y->entries[j + t];
    }
    if (!y->is_leaf) {
        for (j = 0u; j < t; ++j) {
            z->children[j] = y->children[j + t];
            y->children[j + t] = -1;
        }
    }
    y->num_keys = (uint8_t)(t - 1u);

    for (j = parent->num_keys; j > child_pos; --j) {
        parent->children[j + 1u] = parent->children[j];
    }
    parent->children[child_pos + 1u] = z_id;

    for (j = parent->num_keys; j > child_pos; --j) {
        parent->entries[j] = parent->entries[j - 1u];
    }
    parent->entries[child_pos] = y->entries[t - 1u];
    parent->num_keys += 1u;
}

static void _insert_nonfull(dri_am_store_t *s, int16_t nid, const dri_bt_entry_t *entry) {
    int16_t cur_id = nid;
    for (;;) {
        dri_bt_node_t *x = &s->nodes[cur_id];
        int32_t i = (int32_t)x->num_keys - 1;
        if (x->is_leaf) {
            while (i >= 0 && _entry_cmp(entry, &x->entries[i]) < 0) {
                x->entries[i + 1] = x->entries[i];
                i -= 1;
            }
            x->entries[i + 1] = *entry;
            x->num_keys += 1u;
            return;
        } else {
            uint8_t child_pos;
            while (i >= 0 && _entry_cmp(entry, &x->entries[i]) < 0) {
                i -= 1;
            }
            child_pos = (uint8_t)(i + 1);
            if (s->nodes[x->children[child_pos]].num_keys == (uint8_t)DRI_BTREE_MAX_KEYS) {
                _split_child(s, cur_id, child_pos);
                if (_entry_cmp(entry, &x->entries[child_pos]) > 0) {
                    child_pos += 1u;
                }
            }
            cur_id = x->children[child_pos];
        }
    }
}

static void _btree_insert(dri_am_store_t *s, uint32_t idx, const dri_bt_entry_t *entry) {
    int16_t r_id = s->roots[idx];
    if (r_id < 0) {
        int16_t nr = _node_alloc(s, 1u);
        s->nodes[nr].entries[0] = *entry;
        s->nodes[nr].num_keys = 1u;
        s->roots[idx] = nr;
        return;
    }
    if (s->nodes[r_id].num_keys == (uint8_t)DRI_BTREE_MAX_KEYS) {
        int16_t new_root = _node_alloc(s, 0u);
        s->roots[idx] = new_root;
        s->nodes[new_root].children[0] = r_id;
        _split_child(s, new_root, 0u);
        _insert_nonfull(s, new_root, entry);
    } else {
        _insert_nonfull(s, r_id, entry);
    }
}

int32_t dri_am_insert(dri_am_store_t *s, const char *const *keys, uint32_t num_keys,
                      uint64_t payload_val, uint64_t aux_tag, uint16_t *out_rec_id) {
    char norm_keys[DRI_BTREE_MAX_INDEXES][DRI_BTREE_KEY_LEN];
    uint32_t idx;
    uint32_t total_nodes_needed = 0u;
    int16_t candidate_rid;
    int16_t rid;
    dri_am_record_t *rec;

    if (!s || !keys || num_keys != s->num_indexes || !out_rec_id) {
        return DRI_ERR_INVALID;
    }
    if (s->free_rec_head < 0) {
        return DRI_ERR_BTREE_FULL;
    }

    for (idx = 0u; idx < s->num_indexes; ++idx) {
        _norm_key(keys[idx], norm_keys[idx]);
    }

    /* Atomic duplicate limit pre-check across all indexes */
    for (idx = 0u; idx < s->num_indexes; ++idx) {
        if (s->dup_limits[idx] > 0u) {
            uint32_t existing = _count_key_in_node(s, s->roots[idx], norm_keys[idx]);
            if (existing >= (uint32_t)s->dup_limits[idx]) {
                return DRI_ERR_BTREE_DUP_LIMIT;
            }
        }
    }

    /* Atomic exact node-capacity pre-check across all indexes.
     * Fast path: a B-tree of <= 4096 nodes has height <= 8, so 12 nodes/index is a strict
     * upper bound on splits; skip double B-tree walk whenever free pool headroom exceeds it. */
    if (s->free_node_count < (uint32_t)s->num_indexes * 12u) {
        candidate_rid = s->free_rec_head;
        for (idx = 0u; idx < s->num_indexes; ++idx) {
            dri_bt_entry_t probe;
            memset(&probe, 0, sizeof(probe));
            memcpy(probe.key, norm_keys[idx], DRI_BTREE_KEY_LEN);
            probe.rec_id = (uint16_t)candidate_rid;
            total_nodes_needed += _predict_nodes_for_index(s, idx, &probe);
        }
        if (total_nodes_needed > s->free_node_count) {
            return DRI_ERR_BTREE_FULL;
        }
    }

    rid = _rec_alloc(s);
    rec = &s->records[rid];
    rec->payload_val = payload_val;
    rec->aux_tag = aux_tag;
    for (idx = 0u; idx < s->num_indexes; ++idx) {
        dri_bt_entry_t entry;
        memset(&entry, 0, sizeof(entry));
        memcpy(rec->keys[idx], norm_keys[idx], DRI_BTREE_KEY_LEN);
        memcpy(entry.key, norm_keys[idx], DRI_BTREE_KEY_LEN);
        entry.rec_id = (uint16_t)rid;
        _btree_insert(s, idx, &entry);
    }
    s->total_inserts += 1u;
    *out_rec_id = (uint16_t)rid;
    return DRI_OK;
}

static void _scan_node_asc(const dri_am_store_t *s, int16_t nid,
                           const char *min_key, const char *max_key,
                           uint16_t *out_rec_ids, uint32_t max_out, uint32_t *out_count) {
    const dri_bt_node_t *n;
    uint8_t i;
    if (nid < 0 || *out_count >= max_out) return;
    n = &s->nodes[nid];
    for (i = 0u; i <= n->num_keys && *out_count < max_out; ++i) {
        if (!n->is_leaf) {
            int skip = 0;
            if (min_key && i < n->num_keys && _key_cmp(n->entries[i].key, min_key) < 0) {
                skip = 1;
            }
            if (max_key && i > 0u && _key_cmp(n->entries[i - 1u].key, max_key) > 0) {
                skip = 1;
            }
            if (!skip) {
                _scan_node_asc(s, n->children[i], min_key, max_key,
                               out_rec_ids, max_out, out_count);
            }
        }
        if (i < n->num_keys && *out_count < max_out) {
            int ge_min = (!min_key || _key_cmp(n->entries[i].key, min_key) >= 0);
            int le_max = (!max_key || _key_cmp(n->entries[i].key, max_key) <= 0);
            if (ge_min && le_max) {
                if (out_rec_ids) out_rec_ids[*out_count] = n->entries[i].rec_id;
                *out_count += 1u;
            } else if (max_key && !le_max) {
                break;
            }
        }
    }
}

static void _scan_node_desc(const dri_am_store_t *s, int16_t nid,
                            const char *min_key, const char *max_key,
                            uint16_t *out_rec_ids, uint32_t max_out, uint32_t *out_count) {
    const dri_bt_node_t *n;
    int32_t i;
    if (nid < 0 || *out_count >= max_out) return;
    n = &s->nodes[nid];
    for (i = (int32_t)n->num_keys; i >= 0 && *out_count < max_out; --i) {
        uint8_t ui = (uint8_t)i;
        if (!n->is_leaf) {
            int skip = 0;
            if (min_key && ui < n->num_keys && _key_cmp(n->entries[ui].key, min_key) < 0) {
                skip = 1;
            }
            if (max_key && ui > 0u && _key_cmp(n->entries[ui - 1u].key, max_key) > 0) {
                skip = 1;
            }
            if (!skip) {
                _scan_node_desc(s, n->children[ui], min_key, max_key,
                                out_rec_ids, max_out, out_count);
            }
        }
        if (i > 0 && *out_count < max_out) {
            uint8_t eidx = (uint8_t)(i - 1);
            int ge_min = (!min_key || _key_cmp(n->entries[eidx].key, min_key) >= 0);
            int le_max = (!max_key || _key_cmp(n->entries[eidx].key, max_key) <= 0);
            if (ge_min && le_max) {
                if (out_rec_ids) out_rec_ids[*out_count] = n->entries[eidx].rec_id;
                *out_count += 1u;
            } else if (min_key && !ge_min) {
                break;
            }
        }
    }
}

int32_t dri_am_range_scan(const dri_am_store_t *s, uint32_t index_id,
                          const char *min_key, const char *max_key,
                          uint8_t descending, uint16_t *out_rec_ids,
                          uint32_t max_out, uint32_t *out_count) {
    char lo_buf[DRI_BTREE_KEY_LEN];
    char hi_buf[DRI_BTREE_KEY_LEN];
    const char *lo_ptr = NULL;
    const char *hi_ptr = NULL;

    if (!s || index_id >= s->num_indexes || !out_count) {
        return DRI_ERR_INVALID;
    }
    *out_count = 0u;
    if (min_key) {
        _norm_key(min_key, lo_buf);
        lo_ptr = lo_buf;
    }
    if (max_key) {
        _norm_key(max_key, hi_buf);
        hi_ptr = hi_buf;
    }
    if (lo_ptr && hi_ptr && _key_cmp(lo_ptr, hi_ptr) > 0) {
        return DRI_OK;
    }
    if (s->roots[index_id] < 0 || max_out == 0u) {
        return DRI_OK;
    }
    if (descending) {
        _scan_node_desc(s, s->roots[index_id], lo_ptr, hi_ptr, out_rec_ids, max_out, out_count);
    } else {
        _scan_node_asc(s, s->roots[index_id], lo_ptr, hi_ptr, out_rec_ids, max_out, out_count);
    }
    return DRI_OK;
}

int32_t dri_am_search(const dri_am_store_t *s, uint32_t index_id, const char *key,
                      uint16_t *out_rec_ids, uint32_t max_out, uint32_t *out_count) {
    int32_t rc;
    if (!s || index_id >= s->num_indexes || !key || !out_count) {
        return DRI_ERR_INVALID;
    }
    rc = dri_am_range_scan(s, index_id, key, key, 0u, out_rec_ids, max_out, out_count);
    if (rc != DRI_OK) return rc;
    if (*out_count == 0u) return DRI_ERR_BTREE_NOT_FOUND;
    return DRI_OK;
}

int32_t dri_am_lock_record(dri_am_store_t *s, uint16_t rec_id, uint32_t pid, uint8_t lock_mode) {
    dri_am_record_t *r;
    uint8_t i;
    if (!s || (uint32_t)rec_id >= DRI_BTREE_MAX_RECORDS) {
        return DRI_ERR_BTREE_NOT_FOUND;
    }
    if (lock_mode != (uint8_t)DRI_BTLOCK_SHARED_VAL &&
        lock_mode != (uint8_t)DRI_BTLOCK_EXCLUSIVE_VAL) {
        return DRI_ERR_INVALID;
    }
    r = &s->records[rec_id];
    if (!r->active) return DRI_ERR_BTREE_NOT_FOUND;

    if (r->lock_mode == (uint8_t)DRI_BTLOCK_NONE_VAL) {
        if (lock_mode == (uint8_t)DRI_BTLOCK_SHARED_VAL) {
            r->lock_mode = (uint8_t)DRI_BTLOCK_SHARED_VAL;
            r->shared_pids[0] = pid;
            r->shared_count = 1u;
            r->lock_owner_pid = 0u;
        } else {
            r->lock_mode = (uint8_t)DRI_BTLOCK_EXCLUSIVE_VAL;
            r->lock_owner_pid = pid;
            r->shared_count = 0u;
        }
        return DRI_OK;
    }

    if (r->lock_mode == (uint8_t)DRI_BTLOCK_SHARED_VAL) {
        if (lock_mode == (uint8_t)DRI_BTLOCK_SHARED_VAL) {
            for (i = 0u; i < r->shared_count; ++i) {
                if (r->shared_pids[i] == pid) return DRI_OK;
            }
            if (r->shared_count < (uint8_t)DRI_AM_MAX_SHARED_PIDS) {
                r->shared_pids[r->shared_count] = pid;
                r->shared_count += 1u;
                return DRI_OK;
            }
            s->lock_conflicts += 1u;
            return DRI_ERR_BTREE_LOCKED;
        }
        /* Requested EXCLUSIVE: allow upgrade only if pid is sole shared holder */
        if (r->shared_count == 1u && r->shared_pids[0] == pid) {
            r->lock_mode = (uint8_t)DRI_BTLOCK_EXCLUSIVE_VAL;
            r->lock_owner_pid = pid;
            r->shared_count = 0u;
            return DRI_OK;
        }
        s->lock_conflicts += 1u;
        return DRI_ERR_BTREE_LOCKED;
    }

    /* Currently EXCLUSIVE */
    if (r->lock_owner_pid == pid) {
        /* Same PID retains its stronger EXCLUSIVE lock idempotently */
        return DRI_OK;
    }
    s->lock_conflicts += 1u;
    return DRI_ERR_BTREE_LOCKED;
}

int32_t dri_am_unlock_record(dri_am_store_t *s, uint16_t rec_id, uint32_t pid) {
    dri_am_record_t *r;
    uint8_t i;
    if (!s || (uint32_t)rec_id >= DRI_BTREE_MAX_RECORDS) {
        return DRI_ERR_BTREE_NOT_FOUND;
    }
    r = &s->records[rec_id];
    if (!r->active) return DRI_ERR_BTREE_NOT_FOUND;

    if (r->lock_mode == (uint8_t)DRI_BTLOCK_NONE_VAL) {
        return DRI_OK;
    }
    if (r->lock_mode == (uint8_t)DRI_BTLOCK_EXCLUSIVE_VAL) {
        if (r->lock_owner_pid != pid) {
            s->lock_conflicts += 1u;
            return DRI_ERR_BTREE_LOCKED;
        }
        r->lock_mode = (uint8_t)DRI_BTLOCK_NONE_VAL;
        r->lock_owner_pid = 0u;
        return DRI_OK;
    }
    /* SHARED */
    for (i = 0u; i < r->shared_count; ++i) {
        if (r->shared_pids[i] == pid) {
            uint8_t j;
            for (j = i; (uint8_t)(j + 1u) < r->shared_count; ++j) {
                r->shared_pids[j] = r->shared_pids[j + 1u];
            }
            r->shared_count -= 1u;
            if (r->shared_count == 0u) {
                r->lock_mode = (uint8_t)DRI_BTLOCK_NONE_VAL;
            }
            return DRI_OK;
        }
    }
    s->lock_conflicts += 1u;
    return DRI_ERR_BTREE_LOCKED;
}

/* CLRS B-Tree deletion helpers (t = DRI_BTREE_ORDER = 4) */
static dri_bt_entry_t _get_predecessor(const dri_am_store_t *s, int16_t nid) {
    const dri_bt_node_t *cur = &s->nodes[nid];
    while (!cur->is_leaf) {
        cur = &s->nodes[cur->children[cur->num_keys]];
    }
    return cur->entries[cur->num_keys - 1u];
}

static dri_bt_entry_t _get_successor(const dri_am_store_t *s, int16_t nid) {
    const dri_bt_node_t *cur = &s->nodes[nid];
    while (!cur->is_leaf) {
        cur = &s->nodes[cur->children[0]];
    }
    return cur->entries[0];
}

static void _merge_children(dri_am_store_t *s, int16_t parent_id, uint8_t idx) {
    dri_bt_node_t *parent = &s->nodes[parent_id];
    int16_t left_id = parent->children[idx];
    int16_t right_id = parent->children[idx + 1u];
    dri_bt_node_t *left = &s->nodes[left_id];
    dri_bt_node_t *right = &s->nodes[right_id];
    uint8_t j;
    const uint8_t base = left->num_keys;

    left->entries[base] = parent->entries[idx];
    for (j = 0u; j < right->num_keys; ++j) {
        left->entries[base + 1u + j] = right->entries[j];
    }
    if (!left->is_leaf) {
        for (j = 0u; j <= right->num_keys; ++j) {
            left->children[base + 1u + j] = right->children[j];
        }
    }
    left->num_keys = (uint8_t)(base + 1u + right->num_keys);

    for (j = idx; (uint8_t)(j + 1u) < parent->num_keys; ++j) {
        parent->entries[j] = parent->entries[j + 1u];
    }
    for (j = (uint8_t)(idx + 1u); j < parent->num_keys; ++j) {
        parent->children[j] = parent->children[j + 1u];
    }
    parent->children[parent->num_keys] = -1;
    parent->num_keys -= 1u;

    _node_free(s, right_id);
}

static void _borrow_from_prev(dri_am_store_t *s, int16_t parent_id, uint8_t idx) {
    dri_bt_node_t *parent = &s->nodes[parent_id];
    dri_bt_node_t *child = &s->nodes[parent->children[idx]];
    dri_bt_node_t *sib = &s->nodes[parent->children[idx - 1u]];
    int32_t j;

    for (j = (int32_t)child->num_keys - 1; j >= 0; --j) {
        child->entries[j + 1] = child->entries[j];
    }
    if (!child->is_leaf) {
        for (j = (int32_t)child->num_keys; j >= 0; --j) {
            child->children[j + 1] = child->children[j];
        }
        child->children[0] = sib->children[sib->num_keys];
        sib->children[sib->num_keys] = -1;
    }
    child->entries[0] = parent->entries[idx - 1u];
    parent->entries[idx - 1u] = sib->entries[sib->num_keys - 1u];
    child->num_keys += 1u;
    sib->num_keys -= 1u;
}

static void _borrow_from_next(dri_am_store_t *s, int16_t parent_id, uint8_t idx) {
    dri_bt_node_t *parent = &s->nodes[parent_id];
    dri_bt_node_t *child = &s->nodes[parent->children[idx]];
    dri_bt_node_t *sib = &s->nodes[parent->children[idx + 1u]];
    uint8_t j;

    child->entries[child->num_keys] = parent->entries[idx];
    if (!child->is_leaf) {
        child->children[child->num_keys + 1u] = sib->children[0];
    }
    parent->entries[idx] = sib->entries[0];

    for (j = 1u; j < sib->num_keys; ++j) {
        sib->entries[j - 1u] = sib->entries[j];
    }
    if (!sib->is_leaf) {
        for (j = 1u; j <= sib->num_keys; ++j) {
            sib->children[j - 1u] = sib->children[j];
        }
        sib->children[sib->num_keys] = -1;
    }
    child->num_keys += 1u;
    sib->num_keys -= 1u;
}

static void _delete_from_node(dri_am_store_t *s, int16_t nid, const dri_bt_entry_t *target) {
    dri_bt_node_t *x = &s->nodes[nid];
    uint8_t i = 0u;
    const uint8_t t = (uint8_t)DRI_BTREE_ORDER;

    while (i < x->num_keys && _entry_cmp(target, &x->entries[i]) > 0) {
        i += 1u;
    }

    if (i < x->num_keys && _entry_cmp(target, &x->entries[i]) == 0) {
        if (x->is_leaf) {
            uint8_t j;
            for (j = i; (uint8_t)(j + 1u) < x->num_keys; ++j) {
                x->entries[j] = x->entries[j + 1u];
            }
            x->num_keys -= 1u;
            return;
        }
        /* Internal node contains target at entries[i] */
        if (s->nodes[x->children[i]].num_keys >= t) {
            dri_bt_entry_t pred = _get_predecessor(s, x->children[i]);
            x->entries[i] = pred;
            _delete_from_node(s, x->children[i], &pred);
        } else if (s->nodes[x->children[i + 1u]].num_keys >= t) {
            dri_bt_entry_t succ = _get_successor(s, x->children[i + 1u]);
            x->entries[i] = succ;
            _delete_from_node(s, x->children[i + 1u], &succ);
        } else {
            int16_t merged_id = x->children[i];
            _merge_children(s, nid, i);
            _delete_from_node(s, merged_id, target);
        }
        return;
    }

    if (x->is_leaf) {
        return; /* Not found */
    }

    {
        uint8_t descend_pos = i;
        int16_t child_id = x->children[descend_pos];
        if (s->nodes[child_id].num_keys == (uint8_t)(t - 1u)) {
            if (descend_pos > 0u && s->nodes[x->children[descend_pos - 1u]].num_keys >= t) {
                _borrow_from_prev(s, nid, descend_pos);
            } else if (descend_pos < x->num_keys &&
                       s->nodes[x->children[descend_pos + 1u]].num_keys >= t) {
                _borrow_from_next(s, nid, descend_pos);
            } else {
                if (descend_pos < x->num_keys) {
                    _merge_children(s, nid, descend_pos);
                } else {
                    descend_pos -= 1u;
                    _merge_children(s, nid, descend_pos);
                }
            }
        }
        _delete_from_node(s, x->children[descend_pos], target);
    }
}

static void _btree_delete(dri_am_store_t *s, uint32_t idx, const dri_bt_entry_t *target) {
    int16_t root_id = s->roots[idx];
    if (root_id < 0) return;
    _delete_from_node(s, root_id, target);

    if (s->nodes[root_id].num_keys == 0u) {
        if (s->nodes[root_id].is_leaf) {
            s->roots[idx] = -1;
            _node_free(s, root_id);
        } else {
            int16_t new_root = s->nodes[root_id].children[0];
            s->roots[idx] = new_root;
            _node_free(s, root_id);
        }
    }
}

int32_t dri_am_delete(dri_am_store_t *s, uint16_t rec_id, uint32_t caller_pid) {
    dri_am_record_t *r;
    uint32_t idx;
    char saved_keys[DRI_BTREE_MAX_INDEXES][DRI_BTREE_KEY_LEN];

    if (!s || (uint32_t)rec_id >= DRI_BTREE_MAX_RECORDS) {
        return DRI_ERR_BTREE_NOT_FOUND;
    }
    r = &s->records[rec_id];
    if (!r->active) return DRI_ERR_BTREE_NOT_FOUND;

    /* Refuse delete if locked by another PID */
    if (r->lock_mode == (uint8_t)DRI_BTLOCK_EXCLUSIVE_VAL && r->lock_owner_pid != caller_pid) {
        s->lock_conflicts += 1u;
        return DRI_ERR_BTREE_LOCKED;
    }
    if (r->lock_mode == (uint8_t)DRI_BTLOCK_SHARED_VAL) {
        if (r->shared_count > 1u ||
            (r->shared_count == 1u && r->shared_pids[0] != caller_pid)) {
            s->lock_conflicts += 1u;
            return DRI_ERR_BTREE_LOCKED;
        }
    }

    for (idx = 0u; idx < s->num_indexes; ++idx) {
        memcpy(saved_keys[idx], r->keys[idx], DRI_BTREE_KEY_LEN);
    }

    for (idx = 0u; idx < s->num_indexes; ++idx) {
        dri_bt_entry_t target;
        memset(&target, 0, sizeof(target));
        memcpy(target.key, saved_keys[idx], DRI_BTREE_KEY_LEN);
        target.rec_id = rec_id;
        _btree_delete(s, idx, &target);
    }

    _rec_free(s, rec_id);
    s->total_deletes += 1u;
    return DRI_OK;
}

int32_t dri_am_get_record(const dri_am_store_t *s, uint16_t rec_id,
                          uint64_t *out_payload, uint64_t *out_aux,
                          uint8_t *out_lock_mode) {
    const dri_am_record_t *r;
    if (!s || (uint32_t)rec_id >= DRI_BTREE_MAX_RECORDS) {
        return DRI_ERR_BTREE_NOT_FOUND;
    }
    r = &s->records[rec_id];
    if (!r->active) return DRI_ERR_BTREE_NOT_FOUND;
    if (out_payload) *out_payload = r->payload_val;
    if (out_aux) *out_aux = r->aux_tag;
    if (out_lock_mode) *out_lock_mode = r->lock_mode;
    return DRI_OK;
}

typedef struct {
    uint8_t  visited_nodes[DRI_BTREE_MAX_NODES];
    uint32_t total_visited_nodes;
    int32_t  expected_leaf_depth;
    uint32_t entries_in_index;
} _inv_ctx_t;

static int32_t _verify_node(const dri_am_store_t *s, uint32_t idx, int16_t nid,
                            int is_root, int32_t depth,
                            const dri_bt_entry_t *lower_bound,
                            const dri_bt_entry_t *upper_bound,
                            _inv_ctx_t *ictx) {
    const dri_bt_node_t *n;
    uint8_t i;

    if (nid < 0 || (uint32_t)nid >= DRI_BTREE_MAX_NODES) return DRI_ERR_INVALID;
    if (ictx->visited_nodes[nid]) return DRI_ERR_INVALID;
    n = &s->nodes[nid];
    if (!n->active) return DRI_ERR_INVALID;

    ictx->visited_nodes[nid] = 1u;
    ictx->total_visited_nodes += 1u;

    if (n->num_keys > (uint8_t)DRI_BTREE_MAX_KEYS) return DRI_ERR_INVALID;
    if (is_root) {
        if (n->num_keys < 1u) return DRI_ERR_INVALID;
    } else {
        if (n->num_keys < (uint8_t)(DRI_BTREE_ORDER - 1u)) return DRI_ERR_INVALID;
    }

    for (i = 0u; i < n->num_keys; ++i) {
        const dri_bt_entry_t *e = &n->entries[i];
        if ((uint32_t)e->rec_id >= DRI_BTREE_MAX_RECORDS) return DRI_ERR_INVALID;
        if (!s->records[e->rec_id].active) return DRI_ERR_INVALID;
        if (_key_cmp(s->records[e->rec_id].keys[idx], e->key) != 0) return DRI_ERR_INVALID;
        if (lower_bound && _entry_cmp(e, lower_bound) <= 0) return DRI_ERR_INVALID;
        if (upper_bound && _entry_cmp(e, upper_bound) >= 0) return DRI_ERR_INVALID;
        if (i > 0u && _entry_cmp(&n->entries[i - 1u], e) >= 0) return DRI_ERR_INVALID;
        ictx->entries_in_index += 1u;
    }

    if (n->is_leaf) {
        if (ictx->expected_leaf_depth < 0) {
            ictx->expected_leaf_depth = depth;
        } else if (ictx->expected_leaf_depth != depth) {
            return DRI_ERR_INVALID;
        }
        return DRI_OK;
    }

    for (i = 0u; i <= n->num_keys; ++i) {
        const dri_bt_entry_t *child_lo = (i == 0u) ? lower_bound : &n->entries[i - 1u];
        const dri_bt_entry_t *child_hi = (i == n->num_keys) ? upper_bound : &n->entries[i];
        int32_t rc = _verify_node(s, idx, n->children[i], 0, depth + 1,
                                  child_lo, child_hi, ictx);
        if (rc != DRI_OK) return rc;
    }
    return DRI_OK;
}

int32_t dri_am_verify_invariants(const dri_am_store_t *s) {
    _inv_ctx_t ictx;
    uint32_t idx;
    uint32_t free_nodes_seen = 0u;
    uint32_t free_recs_seen = 0u;
    uint32_t active_recs_seen = 0u;
    uint8_t seen_free_node[DRI_BTREE_MAX_NODES];
    uint8_t seen_free_rec[DRI_BTREE_MAX_RECORDS];
    int16_t cur;
    uint32_t i;

    if (!s || s->num_indexes == 0u || s->num_indexes > DRI_BTREE_MAX_INDEXES) {
        return DRI_ERR_INVALID;
    }
    memset(&ictx, 0, sizeof(ictx));
    memset(seen_free_node, 0, sizeof(seen_free_node));
    memset(seen_free_rec, 0, sizeof(seen_free_rec));

    /* Verify node free-list integrity */
    cur = s->free_node_head;
    while (cur >= 0) {
        if ((uint32_t)cur >= DRI_BTREE_MAX_NODES) return DRI_ERR_INVALID;
        if (seen_free_node[cur] || s->nodes[cur].active) return DRI_ERR_INVALID;
        seen_free_node[cur] = 1u;
        free_nodes_seen += 1u;
        cur = s->nodes[cur].next_free;
    }
    if (free_nodes_seen != s->free_node_count) return DRI_ERR_INVALID;

    /* Verify record free-list integrity */
    cur = s->free_rec_head;
    while (cur >= 0) {
        if ((uint32_t)cur >= DRI_BTREE_MAX_RECORDS) return DRI_ERR_INVALID;
        if (seen_free_rec[cur] || s->records[cur].active) return DRI_ERR_INVALID;
        seen_free_rec[cur] = 1u;
        free_recs_seen += 1u;
        cur = s->records[cur].next_free;
    }
    if (free_recs_seen != s->free_rec_count) return DRI_ERR_INVALID;
    for (i = 0u; i < DRI_BTREE_MAX_RECORDS; ++i) {
        if (s->records[i].active) active_recs_seen += 1u;
    }
    if (active_recs_seen != s->active_records) return DRI_ERR_INVALID;
    if (active_recs_seen + free_recs_seen != DRI_BTREE_MAX_RECORDS) return DRI_ERR_INVALID;

    /* Verify every active index B-Tree */
    for (idx = 0u; idx < s->num_indexes; ++idx) {
        ictx.expected_leaf_depth = -1;
        ictx.entries_in_index = 0u;
        if (s->roots[idx] >= 0) {
            int32_t rc = _verify_node(s, idx, s->roots[idx], 1, 0, NULL, NULL, &ictx);
            if (rc != DRI_OK) return rc;
        }
        if (ictx.entries_in_index != s->active_records) return DRI_ERR_INVALID;
    }

    if (ictx.total_visited_nodes + s->free_node_count != DRI_BTREE_MAX_NODES) {
        return DRI_ERR_INVALID;
    }
    return DRI_OK;
}

static uint32_t _tree_height(const dri_am_store_t *s, int16_t root_id) {
    uint32_t h = 0u;
    int16_t cur = root_id;
    while (cur >= 0) {
        h += 1u;
        if (s->nodes[cur].is_leaf) break;
        cur = s->nodes[cur].children[0];
    }
    return h;
}

int32_t dri_am_stats(const dri_am_store_t *s, dri_am_stats_t *out) {
    uint32_t i;
    if (!s || !out) return DRI_ERR_INVALID;
    memset(out, 0, sizeof(*out));
    out->num_indexes = s->num_indexes;
    out->active_records = s->active_records;
    out->free_records = s->free_rec_count;
    out->used_nodes = DRI_BTREE_MAX_NODES - s->free_node_count;
    out->free_nodes = s->free_node_count;
    out->reclaimed_records = s->reclaimed_records;
    out->reclaimed_nodes = s->reclaimed_nodes;
    out->total_inserts = s->total_inserts;
    out->total_deletes = s->total_deletes;
    out->lock_conflicts = s->lock_conflicts;
    for (i = 0u; i < s->num_indexes; ++i) {
        out->heights[i] = _tree_height(s, s->roots[i]);
    }
    return DRI_OK;
}
