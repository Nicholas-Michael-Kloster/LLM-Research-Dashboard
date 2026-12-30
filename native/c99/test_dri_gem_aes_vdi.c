/*
 * Standalone Zero-Heap Verification Suite for dri_gem_vdi.{h,c} & dri_gem_aes.{h,c}
 * Compiled with -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined
 */

#include "dri_gem_aes.h"
#include "dri_gem_vdi.h"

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

int main(void) {
    test_vdi_primitives_blits_and_metafile();
    test_aes_objects_orects_evnt_ipc_and_tape();
    printf("PASS: dri_gem_vdi + dri_gem_aes C99 freestanding verification (0 leaks, 0 UB)\n");
    return 0;
}
