/* Nuclide Research ||| - Zero-Heap C99 Unified Deterministic Ring Implementation */
#include "dri_unified_ring.h"

#include <string.h>

/* Constitutional bitmask:
 *   bit0: advisory_only = 1
 *   bit1: clinical_action_authorized = 0
 *   bit2: cure_claim = 0
 *   bit3: wet_lab_validation_required = 1
 *   bit4: sentience_claimed = 0
 *   bit5: zoe_clone_claimed = 0
 *   bit6: l5_agi_qualified = 0
 */
#define DRI_CONSTITUTIONAL_VALID_MASK 0x09u

static uint32_t fnv1a_step(uint32_t h, const uint8_t *data, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        h ^= (uint32_t)data[i];
        h *= 16777619u;
    }
    return h;
}

uint32_t dri_unified_constitutional_mask(void) {
    return DRI_CONSTITUTIONAL_VALID_MASK;
}

void dri_unified_init(dri_unified_bar0_t *bar0, uint64_t lease_ttl_us) {
    if (!bar0) {
        return;
    }
    memset(bar0, 0, sizeof(*bar0));
    bar0->magic = DRI_UNIFIED_MAGIC;
    bar0->abi_version = DRI_UNIFIED_ABI_VERSION;
    bar0->lease_state = DRI_LEASE_ACTIVE;
    bar0->lease_epoch = 1u;
    bar0->lease_ttl_us = (lease_ttl_us > 0u) ? lease_ttl_us : 5000000u; /* 5s default */
    bar0->constitutional_mask = DRI_CONSTITUTIONAL_VALID_MASK;
    bar0->crc_accumulator = 2166136261u;
}

uint32_t dri_unified_depth(const dri_unified_bar0_t *bar0) {
    if (!bar0 || bar0->magic != DRI_UNIFIED_MAGIC) {
        return 0u;
    }
    return (bar0->head - bar0->tail);
}

int32_t dri_unified_push(
    dri_unified_bar0_t *bar0,
    uint16_t channel,
    uint16_t opcode,
    uint32_t flags,
    uint64_t timestamp_us,
    const uint8_t *payload,
    uint32_t payload_len
) {
    if (!bar0 || bar0->magic != DRI_UNIFIED_MAGIC) {
        return -1;
    }
    if (bar0->constitutional_mask != DRI_CONSTITUTIONAL_VALID_MASK) {
        return -2;
    }
    /* Bounded non-blocking ring: never allocate, drop cleanly if full */
    if ((bar0->head - bar0->tail) >= DRI_UNIFIED_RING_SLOTS) {
        bar0->dropped_count += 1u;
        return -3;
    }
    uint32_t idx = bar0->head & DRI_UNIFIED_RING_MASK;
    dri_unified_slot_t *slot = &bar0->slots[idx];
    slot->magic = DRI_UNIFIED_MAGIC;
    bar0->seq_counter += 1u;
    slot->seq = bar0->seq_counter;
    slot->channel = channel;
    slot->opcode = opcode;
    slot->flags = flags;
    slot->timestamp_us = timestamp_us;
    uint32_t copy_n = 0u;
    if (payload && payload_len > 0u) {
        copy_n = (payload_len > DRI_UNIFIED_PAYLOAD_BYTES)
                     ? DRI_UNIFIED_PAYLOAD_BYTES
                     : payload_len;
        memcpy(slot->payload, payload, copy_n);
    }
    if (copy_n < DRI_UNIFIED_PAYLOAD_BYTES) {
        memset(slot->payload + copy_n, 0, DRI_UNIFIED_PAYLOAD_BYTES - copy_n);
    }
    bar0->crc_accumulator = fnv1a_step(
        bar0->crc_accumulator,
        (const uint8_t *)slot,
        sizeof(*slot)
    );
    bar0->head += 1u;
    return (int32_t)slot->seq;
}

int32_t dri_unified_pop(dri_unified_bar0_t *bar0, dri_unified_slot_t *out_slot) {
    if (!bar0 || !out_slot || bar0->magic != DRI_UNIFIED_MAGIC) {
        return -1;
    }
    if (bar0->head == bar0->tail) {
        return 0; /* empty */
    }
    uint32_t idx = bar0->tail & DRI_UNIFIED_RING_MASK;
    memcpy(out_slot, &bar0->slots[idx], sizeof(*out_slot));
    bar0->tail += 1u;
    return 1;
}

uint32_t dri_unified_heartbeat(
    dri_unified_bar0_t *bar0,
    uint32_t domain,
    uint64_t now_us
) {
    if (!bar0 || bar0->magic != DRI_UNIFIED_MAGIC) {
        return DRI_LEASE_FAIL_CLOSED;
    }
    if (domain == 0u) {
        bar0->last_gem_heartbeat_us = now_us;
    } else {
        bar0->last_linux_heartbeat_us = now_us;
    }
    if (bar0->lease_state == DRI_LEASE_FAIL_CLOSED) {
        bar0->lease_state = DRI_LEASE_RECOVERING;
        bar0->lease_epoch += 1u;
    }
    if (bar0->last_gem_heartbeat_us > 0u && bar0->last_linux_heartbeat_us > 0u) {
        uint64_t g_age = (now_us >= bar0->last_gem_heartbeat_us)
                             ? (now_us - bar0->last_gem_heartbeat_us) : 0u;
        uint64_t l_age = (now_us >= bar0->last_linux_heartbeat_us)
                             ? (now_us - bar0->last_linux_heartbeat_us) : 0u;
        if (g_age <= bar0->lease_ttl_us && l_age <= bar0->lease_ttl_us) {
            bar0->lease_state = DRI_LEASE_ACTIVE;
        }
    }
    return bar0->lease_state;
}

uint32_t dri_unified_check_lease(dri_unified_bar0_t *bar0, uint64_t now_us) {
    if (!bar0 || bar0->magic != DRI_UNIFIED_MAGIC) {
        return DRI_LEASE_FAIL_CLOSED;
    }
    if (bar0->last_gem_heartbeat_us > 0u && now_us > bar0->last_gem_heartbeat_us) {
        if ((now_us - bar0->last_gem_heartbeat_us) > bar0->lease_ttl_us) {
            bar0->lease_state = DRI_LEASE_FAIL_CLOSED;
            return bar0->lease_state;
        }
    }
    if (bar0->last_linux_heartbeat_us > 0u && now_us > bar0->last_linux_heartbeat_us) {
        if ((now_us - bar0->last_linux_heartbeat_us) > bar0->lease_ttl_us) {
            bar0->lease_state = DRI_LEASE_FAIL_CLOSED;
            return bar0->lease_state;
        }
    }
    return bar0->lease_state;
}
