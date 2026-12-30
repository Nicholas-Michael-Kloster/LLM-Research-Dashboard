/* Nuclide Research ||| - Zero-Heap C99 Unified Deterministic Ring & BAR0 ABI
 *
 * Single-source SPSC ring and lease-gate control block bridging:
 *   1. GEM Shell (GTK3 / Wayland Desktop)
 *   2. Presentation Team (Native VDI + 1990 VGA Classic Mode)
 *   3. Rome OS (4-OS & Hardware Fleet Control Plane)
 *   4. Linux Symbiote (XDG, PipeWire/D-Bus, Landlock/BPF-LSM Watchdog)
 *   5. Silicon / KVM Backend (KVM Core-Pin + Core-47 SystemVerilog RTL)
 *
 * Aligned to native/c99/dri_abi.yaml (64-byte cache-line slots, zero malloc).
 * Constitutional invariants: advisory_only=1, clinical_action_authorized=0,
 * cure_claim=0, wet_lab_validation_required=1, sentience_claimed=0,
 * zoe_clone_claimed=0, l5_agi_qualified=0.
 */
#ifndef DRI_UNIFIED_RING_H
#define DRI_UNIFIED_RING_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_UNIFIED_MAGIC            0x44524931u /* "DRI1" from dri_abi.yaml */
#define DRI_UNIFIED_ABI_VERSION      0x00020100u /* v2.1.0 */
#define DRI_UNIFIED_RING_SLOTS       64u
#define DRI_UNIFIED_RING_MASK        (DRI_UNIFIED_RING_SLOTS - 1u)
#define DRI_UNIFIED_PAYLOAD_BYTES    40u

/* Channel identifiers across the 5 unified planes */
#define DRI_CHAN_GEM_SHELL           1u
#define DRI_CHAN_PRESENTATION_TEAM   2u
#define DRI_CHAN_ROME_OS_FLEET       3u
#define DRI_CHAN_LINUX_SYMBIOTE      4u
#define DRI_CHAN_SILICON_RTL         5u
#define DRI_CHAN_KNOWLEDGESET        6u

/* Message opcodes */
#define DRI_OP_HEARTBEAT             0x01u
#define DRI_OP_TELEMETRY             0x02u
#define DRI_OP_POLICY_GATE           0x03u
#define DRI_OP_FLEET_ATTEST          0x04u
#define DRI_OP_VDI_IMPORT            0x05u
#define DRI_OP_WATCHDOG_LEASE        0x06u
#define DRI_OP_RTL_VECTOR            0x07u

/* Symbiotic lease gate states (Halbwachs fail-closed automaton) */
#define DRI_LEASE_ACTIVE             1u
#define DRI_LEASE_FAIL_CLOSED        2u
#define DRI_LEASE_RECOVERING         3u

/* Exact 64-byte cache-line-aligned ring slot (zero heap) */
typedef struct __attribute__((aligned(64))) dri_unified_slot {
    uint32_t magic;
    uint32_t seq;
    uint16_t channel;
    uint16_t opcode;
    uint32_t flags;
    uint64_t timestamp_us;
    uint8_t  payload[DRI_UNIFIED_PAYLOAD_BYTES];
} dri_unified_slot_t;

/* BAR0-compatible control & telemetry register bank (mirrors RTL/KVM MMIO) */
typedef struct __attribute__((aligned(64))) dri_unified_bar0 {
    uint32_t magic;
    uint32_t abi_version;
    uint32_t head;
    uint32_t tail;
    uint32_t seq_counter;
    uint32_t dropped_count;
    uint32_t lease_state;
    uint32_t lease_epoch;
    uint64_t last_gem_heartbeat_us;
    uint64_t last_linux_heartbeat_us;
    uint64_t lease_ttl_us;
    uint32_t constitutional_mask; /* bit0=advisory, bit3=wet_lab -> 0x09 */
    uint32_t crc_accumulator;
    dri_unified_slot_t slots[DRI_UNIFIED_RING_SLOTS];
} dri_unified_bar0_t;

void     dri_unified_init(dri_unified_bar0_t *bar0, uint64_t lease_ttl_us);
int32_t  dri_unified_push(
    dri_unified_bar0_t *bar0,
    uint16_t channel,
    uint16_t opcode,
    uint32_t flags,
    uint64_t timestamp_us,
    const uint8_t *payload,
    uint32_t payload_len
);
int32_t  dri_unified_pop(dri_unified_bar0_t *bar0, dri_unified_slot_t *out_slot);
uint32_t dri_unified_depth(const dri_unified_bar0_t *bar0);
uint32_t dri_unified_heartbeat(
    dri_unified_bar0_t *bar0,
    uint32_t domain, /* 0 = GEM, 1 = Linux */
    uint64_t now_us
);
uint32_t dri_unified_check_lease(dri_unified_bar0_t *bar0, uint64_t now_us);
uint32_t dri_unified_constitutional_mask(void);

#ifdef __cplusplus
}
#endif

#endif /* DRI_UNIFIED_RING_H */
