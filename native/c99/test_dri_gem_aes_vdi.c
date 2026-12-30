/*
 * Standalone Zero-Heap Verification Suite for dri_gem_vdi.{h,c} & dri_gem_aes.{h,c}
 * Compiled with -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined
 */

#include "dri_gem_aes.h"
#include "dri_gem_vdi.h"
#include "gem_aes_vdi_abi.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint32_t g_fb32[64 * 64];
static uint32_t g_userdef_hits = 0u;
static int32_t  g_reentrant_rc = 0;

static uint16_t sample_userdef_cb(const dri_aes_parmblk_t *pb, dri_vdi_ctx_t *vdi, int32_t vwk) {
    dri_aes_ctx_t *aes = (dri_aes_ctx_t *)pb->pb_parm;
    g_userdef_hits++;
    /* Attempt forbidden nested AES call inside G_USERDEF -> must fail with ERR_REENTRANT */
    g_reentrant_rc = dri_aes_objc_change(aes, pb->pb_obj, DRI_OS_SELECTED);
    /* Legal VDI draw inside G_USERDEF */
    assert(dri_vdi_vsf_color(vdi, vwk, vdi->palette[7]) == DRI_VDI_OK);
    assert(dri_vdi_v_bar(vdi, vwk, &pb->pb_rect) == DRI_VDI_OK);
    return pb->pb_currstate;
}

static void test_vdi_primitives_blits_and_metafile(void) {
    dri_vdi_ctx_t vdi;
    int32_t vwk = 0;
    int16_t work_out[57];
    dri_grect_t r1 = {10, 10, 20, 20};
    dri_grect_t r2 = {20, 15, 25, 25};
    dri_grect_t clip = {8, 8, 40, 32};
    uint8_t meta_buf[1024];
    size_t meta_len = 0u;
    dri_vdi_meta_writer_t mw;

    /* 1. GRECT geometry & align_x */
    assert(dri_align_x(0) == 0);
    assert(dri_align_x(3) == 0);
    assert(dri_align_x(4) == 16);
    assert(dri_align_x(16) == 16);
    assert(dri_rc_intersect(&r1, &r2) == 1);
    assert(r2.g_x == 20 && r2.g_y == 15 && r2.g_w == 10 && r2.g_h == 15);

    /* 2. Init VDI on 64x64x32 framebuffer + vq_extnd */
    memset(g_fb32, 0, sizeof(g_fb32));
    assert(dri_vdi_init(&vdi, g_fb32, 64u, 64u, 32u) == DRI_VDI_OK);
    assert(vdi.advisory_only == 1u && vdi.clinical_action_authorized == 0u && vdi.sentience_claimed == 0u);
    assert(dri_vdi_opnvwk(&vdi, &vwk) == DRI_VDI_OK && vwk == 1);
    assert(dri_vdi_vq_extnd(&vdi, vwk, 1, work_out) == DRI_VDI_OK);
    assert(work_out[4] == 32);

    /* 3. Clipping firewall + v_bar + v_gtext word-align & pre-clip */
    assert(dri_vdi_vs_clip(&vdi, vwk, 1, &clip) == DRI_VDI_OK);
    assert(dri_vdi_vsf_color(&vdi, vwk, vdi.palette[4]) == DRI_VDI_OK);
    {
        dri_grect_t over = {0, 0, 64, 64};
        assert(dri_vdi_v_bar(&vdi, vwk, &over) == DRI_VDI_OK);
        assert(g_fb32[0] == 0u); /* outside clip untouched */
        assert(g_fb32[10 * 64 + 10] == vdi.palette[4]); /* inside clip filled */
    }
    assert(dri_vdi_vst_color(&vdi, vwk, vdi.palette[0]) == DRI_VDI_OK);
    assert(dri_vdi_v_gtext(&vdi, vwk, 11, 12, "GEM VDI LONG STRING", 1) == DRI_VDI_OK);
    assert(vdi.text_chars_drawn > 0u && vdi.text_chars_preclipped > 0u);

    /* 4. vr_trnfm standard planar <-> chunky 8-bit roundtrip */
    {
        uint16_t std_planes[2 * 16]; /* 16x16, 2 planes = 32 words */
        uint8_t  dev_chunky[16 * 16];
        uint16_t rt_planes[2 * 16];
        dri_mfdb_t ms = {std_planes, 16u, 16u, 1u, 1u, 2u, 0u, 0u, 0u};
        dri_mfdb_t md = {dev_chunky, 16u, 16u, 1u, 0u, 8u, 0u, 0u, 0u};
        dri_mfdb_t mr = {rt_planes,  16u, 16u, 1u, 1u, 2u, 0u, 0u, 0u};
        memset(std_planes, 0, sizeof(std_planes));
        std_planes[0] = 0x8000u;      /* plane 0, (0,0) = 1 */
        std_planes[16] = 0xC000u;     /* plane 1, (0,0) = 1, (1,0) = 1 */
        assert(dri_vdi_vr_trnfm(&ms, &md) == DRI_VDI_OK);
        assert(dev_chunky[0] == 3u && dev_chunky[1] == 2u && dev_chunky[2] == 0u);
        assert(dri_vdi_vr_trnfm(&md, &mr) == DRI_VDI_OK);
        assert(memcmp(std_planes, rt_planes, sizeof(std_planes)) == 0);
    }

    /* 5. vro_cpyfm all 16 logic ops + overlap-safe scroll + vrt_cpyfm 1-bit expansion */
    {
        dri_grect_t full = {0, 0, 64, 64};
        dri_grect_t sr = {8, 8, 8, 8};
        dri_grect_t dr = {12, 12, 8, 8};
        uint16_t mono_icon[8] = {0xFF00u, 0x8100u, 0x8100u, 0xFF00u, 0x0000u, 0x0000u, 0x0000u, 0x0000u};
        dri_mfdb_t m1 = {mono_icon, 16u, 8u, 1u, 1u, 1u, 0u, 0u, 0u};
        dri_grect_t ir = {0, 0, 8, 4};
        dri_grect_t idst = {20, 20, 8, 4};
        assert(dri_vdi_vs_clip(&vdi, vwk, 1, &full) == DRI_VDI_OK);
        /* Overlap-safe S_ONLY blit on screen (fd_addr == NULL) */
        assert(dri_vdi_vro_cpyfm(&vdi, vwk, DRI_S_ONLY, &sr, NULL, &dr, NULL) == DRI_VDI_OK);
        assert(g_fb32[12 * 64 + 12] == vdi.palette[4]);
        /* XOR twice restores exact pixels */
        {
            uint32_t before = g_fb32[12 * 64 + 12];
            assert(dri_vdi_vro_cpyfm(&vdi, vwk, DRI_S_XOR_D, &sr, NULL, &dr, NULL) == DRI_VDI_OK);
            assert(dri_vdi_vro_cpyfm(&vdi, vwk, DRI_S_XOR_D, &sr, NULL, &dr, NULL) == DRI_VDI_OK);
            assert(g_fb32[12 * 64 + 12] == before);
        }
        /* vrt_cpyfm 1-bit -> 32-bit TRANSPARENT */
        assert(dri_vdi_vrt_cpyfm(&vdi, vwk, DRI_MD_TRANS, &ir, &m1, &idst, NULL, vdi.palette[7], 0u) == DRI_VDI_OK);
        assert(g_fb32[20 * 64 + 20] == vdi.palette[7]);
    }

    /* 6. Cursor save-under discipline (M_OFF / M_ON) */
    {
        uint32_t bg = g_fb32[40 * 64 + 40];
        assert(dri_vdi_graf_mouse(&vdi, DRI_MOUSE_ARROW, 40, 40) == DRI_VDI_OK);
        assert(g_fb32[40 * 64 + 40] == vdi.palette[1]); /* arrow pixel drawn */
        assert(dri_vdi_graf_mouse(&vdi, DRI_MOUSE_M_OFF, 0, 0) == DRI_VDI_OK);
        assert(g_fb32[40 * 64 + 40] == bg);             /* save-under cleanly restored */
        assert(dri_vdi_graf_mouse(&vdi, DRI_MOUSE_M_ON, 0, 0) == DRI_VDI_OK);
    }

    /* 7. Zero-heap binary 0xFFFF v400 Metafile writer */
    assert(dri_vdi_meta_begin(&mw, meta_buf, sizeof(meta_buf), 640, 480, 2540, 1694) == DRI_VDI_OK);
    assert(mw.world_w > mw.page_w_mm10 && mw.world_h > mw.page_h_mm10);
    assert(dri_vdi_meta_bar(&mw, 100, 100, 2000, 1000, 4) == DRI_VDI_OK);
    assert(dri_vdi_meta_gtext(&mw, 160, 400, "NUCLIDE GEM C99", 1) == DRI_VDI_OK);
    assert(dri_vdi_meta_finish(&mw, &meta_len) == DRI_VDI_OK);
    assert(meta_len > 64u && meta_buf[0] == 0xFFu && meta_buf[1] == 0xFFu);
    assert(meta_buf[meta_len - 2u] == 0xFFu && meta_buf[meta_len - 1u] == 0xFFu);

    assert(dri_vdi_clsvwk(&vdi, vwk) == DRI_VDI_OK);
}

static void test_aes_objects_orects_evnt_ipc_and_tape(void) {
    dri_vdi_ctx_t vdi;
    dri_aes_ctx_t aes;
    int32_t vwk = 0;
    int16_t ap1 = 0, ap2 = 0;
    int16_t root = -1, child1 = -1, udef = -1;
    int16_t ox = 0, oy = 0;
    int16_t w1 = 0, w2 = 0;
    dri_grect_t desk_r = {0, 0, 640, 480};
    dri_grect_t win1_r = {10, 10, 200, 200};
    dri_grect_t win2_r = {60, 60, 80, 80}; /* punches a hole right in the middle of win1! */
    dri_grect_t box;
    int32_t visible_pieces = 0;
    int32_t visible_area = 0;

    assert(sizeof(dri_gem_obj_t) == 24u);
    memset(g_fb32, 0, sizeof(g_fb32));
    assert(dri_vdi_init(&vdi, g_fb32, 64u, 64u, 32u) == DRI_VDI_OK);
    assert(dri_vdi_opnvwk(&vdi, &vwk) == DRI_VDI_OK);
    assert(dri_aes_init(&aes, 640, 480, 8, 16) == DRI_AES_OK);
    assert(aes.advisory_only == 1u && aes.clinical_action_authorized == 0u);

    /* 1. App registry + appl_find + Word-2 overflow IPC pipe (>16 bytes) */
    assert(dri_aes_appl_init(&aes, "GEM_DESK", &ap1) == DRI_AES_OK);
    assert(dri_aes_appl_init(&aes, "AI_SPINE", &ap2) == DRI_AES_OK);
    assert(dri_aes_appl_find(&aes, "AI_SPINE") == ap2);
    {
        uint8_t tx[24] = {20,0, 1,0, 8,0, 0,0, 0,0, 0,0, 0,0, 0,0,  'N','U','C','L','I','D','E','!'};
        uint8_t hdr[16], tail[8];
        assert(dri_aes_appl_write(&aes, ap2, 24u, tx) == DRI_AES_OK);
        assert(dri_aes_appl_read(&aes, ap2, 16u, hdr) == DRI_AES_OK);
        assert(hdr[4] == 8u); /* Word 2 = extra_bytes */
        assert(dri_aes_appl_read(&aes, ap2, 8u, tail) == DRI_AES_OK);
        assert(memcmp(tail, "NUCLIDE!", 8u) == 0);
    }

    /* 2. Flat 24B OBJECT[] ring + rsrc_obfix + objc_find + G_USERDEF non-reentrancy */
    assert(dri_aes_obj_alloc(&aes, DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 0, 0, 64, 64, &root) == DRI_AES_OK);
    assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON | 0x0300u, DRI_OF_SELECTABLE | DRI_OF_TOUCHEXIT, DRI_OS_NORMAL, 0u, 4, 4, 20, 12, &child1) == DRI_AES_OK);
    assert(dri_aes_obj_alloc(&aes, DRI_G_USERDEF, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 28, 4, 16, 16, &udef) == DRI_AES_OK);
    assert(dri_aes_objc_add(&aes, root, child1) == DRI_AES_OK);
    assert(dri_aes_objc_add(&aes, root, udef) == DRI_AES_OK);
    assert(dri_aes_objc_parent(&aes, child1) == root);
    assert(dri_aes_objc_parent(&aes, udef) == root);
    assert(dri_aes_objc_offset(&aes, child1, &ox, &oy) == DRI_AES_OK && ox == 4 && oy == 4);
    assert(dri_aes_objc_find(&aes, root, 4, 10, 10) == child1);

    assert(dri_aes_register_userdef(&aes, 0u, sample_userdef_cb, (uintptr_t)&aes) == DRI_AES_OK);
    {
        dri_grect_t clp = {0, 0, 64, 64};
        assert(dri_aes_objc_draw(&aes, &vdi, vwk, root, 4, &clp) == DRI_AES_OK);
        assert(g_userdef_hits == 1u);
        assert(g_reentrant_rc == DRI_AES_ERR_REENTRANT); /* AES reentry blocked! */
        assert(g_fb32[6 * 64 + 30] == vdi.palette[7]);   /* VDI inside G_USERDEF succeeded */
    }

    /* 3. TEDINFO mask validators */
    assert(dri_aes_ted_validate_char('9', '7') == 1 && dri_aes_ted_validate_char('9', 'A') == 0);
    assert(dri_aes_ted_validate_char('F', 'A') == 1 && dri_aes_ted_validate_char('F', '*') == 1);

    /* 4. Overlapping Window ORECT Subtracter (WF_FIRSTXYWH / WF_NEXTXYWH) */
    assert(dri_aes_wind_create(&aes, ap1, 0x0001u, &desk_r, &w1) == DRI_AES_OK);
    assert(dri_aes_wind_create(&aes, ap2, 0x0001u, &desk_r, &w2) == DRI_AES_OK);
    assert(dri_aes_wind_open(&aes, w1, &win1_r) == DRI_AES_OK);
    assert(dri_aes_wind_open(&aes, w2, &win2_r) == DRI_AES_OK);
    assert(dri_aes_wind_first_xywh(&aes, w1, &box) == DRI_AES_OK);
    while (box.g_w > 0 && box.g_h > 0) {
        dri_grect_t check_overlap = box;
        /* Every returned visible ORECT must be 100% disjoint from top window win2_r */
        assert(dri_rc_intersect(&win2_r, &check_overlap) == 0);
        visible_area += (int32_t)box.g_w * (int32_t)box.g_h;
        visible_pieces++;
        assert(dri_aes_wind_next_xywh(&aes, w1, &box) == DRI_AES_OK);
    }
    assert(visible_pieces == 4); /* exact 4 bands around interior hole */
    /* Area of win1 work (196x180 = 35280) minus win2 (80x80 = 6400) == 28880 */
    assert(visible_area == (196 * 180 - 80 * 80));

    /* 5. Balanced wind_update + crash-safe dri_aes_abort_app() orphan lock recovery */
    assert(dri_aes_wind_update(&aes, ap2, DRI_BEG_UPDATE) == DRI_AES_OK);
    assert(dri_aes_wind_update(&aes, ap1, DRI_BEG_UPDATE) == DRI_AES_ERR_LOCKED);
    assert(dri_aes_abort_app(&aes, ap2) == DRI_AES_OK);
    assert(aes.orphaned_locks_recovered == 1u);
    assert(dri_aes_wind_update(&aes, ap1, DRI_BEG_UPDATE) == DRI_AES_OK);
    assert(dri_aes_wind_update(&aes, ap1, DRI_END_UPDATE) == DRI_AES_OK);

    /* 6. Unified 6-flag evnt_multi + 6-byte deterministic appl_trecord / appl_tplay */
    dri_aes_trecord_start(&aes);
    dri_aes_inject_mouse(&aes, 50, 50, 1u);
    assert(dri_aes_inject_key(&aes, 0x1C0Du, 0u) == DRI_AES_OK);
    dri_aes_advance_clock(&aes, 125u);
    dri_aes_trecord_stop(&aes);
    assert(aes.tape_count == 4u);
    {
        dri_evnt_req_t req;
        dri_evnt_out_t out;
        memset(&req, 0, sizeof(req));
        req.flags   = DRI_MU_KEYBD | DRI_MU_BUTTON | DRI_MU_M1 | DRI_MU_M2 | DRI_MU_TIMER;
        req.bclicks = 1u; req.bmask = 1u; req.bstate = 1u;
        req.m1_exit = 0u; req.m1_rect = (dri_grect_t){40, 40, 30, 30}; /* inside */
        req.m2_exit = 1u; req.m2_rect = (dri_grect_t){0, 0, 10, 10};   /* outside */
        req.timer_ms = 0u; /* cooperative yield */
        assert(dri_aes_evnt_multi(&aes, ap1, &req, &out) == DRI_AES_OK);
        assert((out.which & DRI_MU_KEYBD) != 0u && out.kreturn == 0x1C0Du);
        assert((out.which & DRI_MU_BUTTON) != 0u);
        assert((out.which & DRI_MU_M1) != 0u);
        assert((out.which & DRI_MU_M2) != 0u);
        assert((out.which & DRI_MU_TIMER) != 0u && aes.yield_count == 1u);
    }
    /* Replay deterministic 6-byte tape from clean input state */
    aes.mouse_x = 0; aes.mouse_y = 0; aes.mouse_btn = 0u; aes.now_ms = 0u;
    while (dri_aes_tplay_step(&aes) == DRI_AES_OK) { /* replay all */ }
    assert(aes.mouse_x == 50 && aes.mouse_y == 50 && aes.mouse_btn == 1u && aes.now_ms == 125u);

    /* 7. Bounded declarative form_alert parser */
    {
        dri_form_alert_t al;
        assert(dri_aes_parse_form_alert(1, "[1][Advisory Research Gate|No Clinical Action][OK|Cancel]", &al) == DRI_AES_OK);
        assert(al.icon_id == 1u && al.line_count == 2u && al.button_count == 2u);
        assert(strcmp(al.lines[0], "Advisory Research Gate") == 0);
        assert(strcmp(al.buttons[1], "Cancel") == 0);
        /* Reject > 3 buttons (Miller bound) */
        assert(dri_aes_parse_form_alert(1, "[3][Overflow][A|B|C|D]", &al) == DRI_AES_ERR_INVAL);
    }

    /* 8. Wave 2 C99 vector rasterizers: Cohen-Sutherland v_pline & scanline v_fillarea */
    {
        dri_grect_t clp = {8, 8, 48, 48};
        const int16_t tri[6] = {16, 12, 52, 48, 12, 48};
        memset(g_fb32, 0, sizeof(g_fb32));
        assert(dri_vdi_vs_clip(&vdi, vwk, 1, &clp) == DRI_VDI_OK);
        assert(dri_vdi_vsf_color(&vdi, vwk, 0xFF3B82F6u) == DRI_VDI_OK);
        assert(dri_vdi_v_fillarea(&vdi, vwk, tri, 3u) == DRI_VDI_OK);
        assert(g_fb32[36 * 64 + 24] == 0xFF3B82F6u); /* interior filled */
        assert(g_fb32[4 * 64 + 4] == 0u);            /* outside clip untouched */

        assert(dri_vdi_vsl_color(&vdi, vwk, 0xFFEC4899u) == DRI_VDI_OK);
        assert(dri_vdi_v_pline(&vdi, vwk, -20, 20, 90, 20) == DRI_VDI_OK);
        assert(g_fb32[20 * 64 + 8] == 0xFFEC4899u);
        assert(g_fb32[20 * 64 + 55] == 0xFFEC4899u);
        assert(g_fb32[20 * 64 + 7] == 0u);
        assert(g_fb32[20 * 64 + 56] == 0u);
        assert(dri_vdi_v_pline(&vdi, vwk, -10, -10, 70, 70) == DRI_VDI_OK);
        assert(g_fb32[16 * 64 + 16] == 0xFFEC4899u);
        assert(g_fb32[2 * 64 + 2] == 0u);
        assert(dri_vdi_vs_clip(&vdi, vwk, 0, NULL) == DRI_VDI_OK);
    }

    /* 9. Interactive AES Window Manager extensions (move, full, sliders, z-order, hit-test, IPC) */
    {
        int16_t w3 = 0;
        dri_grect_t w3_full = {0, 24, 640, 456};
        dri_grect_t w3_init = {40, 40, 320, 220};
        dri_grect_t w3_moved = {90, 60, 340, 240};
        dri_grect_t got = {0, 0, 0, 0};
        int16_t z_handles[DRI_AES_MAX_WINS];
        uint16_t z_cnt = 0u;
        char tbuf[40], ibuf[64];
        int16_t is_open = 0, zv = 0;
        uint16_t knd = 0u, hs = 0u, vs = 0u, hsz = 0u, vsz = 0u;
        int16_t msg[8];

        assert(dri_aes_ctx_size() == sizeof(dri_aes_ctx_t));
        assert(dri_aes_set_desktop(&aes, 0, 24, 640, 456) == DRI_AES_OK);
        assert(dri_aes_wind_create(&aes, ap1, DRI_WK_ALL, &w3_full, &w3) == DRI_AES_OK);
        assert(dri_aes_wind_set_title(&aes, w3, "PRESENTATION TEAM 2.0") == DRI_AES_OK);
        assert(dri_aes_wind_set_info(&aes, w3, "Slide 1/6 | VDI 3.1") == DRI_AES_OK);
        assert(dri_aes_wind_open(&aes, w3, &w3_init) == DRI_AES_OK);
        assert(dri_aes_wind_get_top(&aes) == w3);
        assert(dri_aes_wind_find(&aes, 50, 50) == w3);
        /* Hit-test closer, fuller, title, info, sizer, work */
        assert(dri_aes_wind_hit_test(&aes, w3, 45, 45) == DRI_WHIT_CLOSER);
        assert(dri_aes_wind_hit_test(&aes, w3, 355, 45) == DRI_WHIT_FULLER);
        assert(dri_aes_wind_hit_test(&aes, w3, 180, 48) == DRI_WHIT_TITLE);
        assert(dri_aes_wind_hit_test(&aes, w3, 180, 62) == DRI_WHIT_INFO);
        assert(dri_aes_wind_hit_test(&aes, w3, 355, 255) == DRI_WHIT_SIZER);
        assert(dri_aes_wind_hit_test(&aes, w3, 180, 120) == DRI_WHIT_WORK);
        /* Move + resize + full toggle */
        assert(dri_aes_wind_set_curr(&aes, w3, &w3_moved) == DRI_AES_OK);
        assert(dri_aes_wind_get_rect(&aes, w3, DRI_WF_CURRXYWH, &got) == DRI_AES_OK);
        assert(got.g_x == 90 && got.g_y == 60 && got.g_w == 340 && got.g_h == 240);
        assert(dri_aes_wind_full(&aes, w3) == DRI_AES_OK);
        assert(dri_aes_wind_get_rect(&aes, w3, DRI_WF_CURRXYWH, &got) == DRI_AES_OK);
        assert(got.g_x == 0 && got.g_y == 24 && got.g_w == 640 && got.g_h == 456);
        assert(dri_aes_wind_full(&aes, w3) == DRI_AES_OK);
        assert(dri_aes_wind_get_rect(&aes, w3, DRI_WF_CURRXYWH, &got) == DRI_AES_OK);
        assert(got.g_x == 90 && got.g_y == 60);
        /* Sliders + meta + Z-order + posted WM_MOVED message */
        assert(dri_aes_wind_set_slider(&aes, w3, 1, 400u, 250u) == DRI_AES_OK);
        assert(dri_aes_wind_get_meta(&aes, w3, &is_open, &zv, &knd, &hs, &vs, &hsz, &vsz, tbuf, sizeof(tbuf), ibuf, sizeof(ibuf)) == DRI_AES_OK);
        assert(is_open == 1 && vs == 400u && vsz == 250u && strcmp(tbuf, "PRESENTATION TEAM 2.0") == 0);
        assert(dri_aes_wind_z_order(&aes, z_handles, DRI_AES_MAX_WINS, &z_cnt) == DRI_AES_OK && z_cnt >= 1u);
        assert(z_handles[z_cnt - 1u] == w3);
        assert(dri_aes_wind_post_msg(&aes, w3, DRI_WM_MOVED, 90, 60, 340, 240) == DRI_AES_OK);
        assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_MOVED && msg[3] == w3);
    }
}

typedef struct {
    int16_t visited[32];
    uint16_t count;
    int16_t prune_obj;
} map_test_acc_t;

static int32_t map_visit_cb(const dri_aes_ctx_t *ctx, int16_t obj, int16_t abs_x, int16_t abs_y,
                            int16_t depth, void *userdata) {
    map_test_acc_t *acc = (map_test_acc_t *)userdata;
    (void)ctx; (void)abs_x; (void)abs_y; (void)depth;
    if (acc->count < 32u) acc->visited[acc->count++] = obj;
    if (obj == acc->prune_obj) return 0; /* prune children (rsrctree.5) */
    return 1;
}

static void test_aes4_magic_oren_xbra_and_cookies(void) {
    dri_aes_ctx_t aes;
    dri_vdi_ctx_t vdi32, vdi1;
    int32_t vwk32 = 0, vwk1 = 0;
    uint8_t fb1[64 * 8]; /* 64x64 1-bit SM124 framebuffer */
    int16_t ap1 = 0, ap2 = 0, ap_da = 0;

    /* 0. Tier 0 Live Bug Fixes + ABI Struct Sizes */
    assert(sizeof(dri_gem_obj_t) == 24u);
    assert(sizeof(dri_xbra_hdr12_t) == 12u);
    assert(DRI_AC_OPEN == 40 && DRI_AC_CLOSE == 41);
    assert(GEM_AC_OPEN == 40u && GEM_AC_CLOSE == 41u);
    assert(GEM_MSG_NODE_FOCUS == 0x5801u && GEM_MSG_APERTURE_SET == 0x5802u);
    assert(GEM_MSG_TAINT_ALERT == 0x5803u && GEM_MSG_POLICY_EVOLVE == 0x5804u);
    assert(GEM_VA_PROTOSTATUS == 0x4701u && GEM_AV_STATUS == 0x4704u);

    assert(dri_aes_init(&aes, 640, 480, 8, 16) == DRI_AES_OK);
    assert(dri_aes_appl_init(&aes, "GEM_DESK", &ap1) == DRI_AES_OK);
    assert(dri_aes_appl_init(&aes, "APP_TWO", &ap2) == DRI_AES_OK);
    assert(dri_aes_appl_init(&aes, "DESK_ACC", &ap_da) == DRI_AES_OK);

    /* 1. Tim Oren O(1)-stack iterative map_tree with prune-on-zero */
    {
        int16_t r = -1, p1 = -1, c1 = -1, c2 = -1, p2 = -1, c3 = -1;
        map_test_acc_t acc;
        assert(dri_aes_obj_alloc(&aes, DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 0, 0, 200, 200, &r) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 10, 10, 80, 80, &p1) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_NORMAL, 0u, 5, 5, 30, 20, &c1) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_NORMAL, 0u, 5, 30, 30, 20, &c2) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 100, 10, 80, 80, &p2) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON | 0x0700u, DRI_OF_SELECTABLE | DRI_OF_INDIRECT, DRI_OS_NORMAL, 2u, 4, 4, 40, 20, &c3) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, r, p1) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, p1, c1) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, p1, c2) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, r, p2) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, p2, c3) == DRI_AES_OK);

        /* Full O(1)-stack walk visits all 6 nodes in pre-order */
        memset(&acc, 0, sizeof(acc));
        acc.prune_obj = DRI_AES_NIL;
        assert(dri_aes_map_tree_const(&aes, r, DRI_AES_NIL, 8, map_visit_cb, &acc) == DRI_AES_OK);
        assert(acc.count == 6u);
        assert(acc.visited[0] == r && acc.visited[1] == p1 && acc.visited[2] == c1 &&
               acc.visited[3] == c2 && acc.visited[4] == p2 && acc.visited[5] == c3);

        /* Prune p1 -> skips c1 & c2 while still visiting p2 & c3! */
        memset(&acc, 0, sizeof(acc));
        acc.prune_obj = p1;
        assert(dri_aes_map_tree_const(&aes, r, DRI_AES_NIL, 8, map_visit_cb, &acc) == DRI_AES_OK);
        assert(acc.count == 4u);
        assert(acc.visited[0] == r && acc.visited[1] == p1 && acc.visited[2] == p2 && acc.visited[3] == c3);

        /* High-byte extended object type & OF_INDIRECT resolution */
        assert(dri_aes_objc_extype(&aes, c3) == 7u);
        assert(dri_aes_objc_basetype(&aes, c3) == DRI_G_BUTTON);
        assert(dri_aes_set_indirect_spec(&aes, 2u, 0xCAFEBABEu, (uintptr_t)0x1234u) == DRI_AES_OK);
        {
            uint32_t resolved = 0u;
            uintptr_t aux = 0u;
            assert(dri_aes_resolve_indirect(&aes, c3, &resolved, &aux) == DRI_AES_OK);
            assert(resolved == 0xCAFEBABEu && aux == (uintptr_t)0x1234u);
        }
    }

    /* 2. TEDINFO te_ptmplt formatting ('_' slots + '@' blank sentinel) + objc_edit */
    {
        int16_t ed_obj = -1, cursor = 0;
        char fmt[64];
        assert(dri_aes_ted_register(&aes, 0u, "@", "Date: __/__/____", "99999999") == DRI_AES_OK);
        assert(dri_aes_ted_format_template(&aes.teds[0], fmt, sizeof(fmt)) > 0);
        assert(strcmp(fmt, "Date: __/__/____") == 0); /* '@' treated as blank */

        assert(dri_aes_obj_alloc(&aes, DRI_G_FTEXT, DRI_OF_EDITABLE, DRI_OS_NORMAL, 0u, 10, 10, 120, 20, &ed_obj) == DRI_AES_OK);
        assert(dri_aes_objc_edit(&aes, ed_obj, 0u, &cursor, DRI_ED_INIT) == DRI_AES_OK && cursor == 0);
        assert(dri_aes_objc_edit(&aes, ed_obj, (uint16_t)'A', &cursor, DRI_ED_CHAR) == DRI_AES_ERR_INVAL); /* '9' mask rejects alpha */
        assert(dri_aes_objc_edit(&aes, ed_obj, (uint16_t)'1', &cursor, DRI_ED_CHAR) == DRI_AES_OK);
        assert(dri_aes_objc_edit(&aes, ed_obj, (uint16_t)'2', &cursor, DRI_ED_CHAR) == DRI_AES_OK);
        assert(dri_aes_objc_edit(&aes, ed_obj, (uint16_t)'3', &cursor, DRI_ED_CHAR) == DRI_AES_OK);
        assert(dri_aes_objc_edit(&aes, ed_obj, (uint16_t)'0', &cursor, DRI_ED_CHAR) == DRI_AES_OK);
        assert(cursor == 4);
        assert(dri_aes_ted_format_template(&aes.teds[0], fmt, sizeof(fmt)) > 0);
        assert(strcmp(fmt, "Date: 12/30/____") == 0);
        assert(dri_aes_objc_edit(&aes, ed_obj, 0x0E08u, &cursor, DRI_ED_CHAR) == DRI_AES_OK && cursor == 3); /* BS */
        assert(dri_aes_objc_edit(&aes, ed_obj, 0x011Bu, &cursor, DRI_ED_CHAR) == DRI_AES_OK && cursor == 0); /* ESC */
    }

    /* 3. Non-blocking try-lock wind_update (257 / 259) + graf_mouse ownership */
    assert(dri_aes_wind_update(&aes, ap1, DRI_BEG_UPDATE_TRY) == 1);
    assert(dri_aes_wind_update(&aes, ap2, DRI_BEG_UPDATE_TRY) == 0); /* contention returns 0 immediately! */
    assert(dri_aes_wind_update(&aes, ap1, DRI_END_UPDATE) == DRI_AES_OK);
    assert(dri_aes_wind_update(&aes, ap2, DRI_BEG_MCTRL_TRY) == 1);
    assert(dri_aes_wind_update(&aes, ap1, DRI_BEG_MCTRL_TRY) == 0);
    assert(dri_aes_wind_update(&aes, ap2, DRI_END_MCTRL) == DRI_AES_OK);

    assert(dri_aes_graf_mouse(&aes, ap1, DRI_MOUSE_HOURGLASS, NULL) == DRI_AES_OK);
    assert(dri_aes_graf_mouse(&aes, ap1, DRI_M_SAVE, NULL) == DRI_AES_OK);
    assert(dri_aes_graf_mouse(&aes, ap1, DRI_MOUSE_THIN_CROSS, NULL) == DRI_AES_OK);
    assert(dri_aes_graf_mouse(&aes, ap2, DRI_MOUSE_ARROW, NULL) == DRI_AES_ERR_LOCKED); /* owned by ap1 */
    assert(dri_aes_graf_mouse(&aes, ap1, DRI_M_LAST, NULL) == DRI_AES_OK && aes.mouse_form == DRI_MOUSE_HOURGLASS);
    assert(dri_aes_graf_mouse(&aes, ap1, DRI_MOUSE_POINT_HAND, NULL) == DRI_AES_OK);
    assert(dri_aes_graf_mouse(&aes, ap1, DRI_M_RESTORE, NULL) == DRI_AES_OK && aes.mouse_form == DRI_MOUSE_HOURGLASS);
    assert(dri_aes_graf_mouse(&aes, ap2, DRI_MOUSE_ARROW | DRI_M_FORCE, NULL) == DRI_AES_OK && aes.mouse_owner_ap_id == ap2);

    /* 4. AES 4.0 / MagiC Windows: WF_NEWDESK/SCREEN/COLOR/OWNER/BEVENT/BOTTOM/ICONIFY/TOOLBAR/SHADE + Smart Redraw */
    {
        int16_t wa = 0, wb = 0, hit_w = 0, topped = 0, owner = 0, is_op = 0, above = 0, below = 0, nd = -1;
        uint16_t col = 0u, strip_cnt = 0u;
        uintptr_t saddr = 0u;
        uint32_t slen = 0u;
        dri_grect_t desk_r = {0, 0, 640, 480};
        dri_grect_t ra = {20, 20, 220, 160};
        dri_grect_t rb = {120, 60, 220, 160};
        dri_grect_t strips[2];
        int16_t msg[8];

        assert(dri_aes_wind_set_newdesk(&aes, 0) == DRI_AES_OK);
        assert(dri_aes_wind_get_newdesk(&aes, &nd) == DRI_AES_OK && nd == 0);
        assert(dri_aes_wind_set_screen_buf(&aes, (uintptr_t)0xA000u, 8192u) == DRI_AES_OK);
        assert(dri_aes_wind_get_screen_buf(&aes, &saddr, &slen) == DRI_AES_OK && saddr == (uintptr_t)0xA000u && slen == 8192u);
        assert(dri_aes_wind_set_color(&aes, 0, 2u, 7u) == DRI_AES_OK); /* WF_DCOLOR */
        assert(dri_aes_wind_get_color(&aes, 0, 2u, &col) == DRI_AES_OK && col == 7u);

        assert(dri_aes_wind_create(&aes, ap1, DRI_WK_ALL | DRI_WK_SMALLER, &desk_r, &wa) == DRI_AES_OK);
        assert(dri_aes_wind_create(&aes, ap2, DRI_WK_ALL, &desk_r, &wb) == DRI_AES_OK);
        assert(dri_aes_wind_open(&aes, wa, &ra) == DRI_AES_OK);
        assert(dri_aes_wind_open(&aes, wb, &rb) == DRI_AES_OK);
        assert(dri_aes_wind_set_color(&aes, wa, 1u, 11u) == DRI_AES_OK); /* WF_COLOR */
        assert(dri_aes_wind_get_color(&aes, wa, 1u, &col) == DRI_AES_OK && col == 11u);
        assert(dri_aes_wind_get_owner(&aes, wa, &owner, &is_op, &above, &below) == DRI_AES_OK);
        assert(owner == ap1 && is_op == 1 && above == wb && below == DRI_AES_NIL);

        /* WF_BEVENT click-through on background window wa: does NOT top! */
        assert(dri_aes_wind_set_bevent(&aes, wa, 1u) == DRI_AES_OK);
        assert(dri_aes_wind_click(&aes, 40, 40, &hit_w, &topped) == DRI_AES_OK);
        assert(hit_w == wa && topped == 0 && dri_aes_wind_get_top(&aes) == wb);
        /* Disable WF_BEVENT -> clicking wa tops it and posts WM_UNTOPPED(30) to wb & WM_ONTOP(31) to wa */
        assert(dri_aes_wind_set_bevent(&aes, wa, 0u) == DRI_AES_OK);
        assert(dri_aes_wind_click(&aes, 40, 40, &hit_w, &topped) == DRI_AES_OK);
        assert(hit_w == wa && topped == 1 && dri_aes_wind_get_top(&aes) == wa);
        assert(dri_aes_appl_read(&aes, ap2, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_UNTOPPED);
        assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_ONTOP);

        /* WF_BOTTOM -> posts WM_BOTTOMED(33) and raises wb */
        assert(dri_aes_wind_bottom(&aes, wa) == DRI_AES_OK);
        assert(dri_aes_wind_get_top(&aes) == wb);
        assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_BOTTOMED);
        assert(dri_aes_appl_read(&aes, ap2, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_ONTOP);

        /* WF_TOOLBAR reduces work rect & dispatches WM_TOOLBAR(37) */
        {
            dri_grect_t work_before, work_after;
            assert(dri_aes_wind_get_rect(&aes, wa, DRI_WF_WORKXYWH, &work_before) == DRI_AES_OK);
            assert(dri_aes_wind_set_toolbar(&aes, wa, 0, 24) == DRI_AES_OK);
            assert(dri_aes_wind_get_rect(&aes, wa, DRI_WF_WORKXYWH, &work_after) == DRI_AES_OK);
            assert(work_after.g_y == work_before.g_y + 24 && work_after.g_h == work_before.g_h - 24);
            assert(dri_aes_wind_click_toolbar(&aes, wa, 2) == DRI_AES_OK);
            assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_TOOLBAR && msg[4] == 2);
        }

        /* WF_ICONIFY / UNICONIFY / ALLICONIFY & WF_SHADE / UNSHADE */
        assert(dri_aes_wind_iconify(&aes, wa, NULL) == DRI_AES_OK && aes.wins[wa - 1].iconified == 1u);
        assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_ICONIFY);
        assert(dri_aes_wind_uniconify(&aes, wa, NULL) == DRI_AES_OK && aes.wins[wa - 1].iconified == 0u);
        assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_UNICONIFY);
        assert(dri_aes_wind_alliconify(&aes, ap1, NULL) == DRI_AES_OK);
        assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_ALLICONIFY);
        assert(dri_aes_wind_uniconify(&aes, wa, NULL) == DRI_AES_OK);
        assert(dri_aes_appl_read(&aes, ap1, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_UNICONIFY);

        assert(dri_aes_wind_shade(&aes, wb, 1) == DRI_AES_OK && aes.wins[wb - 1].shaded == 1u);
        assert(dri_aes_appl_read(&aes, ap2, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_SHADED);
        assert(dri_aes_wind_shade(&aes, wb, 0) == DRI_AES_OK && aes.wins[wb - 1].shaded == 0u);
        assert(dri_aes_appl_read(&aes, ap2, 16u, msg) == DRI_AES_OK && msg[0] == DRI_WM_UNSHADED);

        /* MagiC Smart Redraw: enlarge 100x80 -> 140x110 yields 2 exact disjoint L-strips */
        {
            dri_grect_t old_w = {10, 20, 100, 80};
            dri_grect_t new_w = {10, 20, 140, 110};
            dri_grect_t ov;
            int32_t area_delta;
            assert(dri_aes_smart_redraw_rects(&old_w, &new_w, strips, &strip_cnt) == DRI_AES_OK);
            assert(strip_cnt == 2u);
            ov = strips[0];
            assert(dri_rc_intersect(&strips[1], &ov) == 0); /* 100% disjoint! */
            area_delta = (int32_t)strips[0].g_w * strips[0].g_h + (int32_t)strips[1].g_w * strips[1].g_h;
            assert(area_delta == (140 * 110 - 100 * 80));
        }
    }

    /* 5. Modeless form_keybd / form_button, Menus (MN_SET), DA lifecycle (AC_OPEN/AC_CLOSE), evnt_dclick, 0x0100 OR */
    {
        int16_t droot = -1, ed1 = -1, ed2 = -1, rb1 = -1, rb2 = -1, okb = -1;
        int16_t next_o = 0, menu_id = -1, da_win = 0, sel_obj = -1;
        uint16_t out_k = 0u;
        dri_mn_set_t mns;
        dri_menu_sub_t sub;
        int16_t msg[8];
        dri_grect_t dr = {10, 10, 180, 100};

        assert(dri_aes_obj_reset(&aes) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 0, 0, 200, 120, &droot) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_FTEXT, DRI_OF_EDITABLE, DRI_OS_NORMAL, 0u, 10, 10, 80, 20, &ed1) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_FTEXT, DRI_OF_EDITABLE, DRI_OS_NORMAL, 0u, 10, 36, 80, 20, &ed2) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON, DRI_OF_SELECTABLE | DRI_OF_RBUTTON, DRI_OS_SELECTED, 0u, 10, 64, 50, 20, &rb1) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON, DRI_OF_SELECTABLE | DRI_OF_RBUTTON, DRI_OS_NORMAL, 0u, 70, 64, 50, 20, &rb2) == DRI_AES_OK);
        assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON, DRI_OF_SELECTABLE | DRI_OF_DEFAULT | DRI_OF_EXIT, DRI_OS_NORMAL, 0u, 130, 64, 50, 20, &okb) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, droot, ed1) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, droot, ed2) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, droot, rb1) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, droot, rb2) == DRI_AES_OK);
        assert(dri_aes_objc_add(&aes, droot, okb) == DRI_AES_OK);

        /* Tab switches ed1 -> ed2; Return exits with okb */
        assert(dri_aes_form_keybd(&aes, ed1, 0x0F09u, &next_o, &out_k) == 1 && next_o == ed2 && out_k == 0u);
        assert(dri_aes_form_button(&aes, rb2, 1, &next_o) == 1);
        assert((aes.objs[rb1].ob_state & DRI_OS_SELECTED) == 0u && (aes.objs[rb2].ob_state & DRI_OS_SELECTED) != 0u);
        assert(dri_aes_form_keybd(&aes, ed2, 0x1C0Du, &next_o, &out_k) == 0 && next_o == okb);

        /* Hierarchical menus & MN_SET defaults (200ms display / 10000ms drag) */
        assert(dri_aes_menu_settings(&aes, 0, &mns) == DRI_AES_OK);
        assert(mns.display_ms == 200 && mns.drag_ms == 10000);
        assert(dri_aes_menu_attach(&aes, DRI_ME_ATTACH, rb1, droot, okb, 1u, &sub) == DRI_AES_OK);
        assert(dri_aes_menu_attach(&aes, DRI_ME_INQUIRE, rb1, 0, 0, 0u, &sub) == DRI_AES_OK && sub.sub_root == droot);
        assert(dri_aes_menu_popup(&aes, droot, 50, 50, okb, &sel_obj) == DRI_AES_OK && sel_obj == okb);
        assert(dri_aes_menu_attach(&aes, DRI_ME_REMOVE, rb1, 0, 0, 0u, NULL) == DRI_AES_OK);

        /* Desk Accessory lifecycle + AC_CLOSE handle teardown */
        assert(dri_aes_menu_register(&aes, ap_da, "  Zoe Monitor", &menu_id) == DRI_AES_OK && menu_id == 0);
        assert(dri_aes_ac_open(&aes, menu_id) == DRI_AES_OK);
        assert(dri_aes_appl_read(&aes, ap_da, 16u, msg) == DRI_AES_OK && msg[0] == DRI_AC_OPEN && msg[4] == menu_id);
        assert(dri_aes_wind_create(&aes, ap_da, DRI_WK_NAME, &dr, &da_win) == DRI_AES_OK);
        assert(dri_aes_wind_open(&aes, da_win, &dr) == DRI_AES_OK);
        assert(dri_aes_ac_close(&aes, menu_id) == DRI_AES_OK);
        assert(aes.wins[da_win - 1].allocated == 0u); /* DA window cleanly torn down on AC_CLOSE! */
        assert(dri_aes_appl_read(&aes, ap_da, 16u, msg) == DRI_AES_OK && msg[0] == DRI_AC_CLOSE && msg[3] == menu_id);

        /* evnt_dclick & 0x0100 negated multi-button OR matching */
        assert(dri_aes_evnt_dclick(&aes, 0, 0) == 2);
        assert(dri_aes_evnt_dclick(&aes, 4, 1) == 4);
        {
            dri_evnt_req_t req;
            dri_evnt_out_t out;
            memset(&req, 0, sizeof(req));
            req.flags   = DRI_MU_BUTTON;
            req.bclicks = DRI_EVNT_BCLICK_NEGATE | 1u;
            req.bmask   = 3u;
            req.bstate  = 0u; /* fire on left OR right button != 0 */
            dri_aes_inject_mouse(&aes, 20, 20, 2u); /* right button pressed */
            assert(dri_aes_evnt_multi(&aes, ap1, &req, &out) == DRI_AES_OK);
            assert((out.which & DRI_MU_BUTTON) != 0u);
        }
    }

    /* 6. G_CICON (33) ARGB32 -> SM124 1-bit resolution fallback + xgrf_stepcalc / xgrf_2box */
    {
        uint32_t argb_px[16 * 16];
        uint16_t mono_px[16];
        dri_cicon_t ci;
        dri_grect_t r = {4, 4, 16, 16};
        uint8_t used = 0u;
        int16_t cx = 0, cy = 0, cnt = 0, xs = 0, ys = 0;
        dri_grect_t frames[32];
        uint16_t nf = 0u;
        uint32_t k;
        for (k = 0u; k < 256u; ++k) argb_px[k] = 0xFF3B82F6u;
        for (k = 0u; k < 16u; ++k) mono_px[k] = 0xFFFFu;

        memset(g_fb32, 0, sizeof(g_fb32));
        memset(fb1, 0, sizeof(fb1));
        assert(dri_vdi_init(&vdi32, g_fb32, 64u, 64u, 32u) == DRI_VDI_OK);
        assert(dri_vdi_opnvwk(&vdi32, &vwk32) == DRI_VDI_OK);
        assert(dri_vdi_init(&vdi1, fb1, 64u, 64u, 1u) == DRI_VDI_OK);
        assert(dri_vdi_opnvwk(&vdi1, &vwk1) == DRI_VDI_OK);

        memset(&ci, 0, sizeof(ci));
        ci.num_planes  = 32u;
        ci.w           = 16u;
        ci.h           = 16u;
        ci.argb32_data = argb_px;
        ci.mono_data   = mono_px;
        ci.fg_color    = 1u;
        ci.bg_color    = 0u;
        assert(dri_aes_register_cicon(&aes, 0u, &ci) == DRI_AES_OK);
        assert(dri_aes_draw_cicon(&aes, &vdi32, vwk32, 0u, &r, &used) == DRI_AES_OK && used == 32u);
        assert(g_fb32[6 * 64 + 6] == 0xFF3B82F6u);
        assert(dri_aes_draw_cicon(&aes, &vdi1, vwk1, 0u, &r, &used) == DRI_AES_OK && used == 1u);

        assert(dri_aes_xgrf_stepcalc(16, 16, 100, 100, 200, 120, &cx, &cy, &cnt, &xs, &ys) == DRI_AES_OK);
        assert(cx == 200 && cy == 160 && cnt >= 2);
        assert(dri_aes_xgrf_2box(cx, cy, 16, 16, 0, cnt, xs, ys, 1, frames, 32u, &nf) == DRI_AES_OK);
        assert(nf == (uint16_t)(cnt * 2));
    }

    /* 7. XBRA 12-byte hook chain + System Cookie Jar + appl_getinfo + appl_search + rsrc_rcfix + appl_read(-1) */
    {
        uint32_t ids[8];
        uint16_t cnt = 0u;
        uint32_t cval = 0u;
        int16_t o1 = 0, o2 = 0, o3 = 0, o4 = 0, atype = 0, aid = 0;
        char aname[9];
        int found_apps = 0;
        dri_gem_obj_t raw_rsh[2] = {
            {DRI_AES_NIL, 1, 1, DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 0, 0, 20, 10},
            {0, DRI_AES_NIL, DRI_AES_NIL, DRI_G_BUTTON, DRI_OF_LASTOB, DRI_OS_NORMAL, 0u, 0x0201, 0x0002, 10, 2}
        };
        int16_t pkt[8] = {DRI_WM_REDRAW, 0, 0, 1, 0, 0, 100, 80};
        int16_t peeked[8], read_nowait[8];

        assert(dri_xbra_install(&aes, 0u, DRI_COOKIE_TAG('H','K','0','1'), (uintptr_t)0x1001u) == DRI_AES_OK);
        assert(dri_xbra_install(&aes, 0u, DRI_COOKIE_TAG('H','K','0','2'), (uintptr_t)0x1002u) == DRI_AES_OK);
        assert(dri_xbra_install(&aes, 0u, DRI_COOKIE_TAG('H','K','0','3'), (uintptr_t)0x1003u) == DRI_AES_OK);
        assert(dri_xbra_install(&aes, 0u, DRI_COOKIE_TAG('H','K','0','2'), (uintptr_t)0x1009u) == DRI_AES_ERR_LOCKED);
        /* Unlink middle hook HK02 without breaking HK03 -> HK01 chain */
        assert(dri_xbra_unlink(&aes, 0u, DRI_COOKIE_TAG('H','K','0','2')) == DRI_AES_OK);
        assert(dri_xbra_walk(&aes, 0u, ids, 8u, &cnt) == DRI_AES_OK && cnt == 2u);
        assert(ids[0] == DRI_COOKIE_TAG('H','K','0','3') && ids[1] == DRI_COOKIE_TAG('H','K','0','1'));

        /* Cookie Jar defaults & custom cookie */
        assert(dri_cookie_get(&aes, DRI_COOKIE_TAG('M','a','g','X'), &cval) == DRI_AES_OK && cval == 0x0600u);
        assert(dri_cookie_set(&aes, DRI_COOKIE_TAG('Z','O','E','4'), 0xDEADBEEFu) == DRI_AES_OK);
        assert(dri_cookie_get(&aes, DRI_COOKIE_TAG('Z','O','E','4'), &cval) == DRI_AES_OK && cval == 0xDEADBEEFu);

        /* appl_getinfo (130) & appl_search (18) */
        assert(dri_aes_appl_getinfo(&aes, 6, &o1, &o2, &o3, &o4) == DRI_AES_OK && o1 == 1);
        assert(dri_aes_appl_getinfo(&aes, 11, &o1, &o2, &o3, &o4) == DRI_AES_OK && (o3 & 1) == 1);
        if (dri_aes_appl_search(&aes, DRI_APP_FIRST, aname, &atype, &aid) == DRI_AES_OK) {
            found_apps++;
            while (dri_aes_appl_search(&aes, DRI_APP_NEXT, aname, &atype, &aid) == DRI_AES_OK) {
                found_apps++;
            }
        }
        assert(found_apps == 3);

        /* rsrc_rcfix (115): converts packed 0x0201 -> 1*8 + 2 = 10px, 0x0002 -> 2*16 = 32px */
        assert(dri_aes_rsrc_rcfix(&aes, raw_rsh, 2u) == DRI_AES_OK);
        assert(aes.objs[1].ob_x == 10 && aes.objs[1].ob_y == 32 && aes.objs[1].ob_width == 80 && aes.objs[1].ob_height == 32);

        /* appl_read(DRI_APR_NOWAIT = -1) non-blocking peek & read */
        assert(dri_aes_set_current_app(&aes, ap1) == DRI_AES_OK);
        assert(dri_aes_appl_read(&aes, DRI_APR_NOWAIT, 16u, read_nowait) == DRI_AES_ERR_NOTFOUND);
        assert(dri_aes_appl_write(&aes, ap1, 16u, pkt) == DRI_AES_OK);
        assert(dri_aes_appl_peek(&aes, DRI_APR_NOWAIT, 16u, peeked) == DRI_AES_OK && peeked[0] == DRI_WM_REDRAW);
        assert(dri_aes_appl_read(&aes, DRI_APR_NOWAIT, 16u, read_nowait) == DRI_AES_OK && read_nowait[0] == DRI_WM_REDRAW);
        assert(dri_aes_appl_read(&aes, DRI_APR_NOWAIT, 16u, read_nowait) == DRI_AES_ERR_NOTFOUND);
    }
}

int main(void) {
    test_vdi_primitives_blits_and_metafile();
    test_aes_objects_orects_evnt_ipc_and_tape();
    test_aes4_magic_oren_xbra_and_cookies();
    printf("PASS: dri_gem_vdi + dri_gem_aes C99 freestanding verification (0 leaks, 0 UB)\n");
    return 0;
}
