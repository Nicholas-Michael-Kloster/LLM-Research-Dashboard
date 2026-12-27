#ifndef ZOE_DRI_CDOS_VMM_H
#define ZOE_DRI_CDOS_VMM_H

/*
 * Pillar 12: Zero-Heap C99 Concurrent DOS 386 / XM Virtual Machine Manager
 * (V86 Paging + EEMS/LIM-EMS 4-Board 512-Bank Switcher + 255-Task Bitmap +
 * Live Packed DRI_REG_CDOS_MMU_CTL Control Register).
 *
 * Clean-room C99 synthesis reusing Willow Cove BMI1/BMI2 bit-scanning
 * (`dri_bmi2_scan_mask64`) and hardware POPCNT (`dri_cdos_popcnt64`) with
 * zero dynamic heap allocation (`malloc`/`free` forbidden).
 *
 * Constitutional invariants (enforced via dri_abi.yaml -> dri_kernel_abi.h):
 * advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 * wet_lab_validation_required=1, sentience_claimed=0, zoe_clone_claimed=0,
 * l5_agi_qualified=0.
 */

#include "dri_cern_primitives.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Sentinel values */
#define DRI_CDOS_NO_TASK    0xFFFFu
#define DRI_CDOS_NO_BANK    (-1)
#define DRI_CDOS_NO_MGE_WS  0xFFu

/* 386 V86 Page-Table Entry permission/status flags */
#define DRI_V86_PTE_PRESENT 0x01u
#define DRI_V86_PTE_WRITE   0x02u
#define DRI_V86_PTE_USER    0x04u
#define DRI_V86_PTE_DIRTY   0x08u
#define DRI_V86_PTE_EXEC    0x10u

/* Compile-time ABI parity checks */
typedef char dri_cdos_chk_tasks[(DRI_V86_MAX_TASKS == 255u) ? 1 : -1];
typedef char dri_cdos_chk_pages[(DRI_V86_MAX_PAGES == 256u) ? 1 : -1];
typedef char dri_cdos_chk_pgsz[(DRI_V86_PAGE_BYTES == 4096u) ? 1 : -1];
typedef char dri_cdos_chk_boards[(DRI_EEMS_MAX_BOARDS == 4u) ? 1 : -1];
typedef char dri_cdos_chk_banks[(DRI_EEMS_MAX_BANKS == 512u) ? 1 : -1];
typedef char dri_cdos_chk_slots[(DRI_EEMS_FRAME_SLOTS == 4u) ? 1 : -1];
typedef char dri_cdos_chk_bksz[(DRI_EEMS_BANK_BYTES == 16384u) ? 1 : -1];
typedef char dri_cdos_chk_mge[(DRI_MGE_MAX_WORKSTATIONS == 5u) ? 1 : -1];

typedef struct {
    uint8_t  active;
    uint8_t  flags;        /* DRI_V86_PTE_* bitmask */
    uint8_t  draughts_sq;  /* 0 = unbound, 1..32 = Pillar 7 Draughts square */
    uint8_t  reserved;
    uint16_t task_id;      /* owning task 0..254 */
    uint16_t virt_page;    /* virtual 4 KiB page index */
    uint32_t phys_frame;   /* physical 4 KiB frame index */
} dri_v86_pte_t;

typedef struct {
    uint8_t  allocated;
    uint8_t  board_id;     /* 0..DRI_EEMS_MAX_BOARDS - 1 */
    uint16_t owner_task;   /* 0..254 or DRI_CDOS_NO_TASK */
} dri_eems_bank_t;

typedef struct {
    uint8_t  active;
    uint8_t  personality;  /* DRI_PERS_NATIVE_VAL / DOS_V86 / MGE_GFX */
    uint8_t  v86_mode;     /* 1 = running in 386 V86 mode */
    uint8_t  mge_ws_id;    /* 0..4 or DRI_CDOS_NO_MGE_WS */
    int16_t  eems_frames[DRI_EEMS_FRAME_SLOTS]; /* saved logical bank IDs or -1 */
    uint32_t mapped_pages;
    uint32_t page_faults;
    uint32_t bank_faults;
} dri_cdos_task_t;

typedef struct {
    /* 255-task active bitmap (bits 0..254; bit 63 of word 3 always 0) */
    uint64_t task_mask[4];

    uint16_t active_task;
    uint8_t  v86_enable;
    uint8_t  eems_enable;
    uint8_t  mge_active_mask;     /* 5-bit mask for MGE workstations 0..4 */
    uint8_t  sid_trace_enable;
    uint8_t  btree_auto_reclaim;
    uint8_t  reserved0;

    /* Live packed DRI_REG_CDOS_MMU_CTL register */
    uint32_t mmu_ctl_reg;

    /* Telemetry counters */
    uint32_t page_fault_count;
    uint32_t bank_fault_count;
    uint32_t personality_denials;
    uint32_t context_switches;
    uint32_t mapped_pte_count;
    uint32_t eems_allocated_count;

    /* Active context hardware EEMS page-frame window (4 x 16 KiB slots) */
    int16_t  eems_active_frames[DRI_EEMS_FRAME_SLOTS];

    /* Static zero-heap pools */
    dri_cdos_task_t tasks[DRI_V86_MAX_TASKS];
    dri_v86_pte_t   ptes[DRI_V86_MAX_PAGES];
    dri_eems_bank_t eems_banks[DRI_EEMS_MAX_BANKS];
} dri_cdos_vmm_t;

/* Hardware-accelerated 64-bit population count with portable C99 fallback */
uint32_t dri_cdos_popcnt64(uint64_t v);

/* Lifecycle, control register, & personality enforcement */
void     dri_cdos_vmm_init(dri_cdos_vmm_t *vmm);
void     dri_cdos_sync_mmu_ctl(dri_cdos_vmm_t *vmm);
int32_t  dri_cdos_set_ctl_flags(dri_cdos_vmm_t *vmm, uint8_t v86_enable,
                                uint8_t eems_enable, uint8_t mge_active_mask,
                                uint8_t sid_trace_enable, uint8_t btree_auto_reclaim);
int32_t  dri_cdos_personality_check(dri_cdos_vmm_t *vmm, uint16_t task_id,
                                    uint8_t required_personality);

/* O(1) 255-task bitmap allocator & zero-copy context switcher */
int32_t  dri_cdos_task_alloc(dri_cdos_vmm_t *vmm, uint8_t personality,
                             uint16_t *out_task_id);
int32_t  dri_cdos_task_free(dri_cdos_vmm_t *vmm, uint16_t task_id);
uint32_t dri_cdos_task_count(const dri_cdos_vmm_t *vmm);
int32_t  dri_cdos_task_is_active(const dri_cdos_vmm_t *vmm, uint16_t task_id);
uint32_t dri_cdos_scan_active_tasks(const dri_cdos_vmm_t *vmm, uint16_t *out_ids,
                                    uint32_t max_out);
int32_t  dri_cdos_context_switch(dri_cdos_vmm_t *vmm, uint16_t next_task_id);

/* Zero-copy 386 V86 page-table manager */
int32_t  dri_v86_map_page(dri_cdos_vmm_t *vmm, uint16_t task_id,
                          uint16_t virt_page, uint32_t phys_frame,
                          uint8_t flags, uint8_t draughts_sq);
int32_t  dri_v86_unmap_page(dri_cdos_vmm_t *vmm, uint16_t task_id,
                            uint16_t virt_page);
int32_t  dri_v86_translate(dri_cdos_vmm_t *vmm, uint16_t task_id,
                           uint64_t virt_addr, uint8_t is_write,
                           uint64_t *out_phys_addr);
int32_t  dri_v86_translate_active(dri_cdos_vmm_t *vmm, uint64_t virt_addr,
                                  uint8_t is_write, uint64_t *out_phys_addr);

/* XM EEMS / LIM-EMS 4-board 512-bank switcher & 4-slot frame window */
int32_t  dri_eems_alloc_bank(dri_cdos_vmm_t *vmm, uint16_t task_id,
                             uint8_t board_id, uint16_t *out_bank_id);
int32_t  dri_eems_free_bank(dri_cdos_vmm_t *vmm, uint16_t task_id,
                            uint16_t bank_id);
int32_t  dri_eems_map_frame(dri_cdos_vmm_t *vmm, uint16_t task_id,
                            uint8_t frame_slot, uint16_t bank_id);
int32_t  dri_eems_unmap_frame(dri_cdos_vmm_t *vmm, uint16_t task_id,
                              uint8_t frame_slot);
int32_t  dri_eems_translate(dri_cdos_vmm_t *vmm, uint16_t task_id,
                            uint8_t frame_slot, uint32_t offset_in_bank,
                            uint64_t *out_phys_addr);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_CDOS_VMM_H */
