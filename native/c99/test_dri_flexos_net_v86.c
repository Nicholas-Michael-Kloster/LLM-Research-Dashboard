#include "dri_flexos_net_v86.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_flexnet_loclname_sockets_noip_and_moredata(void) {
    dri_flexos_net_v86_ctx_t ctx;
    uint32_t srv_c = 0u, cli_c = 0u, custom_sock = 0u;
    const uint8_t msg[17] = "FLEXNET_PILLAR11";
    uint8_t chunk[8];
    uint16_t got = 0u;
    uint32_t i;

    dri_flexos_net_v86_init(&ctx);

    /* Write-once LOCLNAME (E_LNAMESET on second write) */
    assert(dri_net_set_loclname(&ctx, "node0_fcc") == DRI_OK);
    assert(strcmp(ctx.loclname, "NODE0_FCC") == 0);
    assert(dri_net_set_loclname(&ctx, "node1_alt") == DRI_ERR_NET_LNAMESET);
    assert(ctx.lnameset_rejections == 1u);

    /* Well-known sockets DRIRQSTR, DRISRVR, DRINAMES */
    assert(dri_net_lookup_socket(&ctx, "DRIRQSTR") == (int32_t)DRI_NET_SOCK_DRIRQSTR);
    assert(dri_net_lookup_socket(&ctx, "DRISRVR") == (int32_t)DRI_NET_SOCK_DRISRVR);
    assert(dri_net_lookup_socket(&ctx, "DRINAMES") == (int32_t)DRI_NET_SOCK_DRINAMES);
    assert(dri_net_register_socket(&ctx, "SYSTAT_SVC", 1u, &custom_sock) == DRI_OK);
    assert(dri_net_lookup_socket(&ctx, "systat_svc") == (int32_t)custom_sock);

    /* Connect without listener -> E_CONFAIL */
    assert(dri_net_connect(&ctx, 2u, 4u, "DRISRVR", &cli_c) == DRI_ERR_NET_CONFAIL);

    /* AWAIT_CONNECT + CONNECT */
    assert(dri_net_await_connect(&ctx, 1u, "DRISRVR", &srv_c) == DRI_OK);
    assert(ctx.noip_active == 1u);
    assert(dri_net_oip_memory_bytes(&ctx) == DRI_NET_OIP_BYTES);
    assert(dri_net_connect(&ctx, 2u, 4u, "DRISRVR", &cli_c) == DRI_OK);
    assert(ctx.noip_active == 2u);

    /* Empty receive with timeout flag -> E_REQTMO */
    assert(dri_net_dg_receive(&ctx, srv_c, chunk, sizeof(chunk), &got, 1u) == DRI_ERR_NET_REQTMO);
    assert(ctx.net_timeout_count == 1u);

    /* DG_SEND + chunked DG_RECEIVE returning E_MOREDATA then DRI_OK */
    assert(dri_net_dg_send(&ctx, cli_c, msg, 16u) == DRI_OK);
    assert(ctx.noip_active == 3u);
    assert(dri_net_dg_receive(&ctx, srv_c, chunk, 6u, &got, 0u) == DRI_ERR_NET_MOREDATA);
    assert(got == 6u && memcmp(chunk, "FLEXNE", 6u) == 0);
    assert(dri_net_dg_receive(&ctx, srv_c, chunk, 6u, &got, 0u) == DRI_ERR_NET_MOREDATA);
    assert(got == 6u && memcmp(chunk, "T_PILL", 6u) == 0);
    assert(dri_net_dg_receive(&ctx, srv_c, chunk, 6u, &got, 0u) == DRI_OK);
    assert(got == 4u && memcmp(chunk, "AR11", 4u) == 0);
    assert(ctx.noip_active == 2u);

    /* CANCEL releases OIP and increments cancel counter */
    assert(dri_net_cancel(&ctx, cli_c) == DRI_OK);
    assert(ctx.net_cancel_count == 1u);
    assert(dri_net_disconnect(&ctx, srv_c) == DRI_OK);
    assert(ctx.noip_active == 0u);

    /* Bounded NOIP pool: exactly DRI_NET_NOIP_MAX (32 * 128 B = 4096 B) then E_NO_OIP */
    for (i = 0u; i < DRI_NET_NOIP_MAX; ++i) {
        assert(dri_net_oip_reserve(&ctx) == DRI_OK);
    }
    assert(dri_net_oip_memory_bytes(&ctx) == DRI_NET_NOIP_MAX * DRI_NET_OIP_BYTES);
    assert(dri_net_oip_reserve(&ctx) == DRI_ERR_NET_NO_OIP);
    assert(ctx.noip_rejections == 1u);
    for (i = 0u; i < DRI_NET_NOIP_MAX; ++i) {
        assert(dri_net_oip_release(&ctx) == DRI_OK);
    }
    assert(ctx.noip_active == 0u);
}

static void test_sm_locality_firewall_and_semaphore(void) {
    dri_flexos_net_v86_ctx_t ctx;
    uint32_t sm_id = 0u, opened_id = 0u, sz = 0u;
    uint16_t sec = 0u, ocnt = 0u;
    int32_t owner = -1;
    uint8_t wbuf[8] = {1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u};
    uint8_t rbuf[8];

    dri_flexos_net_v86_init(&ctx);

    /* Hard mid == 0 locality invariant (Theorem T5 / Invariant I5) */
    assert(dri_sm_create(&ctx, 1u, 0u, "RINGBUF", 64u, 0x088Fu, 0u, 0u, &sm_id) == DRI_ERR_SM_REMOTE_DENIED);
    assert(dri_sm_create(&ctx, 0u, 1u, "RINGBUF", 64u, 0x088Fu, 10u, 2u, &sm_id) == DRI_OK);
    assert(dri_sm_open(&ctx, 4u, 2u, "RINGBUF", &opened_id) == DRI_ERR_SM_REMOTE_DENIED);
    assert(dri_sm_open(&ctx, 0u, 2u, "RINGBUF", &opened_id) == DRI_OK);
    assert(opened_id == sm_id);
    assert(dri_sm_get(&ctx, 9u, sm_id, &sz, &sec, &ocnt, &owner) == DRI_ERR_SM_REMOTE_DENIED);
    assert(dri_sm_get(&ctx, 0u, sm_id, &sz, &sec, &ocnt, &owner) == DRI_OK);
    assert(sz == 64u && sec == 0x088Fu && ocnt == 2u && owner == -1);
    assert(ctx.sm_remote_denials == 3u);

    /* Semaphore lock blocks other PID until unlocked */
    assert(dri_sm_lock(&ctx, 0u, 1u, sm_id) == DRI_OK);
    assert(dri_sm_write(&ctx, 0u, 2u, sm_id, 0u, wbuf, 8u) == DRI_ERR_LOCK_CONFLICT);
    assert(dri_sm_write(&ctx, 0u, 1u, sm_id, 0u, wbuf, 8u) == DRI_OK);
    assert(dri_sm_unlock(&ctx, 0u, 2u, sm_id) == DRI_ERR_UNOWNED_MX);
    assert(dri_sm_unlock(&ctx, 0u, 1u, sm_id) == DRI_OK);

    memset(rbuf, 0, sizeof(rbuf));
    assert(dri_sm_read(&ctx, 0u, 2u, sm_id, 0u, rbuf, 8u) == DRI_OK);
    assert(memcmp(rbuf, wbuf, 8u) == 0);

    /* Deferred DELETE reaps region on last CLOSE */
    assert(dri_sm_delete(&ctx, 0u, sm_id) == DRI_OK);
    assert(ctx.sm_active_count == 1u);
    assert(dri_sm_close(&ctx, 0u, 1u, sm_id) == DRI_OK);
    assert(ctx.sm_active_count == 1u);
    assert(dri_sm_close(&ctx, 0u, 2u, sm_id) == DRI_OK);
    assert(ctx.sm_active_count == 0u);
}

static void test_removable_subdrivers(void) {
    dri_flexos_net_v86_ctx_t ctx;
    uint32_t root_id = 0u, sub_rem = 0u, sub_perm = 0u;

    dri_flexos_net_v86_init(&ctx);

    /* Root in NEEDSD advances to RMOWNED when subdriver attaches */
    assert(dri_subdrv_install(&ctx, "SERIAL", -1, DRI_SUBDRV_FLAG_NEEDSD | DRI_SUBDRV_REMOVABLE, 0u, &root_id) == DRI_OK);
    assert(ctx.subdrvs[root_id].instat == (uint8_t)DRI_INSTAT_NEEDSD_VAL);

    assert(dri_subdrv_install(&ctx, "ARNET8", (int16_t)root_id, DRI_SUBDRV_REMOVABLE, 1u, &sub_rem) == DRI_OK);
    assert(ctx.subdrvs[root_id].instat == (uint8_t)DRI_INSTAT_RMOWNED_VAL);
    assert(ctx.subdrvs[sub_rem].instat == (uint8_t)DRI_INSTAT_DVROWNED_VAL);

    /* Permanent subdriver (bit 5 clear) rejects uninstall */
    assert(dri_subdrv_install(&ctx, "CONS0", (int16_t)root_id, 0u, 0u, &sub_perm) == DRI_OK);
    assert(dri_subdrv_uninstall(&ctx, sub_perm, DRI_SUBDRV_UNINSTALL) == DRI_ERR_SUBDRV_PERMANENT);
    assert(ctx.subdrv_perm_blocks == 1u);

    /* Missing bit-10 SUBDRIVE uninstall flag rejected */
    assert(dri_subdrv_uninstall(&ctx, sub_rem, 0u) == DRI_ERR_INVALID);

    /* OPT state transition and clean removable uninstall */
    assert(dri_subdrv_set_state(&ctx, sub_rem, (uint8_t)DRI_INSTAT_OPT_VAL) == DRI_OK);
    assert(dri_subdrv_uninstall(&ctx, sub_rem, DRI_SUBDRV_UNINSTALL) == DRI_OK);
    assert(ctx.subdrv_uninstall_count == 1u);
    assert(ctx.subdrvs[sub_rem].instat == (uint8_t)DRI_INSTAT_NOTINSTALLED_VAL);

    /* Parent still blocked while permanent child exists */
    assert(dri_subdrv_uninstall(&ctx, root_id, DRI_SUBDRV_UNINSTALL) == DRI_ERR_LOCK_CONFLICT);
}

static void test_v86_trap_mrange_and_dr_watchpoints(void) {
    dri_flexos_net_v86_ctx_t ctx;
    uint32_t emu = 0u, hits = 0u;
    uint32_t ctl = 0u;

    dri_flexos_net_v86_init(&ctx);

    /* Counterexample E4: IOPL=3 or CPL!=3 rejected */
    assert(dri_v86_enter(&ctx, 3u, 3u) == DRI_ERR_V86_PRIV_TRAP);
    assert(dri_v86_enter(&ctx, 0u, 0u) == DRI_ERR_V86_PRIV_TRAP);
    assert(dri_v86_enter(&ctx, 3u, 0u) == DRI_OK);
    assert(ctx.v86.vm_active == 1u && ctx.v86.cpl == 3u && ctx.v86.iopl == 0u);

    /* Sensitive instructions trap via EXGATE */
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_NOP_VAL, 0u, &emu) == DRI_OK);
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_CLI_VAL, 0u, &emu) == DRI_ERR_V86_PRIV_TRAP);
    assert(ctx.v86.vif == 0u);
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_PUSHF_VAL, 0u, &emu) == DRI_ERR_V86_PRIV_TRAP);
    assert((emu & DRI_EFLAGS_IF_BIT) == 0u);
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_STI_VAL, 0u, &emu) == DRI_ERR_V86_PRIV_TRAP);
    assert(ctx.v86.vif == 1u);
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_POPF_VAL, 0x3000u, &emu) == DRI_ERR_V86_PRIV_TRAP);
    assert(ctx.v86.iopl == 0u && ctx.v86.vif == 0u);
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_IN_VAL, 0x3F8u, &emu) == DRI_ERR_V86_PRIV_TRAP);
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_OUT_VAL, 0x3F8u, &emu) == DRI_ERR_V86_PRIV_TRAP);
    assert(dri_v86_exec_op(&ctx, (uint8_t)DRI_V86_OP_INT_VAL, 0x21u, &emu) == DRI_ERR_V86_PRIV_TRAP);

    /* MRANGE_V86 exact [0, 0x10FFEF] boundary */
    assert(dri_v86_mrange(&ctx, 0x000000u, 0x1000u) == DRI_OK);
    assert(dri_v86_mrange(&ctx, 0x10FFEFu, 1u) == DRI_OK);
    assert(dri_v86_mrange(&ctx, 0x10FFEFu, 2u) == DRI_ERR_V86_RANGE_FAULT);
    assert(dri_v86_mrange(&ctx, 0x10FFF0u, 1u) == DRI_ERR_V86_RANGE_FAULT);
    assert(dri_v86_mrange(&ctx, 0xFFFFFFF0u, 0x20u) == DRI_ERR_V86_RANGE_FAULT);
    assert(ctx.v86.range_faults == 3u);

    /* Virtualized DR0-DR3/DR6/DR7 watchpoints */
    assert(dri_v86_dr_set(&ctx, 0u, 0x0200u, (uint8_t)DRI_DB_EXE_VAL, (uint8_t)DRI_DB_LONG_VAL, 1u) == DRI_ERR_INVALID);
    assert(dri_v86_dr_set(&ctx, 0u, 0x0200u, (uint8_t)DRI_DB_EXE_VAL, (uint8_t)DRI_DB_BYTE_VAL, 1u) == DRI_OK);
    assert(dri_v86_dr_set(&ctx, 1u, 0x2278u, (uint8_t)DRI_DB_WRT_VAL, (uint8_t)DRI_DB_WORD_VAL, 1u) == DRI_OK);
    assert(dri_v86_dr_set(&ctx, 2u, 0xA5A2u, (uint8_t)DRI_DB_RW_VAL, (uint8_t)DRI_DB_LONG_VAL, 1u) == DRI_OK);

    assert(dri_v86_dr_check(&ctx, 0x0200u, 1u, DRI_DR_ACCESS_EXEC, &hits) == DRI_OK && hits == 0x1u);
    assert(dri_v86_dr_check(&ctx, 0x0200u, 1u, DRI_DR_ACCESS_READ, &hits) == DRI_OK && hits == 0x0u);
    assert(dri_v86_dr_check(&ctx, 0x2279u, 1u, DRI_DR_ACCESS_WRITE, &hits) == DRI_OK && hits == 0x2u);
    assert(dri_v86_dr_check(&ctx, 0x2279u, 1u, DRI_DR_ACCESS_READ, &hits) == DRI_OK && hits == 0x0u);
    assert(dri_v86_dr_check(&ctx, 0xA5A5u, 1u, DRI_DR_ACCESS_READ, &hits) == DRI_OK && hits == 0x4u);
    assert((ctx.v86.dr6 & 0xFu) == 0x4u);

    ctl = dri_flexos_net_v86_ctl_reg(&ctx);
    assert(((ctl & DRI_REG_FLEXOS_NET_V86_CTL_V86_VM_ACTIVE_MASK) >> DRI_REG_FLEXOS_NET_V86_CTL_V86_VM_ACTIVE_SHIFT) == 1u);
    assert(((ctl & DRI_REG_FLEXOS_NET_V86_CTL_DR_LOCAL_MASK_MASK) >> DRI_REG_FLEXOS_NET_V86_CTL_DR_LOCAL_MASK_SHIFT) == 0x7u);
    assert(dri_v86_exit(&ctx) == DRI_OK);
    assert(ctx.v86.vm_active == 0u);
}

int main(void) {
    test_flexnet_loclname_sockets_noip_and_moredata();
    test_sm_locality_firewall_and_semaphore();
    test_removable_subdrivers();
    test_v86_trap_mrange_and_dr_watchpoints();
    printf("test_dri_flexos_net_v86: ALL PILLAR 11-12 FLEXOS ZERO-HEAP C99 CHECKS PASSED (sizeof=%zu, hw_crc32c=%d, abi=%s)\n",
           sizeof(dri_flexos_net_v86_ctx_t), dri_crc32c_has_hw_accel(), DRI_ABI_VERSION_STR);
    return 0;
}
