#ifndef ZOE_DRI_FLEXOS_NET_V86_H
#define ZOE_DRI_FLEXOS_NET_V86_H

/*
 * FlexOS Pillars 11-12: Zero-Heap C99 FlexNet NET: SVC Engine, sm: Local-Only
 * Shared Memory Manager (mid == 0 Firewall), Removable Subdriver INSTAT
 * Lifecycle (DVRUNLK), and 80386 V86/DAE Trap-and-Emulate + DR0-DR7 Watchpoints.
 *
 * Clean-room C99 synthesis grounded in Digital Research FlexNet V1.3 (1082-2003)
 * and FlexOS 386 V1.4 Beta Release Note 2 (1079-1001-002). Enforces all 7
 * non-clinical constitutional invariants via dri_abi.yaml -> dri_kernel_abi.h.
 */

#include "dri_cern_primitives.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Well-known FlexNet socket identifiers (pre-populated by init). */
#define DRI_NET_SOCK_DRIRQSTR 0u
#define DRI_NET_SOCK_DRISRVR  1u
#define DRI_NET_SOCK_DRINAMES 2u

/* V86 EFLAGS architectural bit positions (80386). */
#define DRI_EFLAGS_IF_BIT   0x00000200u
#define DRI_EFLAGS_IOPL_POS 12u
#define DRI_EFLAGS_VM_BIT   0x00020000u

/* DR watchpoint access kinds passed to dri_v86_dr_check(). */
#define DRI_DR_ACCESS_EXEC  0u
#define DRI_DR_ACCESS_WRITE 1u
#define DRI_DR_ACCESS_READ  2u

/* Optional root-driver install flag requesting subdriver before activation. */
#define DRI_SUBDRV_FLAG_NEEDSD 0x0001u

typedef struct {
    uint8_t  active;
    uint8_t  well_known;
    uint16_t reserved;
    uint32_t owner_pid;
    char     name[DRI_NET_NAME_LEN];
} dri_net_socket_t;

typedef struct {
    uint8_t  active;
    uint8_t  state;          /* dri_net_conn_state_t */
    uint8_t  oip_held;       /* 1 if connection holds 128B NOIP slot */
    uint8_t  rx_oip_held;    /* 1 if unread datagram holds 128B NOIP slot */
    int16_t  peer_conn_id;   /* -1 if unpaired, else 0..DRI_NET_MAX_CONNS-1 */
    uint16_t sock_id;
    uint32_t owner_pid;
    uint32_t local_mid;
    uint32_t remote_mid;
    uint16_t rx_len;
    uint16_t rx_read_off;
    uint8_t  rx_buf[DRI_NET_MAX_DGRAM];
} dri_net_conn_t;

typedef struct {
    uint8_t  active;
    uint8_t  marked_delete;
    uint8_t  sem_locked;
    uint8_t  reserved;
    int32_t  sem_owner_pid;  /* -1 when unlocked */
    uint32_t key;
    uint32_t size;           /* 1..DRI_SM_BUF_BYTES */
    uint16_t security;       /* authentic wmex.h RWEDMask layout */
    uint16_t user_id;
    uint16_t group_id;
    uint16_t open_count;
    uint32_t open_pid_mask;  /* bit pid set while pid has sm: open */
    uint64_t ubuffer_va;
    uint64_t sbuffer_pa;
    char     name[DRI_NET_NAME_LEN];
    uint8_t  data[DRI_SM_BUF_BYTES];
} dri_sm_region_t;

typedef struct {
    uint8_t  active;
    uint8_t  instat;         /* dri_subdrv_instat_t (0..4) */
    uint16_t flags;          /* bit 5 REMOVABLE (0x20), bit 10 UNINSTALL (0x400) */
    int16_t  parent_id;      /* -1 for root driver, else parent slot index */
    uint16_t child_count;
    uint32_t owner_pid;
    char     name[DRI_NET_NAME_LEN];
} dri_subdrv_slot_t;

typedef struct {
    uint8_t  vm_active;      /* 1 when EFLAGS.VM == 1 */
    uint8_t  cpl;            /* must be 3 in V86 */
    uint8_t  iopl;           /* must be < 3 in V86 */
    uint8_t  vif;            /* virtualized interrupt flag */
    uint32_t eflags;
    uint32_t exgate_traps;
    uint32_t range_faults;
    uint32_t dr_hits;
    uint32_t last_trap_op;
    uint32_t last_trap_arg;
    uint32_t dr_addr[DRI_V86_DR_SLOTS];
    uint32_t dr6;
    uint32_t dr7;
} dri_v86_ctx_t;

typedef struct {
    /* FlexNet NET: state */
    uint8_t          loclname_set;
    uint8_t          reserved0[3];
    char             loclname[DRI_NET_NAME_LEN];
    uint32_t         noip_active;
    uint32_t         noip_peak;
    uint32_t         extra_oip_held;
    uint32_t         noip_rejections;
    uint32_t         lnameset_rejections;
    uint32_t         net_cancel_count;
    uint32_t         net_timeout_count;
    uint32_t         net_moredata_count;
    dri_net_socket_t sockets[DRI_NET_MAX_SOCKETS];
    dri_net_conn_t   conns[DRI_NET_MAX_CONNS];

    /* sm: local-only shared memory state */
    uint32_t         sm_active_count;
    uint32_t         sm_remote_denials;
    uint32_t         sm_next_key;
    dri_sm_region_t  sm[DRI_SM_MAX_REGIONS];

    /* Removable subdriver lifecycle (DVRUNLK / INSTAT) */
    uint32_t          subdrv_active_count;
    uint32_t          subdrv_perm_blocks;
    uint32_t          subdrv_uninstall_count;
    dri_subdrv_slot_t subdrvs[DRI_SUBDRV_MAX_SLOTS];

    /* 80386 V86/DAE trap-and-emulate + DR0-DR7 watchpoints */
    dri_v86_ctx_t    v86;
} dri_flexos_net_v86_ctx_t;

/* Lifecycle & packed ABI control register */
void     dri_flexos_net_v86_init(dri_flexos_net_v86_ctx_t *ctx);
uint32_t dri_flexos_net_v86_ctl_reg(const dri_flexos_net_v86_ctx_t *ctx);

/* 1. FlexNet NET: Engine */
int32_t  dri_net_set_loclname(dri_flexos_net_v86_ctx_t *ctx, const char *name);
int32_t  dri_net_register_socket(dri_flexos_net_v86_ctx_t *ctx, const char *name,
                                 uint32_t owner_pid, uint32_t *out_sock_id);
int32_t  dri_net_lookup_socket(const dri_flexos_net_v86_ctx_t *ctx, const char *name);
int32_t  dri_net_oip_reserve(dri_flexos_net_v86_ctx_t *ctx);
int32_t  dri_net_oip_release(dri_flexos_net_v86_ctx_t *ctx);
uint32_t dri_net_oip_memory_bytes(const dri_flexos_net_v86_ctx_t *ctx);
int32_t  dri_net_await_connect(dri_flexos_net_v86_ctx_t *ctx, uint32_t owner_pid,
                               const char *sock_name, uint32_t *out_conn_id);
int32_t  dri_net_connect(dri_flexos_net_v86_ctx_t *ctx, uint32_t owner_pid,
                         uint32_t remote_mid, const char *sock_name,
                         uint32_t *out_conn_id);
int32_t  dri_net_disconnect(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id);
int32_t  dri_net_cancel(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id);
int32_t  dri_net_dg_send(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id,
                         const uint8_t *payload, uint16_t len);
int32_t  dri_net_dg_receive(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id,
                            uint8_t *out_buf, uint16_t cap,
                            uint16_t *out_bytes_read, uint8_t timeout_if_empty);

/* 2. sm: Shared-Memory Manager (Hard mid == 0 locality firewall) */
int32_t  dri_sm_create(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                       const char *name, uint32_t size, uint16_t security,
                       uint16_t user_id, uint16_t group_id, uint32_t *out_sm_id);
int32_t  dri_sm_open(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                     const char *name, uint32_t *out_sm_id);
int32_t  dri_sm_get(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t sm_id,
                    uint32_t *out_size, uint16_t *out_security,
                    uint16_t *out_open_count, int32_t *out_sem_owner);
int32_t  dri_sm_lock(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                     uint32_t sm_id);
int32_t  dri_sm_unlock(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                       uint32_t sm_id);
int32_t  dri_sm_write(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                      uint32_t sm_id, uint32_t offset,
                      const uint8_t *src, uint32_t len);
int32_t  dri_sm_read(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                     uint32_t sm_id, uint32_t offset,
                     uint8_t *dst, uint32_t len);
int32_t  dri_sm_close(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                      uint32_t sm_id);
int32_t  dri_sm_delete(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t sm_id);

/* 3. Removable Subdriver Lifecycle (INSTAT 5-state machine + DVRUNLK) */
int32_t  dri_subdrv_install(dri_flexos_net_v86_ctx_t *ctx, const char *name,
                            int16_t parent_id, uint16_t flags,
                            uint32_t owner_pid, uint32_t *out_slot_id);
int32_t  dri_subdrv_set_state(dri_flexos_net_v86_ctx_t *ctx, uint32_t slot_id,
                              uint8_t new_instat);
int32_t  dri_subdrv_uninstall(dri_flexos_net_v86_ctx_t *ctx, uint32_t slot_id,
                              uint16_t svc_flags);

/* 4. 80386 V86/DAE Trap-and-Emulate + MRANGE_V86 + DR0-DR7 Watchpoints */
int32_t  dri_v86_enter(dri_flexos_net_v86_ctx_t *ctx, uint8_t cpl, uint8_t iopl);
int32_t  dri_v86_exit(dri_flexos_net_v86_ctx_t *ctx);
int32_t  dri_v86_exec_op(dri_flexos_net_v86_ctx_t *ctx, uint8_t op,
                         uint32_t arg, uint32_t *out_emulated_val);
int32_t  dri_v86_mrange(dri_flexos_net_v86_ctx_t *ctx, uint32_t linear_addr,
                        uint32_t len);
int32_t  dri_v86_dr_set(dri_flexos_net_v86_ctx_t *ctx, uint8_t slot,
                        uint32_t addr, uint8_t kind, uint8_t len_code,
                        uint8_t enable);
int32_t  dri_v86_dr_check(dri_flexos_net_v86_ctx_t *ctx, uint32_t access_addr,
                          uint32_t access_len, uint8_t access_kind,
                          uint32_t *out_hit_mask);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_FLEXOS_NET_V86_H */
