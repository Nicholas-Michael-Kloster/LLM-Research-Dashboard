/*
 * Nuclide Research ||| - GEM-G1 Live Verilated SystemVerilog GPU Driver (libgem_gpu_rtl.so)
 *
 * Wraps the compiled Verilator model of native/rtl_gem_gpu/rtl/gem_gpu_top.sv into:
 *   1. A pluggable libgem_vdi.so driver vtable (Device ID 71..79)
 *   2. Direct C ABI endpoints for Python ctypes & GTK3 GEM VDI Studio
 */

#include "gem_gpu_vdi_drv.h"

#include <verilated.h>
#include "Vgem_gpu_top.h"

#include <algorithm>
#include <cstring>
#include <vector>

static constexpr uint32_t kGpuVramBytes   = 4u * 1024u * 1024u;
static constexpr uint32_t kGpuAuxVtxBase  = 0x180000u;
static constexpr uint32_t kGpuAuxStrBase  = 0x190000u;
static constexpr uint32_t kGpuAuxTrnSrc   = 0x1A0000u;
static constexpr uint32_t kGpuAuxTrnDst   = 0x1C0000u;
static constexpr uint32_t kGpuMetaBase    = 0x200000u;

struct gem_gpu_rtl_ctx {
    Vgem_gpu_top dut;
    std::vector<uint8_t> vram;
    uint16_t width;
    uint16_t height;
    uint32_t oob_writes;

    gem_gpu_rtl_ctx(uint16_t w, uint16_t h)
        : vram(kGpuVramBytes, 0u), width(w ? w : 640u), height(h ? h : 480u), oob_writes(0u) {
        reset();
    }

    void tick() {
        dut.clk_i = 0;
        dut.eval();
        bool req = dut.vram_req_o != 0;
        bool we  = dut.vram_we_o != 0;
        uint32_t addr = dut.vram_addr_o;
        uint8_t wdata = dut.vram_wdata_o;

        dut.clk_i = 1;
        if (req) {
            dut.vram_ack_i = 1;
            if (addr < kGpuVramBytes) {
                if (we) {
                    vram[addr] = wdata;
                    if (addr >= (uint32_t)width * (uint32_t)height && addr < 0x100000u) {
                        oob_writes++;
                    }
                } else {
                    dut.vram_rdata_i = vram[addr];
                }
            } else {
                dut.vram_rdata_i = 0;
                if (we) oob_writes++;
            }
        } else {
            dut.vram_ack_i = 0;
        }
        dut.eval();
    }

    void reset() {
        std::fill(vram.begin(), vram.end(), 0u);
        oob_writes            = 0u;
        dut.rst_ni            = 0;
        dut.mmio_valid_i      = 0;
        dut.mmio_we_i         = 0;
        dut.mmio_addr_i       = 0;
        dut.mmio_wdata_i      = 0;
        dut.cmd_valid_i       = 0;
        dut.cmd_word_i        = 0;
        dut.host_big_endian_i = 0;
        dut.vram_rdata_i      = 0;
        dut.vram_ack_i        = 0;
        dut.scan_x_i          = 0;
        dut.scan_y_i          = 0;
        dut.scan_vram_px_i    = 0;
        for (int i = 0; i < 6; ++i) tick();
        dut.rst_ni = 1;
        for (int i = 0; i < 4; ++i) tick();
        mmio_write(GEM_GPU_REG_VRAM_W, width);
        mmio_write(GEM_GPU_REG_VRAM_H, height);
    }

    void mmio_write(uint16_t addr, uint32_t val) {
        dut.mmio_valid_i = 1;
        dut.mmio_we_i    = 1;
        dut.mmio_addr_i  = addr;
        dut.mmio_wdata_i = val;
        tick();
        dut.mmio_valid_i = 0;
        dut.mmio_we_i    = 0;
        tick();
    }

    uint32_t mmio_read(uint16_t addr) {
        dut.mmio_valid_i = 1;
        dut.mmio_we_i    = 0;
        dut.mmio_addr_i  = addr;
        dut.clk_i        = 0;
        dut.eval();
        uint32_t v = dut.mmio_rdata_o;
        tick();
        dut.mmio_valid_i = 0;
        return v;
    }

    int32_t push_slot(const gem_gpu_cmd_slot_t *s, bool be) {
        if (!s) return GEM_VDI_ERR_INVAL;
        dut.host_big_endian_i = be ? 1 : 0;
        for (unsigned i = 0u; i < 8u; ++i) {
            uint64_t w = gem_gpu_slot_word64(s, i);
            if (be) {
                w = ((w & 0x00FF00FF00FF00FFULL) << 8) | ((w & 0xFF00FF00FF00FF00ULL) >> 8);
            }
            uint32_t guard = 0u;
            while (!dut.cmd_ready_o && guard < 1000000u) {
                tick();
                guard++;
            }
            if (guard >= 1000000u) {
                dut.cmd_valid_i       = 0;
                dut.host_big_endian_i = 0;
                return GEM_VDI_ERR_OVERFLOW;
            }
            dut.cmd_valid_i = 1;
            dut.cmd_word_i  = w;
            tick();
        }
        dut.cmd_valid_i       = 0;
        dut.host_big_endian_i = 0;
        return GEM_VDI_OK;
    }

    int32_t wait_idle(uint32_t max_cycles) {
        tick();
        tick();
        uint32_t c = 0u;
        while (dut.busy_o && c < max_cycles) {
            tick();
            c++;
        }
        return dut.busy_o ? GEM_VDI_ERR_OVERFLOW : GEM_VDI_OK;
    }

    void sync_to_wk_fb(gem_vdi_wk_t *wk) {
        if (!wk || !wk->surface.fd_addr || wk->surface.fd_nplanes != 32u) return;
        size_t cap = (size_t)wk->surface.fd_w * (size_t)wk->surface.fd_h;
        gem_gpu_rtl_scanout_argb32(this, (uint32_t *)wk->surface.fd_addr, cap, 0);
    }
};

/* Push workstation's active modal attributes to GPU handle slot before draw */
static void sync_wk_attrs_to_rtl(gem_gpu_rtl_ctx_t *g, const gem_vdi_wk_t *wk) {
    uint8_t h = (wk->handle >= 1 && wk->handle <= 16) ? (uint8_t)(wk->handle - 1) : 0u;
    auto send1 = [&](uint8_t op, int16_t v0) {
        gem_gpu_cmd_slot_t s;
        gem_gpu_slot_init(&s, op, 0u, h, 0u, 0u, 1u);
        s.payload.i16[0] = v0;
        g->push_slot(&s, false);
    };
    auto send2 = [&](uint8_t op, int16_t v0, int16_t v1) {
        gem_gpu_cmd_slot_t s;
        gem_gpu_slot_init(&s, op, 0u, h, 0u, 0u, 2u);
        s.payload.i16[0] = v0;
        s.payload.i16[1] = v1;
        g->push_slot(&s, false);
    };
    send1(VDI_OP_VSWR_MODE,     wk->wr_mode);
    send1(VDI_OP_VSL_TYPE,      wk->line_type);
    send1(VDI_OP_VSL_UDSTY,     (int16_t)wk->line_udsty);
    send1(VDI_OP_VSL_WIDTH,     wk->line_width);
    send1(VDI_OP_VSL_COLOR,     wk->line_color);
    send2(VDI_OP_VSL_ENDS,      wk->line_beg_end, wk->line_end_end);
    send1(VDI_OP_VSM_TYPE,      wk->marker_type);
    send1(VDI_OP_VSM_HEIGHT,    wk->marker_height);
    send1(VDI_OP_VSM_COLOR,     wk->marker_color);
    send1(VDI_OP_VSF_INTERIOR,  wk->fill_interior);
    send1(VDI_OP_VSF_STYLE,     wk->fill_style);
    send1(VDI_OP_VSF_COLOR,     wk->fill_color);
    send1(VDI_OP_VSF_PERIMETER, wk->fill_perimeter);
    send1(VDI_OP_VST_COLOR,     wk->text_color);
    send1(VDI_OP_VST_HEIGHT,    wk->text_height);
    send1(VDI_OP_VST_ROTATION,  wk->text_rotation);
    send2(VDI_OP_VST_ALIGNMENT, wk->text_halign, wk->text_valign);
    send1(VDI_OP_VST_EFFECTS,   (int16_t)wk->text_effects);

    gem_gpu_cmd_slot_t sc;
    gem_gpu_slot_init(&sc, VDI_OP_VS_CLIP, 0u, h, 0u, 2u, 1u);
    sc.payload.i16[0] = wk->clip_on ? 1 : 0;
    sc.payload.i16[1] = (int16_t)wk->clip_user.x0;
    sc.payload.i16[2] = (int16_t)wk->clip_user.y0;
    sc.payload.i16[3] = (int16_t)wk->clip_user.x1;
    sc.payload.i16[4] = (int16_t)wk->clip_user.y1;
    g->push_slot(&sc, false);
}

/* =========================================================================
 * Pluggable gem_vdi_driver_ops_t Callbacks (Device ID 71..79)
 * ========================================================================= */

static int32_t gpu_drv_open(gem_vdi_wk_t *wk) {
    if (!wk) return GEM_VDI_ERR_INVAL;
    uint16_t w = wk->width ? wk->width : 640u;
    uint16_t h = wk->height ? wk->height : 480u;
    wk->drv_priv = (void *)new gem_gpu_rtl_ctx(w, h);
    return GEM_VDI_OK;
}

static void gpu_drv_close(gem_vdi_wk_t *wk) {
    if (!wk || !wk->drv_priv) return;
    delete (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    wk->drv_priv = NULL;
}

static void gpu_drv_clear(gem_vdi_wk_t *wk) {
    if (!wk || !wk->drv_priv) return;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    uint16_t w = wk->surface.fd_w ? wk->surface.fd_w : wk->width;
    uint16_t h = wk->surface.fd_h ? wk->surface.fd_h : wk->height;
    if (w != g->width || h != g->height) {
        g->width  = w;
        g->height = h;
        g->mmio_write(GEM_GPU_REG_VRAM_W, w);
        g->mmio_write(GEM_GPU_REG_VRAM_H, h);
    }
    gem_gpu_cmd_slot_t s;
    gem_gpu_slot_init(&s, VDI_OP_CLRWK, 0u, (uint8_t)((wk->handle - 1) & 15), 0u, 0u, 0u);
    g->push_slot(&s, false);
    g->wait_idle(20000000u);
    g->sync_to_wk_fb(wk);
}

static void gpu_drv_update(gem_vdi_wk_t *wk) {
    if (!wk || !wk->drv_priv) return;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    g->wait_idle(20000000u);
    g->sync_to_wk_fb(wk);
}

static void gpu_drv_submit_verts(gem_gpu_rtl_ctx_t *g, gem_vdi_wk_t *wk, uint8_t op,
                                 const int32_t *xy, uint16_t count) {
    if (!xy || count == 0u) return;
    sync_wk_attrs_to_rtl(g, wk);
    uint8_t h = (uint8_t)((wk->handle - 1) & 15);
    uint16_t n = (count > 64u) ? 64u : count;
    gem_gpu_cmd_slot_t s;
    if (n <= 14u) {
        gem_gpu_slot_init(&s, op, 0u, h, 0u, (uint8_t)n, 0u);
        for (uint16_t i = 0u; i < n; ++i) {
            s.payload.i16[i * 2u + 0u] = (int16_t)xy[i * 2u + 0u];
            s.payload.i16[i * 2u + 1u] = (int16_t)xy[i * 2u + 1u];
        }
    } else {
        for (uint16_t i = 0u; i < n; ++i) {
            int16_t vx = (int16_t)xy[i * 2u + 0u];
            int16_t vy = (int16_t)xy[i * 2u + 1u];
            size_t off = kGpuAuxVtxBase + (size_t)i * 4u;
            g->vram[off + 0u] = (uint8_t)(vx & 0xFF);
            g->vram[off + 1u] = (uint8_t)((vx >> 8) & 0xFF);
            g->vram[off + 2u] = (uint8_t)(vy & 0xFF);
            g->vram[off + 3u] = (uint8_t)((vy >> 8) & 0xFF);
        }
        gem_gpu_slot_init(&s, op, 0u, h, GEM_GPU_FLAG_AUX_VRAM, (uint8_t)n, 0u);
        s.payload.u16[0] = (uint16_t)(kGpuAuxVtxBase & 0xFFFFu);
        s.payload.u16[1] = (uint16_t)(kGpuAuxVtxBase >> 16);
    }
    g->push_slot(&s, false);
    g->wait_idle(20000000u);
    g->sync_to_wk_fb(wk);
}

static void gpu_drv_pline(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    if (!wk || !wk->drv_priv) return;
    gpu_drv_submit_verts((gem_gpu_rtl_ctx_t *)wk->drv_priv, wk, VDI_OP_PLINE, xy, count);
}

static void gpu_drv_pmarker(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    if (!wk || !wk->drv_priv) return;
    gpu_drv_submit_verts((gem_gpu_rtl_ctx_t *)wk->drv_priv, wk, VDI_OP_PMARKER, xy, count);
}

static void gpu_drv_fillarea(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    if (!wk || !wk->drv_priv) return;
    gpu_drv_submit_verts((gem_gpu_rtl_ctx_t *)wk->drv_priv, wk, VDI_OP_FILLAREA, xy, count);
}

static void gpu_drv_gdp(gem_vdi_wk_t *wk, int16_t sub_id, const int32_t *xy, uint16_t n_pts,
                        const int16_t *intin, uint16_t n_intin) {
    if (!wk || !wk->drv_priv || !xy) return;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    sync_wk_attrs_to_rtl(g, wk);
    uint8_t h = (uint8_t)((wk->handle - 1) & 15);
    gem_gpu_cmd_slot_t s;
    gem_gpu_slot_init(&s, VDI_OP_GDP, (uint8_t)sub_id, h, 0u, (uint8_t)n_pts, n_intin);

    if ((sub_id == VDI_GDP_BAR || sub_id == VDI_GDP_RBOX || sub_id == VDI_GDP_RFBOX) && n_pts >= 2u) {
        s.payload.i16[0] = (int16_t)xy[0]; s.payload.i16[1] = (int16_t)xy[1];
        s.payload.i16[2] = (int16_t)xy[2]; s.payload.i16[3] = (int16_t)xy[3];
    } else if (sub_id == VDI_GDP_CIRCLE && n_pts >= 3u) {
        s.payload.i16[0] = (int16_t)xy[0]; s.payload.i16[1] = (int16_t)xy[1];
        s.payload.i16[2] = (int16_t)xy[4];
    } else if (sub_id == VDI_GDP_ELLIPSE && n_pts >= 2u) {
        s.payload.i16[0] = (int16_t)xy[0]; s.payload.i16[1] = (int16_t)xy[1];
        s.payload.i16[2] = (int16_t)xy[2]; s.payload.i16[3] = (int16_t)xy[3];
    } else if ((sub_id == VDI_GDP_ARC || sub_id == VDI_GDP_PIESLICE) && n_pts >= 4u && intin && n_intin >= 2u) {
        s.payload.i16[0] = (int16_t)xy[0]; s.payload.i16[1] = (int16_t)xy[1];
        s.payload.i16[2] = (int16_t)xy[6];
        s.payload.i16[3] = intin[0];       s.payload.i16[4] = intin[1];
    } else if ((sub_id == VDI_GDP_ELLARC || sub_id == VDI_GDP_ELLPIE) && n_pts >= 2u && intin && n_intin >= 2u) {
        s.payload.i16[0] = (int16_t)xy[0]; s.payload.i16[1] = (int16_t)xy[1];
        s.payload.i16[2] = (int16_t)xy[2]; s.payload.i16[3] = (int16_t)xy[3];
        s.payload.i16[4] = intin[0];       s.payload.i16[5] = intin[1];
    } else if (sub_id == VDI_GDP_JUSTIFIED && n_pts >= 2u && intin && n_intin >= 2u) {
        uint16_t tlen = (uint16_t)(n_intin - 2u);
        if (tlen > 44u) tlen = 44u;
        s.n_int          = tlen;
        s.payload.i16[0] = (int16_t)xy[0]; s.payload.i16[1] = (int16_t)xy[1];
        s.payload.i16[2] = (int16_t)xy[2];
        s.payload.i16[3] = intin[0];       s.payload.i16[4] = intin[1];
        for (uint16_t i = 0u; i < tlen; ++i) s.payload.u8[10u + i] = (uint8_t)(intin[2u + i] & 0xFF);
    } else {
        return;
    }

    g->push_slot(&s, false);
    g->wait_idle(20000000u);
    g->sync_to_wk_fb(wk);
}

static void gpu_drv_gtext(gem_vdi_wk_t *wk, int32_t x, int32_t y, const uint8_t *text, uint16_t len) {
    if (!wk || !wk->drv_priv || !text || len == 0u) return;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    sync_wk_attrs_to_rtl(g, wk);
    uint8_t h = (uint8_t)((wk->handle - 1) & 15);
    uint16_t n = (len > 64u) ? 64u : len;
    gem_gpu_cmd_slot_t s;
    if (n <= 52u) {
        gem_gpu_slot_init(&s, VDI_OP_GTEXT, 0u, h, 0u, 1u, n);
        s.payload.i16[0] = (int16_t)x;
        s.payload.i16[1] = (int16_t)y;
        for (uint16_t i = 0u; i < n; ++i) s.payload.u8[4u + i] = text[i];
    } else {
        std::memcpy(&g->vram[kGpuAuxStrBase], text, n);
        gem_gpu_slot_init(&s, VDI_OP_GTEXT, 0u, h, GEM_GPU_FLAG_AUX_VRAM, 1u, n);
        s.payload.i16[0] = (int16_t)x;
        s.payload.i16[1] = (int16_t)y;
        s.payload.u16[2] = (uint16_t)(kGpuAuxStrBase & 0xFFFFu);
        s.payload.u16[3] = (uint16_t)(kGpuAuxStrBase >> 16);
    }
    g->push_slot(&s, false);
    g->wait_idle(20000000u);
    g->sync_to_wk_fb(wk);
}

static void gpu_drv_set_clip(gem_vdi_wk_t *wk) {
    if (!wk || !wk->drv_priv) return;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    uint8_t h = (uint8_t)((wk->handle - 1) & 15);
    gem_gpu_cmd_slot_t s;
    gem_gpu_slot_init(&s, VDI_OP_VS_CLIP, 0u, h, 0u, 2u, 1u);
    s.payload.i16[0] = wk->clip_on ? 1 : 0;
    s.payload.i16[1] = (int16_t)wk->clip_user.x0;
    s.payload.i16[2] = (int16_t)wk->clip_user.y0;
    s.payload.i16[3] = (int16_t)wk->clip_user.x1;
    s.payload.i16[4] = (int16_t)wk->clip_user.y1;
    g->push_slot(&s, false);
    g->wait_idle(100000u);
}

static void gpu_drv_set_color(gem_vdi_wk_t *wk, uint16_t idx, uint16_t r1000, uint16_t g1000, uint16_t b1000) {
    if (!wk || !wk->drv_priv) return;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    gem_gpu_cmd_slot_t s;
    gem_gpu_slot_init(&s, VDI_OP_VS_COLOR, 0u, 0u, 0u, 0u, 4u);
    s.payload.u16[0] = idx;
    s.payload.u16[1] = r1000;
    s.payload.u16[2] = g1000;
    s.payload.u16[3] = b1000;
    g->push_slot(&s, false);
    g->wait_idle(100000u);
}

static void gpu_drv_hline(gem_vdi_wk_t *wk, int32_t y, int32_t x0, int32_t x1,
                          uint16_t color_idx, uint16_t pattern_row) {
    if (!wk || !wk->drv_priv) return;
    (void)pattern_row;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    uint8_t h = (uint8_t)((wk->handle - 1) & 15);
    gem_gpu_cmd_slot_t c;
    gem_gpu_slot_init(&c, VDI_OP_VSF_COLOR, 0u, h, 0u, 0u, 1u);
    c.payload.u16[0] = color_idx;
    g->push_slot(&c, false);
    gem_gpu_cmd_slot_t r;
    gem_gpu_slot_init(&r, VDI_OP_VR_RECFL, 0u, h, 0u, 2u, 0u);
    r.payload.i16[0] = (int16_t)x0; r.payload.i16[1] = (int16_t)y;
    r.payload.i16[2] = (int16_t)x1; r.payload.i16[3] = (int16_t)y;
    g->push_slot(&r, false);
    g->wait_idle(1000000u);
}

static void gpu_drv_put_pixel(gem_vdi_wk_t *wk, int32_t x, int32_t y, uint16_t color_idx) {
    gpu_drv_hline(wk, y, x, x, color_idx, 0xFFFFu);
}

static int32_t gpu_drv_get_pixel(const gem_vdi_wk_t *wk, int32_t x, int32_t y,
                                 uint32_t *out_pel, uint16_t *out_idx) {
    if (!wk || !wk->drv_priv) return GEM_VDI_ERR_INVAL;
    auto *g = (gem_gpu_rtl_ctx_t *)wk->drv_priv;
    uint8_t hw = 0u, idx = 0u;
    int32_t rc = gem_gpu_rtl_get_pixel(g, (int16_t)x, (int16_t)y, &hw, &idx);
    if (rc != GEM_VDI_OK) return rc;
    if (out_pel) *out_pel = hw;
    if (out_idx) *out_idx = idx;
    return GEM_VDI_OK;
}

static const gem_vdi_driver_ops_t k_drv_gpu_rtl = {
    "GEM_G1_SV_RTL_GPU",
    GEM_GPU_DEV_ID_MIN,
    GEM_GPU_DEV_ID_MAX,
    2, /* in/out workstation */
    gpu_drv_open,
    gpu_drv_close,
    gpu_drv_clear,
    gpu_drv_update,
    gpu_drv_pline,
    gpu_drv_pmarker,
    gpu_drv_fillarea,
    gpu_drv_gdp,
    gpu_drv_gtext,
    NULL, /* Bezier tessellation falls back to gem_vdi.c -> gpu_drv_pline / fillarea */
    gpu_drv_set_clip,
    gpu_drv_set_color,
    gpu_drv_hline,
    gpu_drv_put_pixel,
    gpu_drv_get_pixel
};

extern "C" {

const gem_vdi_driver_ops_t *gem_gpu_rtl_driver_ops(void) {
    return &k_drv_gpu_rtl;
}

gem_gpu_rtl_ctx_t *gem_gpu_rtl_create(uint16_t width, uint16_t height) {
    return new gem_gpu_rtl_ctx(width, height);
}

void gem_gpu_rtl_destroy(gem_gpu_rtl_ctx_t *gpu) {
    delete gpu;
}

void gem_gpu_rtl_reset(gem_gpu_rtl_ctx_t *gpu) {
    if (gpu) gpu->reset();
}

uint32_t gem_gpu_rtl_mmio_read(gem_gpu_rtl_ctx_t *gpu, uint16_t addr) {
    return gpu ? gpu->mmio_read(addr) : 0u;
}

void gem_gpu_rtl_mmio_write(gem_gpu_rtl_ctx_t *gpu, uint16_t addr, uint32_t val) {
    if (gpu) gpu->mmio_write(addr, val);
}

int32_t gem_gpu_rtl_submit_slot(gem_gpu_rtl_ctx_t *gpu, const gem_gpu_cmd_slot_t *slot, int big_endian) {
    if (!gpu || !slot) return GEM_VDI_ERR_INVAL;
    return gpu->push_slot(slot, big_endian != 0);
}

int32_t gem_gpu_rtl_exec_slots(gem_gpu_rtl_ctx_t *gpu, const gem_gpu_cmd_slot_t *slots, size_t count) {
    if (!gpu || (!slots && count > 0u)) return GEM_VDI_ERR_INVAL;
    for (size_t i = 0u; i < count; ++i) {
        int32_t rc = gpu->push_slot(&slots[i], false);
        if (rc != GEM_VDI_OK) return rc;
        rc = gpu->wait_idle(20000000u);
        if (rc != GEM_VDI_OK) return rc;
    }
    return GEM_VDI_OK;
}

int32_t gem_gpu_rtl_wait_idle(gem_gpu_rtl_ctx_t *gpu, uint32_t max_cycles) {
    if (!gpu) return GEM_VDI_ERR_INVAL;
    return gpu->wait_idle(max_cycles ? max_cycles : 20000000u);
}

int32_t gem_gpu_rtl_replay_metafile(gem_gpu_rtl_ctx_t *gpu, const uint8_t *meta_bytes,
                                    size_t meta_len, int scale_to_canvas) {
    if (!gpu || !meta_bytes || meta_len < 6u) return GEM_VDI_ERR_INVAL;
    if (kGpuMetaBase + meta_len > kGpuVramBytes) return GEM_VDI_ERR_OVERFLOW;
    std::memcpy(&gpu->vram[kGpuMetaBase], meta_bytes, meta_len);

    gem_gpu_cmd_slot_t s;
    gem_gpu_slot_init(&s, GEM_GPU_OP_EXEC_META, 0u, 0u, 0u, 0u, 0u);
    s.payload.u16[0] = (uint16_t)(kGpuMetaBase & 0xFFFFu);
    s.payload.u16[1] = (uint16_t)(kGpuMetaBase >> 16);
    s.payload.u16[2] = (uint16_t)(meta_len & 0xFFFFu);
    s.payload.u16[3] = (uint16_t)(meta_len >> 16);
    s.payload.u16[4] = scale_to_canvas ? 1u : 0u;
    int32_t rc = gpu->push_slot(&s, false);
    if (rc != GEM_VDI_OK) return rc;
    return gpu->wait_idle(50000000u);
}

void gem_gpu_rtl_set_cursor(gem_gpu_rtl_ctx_t *gpu, int16_t x, int16_t y, int visible) {
    if (!gpu) return;
    uint32_t cx = (x < 0) ? 0u : (uint32_t)(x & 0x0FFF);
    uint32_t cy = (y < 0) ? 0u : (uint32_t)(y & 0x0FFF);
    gpu->mmio_write(GEM_GPU_REG_CURSOR_XY, (cy << 16) | cx);
    gpu->mmio_write(GEM_GPU_REG_CURSOR_CTRL, visible ? 1u : 0u);
}

int32_t gem_gpu_rtl_set_clip_list(gem_gpu_rtl_ctx_t *gpu, const int16_t *rects_xyxy, uint16_t rect_count) {
    if (!gpu) return GEM_VDI_ERR_INVAL;
    gem_gpu_cmd_slot_t clr;
    gem_gpu_slot_init(&clr, GEM_GPU_OP_CLIP_LIST, 0u, 0u, 0u, 0u, 0u);
    gpu->push_slot(&clr, false);
    gpu->wait_idle(100000u);
    if (!rects_xyxy || rect_count == 0u) return GEM_VDI_OK;

    uint16_t n = (rect_count > 16u) ? 16u : rect_count;
    uint16_t off = 0u;
    while (off < n) {
        uint16_t chunk = (uint16_t)((n - off > 7u) ? 7u : (n - off));
        gem_gpu_cmd_slot_t add;
        gem_gpu_slot_init(&add, GEM_GPU_OP_CLIP_LIST, 1u, 0u, 0u, (uint8_t)chunk, 0u);
        for (uint16_t i = 0u; i < chunk; ++i) {
            add.payload.i16[i * 4u + 0u] = rects_xyxy[(off + i) * 4u + 0u];
            add.payload.i16[i * 4u + 1u] = rects_xyxy[(off + i) * 4u + 1u];
            add.payload.i16[i * 4u + 2u] = rects_xyxy[(off + i) * 4u + 2u];
            add.payload.i16[i * 4u + 3u] = rects_xyxy[(off + i) * 4u + 3u];
        }
        gpu->push_slot(&add, false);
        gpu->wait_idle(100000u);
        off = (uint16_t)(off + chunk);
    }
    return GEM_VDI_OK;
}

int32_t gem_gpu_rtl_vr_trnfm(gem_gpu_rtl_ctx_t *gpu, const uint8_t *src, uint8_t *dst,
                             uint16_t tiles, uint8_t nplanes, int chunky_to_planar) {
    if (!gpu || !src || !dst || tiles == 0u || nplanes == 0u || nplanes > 8u) return GEM_VDI_ERR_INVAL;
    size_t planar_bytes = (size_t)tiles * 2u * (size_t)nplanes;
    size_t chunky_bytes = (size_t)tiles * 16u;
    if (planar_bytes > 0x20000u || chunky_bytes > 0x20000u) return GEM_VDI_ERR_OVERFLOW;

    std::memcpy(&gpu->vram[kGpuAuxTrnSrc], src, chunky_to_planar ? chunky_bytes : planar_bytes);
    gem_gpu_cmd_slot_t s;
    uint8_t sub = (uint8_t)(((nplanes & 0x0Fu) << 1) | (chunky_to_planar ? 1u : 0u));
    gem_gpu_slot_init(&s, VDI_OP_VR_TRNFM, sub, 0u, 0u, 0u, 0u);
    s.payload.u16[0] = (uint16_t)(kGpuAuxTrnSrc & 0xFFFFu);
    s.payload.u16[1] = (uint16_t)(kGpuAuxTrnSrc >> 16);
    s.payload.u16[2] = (uint16_t)(kGpuAuxTrnDst & 0xFFFFu);
    s.payload.u16[3] = (uint16_t)(kGpuAuxTrnDst >> 16);
    s.payload.u16[4] = tiles;
    int32_t rc = gpu->push_slot(&s, false);
    if (rc != GEM_VDI_OK) return rc;
    rc = gpu->wait_idle(20000000u);
    if (rc != GEM_VDI_OK) return rc;
    std::memcpy(dst, &gpu->vram[kGpuAuxTrnDst], chunky_to_planar ? planar_bytes : chunky_bytes);
    return GEM_VDI_OK;
}

int32_t gem_gpu_rtl_scanout_argb32(gem_gpu_rtl_ctx_t *gpu, uint32_t *out_argb,
                                   size_t pixel_cap, int include_cursor) {
    if (!gpu || !out_argb) return GEM_VDI_ERR_INVAL;
    size_t total = (size_t)gpu->width * (size_t)gpu->height;
    if (pixel_cap < total) return GEM_VDI_ERR_BOUNDS;

    uint32_t prev_cur = gpu->mmio_read(GEM_GPU_REG_CURSOR_CTRL);
    if (!include_cursor && (prev_cur & 1u)) {
        gpu->mmio_write(GEM_GPU_REG_CURSOR_CTRL, 0u);
    }

    for (uint16_t y = 0u; y < gpu->height; ++y) {
        size_t row = (size_t)y * (size_t)gpu->width;
        for (uint16_t x = 0u; x < gpu->width; ++x) {
            gpu->dut.scan_x_i       = x;
            gpu->dut.scan_y_i       = y;
            gpu->dut.scan_vram_px_i = gpu->vram[row + x];
            gpu->dut.eval();
            out_argb[row + x]       = 0xFF000000u | (gpu->dut.scan_rgb_o & 0x00FFFFFFu);
        }
    }

    if (!include_cursor && (prev_cur & 1u)) {
        gpu->mmio_write(GEM_GPU_REG_CURSOR_CTRL, 1u);
    }
    return GEM_VDI_OK;
}

int32_t gem_gpu_rtl_get_pixel(gem_gpu_rtl_ctx_t *gpu, int16_t x, int16_t y,
                              uint8_t *out_hw_px, uint8_t *out_vdi_idx) {
    if (!gpu) return GEM_VDI_ERR_INVAL;
    if (x < 0 || y < 0 || x >= (int16_t)gpu->width || y >= (int16_t)gpu->height) {
        return GEM_VDI_ERR_BOUNDS;
    }
    uint8_t hw = gpu->vram[(size_t)y * (size_t)gpu->width + (size_t)x];
    if (out_hw_px)   *out_hw_px   = hw;
    if (out_vdi_idx) *out_vdi_idx = gem_gpu_hw_px_to_vdi(hw, 1u);
    return GEM_VDI_OK;
}

int32_t gem_gpu_rtl_get_telemetry(gem_gpu_rtl_ctx_t *gpu, gem_gpu_rtl_telemetry_t *out) {
    if (!gpu || !out) return GEM_VDI_ERR_INVAL;
    uint32_t cxy = gpu->mmio_read(GEM_GPU_REG_CURSOR_XY);
    uint32_t cct = gpu->mmio_read(GEM_GPU_REG_CURSOR_CTRL);
    out->magic               = gpu->mmio_read(GEM_GPU_REG_MAGIC);
    out->abi_version         = gpu->mmio_read(GEM_GPU_REG_ABI_VER);
    out->constitutional_mask = gpu->mmio_read(GEM_GPU_REG_CONST_MASK);
    out->width               = gpu->width;
    out->height              = gpu->height;
    out->cycles              = gpu->dut.perf_cycles_o;
    out->cmds_retired        = gpu->dut.perf_cmds_o;
    out->pixels_written      = gpu->dut.perf_pixels_o;
    out->spans_emitted       = gpu->dut.perf_spans_o;
    out->clipped_rejects     = gpu->dut.perf_clips_o;
    out->blits_done          = gpu->dut.perf_blits_o;
    out->oob_writes          = gpu->oob_writes;
    out->cursor_x            = cxy & 0x0FFFu;
    out->cursor_y            = (cxy >> 16) & 0x0FFFu;
    out->cursor_visible      = cct & 1u;
    return GEM_VDI_OK;
}

} /* extern "C" */
