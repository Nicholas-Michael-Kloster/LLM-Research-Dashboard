#include "dri_cdos_vmm.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_255_task_bitmap_and_personality_limits(void) {
    dri_cdos_vmm_t vmm;
    uint16_t ids[DRI_V86_MAX_TASKS];
    uint16_t scanned[DRI_V86_MAX_TASKS];
    uint16_t extra = 0u;
    uint32_t i;

    dri_cdos_vmm_init(&vmm);
    assert(dri_cdos_task_count(&vmm) == 0u);
    assert((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_V86_ENABLE_MASK) != 0u);
    assert((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_MASK) != 0u);

    /* Invalid personality rejected with DRI_ERR_PERSONALITY_DENIED */
    assert(dri_cdos_task_alloc(&vmm, 3u, &extra) == DRI_ERR_PERSONALITY_DENIED);
    assert(vmm.personality_denials == 1u);

    /* Allocate all 255 tasks across all 3 valid personalities */
    for (i = 0u; i < DRI_V86_MAX_TASKS; ++i) {
        uint8_t pers = (uint8_t)(i % 3u);
        assert(dri_cdos_task_alloc(&vmm, pers, &ids[i]) == DRI_OK);
        assert(ids[i] == (uint16_t)i);
        assert(dri_cdos_task_is_active(&vmm, ids[i]) == 1);
    }
    assert(dri_cdos_task_count(&vmm) == DRI_V86_MAX_TASKS);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_MASK)
            >> DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_SHIFT) == 255u);

    /* 256th allocation must fail with DRI_ERR_V86_TASK_LIMIT */
    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_DOS_V86_VAL, &extra) == DRI_ERR_V86_TASK_LIMIT);

    /* BMI2 scanner must return all 255 task IDs in ascending order */
    assert(dri_cdos_scan_active_tasks(&vmm, scanned, DRI_V86_MAX_TASKS) == 255u);
    for (i = 0u; i < DRI_V86_MAX_TASKS; ++i) {
        assert(scanned[i] == (uint16_t)i);
    }

    /* Free task 137 (word 2) and task 254 (word 3 top bit), then reallocate O(1) lowest-first */
    assert(dri_cdos_task_free(&vmm, 137u) == DRI_OK);
    assert(dri_cdos_task_free(&vmm, 254u) == DRI_OK);
    assert(dri_cdos_task_count(&vmm) == 253u);

    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_MGE_GFX_VAL, &extra) == DRI_OK);
    assert(extra == 137u);
    assert(dri_cdos_personality_check(&vmm, 137u, DRI_PERS_MGE_GFX_VAL) == DRI_OK);
    assert(dri_cdos_personality_check(&vmm, 137u, DRI_PERS_DOS_V86_VAL) == DRI_ERR_PERSONALITY_DENIED);

    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_NATIVE_VAL, &extra) == DRI_OK);
    assert(extra == 254u);
    assert(dri_cdos_task_count(&vmm) == 255u);
}

static void test_v86_paging_isolation_and_zero_copy_switch(void) {
    dri_cdos_vmm_t vmm;
    uint16_t t0 = 0u, t1 = 0u;
    uint64_t phys = 0u;

    dri_cdos_vmm_init(&vmm);
    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_DOS_V86_VAL, &t0) == DRI_OK);
    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_MGE_GFX_VAL, &t1) == DRI_OK);

    /* Map page 4 (0x4000) RW for t0 on frame 10, RO for t1 on frame 20 */
    assert(dri_v86_map_page(&vmm, t0, 4u, 10u,
                            DRI_V86_PTE_PRESENT | DRI_V86_PTE_WRITE | DRI_V86_PTE_USER,
                            1u) == DRI_OK);
    assert(dri_v86_map_page(&vmm, t1, 4u, 20u,
                            DRI_V86_PTE_PRESENT | DRI_V86_PTE_USER,
                            2u) == DRI_OK);

    /* Switch active task to t0 -> PERS_MODE reflects DOS_V86 (1) */
    assert(dri_cdos_context_switch(&vmm, t0) == DRI_OK);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK)
            >> DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT) == DRI_PERS_DOS_V86_VAL);

    /* t0 writes 0x4123 -> phys frame 10 * 4096 + 0x123 */
    assert(dri_v86_translate_active(&vmm, 0x4123u, 1u, &phys) == DRI_OK);
    assert(phys == (10ull * DRI_V86_PAGE_BYTES) + 0x123ull);

    /* Unmapped page 5 in t0 faults with DRI_ERR_V86_PAGE_FAULT */
    assert(dri_v86_translate_active(&vmm, 0x5000u, 0u, &phys) == DRI_ERR_V86_PAGE_FAULT);
    assert(vmm.page_fault_count == 1u);

    /* Zero-copy switch to t1 -> same VA 0x4123 maps to frame 20 (strict isolation!) */
    assert(dri_cdos_context_switch(&vmm, t1) == DRI_OK);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK)
            >> DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT) == DRI_PERS_MGE_GFX_VAL);
    assert(dri_v86_translate_active(&vmm, 0x4123u, 0u, &phys) == DRI_OK);
    assert(phys == (20ull * DRI_V86_PAGE_BYTES) + 0x123ull);

    /* Write to read-only page in t1 faults with DRI_ERR_V86_PAGE_FAULT */
    assert(dri_v86_translate_active(&vmm, 0x4123u, 1u, &phys) == DRI_ERR_V86_PAGE_FAULT);
    assert(vmm.page_fault_count == 2u);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_MASK)
            >> DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_SHIFT) == 2u);

    /* Unmap page 4 in t1 -> subsequent read faults */
    assert(dri_v86_unmap_page(&vmm, t1, 4u) == DRI_OK);
    assert(dri_v86_translate_active(&vmm, 0x4123u, 0u, &phys) == DRI_ERR_V86_PAGE_FAULT);

    /* Freeing t0 reclaims its PTEs cleanly */
    assert(dri_cdos_task_free(&vmm, t0) == DRI_OK);
    assert(vmm.mapped_pte_count == 0u);
}

static void test_eems_4board_512bank_and_context_save_restore(void) {
    dri_cdos_vmm_t vmm;
    uint16_t t0 = 0u, t1 = 0u;
    uint16_t b0 = 0u, b1 = 0u, b2 = 0u, tmp = 0u;
    uint64_t phys = 0u;
    uint32_t i;

    dri_cdos_vmm_init(&vmm);
    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_DOS_V86_VAL, &t0) == DRI_OK);
    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_DOS_V86_VAL, &t1) == DRI_OK);

    /* Invalid board ID (>= 4) rejected with DRI_ERR_EEMS_BANK_FAULT */
    assert(dri_eems_alloc_bank(&vmm, t0, 4u, &tmp) == DRI_ERR_EEMS_BANK_FAULT);

    assert(dri_eems_alloc_bank(&vmm, t0, 0u, &b0) == DRI_OK);
    assert(dri_eems_alloc_bank(&vmm, t0, 2u, &b1) == DRI_OK);
    assert(dri_eems_alloc_bank(&vmm, t1, 3u, &b2) == DRI_OK);

    /* Cross-task ownership violation: t1 cannot map or free t0's bank */
    assert(dri_eems_map_frame(&vmm, t1, 0u, b0) == DRI_ERR_EEMS_BANK_FAULT);
    assert(dri_eems_free_bank(&vmm, t1, b0) == DRI_ERR_EEMS_BANK_FAULT);

    /* Context switch t0 -> map slots 0 & 1; switch t1 -> map slot 0; switch back -> restored! */
    assert(dri_cdos_context_switch(&vmm, t0) == DRI_OK);
    assert(dri_eems_map_frame(&vmm, t0, 0u, b0) == DRI_OK);
    assert(dri_eems_map_frame(&vmm, t0, 1u, b1) == DRI_OK);
    assert(vmm.eems_active_frames[0] == (int16_t)b0);
    assert(vmm.eems_active_frames[1] == (int16_t)b1);

    assert(dri_cdos_context_switch(&vmm, t1) == DRI_OK);
    assert(vmm.eems_active_frames[0] == DRI_CDOS_NO_BANK);
    assert(dri_eems_map_frame(&vmm, t1, 0u, b2) == DRI_OK);
    assert(dri_eems_translate(&vmm, t1, 0u, 0x0200u, &phys) == DRI_OK);
    assert(phys == ((3ull << 24u) | ((uint64_t)b2 * DRI_EEMS_BANK_BYTES + 0x0200ull)));

    /* Switch back to t0: slots 0 & 1 automatically restored */
    assert(dri_cdos_context_switch(&vmm, t0) == DRI_OK);
    assert(vmm.eems_active_frames[0] == (int16_t)b0);
    assert(vmm.eems_active_frames[1] == (int16_t)b1);
    assert(dri_eems_translate(&vmm, t0, 1u, 0x1000u, &phys) == DRI_OK);
    assert(phys == ((2ull << 24u) | ((uint64_t)b1 * DRI_EEMS_BANK_BYTES + 0x1000ull)));

    /* Fill remaining 509 banks across boards 0..3 up to 512 capacity, then verify 513th faults */
    for (i = 3u; i < DRI_EEMS_MAX_BANKS; ++i) {
        assert(dri_eems_alloc_bank(&vmm, t0, (uint8_t)(i % DRI_EEMS_MAX_BOARDS), &tmp) == DRI_OK);
    }
    assert(vmm.eems_allocated_count == DRI_EEMS_MAX_BANKS);
    assert(dri_eems_alloc_bank(&vmm, t0, 0u, &tmp) == DRI_ERR_EEMS_BANK_FAULT);

    /* Freeing t0 reclaims all 511 banks owned by t0, leaving only t1's 1 bank */
    assert(dri_cdos_task_free(&vmm, t0) == DRI_OK);
    assert(vmm.eems_allocated_count == 1u);
}

static void test_mmu_ctl_register_bitfields(void) {
    dri_cdos_vmm_t vmm;
    uint16_t t0 = 0u;
    uint64_t phys = 0u;

    dri_cdos_vmm_init(&vmm);
    assert(dri_cdos_task_alloc(&vmm, DRI_PERS_MGE_GFX_VAL, &t0) == DRI_OK);
    assert(dri_cdos_context_switch(&vmm, t0) == DRI_OK);
    assert(dri_cdos_set_ctl_flags(&vmm, 1u, 1u, 0x15u, 1u, 1u) == DRI_OK);

    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_V86_ENABLE_MASK)
            >> DRI_REG_CDOS_MMU_CTL_V86_ENABLE_SHIFT) == 1u);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_MASK)
            >> DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_SHIFT) == 1u);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK)
            >> DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT) == DRI_PERS_MGE_GFX_VAL);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_MASK)
            >> DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_SHIFT) == 0x15u);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_MASK)
            >> DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_SHIFT) == 1u);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_MASK)
            >> DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_SHIFT) == 1u);
    assert(((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_MASK)
            >> DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_SHIFT) == 1u);

    /* Reject MGE mask > 5 bits (> 0x1F) */
    assert(dri_cdos_set_ctl_flags(&vmm, 1u, 1u, 0x20u, 0u, 0u) == DRI_ERR_INVALID);

    /* Disabling V86 forces translation fault */
    assert(dri_v86_map_page(&vmm, t0, 1u, 7u, DRI_V86_PTE_PRESENT | DRI_V86_PTE_WRITE, 0u) == DRI_OK);
    assert(dri_cdos_set_ctl_flags(&vmm, 0u, 0u, 0u, 0u, 0u) == DRI_OK);
    assert(dri_v86_translate(&vmm, t0, 0x1000u, 0u, &phys) == DRI_ERR_V86_PAGE_FAULT);
}

int main(void) {
    test_255_task_bitmap_and_personality_limits();
    test_v86_paging_isolation_and_zero_copy_switch();
    test_eems_4board_512bank_and_context_save_restore();
    test_mmu_ctl_register_bitfields();
    printf("test_dri_cdos_vmm: ALL PILLAR-12 CDOS 386/XM ZERO-HEAP C99 CHECKS PASSED "
           "(vmm_bytes=%zu, hw_crc32c=%d, abi=%s)\n",
           sizeof(dri_cdos_vmm_t), dri_crc32c_has_hw_accel(), DRI_ABI_VERSION_STR);
    return 0;
}
