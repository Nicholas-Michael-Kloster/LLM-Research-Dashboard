#include "dri_flexos_net_v86.h"

#include <string.h>

static int _norm_name(char dst[DRI_NET_NAME_LEN], const char *src) {
    size_t i = 0u;
    if (!src || src[0] == '\0') return 0;
    while (src[i] != '\0' && i < (size_t)(DRI_NET_NAME_LEN - 1u)) {
        char c = src[i];
        if (c >= 'a' && c <= 'z') c = (char)(c - ('a' - 'A'));
        dst[i] = c;
        i += 1u;
    }
    dst[i] = '\0';
    return i > 0u ? 1 : 0;
}

static int _oip_take(dri_flexos_net_v86_ctx_t *ctx) {
    if (ctx->noip_active >= DRI_NET_NOIP_MAX) {
        ctx->noip_rejections += 1u;
        return DRI_ERR_NET_NO_OIP;
    }
    ctx->noip_active += 1u;
    if (ctx->noip_active > ctx->noip_peak) {
        ctx->noip_peak = ctx->noip_active;
    }
    return DRI_OK;
}

static void _oip_give(dri_flexos_net_v86_ctx_t *ctx) {
    if (ctx->noip_active > 0u) {
        ctx->noip_active -= 1u;
    }
}

void dri_flexos_net_v86_init(dri_flexos_net_v86_ctx_t *ctx) {
    uint32_t i;
    if (!ctx) return;
    memset(ctx, 0, sizeof(*ctx));

    /* Pre-populate the 3 canonical FlexNet well-known sockets */
    ctx->sockets[DRI_NET_SOCK_DRIRQSTR].active = 1u;
    ctx->sockets[DRI_NET_SOCK_DRIRQSTR].well_known = 1u;
    _norm_name(ctx->sockets[DRI_NET_SOCK_DRIRQSTR].name, "DRIRQSTR");

    ctx->sockets[DRI_NET_SOCK_DRISRVR].active = 1u;
    ctx->sockets[DRI_NET_SOCK_DRISRVR].well_known = 1u;
    _norm_name(ctx->sockets[DRI_NET_SOCK_DRISRVR].name, "DRISRVR");

    ctx->sockets[DRI_NET_SOCK_DRINAMES].active = 1u;
    ctx->sockets[DRI_NET_SOCK_DRINAMES].well_known = 1u;
    _norm_name(ctx->sockets[DRI_NET_SOCK_DRINAMES].name, "DRINAMES");

    for (i = 0u; i < DRI_NET_MAX_CONNS; ++i) {
        ctx->conns[i].peer_conn_id = -1;
    }
    for (i = 0u; i < DRI_SM_MAX_REGIONS; ++i) {
        ctx->sm[i].sem_owner_pid = -1;
    }
    for (i = 0u; i < DRI_SUBDRV_MAX_SLOTS; ++i) {
        ctx->subdrvs[i].parent_id = -1;
    }
    ctx->sm_next_key = 1u;
}

uint32_t dri_flexos_net_v86_ctl_reg(const dri_flexos_net_v86_ctx_t *ctx) {
    uint32_t reg = 0u;
    uint32_t dr_mask = 0u;
    uint32_t i;
    uint32_t sm_cnt;
    uint32_t noip_cnt;
    uint32_t sub_cnt;
    uint32_t trap_cnt;

    if (!ctx) return 0u;
    for (i = 0u; i < DRI_V86_DR_SLOTS; ++i) {
        if ((ctx->v86.dr7 & (1u << (2u * i))) != 0u) {
            dr_mask |= (1u << i);
        }
    }
    sm_cnt = ctx->sm_active_count > 31u ? 31u : ctx->sm_active_count;
    noip_cnt = ctx->noip_active > 63u ? 63u : ctx->noip_active;
    sub_cnt = ctx->subdrv_active_count > 31u ? 31u : ctx->subdrv_active_count;
    trap_cnt = ctx->v86.exgate_traps > 31u ? 31u : ctx->v86.exgate_traps;

    reg |= ((uint32_t)(ctx->loclname_set ? 1u : 0u) << DRI_REG_FLEXOS_NET_V86_CTL_LOCLNAME_SET_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_LOCLNAME_SET_MASK;
    reg |= ((uint32_t)(ctx->v86.vm_active ? 1u : 0u) << DRI_REG_FLEXOS_NET_V86_CTL_V86_VM_ACTIVE_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_V86_VM_ACTIVE_MASK;
    reg |= ((uint32_t)(ctx->v86.cpl & 0x3u) << DRI_REG_FLEXOS_NET_V86_CTL_V86_CPL_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_V86_CPL_MASK;
    reg |= ((uint32_t)(ctx->v86.iopl & 0x3u) << DRI_REG_FLEXOS_NET_V86_CTL_V86_IOPL_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_V86_IOPL_MASK;
    reg |= ((uint32_t)(ctx->v86.vif ? 1u : 0u) << DRI_REG_FLEXOS_NET_V86_CTL_V86_VIF_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_V86_VIF_MASK;
    reg |= (dr_mask << DRI_REG_FLEXOS_NET_V86_CTL_DR_LOCAL_MASK_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_DR_LOCAL_MASK_MASK;
    reg |= (sm_cnt << DRI_REG_FLEXOS_NET_V86_CTL_SM_ACTIVE_CNT_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_SM_ACTIVE_CNT_MASK;
    reg |= (noip_cnt << DRI_REG_FLEXOS_NET_V86_CTL_NOIP_ACTIVE_CNT_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_NOIP_ACTIVE_CNT_MASK;
    reg |= (sub_cnt << DRI_REG_FLEXOS_NET_V86_CTL_SUBDRV_ACTIVE_CNT_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_SUBDRV_ACTIVE_CNT_MASK;
    reg |= (trap_cnt << DRI_REG_FLEXOS_NET_V86_CTL_TRAP_OVERFLOW_SHIFT)
           & DRI_REG_FLEXOS_NET_V86_CTL_TRAP_OVERFLOW_MASK;
    return reg;
}

/* ------------------------------------------------------------------------- */
/* 1. FlexNet NET: SVC Engine                                                */
/* ------------------------------------------------------------------------- */

int32_t dri_net_set_loclname(dri_flexos_net_v86_ctx_t *ctx, const char *name) {
    char norm[DRI_NET_NAME_LEN];
    if (!ctx || !_norm_name(norm, name)) return DRI_ERR_INVALID;
    if (ctx->loclname_set) {
        ctx->lnameset_rejections += 1u;
        return DRI_ERR_NET_LNAMESET;
    }
    memcpy(ctx->loclname, norm, DRI_NET_NAME_LEN);
    ctx->loclname_set = 1u;
    return DRI_OK;
}

int32_t dri_net_lookup_socket(const dri_flexos_net_v86_ctx_t *ctx, const char *name) {
    char norm[DRI_NET_NAME_LEN];
    uint32_t i;
    if (!ctx || !_norm_name(norm, name)) return DRI_ERR_INVALID;
    for (i = 0u; i < DRI_NET_MAX_SOCKETS; ++i) {
        if (ctx->sockets[i].active && strcmp(ctx->sockets[i].name, norm) == 0) {
            return (int32_t)i;
        }
    }
    return DRI_ERR_INVALID;
}

int32_t dri_net_register_socket(dri_flexos_net_v86_ctx_t *ctx, const char *name,
                                uint32_t owner_pid, uint32_t *out_sock_id) {
    char norm[DRI_NET_NAME_LEN];
    uint32_t i;
    if (!ctx || !out_sock_id || owner_pid >= DRI_MAX_PROCS || !_norm_name(norm, name)) {
        return DRI_ERR_INVALID;
    }
    if (dri_net_lookup_socket(ctx, norm) >= 0) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_NET_MAX_SOCKETS; ++i) {
        if (!ctx->sockets[i].active) {
            ctx->sockets[i].active = 1u;
            ctx->sockets[i].well_known = 0u;
            ctx->sockets[i].owner_pid = owner_pid;
            memcpy(ctx->sockets[i].name, norm, DRI_NET_NAME_LEN);
            *out_sock_id = i;
            return DRI_OK;
        }
    }
    return DRI_ERR_FULL;
}

int32_t dri_net_oip_reserve(dri_flexos_net_v86_ctx_t *ctx) {
    int32_t rc;
    if (!ctx) return DRI_ERR_INVALID;
    rc = _oip_take(ctx);
    if (rc == DRI_OK) {
        ctx->extra_oip_held += 1u;
    }
    return rc;
}

int32_t dri_net_oip_release(dri_flexos_net_v86_ctx_t *ctx) {
    if (!ctx || ctx->extra_oip_held == 0u) return DRI_ERR_INVALID;
    ctx->extra_oip_held -= 1u;
    _oip_give(ctx);
    return DRI_OK;
}

uint32_t dri_net_oip_memory_bytes(const dri_flexos_net_v86_ctx_t *ctx) {
    if (!ctx) return 0u;
    return ctx->noip_active * DRI_NET_OIP_BYTES;
}

static int32_t _alloc_conn_slot(const dri_flexos_net_v86_ctx_t *ctx) {
    uint32_t i;
    for (i = 0u; i < DRI_NET_MAX_CONNS; ++i) {
        if (!ctx->conns[i].active) return (int32_t)i;
    }
    return -1;
}

int32_t dri_net_await_connect(dri_flexos_net_v86_ctx_t *ctx, uint32_t owner_pid,
                              const char *sock_name, uint32_t *out_conn_id) {
    int32_t sock_id;
    int32_t slot;
    int32_t rc;
    dri_net_conn_t *c;

    if (!ctx || !out_conn_id || owner_pid >= DRI_MAX_PROCS) return DRI_ERR_INVALID;
    sock_id = dri_net_lookup_socket(ctx, sock_name);
    if (sock_id < 0) return DRI_ERR_NET_CONFAIL;

    slot = _alloc_conn_slot(ctx);
    if (slot < 0) return DRI_ERR_FULL;

    rc = _oip_take(ctx);
    if (rc != DRI_OK) return rc;

    c = &ctx->conns[slot];
    memset(c, 0, sizeof(*c));
    c->active = 1u;
    c->state = (uint8_t)DRI_NET_CONN_LISTENING_VAL;
    c->oip_held = 1u;
    c->peer_conn_id = -1;
    c->sock_id = (uint16_t)sock_id;
    c->owner_pid = owner_pid;
    c->local_mid = 0u;
    c->remote_mid = 0u;
    *out_conn_id = (uint32_t)slot;
    return DRI_OK;
}

int32_t dri_net_connect(dri_flexos_net_v86_ctx_t *ctx, uint32_t owner_pid,
                        uint32_t remote_mid, const char *sock_name,
                        uint32_t *out_conn_id) {
    int32_t sock_id;
    int32_t srv_idx = -1;
    int32_t cli_idx;
    int32_t rc;
    uint32_t i;
    dri_net_conn_t *cli;
    dri_net_conn_t *srv;

    if (!ctx || !out_conn_id || owner_pid >= DRI_MAX_PROCS) return DRI_ERR_INVALID;
    sock_id = dri_net_lookup_socket(ctx, sock_name);
    if (sock_id < 0) return DRI_ERR_NET_CONFAIL;

    for (i = 0u; i < DRI_NET_MAX_CONNS; ++i) {
        if (ctx->conns[i].active &&
            ctx->conns[i].state == (uint8_t)DRI_NET_CONN_LISTENING_VAL &&
            ctx->conns[i].sock_id == (uint16_t)sock_id) {
            srv_idx = (int32_t)i;
            break;
        }
    }
    if (srv_idx < 0) return DRI_ERR_NET_CONFAIL;

    cli_idx = _alloc_conn_slot(ctx);
    if (cli_idx < 0) return DRI_ERR_FULL;

    rc = _oip_take(ctx);
    if (rc != DRI_OK) return rc;

    srv = &ctx->conns[srv_idx];
    cli = &ctx->conns[cli_idx];
    memset(cli, 0, sizeof(*cli));
    cli->active = 1u;
    cli->state = (uint8_t)DRI_NET_CONN_CONNECTED_VAL;
    cli->oip_held = 1u;
    cli->peer_conn_id = (int16_t)srv_idx;
    cli->sock_id = (uint16_t)sock_id;
    cli->owner_pid = owner_pid;
    cli->local_mid = 0u;
    cli->remote_mid = remote_mid;

    srv->state = (uint8_t)DRI_NET_CONN_CONNECTED_VAL;
    srv->peer_conn_id = (int16_t)cli_idx;
    srv->remote_mid = remote_mid;

    *out_conn_id = (uint32_t)cli_idx;
    return DRI_OK;
}

static int32_t _teardown_conn(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id, uint8_t final_state) {
    dri_net_conn_t *c;
    if (!ctx || conn_id >= DRI_NET_MAX_CONNS) return DRI_ERR_INVALID;
    c = &ctx->conns[conn_id];
    if (!c->active) return DRI_ERR_INVALID;

    if (c->peer_conn_id >= 0 && (uint32_t)c->peer_conn_id < DRI_NET_MAX_CONNS) {
        dri_net_conn_t *peer = &ctx->conns[c->peer_conn_id];
        if (peer->active && peer->peer_conn_id == (int16_t)conn_id) {
            peer->peer_conn_id = -1;
            peer->state = (uint8_t)DRI_NET_CONN_DISCONNECTED_VAL;
        }
    }
    if (c->oip_held) {
        c->oip_held = 0u;
        _oip_give(ctx);
    }
    if (c->rx_oip_held) {
        c->rx_oip_held = 0u;
        _oip_give(ctx);
    }
    c->rx_len = 0u;
    c->rx_read_off = 0u;
    c->peer_conn_id = -1;
    c->state = final_state;
    c->active = 0u;
    return DRI_OK;
}

int32_t dri_net_disconnect(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id) {
    return _teardown_conn(ctx, conn_id, (uint8_t)DRI_NET_CONN_DISCONNECTED_VAL);
}

int32_t dri_net_cancel(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id) {
    int32_t rc = _teardown_conn(ctx, conn_id, (uint8_t)DRI_NET_CONN_CANCELLED_VAL);
    if (rc == DRI_OK) {
        ctx->net_cancel_count += 1u;
    }
    return rc;
}

int32_t dri_net_dg_send(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id,
                        const uint8_t *payload, uint16_t len) {
    dri_net_conn_t *src;
    dri_net_conn_t *dst;
    int32_t rc;

    if (!ctx || !payload || conn_id >= DRI_NET_MAX_CONNS || len == 0u || len > DRI_NET_MAX_DGRAM) {
        return DRI_ERR_INVALID;
    }
    src = &ctx->conns[conn_id];
    if (!src->active || src->state != (uint8_t)DRI_NET_CONN_CONNECTED_VAL ||
        src->peer_conn_id < 0 || (uint32_t)src->peer_conn_id >= DRI_NET_MAX_CONNS) {
        return DRI_ERR_NET_CONFAIL;
    }
    dst = &ctx->conns[src->peer_conn_id];
    if (!dst->active || dst->state != (uint8_t)DRI_NET_CONN_CONNECTED_VAL) {
        return DRI_ERR_NET_CONFAIL;
    }
    if (dst->rx_len > dst->rx_read_off) {
        return DRI_ERR_FULL;
    }
    rc = _oip_take(ctx);
    if (rc != DRI_OK) return rc;

    memcpy(dst->rx_buf, payload, len);
    dst->rx_len = len;
    dst->rx_read_off = 0u;
    dst->rx_oip_held = 1u;
    return DRI_OK;
}

int32_t dri_net_dg_receive(dri_flexos_net_v86_ctx_t *ctx, uint32_t conn_id,
                           uint8_t *out_buf, uint16_t cap,
                           uint16_t *out_bytes_read, uint8_t timeout_if_empty) {
    dri_net_conn_t *c;
    uint16_t rem;
    uint16_t take;

    if (!ctx || !out_buf || !out_bytes_read || conn_id >= DRI_NET_MAX_CONNS || cap == 0u) {
        return DRI_ERR_INVALID;
    }
    *out_bytes_read = 0u;
    c = &ctx->conns[conn_id];
    if (!c->active) return DRI_ERR_NET_CONFAIL;

    if (c->rx_read_off >= c->rx_len) {
        if (timeout_if_empty) {
            ctx->net_timeout_count += 1u;
            return DRI_ERR_NET_REQTMO;
        }
        return DRI_OK;
    }

    rem = (uint16_t)(c->rx_len - c->rx_read_off);
    take = cap < rem ? cap : rem;
    memcpy(out_buf, &c->rx_buf[c->rx_read_off], take);
    c->rx_read_off = (uint16_t)(c->rx_read_off + take);
    *out_bytes_read = take;

    if (c->rx_read_off < c->rx_len) {
        ctx->net_moredata_count += 1u;
        return DRI_ERR_NET_MOREDATA;
    }
    c->rx_len = 0u;
    c->rx_read_off = 0u;
    if (c->rx_oip_held) {
        c->rx_oip_held = 0u;
        _oip_give(ctx);
    }
    return DRI_OK;
}

/* ------------------------------------------------------------------------- */
/* 2. sm: Shared-Memory Manager (Hard mid == 0 locality firewall)            */
/* ------------------------------------------------------------------------- */

static int32_t _sm_check_local(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid) {
    if (mid != 0u) {
        ctx->sm_remote_denials += 1u;
        return DRI_ERR_SM_REMOTE_DENIED;
    }
    return DRI_OK;
}

int32_t dri_sm_create(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                      const char *name, uint32_t size, uint16_t security,
                      uint16_t user_id, uint16_t group_id, uint32_t *out_sm_id) {
    char norm[DRI_NET_NAME_LEN];
    uint32_t i;
    int32_t free_idx = -1;

    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (!out_sm_id || pid >= DRI_MAX_PROCS || size == 0u || size > DRI_SM_BUF_BYTES ||
        !_norm_name(norm, name)) {
        return DRI_ERR_INVALID;
    }

    for (i = 0u; i < DRI_SM_MAX_REGIONS; ++i) {
        if (ctx->sm[i].active) {
            if (!ctx->sm[i].marked_delete && strcmp(ctx->sm[i].name, norm) == 0) {
                return DRI_ERR_INVALID;
            }
        } else if (free_idx < 0) {
            free_idx = (int32_t)i;
        }
    }
    if (free_idx < 0) return DRI_ERR_FULL;

    {
        dri_sm_region_t *r = &ctx->sm[free_idx];
        memset(r, 0, sizeof(*r));
        r->active = 1u;
        r->sem_owner_pid = -1;
        r->key = ctx->sm_next_key++;
        r->size = size;
        r->security = security;
        r->user_id = user_id;
        r->group_id = group_id;
        r->open_count = 1u;
        r->open_pid_mask = (1u << pid);
        r->ubuffer_va = 0x200000u + ((uint64_t)(uint32_t)free_idx * 0x1000u);
        r->sbuffer_pa = 0x800000u + ((uint64_t)(uint32_t)free_idx * 0x1000u);
        memcpy(r->name, norm, DRI_NET_NAME_LEN);
        ctx->sm_active_count += 1u;
        *out_sm_id = (uint32_t)free_idx;
    }
    return DRI_OK;
}

int32_t dri_sm_open(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                    const char *name, uint32_t *out_sm_id) {
    char norm[DRI_NET_NAME_LEN];
    uint32_t i;

    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (!out_sm_id || pid >= DRI_MAX_PROCS || !_norm_name(norm, name)) return DRI_ERR_INVALID;

    for (i = 0u; i < DRI_SM_MAX_REGIONS; ++i) {
        dri_sm_region_t *r = &ctx->sm[i];
        if (r->active && !r->marked_delete && strcmp(r->name, norm) == 0) {
            uint32_t bit = (1u << pid);
            if ((r->open_pid_mask & bit) == 0u) {
                r->open_pid_mask |= bit;
                r->open_count += 1u;
            }
            *out_sm_id = i;
            return DRI_OK;
        }
    }
    return DRI_ERR_INVALID;
}

int32_t dri_sm_get(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t sm_id,
                   uint32_t *out_size, uint16_t *out_security,
                   uint16_t *out_open_count, int32_t *out_sem_owner) {
    const dri_sm_region_t *r;
    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (sm_id >= DRI_SM_MAX_REGIONS || !ctx->sm[sm_id].active) return DRI_ERR_INVALID;
    r = &ctx->sm[sm_id];
    if (out_size) *out_size = r->size;
    if (out_security) *out_security = r->security;
    if (out_open_count) *out_open_count = r->open_count;
    if (out_sem_owner) *out_sem_owner = r->sem_owner_pid;
    return DRI_OK;
}

int32_t dri_sm_lock(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                    uint32_t sm_id) {
    dri_sm_region_t *r;
    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (pid >= DRI_MAX_PROCS || sm_id >= DRI_SM_MAX_REGIONS || !ctx->sm[sm_id].active) {
        return DRI_ERR_INVALID;
    }
    r = &ctx->sm[sm_id];
    if ((r->open_pid_mask & (1u << pid)) == 0u) return DRI_ERR_INVALID;
    if (r->sem_locked && r->sem_owner_pid != (int32_t)pid) return DRI_ERR_LOCK_CONFLICT;
    r->sem_locked = 1u;
    r->sem_owner_pid = (int32_t)pid;
    return DRI_OK;
}

int32_t dri_sm_unlock(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                      uint32_t sm_id) {
    dri_sm_region_t *r;
    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (pid >= DRI_MAX_PROCS || sm_id >= DRI_SM_MAX_REGIONS || !ctx->sm[sm_id].active) {
        return DRI_ERR_INVALID;
    }
    r = &ctx->sm[sm_id];
    if (!r->sem_locked || r->sem_owner_pid != (int32_t)pid) return DRI_ERR_UNOWNED_MX;
    r->sem_locked = 0u;
    r->sem_owner_pid = -1;
    return DRI_OK;
}

int32_t dri_sm_write(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                     uint32_t sm_id, uint32_t offset,
                     const uint8_t *src, uint32_t len) {
    dri_sm_region_t *r;
    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (!src || pid >= DRI_MAX_PROCS || sm_id >= DRI_SM_MAX_REGIONS || !ctx->sm[sm_id].active) {
        return DRI_ERR_INVALID;
    }
    r = &ctx->sm[sm_id];
    if ((r->open_pid_mask & (1u << pid)) == 0u) return DRI_ERR_INVALID;
    if (r->sem_locked && r->sem_owner_pid != (int32_t)pid) return DRI_ERR_LOCK_CONFLICT;
    if (offset > r->size || len > r->size - offset) return DRI_ERR_INVALID;
    if (len > 0u) {
        memcpy(&r->data[offset], src, len);
    }
    return DRI_OK;
}

int32_t dri_sm_read(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                    uint32_t sm_id, uint32_t offset,
                    uint8_t *dst, uint32_t len) {
    const dri_sm_region_t *r;
    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (!dst || pid >= DRI_MAX_PROCS || sm_id >= DRI_SM_MAX_REGIONS || !ctx->sm[sm_id].active) {
        return DRI_ERR_INVALID;
    }
    r = &ctx->sm[sm_id];
    if ((r->open_pid_mask & (1u << pid)) == 0u) return DRI_ERR_INVALID;
    if (r->sem_locked && r->sem_owner_pid != (int32_t)pid) return DRI_ERR_LOCK_CONFLICT;
    if (offset > r->size || len > r->size - offset) return DRI_ERR_INVALID;
    if (len > 0u) {
        memcpy(dst, &r->data[offset], len);
    }
    return DRI_OK;
}

static void _sm_reap_if_ready(dri_flexos_net_v86_ctx_t *ctx, dri_sm_region_t *r) {
    if (r->active && r->marked_delete && r->open_count == 0u) {
        memset(r, 0, sizeof(*r));
        r->sem_owner_pid = -1;
        if (ctx->sm_active_count > 0u) ctx->sm_active_count -= 1u;
    }
}

int32_t dri_sm_close(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t pid,
                     uint32_t sm_id) {
    dri_sm_region_t *r;
    uint32_t bit;
    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (pid >= DRI_MAX_PROCS || sm_id >= DRI_SM_MAX_REGIONS || !ctx->sm[sm_id].active) {
        return DRI_ERR_INVALID;
    }
    r = &ctx->sm[sm_id];
    bit = (1u << pid);
    if ((r->open_pid_mask & bit) == 0u) return DRI_ERR_INVALID;
    r->open_pid_mask &= ~bit;
    if (r->open_count > 0u) r->open_count -= 1u;
    if (r->sem_locked && r->sem_owner_pid == (int32_t)pid) {
        r->sem_locked = 0u;
        r->sem_owner_pid = -1;
    }
    _sm_reap_if_ready(ctx, r);
    return DRI_OK;
}

int32_t dri_sm_delete(dri_flexos_net_v86_ctx_t *ctx, uint32_t mid, uint32_t sm_id) {
    dri_sm_region_t *r;
    if (!ctx) return DRI_ERR_INVALID;
    if (_sm_check_local(ctx, mid) != DRI_OK) return DRI_ERR_SM_REMOTE_DENIED;
    if (sm_id >= DRI_SM_MAX_REGIONS || !ctx->sm[sm_id].active) return DRI_ERR_INVALID;
    r = &ctx->sm[sm_id];
    r->marked_delete = 1u;
    _sm_reap_if_ready(ctx, r);
    return DRI_OK;
}

/* ------------------------------------------------------------------------- */
/* 3. Removable Subdriver Lifecycle (INSTAT 5-State Machine + DVRUNLK)       */
/* ------------------------------------------------------------------------- */

int32_t dri_subdrv_install(dri_flexos_net_v86_ctx_t *ctx, const char *name,
                           int16_t parent_id, uint16_t flags,
                           uint32_t owner_pid, uint32_t *out_slot_id) {
    char norm[DRI_NET_NAME_LEN];
    uint32_t i;
    int32_t free_idx = -1;

    if (!ctx || !out_slot_id || owner_pid >= DRI_MAX_PROCS || !_norm_name(norm, name)) {
        return DRI_ERR_INVALID;
    }
    if (parent_id < -1 || parent_id >= (int16_t)DRI_SUBDRV_MAX_SLOTS) {
        return DRI_ERR_INVALID;
    }
    if (parent_id >= 0 && !ctx->subdrvs[parent_id].active) {
        return DRI_ERR_INVALID;
    }

    for (i = 0u; i < DRI_SUBDRV_MAX_SLOTS; ++i) {
        if (ctx->subdrvs[i].active) {
            if (strcmp(ctx->subdrvs[i].name, norm) == 0) return DRI_ERR_INVALID;
        } else if (free_idx < 0) {
            free_idx = (int32_t)i;
        }
    }
    if (free_idx < 0) return DRI_ERR_FULL;

    {
        dri_subdrv_slot_t *s = &ctx->subdrvs[free_idx];
        memset(s, 0, sizeof(*s));
        s->active = 1u;
        s->parent_id = parent_id;
        s->flags = (uint16_t)(flags & (DRI_SUBDRV_REMOVABLE | DRI_SUBDRV_FLAG_NEEDSD));
        s->owner_pid = owner_pid;
        memcpy(s->name, norm, DRI_NET_NAME_LEN);
        if (parent_id >= 0) {
            s->instat = (uint8_t)DRI_INSTAT_DVROWNED_VAL;
            ctx->subdrvs[parent_id].child_count += 1u;
            if (ctx->subdrvs[parent_id].instat == (uint8_t)DRI_INSTAT_NEEDSD_VAL) {
                ctx->subdrvs[parent_id].instat = (uint8_t)DRI_INSTAT_RMOWNED_VAL;
            }
        } else if ((flags & DRI_SUBDRV_FLAG_NEEDSD) != 0u) {
            s->instat = (uint8_t)DRI_INSTAT_NEEDSD_VAL;
        } else {
            s->instat = (uint8_t)DRI_INSTAT_RMOWNED_VAL;
        }
        ctx->subdrv_active_count += 1u;
        *out_slot_id = (uint32_t)free_idx;
    }
    return DRI_OK;
}

int32_t dri_subdrv_set_state(dri_flexos_net_v86_ctx_t *ctx, uint32_t slot_id,
                             uint8_t new_instat) {
    dri_subdrv_slot_t *s;
    if (!ctx || slot_id >= DRI_SUBDRV_MAX_SLOTS || !ctx->subdrvs[slot_id].active) {
        return DRI_ERR_INVALID;
    }
    if (new_instat == (uint8_t)DRI_INSTAT_NOTINSTALLED_VAL ||
        new_instat > (uint8_t)DRI_INSTAT_OPT_VAL) {
        return DRI_ERR_INVALID;
    }
    s = &ctx->subdrvs[slot_id];
    /* Enforce valid INSTAT progression */
    if (s->instat == new_instat) return DRI_OK;
    if (s->instat == (uint8_t)DRI_INSTAT_NEEDSD_VAL &&
        new_instat != (uint8_t)DRI_INSTAT_RMOWNED_VAL) {
        return DRI_ERR_INVALID;
    }
    if (s->parent_id >= 0 && new_instat == (uint8_t)DRI_INSTAT_NEEDSD_VAL) {
        return DRI_ERR_INVALID;
    }
    s->instat = new_instat;
    return DRI_OK;
}

int32_t dri_subdrv_uninstall(dri_flexos_net_v86_ctx_t *ctx, uint32_t slot_id,
                             uint16_t svc_flags) {
    dri_subdrv_slot_t *s;
    if (!ctx || slot_id >= DRI_SUBDRV_MAX_SLOTS || !ctx->subdrvs[slot_id].active) {
        return DRI_ERR_INVALID;
    }
    if ((svc_flags & DRI_SUBDRV_UNINSTALL) == 0u) {
        return DRI_ERR_INVALID;
    }
    s = &ctx->subdrvs[slot_id];
    if ((s->flags & DRI_SUBDRV_REMOVABLE) == 0u) {
        ctx->subdrv_perm_blocks += 1u;
        return DRI_ERR_SUBDRV_PERMANENT;
    }
    if (s->child_count > 0u) {
        return DRI_ERR_LOCK_CONFLICT;
    }
    if (s->parent_id >= 0 && (uint32_t)s->parent_id < DRI_SUBDRV_MAX_SLOTS) {
        dri_subdrv_slot_t *p = &ctx->subdrvs[s->parent_id];
        if (p->child_count > 0u) p->child_count -= 1u;
    }
    s->instat = (uint8_t)DRI_INSTAT_NOTINSTALLED_VAL;
    s->active = 0u;
    s->parent_id = -1;
    if (ctx->subdrv_active_count > 0u) ctx->subdrv_active_count -= 1u;
    ctx->subdrv_uninstall_count += 1u;
    return DRI_OK;
}

/* ------------------------------------------------------------------------- */
/* 4. 80386 V86/DAE Trap-and-Emulate + MRANGE_V86 + DR0-DR7 Watchpoints      */
/* ------------------------------------------------------------------------- */

int32_t dri_v86_enter(dri_flexos_net_v86_ctx_t *ctx, uint8_t cpl, uint8_t iopl) {
    if (!ctx) return DRI_ERR_INVALID;
    /* Theorem T7 / Counterexample E4: V86 requires CPL==3 and IOPL<3 */
    if (cpl != 3u || iopl >= 3u) {
        ctx->v86.exgate_traps += 1u;
        return DRI_ERR_V86_PRIV_TRAP;
    }
    ctx->v86.vm_active = 1u;
    ctx->v86.cpl = 3u;
    ctx->v86.iopl = iopl;
    ctx->v86.vif = 1u;
    ctx->v86.eflags = DRI_EFLAGS_VM_BIT | DRI_EFLAGS_IF_BIT |
                      ((uint32_t)iopl << DRI_EFLAGS_IOPL_POS);
    return DRI_OK;
}

int32_t dri_v86_exit(dri_flexos_net_v86_ctx_t *ctx) {
    if (!ctx) return DRI_ERR_INVALID;
    ctx->v86.vm_active = 0u;
    ctx->v86.eflags &= ~DRI_EFLAGS_VM_BIT;
    return DRI_OK;
}

int32_t dri_v86_exec_op(dri_flexos_net_v86_ctx_t *ctx, uint8_t op,
                        uint32_t arg, uint32_t *out_emulated_val) {
    if (!ctx || !ctx->v86.vm_active) return DRI_ERR_INVALID;
    if (out_emulated_val) *out_emulated_val = 0u;

    if (op == (uint8_t)DRI_V86_OP_NOP_VAL) {
        return DRI_OK;
    }
    if (op > (uint8_t)DRI_V86_OP_POPF_VAL) {
        return DRI_ERR_INVALID;
    }

    /* Sensitive V86 instructions trap via EXGATE when CPL==3 && IOPL<3 */
    ctx->v86.exgate_traps += 1u;
    ctx->v86.last_trap_op = op;
    ctx->v86.last_trap_arg = arg;

    switch (op) {
        case DRI_V86_OP_CLI_VAL:
            ctx->v86.vif = 0u;
            if (out_emulated_val) *out_emulated_val = 0u;
            break;
        case DRI_V86_OP_STI_VAL:
            ctx->v86.vif = 1u;
            if (out_emulated_val) *out_emulated_val = 1u;
            break;
        case DRI_V86_OP_PUSHF_VAL: {
            uint32_t vflags = (ctx->v86.eflags & ~DRI_EFLAGS_IF_BIT) |
                              (ctx->v86.vif ? DRI_EFLAGS_IF_BIT : 0u);
            if (out_emulated_val) *out_emulated_val = vflags & 0xFFFFu;
            break;
        }
        case DRI_V86_OP_POPF_VAL:
            /* Virtualize IF only; never let V86 elevate IOPL or clear VM */
            ctx->v86.vif = (arg & DRI_EFLAGS_IF_BIT) ? 1u : 0u;
            if (out_emulated_val) *out_emulated_val = ctx->v86.vif;
            break;
        case DRI_V86_OP_IN_VAL:
            if (out_emulated_val) *out_emulated_val = 0xFFu;
            break;
        case DRI_V86_OP_OUT_VAL:
            if (out_emulated_val) *out_emulated_val = arg & 0xFFFFu;
            break;
        case DRI_V86_OP_INT_VAL:
            if (out_emulated_val) *out_emulated_val = arg & 0xFFu;
            break;
        default:
            return DRI_ERR_INVALID;
    }
    return DRI_ERR_V86_PRIV_TRAP;
}

int32_t dri_v86_mrange(dri_flexos_net_v86_ctx_t *ctx, uint32_t linear_addr,
                       uint32_t len) {
    if (!ctx) return DRI_ERR_INVALID;
    if (len == 0u || linear_addr > DRI_V86_MAX_ADDR ||
        (len - 1u) > (DRI_V86_MAX_ADDR - linear_addr)) {
        ctx->v86.range_faults += 1u;
        return DRI_ERR_V86_RANGE_FAULT;
    }
    return DRI_OK;
}

int32_t dri_v86_dr_set(dri_flexos_net_v86_ctx_t *ctx, uint8_t slot,
                       uint32_t addr, uint8_t kind, uint8_t len_code,
                       uint8_t enable) {
    uint32_t rw_shift;
    uint32_t len_shift;
    uint32_t en_bit;

    if (!ctx || slot >= DRI_V86_DR_SLOTS) return DRI_ERR_INVALID;
    if (kind != (uint8_t)DRI_DB_EXE_VAL &&
        kind != (uint8_t)DRI_DB_WRT_VAL &&
        kind != (uint8_t)DRI_DB_RW_VAL) {
        return DRI_ERR_INVALID;
    }
    if (len_code != (uint8_t)DRI_DB_BYTE_VAL &&
        len_code != (uint8_t)DRI_DB_WORD_VAL &&
        len_code != (uint8_t)DRI_DB_LONG_VAL) {
        return DRI_ERR_INVALID;
    }
    /* 80386 architectural rule: DB_EXE watchpoints must use BYTE length (00b) */
    if (kind == (uint8_t)DRI_DB_EXE_VAL && len_code != (uint8_t)DRI_DB_BYTE_VAL) {
        return DRI_ERR_INVALID;
    }

    ctx->v86.dr_addr[slot] = addr;
    en_bit = 1u << (2u * (uint32_t)slot);
    rw_shift = 16u + (4u * (uint32_t)slot);
    len_shift = 18u + (4u * (uint32_t)slot);

    ctx->v86.dr7 &= ~(en_bit | (0x3u << rw_shift) | (0x3u << len_shift));
    if (enable) {
        ctx->v86.dr7 |= en_bit;
    }
    ctx->v86.dr7 |= ((uint32_t)kind << rw_shift) | ((uint32_t)len_code << len_shift);
    return DRI_OK;
}

static uint32_t _dr_len_bytes(uint32_t len_code) {
    if (len_code == (uint32_t)DRI_DB_WORD_VAL) return 2u;
    if (len_code == (uint32_t)DRI_DB_LONG_VAL) return 4u;
    return 1u;
}

int32_t dri_v86_dr_check(dri_flexos_net_v86_ctx_t *ctx, uint32_t access_addr,
                         uint32_t access_len, uint8_t access_kind,
                         uint32_t *out_hit_mask) {
    uint32_t hits = 0u;
    uint32_t i;
    uint32_t acc_end;

    if (!ctx || !out_hit_mask || access_len == 0u || access_kind > DRI_DR_ACCESS_READ) {
        return DRI_ERR_INVALID;
    }
    acc_end = (access_addr <= 0xFFFFFFFFu - (access_len - 1u))
                  ? (access_addr + access_len - 1u)
                  : 0xFFFFFFFFu;

    for (i = 0u; i < DRI_V86_DR_SLOTS; ++i) {
        uint32_t enabled = (ctx->v86.dr7 >> (2u * i)) & 0x3u;
        uint32_t rw;
        uint32_t lcode;
        uint32_t wp_bytes;
        uint32_t wp_start;
        uint32_t wp_end;
        int kind_match = 0;

        if (enabled == 0u) continue;
        rw = (ctx->v86.dr7 >> (16u + 4u * i)) & 0x3u;
        lcode = (ctx->v86.dr7 >> (18u + 4u * i)) & 0x3u;

        if (rw == (uint32_t)DRI_DB_EXE_VAL && access_kind == DRI_DR_ACCESS_EXEC) {
            kind_match = 1;
        } else if (rw == (uint32_t)DRI_DB_WRT_VAL && access_kind == DRI_DR_ACCESS_WRITE) {
            kind_match = 1;
        } else if (rw == (uint32_t)DRI_DB_RW_VAL &&
                   (access_kind == DRI_DR_ACCESS_WRITE || access_kind == DRI_DR_ACCESS_READ)) {
            kind_match = 1;
        }
        if (!kind_match) continue;

        wp_bytes = _dr_len_bytes(lcode);
        wp_start = ctx->v86.dr_addr[i];
        wp_end = (wp_start <= 0xFFFFFFFFu - (wp_bytes - 1u))
                     ? (wp_start + wp_bytes - 1u)
                     : 0xFFFFFFFFu;

        if (access_addr <= wp_end && wp_start <= acc_end) {
            hits |= (1u << i);
        }
    }

    ctx->v86.dr6 = (ctx->v86.dr6 & ~0xFu) | hits;
    if (hits != 0u) {
        ctx->v86.dr_hits += 1u;
    }
    *out_hit_mask = hits;
    return DRI_OK;
}
