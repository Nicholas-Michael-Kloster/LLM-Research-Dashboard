#include "dri_cdos_vmm.h"

#include <string.h>

static uint64_t _word_valid_mask(uint32_t word_idx) {
    /* Bits 0..254 cover 255 tasks: words 0..2 have 64 bits, word 3 has 63 bits. */
    return (word_idx == 3u) ? 0x7FFFFFFFFFFFFFFFull : 0xFFFFFFFFFFFFFFFFull;
}

uint32_t dri_cdos_popcnt64(uint64_t v) {
#if defined(__GNUC__) || defined(__clang__)
    return (uint32_t)__builtin_popcountll(v);
#else
    uint32_t c = 0u;
    while (v != 0ull) {
        v &= (v - 1ull);
        c += 1u;
    }
    return c;
#endif
}

static int _task_active_unchecked(const dri_cdos_vmm_t *vmm, uint16_t task_id) {
    uint32_t w = (uint32_t)task_id >> 6u;
    uint32_t b = (uint32_t)task_id & 63u;
    return ((vmm->task_mask[w] >> b) & 1ull) != 0ull;
}

void dri_cdos_sync_mmu_ctl(dri_cdos_vmm_t *vmm) {
    uint32_t reg = 0u;
    uint32_t pers = DRI_PERS_NATIVE_VAL;
    uint32_t faults;
    uint32_t active_cnt;

    if (!vmm) {
        return;
    }
    if (vmm->active_task < DRI_V86_MAX_TASKS && _task_active_unchecked(vmm, vmm->active_task)) {
        pers = (uint32_t)vmm->tasks[vmm->active_task].personality;
    }
    faults = (vmm->page_fault_count > 255u) ? 255u : vmm->page_fault_count;
    active_cnt = dri_cdos_task_count(vmm);
    if (active_cnt > 255u) {
        active_cnt = 255u;
    }

    reg |= (((uint32_t)(vmm->v86_enable ? 1u : 0u) << DRI_REG_CDOS_MMU_CTL_V86_ENABLE_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_V86_ENABLE_MASK);
    reg |= (((uint32_t)(vmm->eems_enable ? 1u : 0u) << DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_EEMS_ENABLE_MASK);
    reg |= ((pers << DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK);
    reg |= (((uint32_t)(vmm->mge_active_mask & 0x1Fu) << DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_MASK);
    reg |= (((uint32_t)(vmm->sid_trace_enable ? 1u : 0u) << DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_SID_TRACE_ENABLE_MASK);
    reg |= (((uint32_t)(vmm->btree_auto_reclaim ? 1u : 0u) << DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_BTREE_AUTO_RECLAIM_MASK);
    reg |= ((faults << DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_MASK);
    reg |= ((active_cnt << DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_SHIFT)
            & DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_MASK);

    vmm->mmu_ctl_reg = reg;
}

void dri_cdos_vmm_init(dri_cdos_vmm_t *vmm) {
    uint32_t i;
    uint32_t s;

    if (!vmm) {
        return;
    }
    memset(vmm, 0, sizeof(*vmm));
    vmm->active_task = DRI_CDOS_NO_TASK;
    vmm->v86_enable = 1u;
    vmm->eems_enable = 1u;
    vmm->mge_active_mask = 0u;
    vmm->sid_trace_enable = 0u;
    vmm->btree_auto_reclaim = 0u;

    for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
        vmm->eems_active_frames[s] = DRI_CDOS_NO_BANK;
    }
    for (i = 0u; i < DRI_V86_MAX_TASKS; ++i) {
        vmm->tasks[i].mge_ws_id = DRI_CDOS_NO_MGE_WS;
        for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
            vmm->tasks[i].eems_frames[s] = DRI_CDOS_NO_BANK;
        }
    }
    for (i = 0u; i < DRI_EEMS_MAX_BANKS; ++i) {
        vmm->eems_banks[i].owner_task = DRI_CDOS_NO_TASK;
    }
    dri_cdos_sync_mmu_ctl(vmm);
}

int32_t dri_cdos_set_ctl_flags(dri_cdos_vmm_t *vmm, uint8_t v86_enable,
                               uint8_t eems_enable, uint8_t mge_active_mask,
                               uint8_t sid_trace_enable, uint8_t btree_auto_reclaim) {
    if (!vmm) {
        return DRI_ERR_INVALID;
    }
    if ((mge_active_mask & ~0x1Fu) != 0u) {
        return DRI_ERR_INVALID;
    }
    vmm->v86_enable = v86_enable ? 1u : 0u;
    vmm->eems_enable = eems_enable ? 1u : 0u;
    vmm->mge_active_mask = mge_active_mask & 0x1Fu;
    vmm->sid_trace_enable = sid_trace_enable ? 1u : 0u;
    vmm->btree_auto_reclaim = btree_auto_reclaim ? 1u : 0u;
    dri_cdos_sync_mmu_ctl(vmm);
    return DRI_OK;
}

int32_t dri_cdos_personality_check(dri_cdos_vmm_t *vmm, uint16_t task_id,
                                   uint8_t required_personality) {
    if (!vmm || task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }
    if (required_personality > DRI_PERS_MGE_GFX_VAL) {
        vmm->personality_denials += 1u;
        return DRI_ERR_PERSONALITY_DENIED;
    }
    if (vmm->tasks[task_id].personality != required_personality) {
        vmm->personality_denials += 1u;
        return DRI_ERR_PERSONALITY_DENIED;
    }
    return DRI_OK;
}

uint32_t dri_cdos_task_count(const dri_cdos_vmm_t *vmm) {
    uint32_t w;
    uint32_t total = 0u;

    if (!vmm) {
        return 0u;
    }
    for (w = 0u; w < 4u; ++w) {
        total += dri_cdos_popcnt64(vmm->task_mask[w] & _word_valid_mask(w));
    }
    return total;
}

int32_t dri_cdos_task_is_active(const dri_cdos_vmm_t *vmm, uint16_t task_id) {
    if (!vmm || task_id >= DRI_V86_MAX_TASKS) {
        return 0;
    }
    return _task_active_unchecked(vmm, task_id) ? 1 : 0;
}

uint32_t dri_cdos_scan_active_tasks(const dri_cdos_vmm_t *vmm, uint16_t *out_ids,
                                    uint32_t max_out) {
    uint32_t w;
    uint32_t total = 0u;
    uint8_t local_bits[64];

    if (!vmm) {
        return 0u;
    }
    for (w = 0u; w < 4u; ++w) {
        uint64_t word = vmm->task_mask[w] & _word_valid_mask(w);
        uint32_t n = dri_bmi2_scan_mask64(word, local_bits, 64u);
        uint32_t j;
        for (j = 0u; j < n; ++j) {
            if (out_ids != NULL && total < max_out) {
                out_ids[total] = (uint16_t)(w * 64u + (uint32_t)local_bits[j]);
            }
            total += 1u;
        }
    }
    return total;
}

int32_t dri_cdos_task_alloc(dri_cdos_vmm_t *vmm, uint8_t personality,
                            uint16_t *out_task_id) {
    uint32_t w;

    if (!vmm || !out_task_id) {
        return DRI_ERR_INVALID;
    }
    if (personality > DRI_PERS_MGE_GFX_VAL) {
        vmm->personality_denials += 1u;
        return DRI_ERR_PERSONALITY_DENIED;
    }

    for (w = 0u; w < 4u; ++w) {
        uint64_t free_word = (~vmm->task_mask[w]) & _word_valid_mask(w);
        if (free_word != 0ull) {
            uint64_t lsb = free_word & (~free_word + 1ull);
            uint8_t bit = 0u;
            uint16_t tid;
            uint32_t s;
            dri_cdos_task_t *t;

            (void)dri_bmi2_scan_mask64(lsb, &bit, 1u);
            tid = (uint16_t)(w * 64u + (uint32_t)bit);
            vmm->task_mask[w] |= (1ull << bit);

            t = &vmm->tasks[tid];
            memset(t, 0, sizeof(*t));
            t->active = 1u;
            t->personality = personality;
            t->v86_mode = (personality == DRI_PERS_DOS_V86_VAL) ? 1u : 0u;
            t->mge_ws_id = DRI_CDOS_NO_MGE_WS;
            for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
                t->eems_frames[s] = DRI_CDOS_NO_BANK;
            }

            *out_task_id = tid;
            dri_cdos_sync_mmu_ctl(vmm);
            return DRI_OK;
        }
    }
    return DRI_ERR_V86_TASK_LIMIT;
}

int32_t dri_cdos_task_free(dri_cdos_vmm_t *vmm, uint16_t task_id) {
    uint32_t i;
    uint32_t s;
    uint32_t w;
    uint32_t b;

    if (!vmm || task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }

    /* Reclaim all V86 PTEs owned by task_id */
    for (i = 0u; i < DRI_V86_MAX_PAGES; ++i) {
        if (vmm->ptes[i].active && vmm->ptes[i].task_id == task_id) {
            memset(&vmm->ptes[i], 0, sizeof(vmm->ptes[i]));
            if (vmm->mapped_pte_count > 0u) {
                vmm->mapped_pte_count -= 1u;
            }
        }
    }

    /* Reclaim all EEMS banks owned by task_id */
    for (i = 0u; i < DRI_EEMS_MAX_BANKS; ++i) {
        if (vmm->eems_banks[i].allocated && vmm->eems_banks[i].owner_task == task_id) {
            vmm->eems_banks[i].allocated = 0u;
            vmm->eems_banks[i].board_id = 0u;
            vmm->eems_banks[i].owner_task = DRI_CDOS_NO_TASK;
            if (vmm->eems_allocated_count > 0u) {
                vmm->eems_allocated_count -= 1u;
            }
        }
    }

    if (vmm->active_task == task_id) {
        vmm->active_task = DRI_CDOS_NO_TASK;
        for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
            vmm->eems_active_frames[s] = DRI_CDOS_NO_BANK;
        }
    }

    memset(&vmm->tasks[task_id], 0, sizeof(vmm->tasks[task_id]));
    vmm->tasks[task_id].mge_ws_id = DRI_CDOS_NO_MGE_WS;
    for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
        vmm->tasks[task_id].eems_frames[s] = DRI_CDOS_NO_BANK;
    }

    w = (uint32_t)task_id >> 6u;
    b = (uint32_t)task_id & 63u;
    vmm->task_mask[w] &= ~(1ull << b);

    dri_cdos_sync_mmu_ctl(vmm);
    return DRI_OK;
}

int32_t dri_cdos_context_switch(dri_cdos_vmm_t *vmm, uint16_t next_task_id) {
    uint32_t s;

    if (!vmm || next_task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, next_task_id)) {
        return DRI_ERR_INVALID;
    }
    if (vmm->active_task == next_task_id) {
        dri_cdos_sync_mmu_ctl(vmm);
        return DRI_OK;
    }

    /* Save outgoing task's active 4-slot EEMS page frame mapping */
    if (vmm->active_task < DRI_V86_MAX_TASKS && _task_active_unchecked(vmm, vmm->active_task)) {
        for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
            vmm->tasks[vmm->active_task].eems_frames[s] = vmm->eems_active_frames[s];
        }
    }

    /* Zero-copy O(1) active task switch + restore incoming task's EEMS frame slots */
    vmm->active_task = next_task_id;
    for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
        vmm->eems_active_frames[s] = vmm->tasks[next_task_id].eems_frames[s];
    }
    vmm->context_switches += 1u;
    dri_cdos_sync_mmu_ctl(vmm);
    return DRI_OK;
}

int32_t dri_v86_map_page(dri_cdos_vmm_t *vmm, uint16_t task_id,
                         uint16_t virt_page, uint32_t phys_frame,
                         uint8_t flags, uint8_t draughts_sq) {
    uint32_t i;
    int32_t free_slot = -1;

    if (!vmm || task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }
    if (draughts_sq > 32u) {
        return DRI_ERR_INVALID;
    }

    for (i = 0u; i < DRI_V86_MAX_PAGES; ++i) {
        if (vmm->ptes[i].active) {
            if (vmm->ptes[i].task_id == task_id && vmm->ptes[i].virt_page == virt_page) {
                /* Remap existing (task_id, virt_page) entry in place */
                vmm->ptes[i].phys_frame = phys_frame;
                vmm->ptes[i].flags = (uint8_t)((flags & ~DRI_V86_PTE_DIRTY) | DRI_V86_PTE_PRESENT);
                vmm->ptes[i].draughts_sq = draughts_sq;
                return DRI_OK;
            }
        } else if (free_slot < 0) {
            free_slot = (int32_t)i;
        }
    }

    if (free_slot < 0) {
        return DRI_ERR_FULL;
    }

    vmm->ptes[free_slot].active = 1u;
    vmm->ptes[free_slot].task_id = task_id;
    vmm->ptes[free_slot].virt_page = virt_page;
    vmm->ptes[free_slot].phys_frame = phys_frame;
    vmm->ptes[free_slot].flags = (uint8_t)((flags & ~DRI_V86_PTE_DIRTY) | DRI_V86_PTE_PRESENT);
    vmm->ptes[free_slot].draughts_sq = draughts_sq;
    vmm->ptes[free_slot].reserved = 0u;
    vmm->mapped_pte_count += 1u;
    vmm->tasks[task_id].mapped_pages += 1u;
    return DRI_OK;
}

int32_t dri_v86_unmap_page(dri_cdos_vmm_t *vmm, uint16_t task_id,
                           uint16_t virt_page) {
    uint32_t i;

    if (!vmm || task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }

    for (i = 0u; i < DRI_V86_MAX_PAGES; ++i) {
        if (vmm->ptes[i].active &&
            vmm->ptes[i].task_id == task_id &&
            vmm->ptes[i].virt_page == virt_page) {
            memset(&vmm->ptes[i], 0, sizeof(vmm->ptes[i]));
            if (vmm->mapped_pte_count > 0u) {
                vmm->mapped_pte_count -= 1u;
            }
            if (vmm->tasks[task_id].mapped_pages > 0u) {
                vmm->tasks[task_id].mapped_pages -= 1u;
            }
            return DRI_OK;
        }
    }
    return DRI_ERR_V86_PAGE_FAULT;
}

int32_t dri_v86_translate(dri_cdos_vmm_t *vmm, uint16_t task_id,
                          uint64_t virt_addr, uint8_t is_write,
                          uint64_t *out_phys_addr) {
    uint64_t vp64;
    uint32_t offset;
    uint32_t i;

    if (!vmm || !out_phys_addr || task_id >= DRI_V86_MAX_TASKS ||
        !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }

    if (!vmm->v86_enable) {
        vmm->page_fault_count += 1u;
        vmm->tasks[task_id].page_faults += 1u;
        dri_cdos_sync_mmu_ctl(vmm);
        return DRI_ERR_V86_PAGE_FAULT;
    }

    vp64 = virt_addr / (uint64_t)DRI_V86_PAGE_BYTES;
    offset = (uint32_t)(virt_addr % (uint64_t)DRI_V86_PAGE_BYTES);
    if (vp64 > 0xFFFFull) {
        vmm->page_fault_count += 1u;
        vmm->tasks[task_id].page_faults += 1u;
        dri_cdos_sync_mmu_ctl(vmm);
        return DRI_ERR_V86_PAGE_FAULT;
    }

    for (i = 0u; i < DRI_V86_MAX_PAGES; ++i) {
        dri_v86_pte_t *p = &vmm->ptes[i];
        if (p->active &&
            p->task_id == task_id &&
            p->virt_page == (uint16_t)vp64 &&
            (p->flags & DRI_V86_PTE_PRESENT) != 0u) {
            if (is_write && (p->flags & DRI_V86_PTE_WRITE) == 0u) {
                vmm->page_fault_count += 1u;
                vmm->tasks[task_id].page_faults += 1u;
                dri_cdos_sync_mmu_ctl(vmm);
                return DRI_ERR_V86_PAGE_FAULT;
            }
            if (is_write) {
                p->flags |= DRI_V86_PTE_DIRTY;
            }
            *out_phys_addr = ((uint64_t)p->phys_frame * (uint64_t)DRI_V86_PAGE_BYTES) +
                             (uint64_t)offset;
            return DRI_OK;
        }
    }

    vmm->page_fault_count += 1u;
    vmm->tasks[task_id].page_faults += 1u;
    dri_cdos_sync_mmu_ctl(vmm);
    return DRI_ERR_V86_PAGE_FAULT;
}

int32_t dri_v86_translate_active(dri_cdos_vmm_t *vmm, uint64_t virt_addr,
                                 uint8_t is_write, uint64_t *out_phys_addr) {
    if (!vmm || !out_phys_addr) {
        return DRI_ERR_INVALID;
    }
    if (vmm->active_task >= DRI_V86_MAX_TASKS ||
        !_task_active_unchecked(vmm, vmm->active_task)) {
        vmm->page_fault_count += 1u;
        dri_cdos_sync_mmu_ctl(vmm);
        return DRI_ERR_V86_PAGE_FAULT;
    }
    return dri_v86_translate(vmm, vmm->active_task, virt_addr, is_write, out_phys_addr);
}

int32_t dri_eems_alloc_bank(dri_cdos_vmm_t *vmm, uint16_t task_id,
                            uint8_t board_id, uint16_t *out_bank_id) {
    uint32_t i;

    if (!vmm || !out_bank_id || task_id >= DRI_V86_MAX_TASKS ||
        !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }
    if (board_id >= DRI_EEMS_MAX_BOARDS) {
        vmm->bank_fault_count += 1u;
        vmm->tasks[task_id].bank_faults += 1u;
        return DRI_ERR_EEMS_BANK_FAULT;
    }

    for (i = 0u; i < DRI_EEMS_MAX_BANKS; ++i) {
        if (!vmm->eems_banks[i].allocated) {
            vmm->eems_banks[i].allocated = 1u;
            vmm->eems_banks[i].board_id = board_id;
            vmm->eems_banks[i].owner_task = task_id;
            vmm->eems_allocated_count += 1u;
            *out_bank_id = (uint16_t)i;
            return DRI_OK;
        }
    }
    vmm->bank_fault_count += 1u;
    vmm->tasks[task_id].bank_faults += 1u;
    return DRI_ERR_EEMS_BANK_FAULT;
}

int32_t dri_eems_free_bank(dri_cdos_vmm_t *vmm, uint16_t task_id,
                           uint16_t bank_id) {
    uint32_t s;

    if (!vmm || task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }
    if (bank_id >= DRI_EEMS_MAX_BANKS ||
        !vmm->eems_banks[bank_id].allocated ||
        vmm->eems_banks[bank_id].owner_task != task_id) {
        vmm->bank_fault_count += 1u;
        vmm->tasks[task_id].bank_faults += 1u;
        return DRI_ERR_EEMS_BANK_FAULT;
    }

    for (s = 0u; s < DRI_EEMS_FRAME_SLOTS; ++s) {
        if (vmm->tasks[task_id].eems_frames[s] == (int16_t)bank_id) {
            vmm->tasks[task_id].eems_frames[s] = DRI_CDOS_NO_BANK;
        }
        if (vmm->active_task == task_id && vmm->eems_active_frames[s] == (int16_t)bank_id) {
            vmm->eems_active_frames[s] = DRI_CDOS_NO_BANK;
        }
    }

    vmm->eems_banks[bank_id].allocated = 0u;
    vmm->eems_banks[bank_id].board_id = 0u;
    vmm->eems_banks[bank_id].owner_task = DRI_CDOS_NO_TASK;
    if (vmm->eems_allocated_count > 0u) {
        vmm->eems_allocated_count -= 1u;
    }
    return DRI_OK;
}

int32_t dri_eems_map_frame(dri_cdos_vmm_t *vmm, uint16_t task_id,
                           uint8_t frame_slot, uint16_t bank_id) {
    if (!vmm || task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }
    if (frame_slot >= DRI_EEMS_FRAME_SLOTS ||
        bank_id >= DRI_EEMS_MAX_BANKS ||
        !vmm->eems_banks[bank_id].allocated ||
        vmm->eems_banks[bank_id].owner_task != task_id) {
        vmm->bank_fault_count += 1u;
        vmm->tasks[task_id].bank_faults += 1u;
        return DRI_ERR_EEMS_BANK_FAULT;
    }

    vmm->tasks[task_id].eems_frames[frame_slot] = (int16_t)bank_id;
    if (vmm->active_task == task_id) {
        vmm->eems_active_frames[frame_slot] = (int16_t)bank_id;
    }
    return DRI_OK;
}

int32_t dri_eems_unmap_frame(dri_cdos_vmm_t *vmm, uint16_t task_id,
                             uint8_t frame_slot) {
    if (!vmm || task_id >= DRI_V86_MAX_TASKS || !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }
    if (frame_slot >= DRI_EEMS_FRAME_SLOTS) {
        return DRI_ERR_EEMS_BANK_FAULT;
    }
    vmm->tasks[task_id].eems_frames[frame_slot] = DRI_CDOS_NO_BANK;
    if (vmm->active_task == task_id) {
        vmm->eems_active_frames[frame_slot] = DRI_CDOS_NO_BANK;
    }
    return DRI_OK;
}

int32_t dri_eems_translate(dri_cdos_vmm_t *vmm, uint16_t task_id,
                           uint8_t frame_slot, uint32_t offset_in_bank,
                           uint64_t *out_phys_addr) {
    int16_t bank_id;
    uint8_t board_id;

    if (!vmm || !out_phys_addr || task_id >= DRI_V86_MAX_TASKS ||
        !_task_active_unchecked(vmm, task_id)) {
        return DRI_ERR_INVALID;
    }
    if (!vmm->eems_enable ||
        frame_slot >= DRI_EEMS_FRAME_SLOTS ||
        offset_in_bank >= DRI_EEMS_BANK_BYTES) {
        vmm->bank_fault_count += 1u;
        vmm->tasks[task_id].bank_faults += 1u;
        return DRI_ERR_EEMS_BANK_FAULT;
    }

    bank_id = (vmm->active_task == task_id)
        ? vmm->eems_active_frames[frame_slot]
        : vmm->tasks[task_id].eems_frames[frame_slot];

    if (bank_id < 0 ||
        (uint32_t)bank_id >= DRI_EEMS_MAX_BANKS ||
        !vmm->eems_banks[bank_id].allocated ||
        vmm->eems_banks[bank_id].owner_task != task_id) {
        vmm->bank_fault_count += 1u;
        vmm->tasks[task_id].bank_faults += 1u;
        return DRI_ERR_EEMS_BANK_FAULT;
    }

    board_id = vmm->eems_banks[bank_id].board_id;
    *out_phys_addr = ((uint64_t)board_id << 24u) |
                     (((uint64_t)(uint16_t)bank_id * (uint64_t)DRI_EEMS_BANK_BYTES) +
                      (uint64_t)offset_in_bank);
    return DRI_OK;
}
