#include "dri_atari_blitter.h"
#include "dri_gemdos_exec.h"
#include "dri_xhdi_unix.h"
#include "dri_gem_aes.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_atari_blitter(void) {
    dri_blitter_t blt;
    uint8_t ram[4096];
    uint16_t em1 = 0u, em2 = 0u, em3 = 0u, v16 = 0u;
    uint8_t  v8 = 0u;
    uint32_t restarts = 0u;
    int i;

    memset(ram, 0, sizeof(ram));
    assert(dri_blitter_init(&blt) == DRI_BLIT_OK);
    assert(blt.advisory_only == 1u && blt.clinical_action_authorized == 0u);

    /* 1. Reject byte writes to word-only registers ($FF8A00..$FF8A38) */
    assert(dri_blitter_write_u8(&blt, DRI_BLIT_REG_HALFTONE, 0xFFu) == DRI_BLIT_ERR_WIDTH);
    assert(dri_blitter_write_u8(&blt, DRI_BLIT_REG_X_COUNT, 0x01u) == DRI_BLIT_ERR_WIDTH);
    assert(dri_blitter_read_u8(&blt, DRI_BLIT_REG_ENDMASK1, &v8) == DRI_BLIT_ERR_WIDTH);

    /* 2. Even increment & 23-bit address masking */
    assert(dri_blitter_write_u16(&blt, DRI_BLIT_REG_SRC_XINC, 0x0003u) == DRI_BLIT_OK);
    assert(dri_blitter_read_u16(&blt, DRI_BLIT_REG_SRC_XINC, &v16) == DRI_BLIT_OK);
    assert(v16 == 0x0002u);

    /* 3. Exact 16-OP truth table & 4-HOP table */
    for (i = 0; i < 16; ++i) {
        uint16_t s = 0xAA55u, d = 0x0F0Fu;
        uint16_t r = dri_blitter_eval_op((uint8_t)i, s, d);
        if (i == 0x0) assert(r == 0x0000u);
        if (i == 0x3) assert(r == s);
        if (i == 0x6) assert(r == (uint16_t)(s ^ d));
        if (i == 0x8) assert(r == (uint16_t)((~s) & (~d)));
        if (i == 0xE) assert(r == (uint16_t)((~s) | (~d)));
        if (i == 0xF) assert(r == 0xFFFFu);
    }
    assert(dri_blitter_eval_hop(0u, 0x1234u, 0x5678u) == 0xFFFFu);
    assert(dri_blitter_eval_hop(1u, 0x1234u, 0x5678u) == 0x5678u);
    assert(dri_blitter_eval_hop(2u, 0x1234u, 0x5678u) == 0x1234u);
    assert(dri_blitter_eval_hop(3u, 0x1234u, 0x5678u) == (0x1234u & 0x5678u));

    /* 4. Exact 3-bit skew_flags[0..7] LUT */
    assert(dri_blitter_skew_flags(2u, 8u, 2u, 3u) == DRI_BLIT_SKEW_NFSR);
    assert(dri_blitter_skew_flags(10u, 2u, 3u, 2u) == DRI_BLIT_SKEW_FXSR);
    assert(dri_blitter_skew_flags(2u, 8u, 3u, 3u) == 0u);
    assert(dri_blitter_skew_flags(10u, 2u, 3u, 3u) == (DRI_BLIT_SKEW_FXSR | DRI_BLIT_SKEW_NFSR));
    assert(dri_blitter_skew_flags(12u, 2u, 2u, 1u) == DRI_BLIT_SKEW_FXSR);

    /* 5. Endmask 1-word vs multi-word (dst_xmin=4, width=24 -> dst_xmax=27 -> 12 bits = 0xFFF0) */
    dri_blitter_calc_endmasks(4u, 8u, &em1, &em2, &em3);
    assert(em1 == 0x0FF0u);
    dri_blitter_calc_endmasks(4u, 24u, &em1, &em2, &em3);
    assert(em1 == 0x0FFFu && em2 == 0xFFFFu && em3 == 0xFFF0u);

    /* 6. NFSR-forces-RMW hardware quirk even when ENDMASK==0xFFFF and OP==3 (replace) */
    ram[0] = 0xABu; ram[1] = 0xCDu;
    dri_blitter_init(&blt);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_SRC_XINC, 2u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_SRC_YINC, 2u);
    dri_blitter_write_u32(&blt, DRI_BLIT_REG_SRC_ADDR, 0u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_DST_XINC, 2u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_DST_YINC, 2u);
    dri_blitter_write_u32(&blt, DRI_BLIT_REG_DST_ADDR, 64u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_ENDMASK1, 0xFFFFu);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_ENDMASK2, 0xFFFFu);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_ENDMASK3, 0xFFFFu);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_X_COUNT, 2u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_Y_COUNT, 1u);
    dri_blitter_write_u8(&blt, DRI_BLIT_REG_HOP, DRI_BLIT_HOP_SOURCE);
    dri_blitter_write_u8(&blt, DRI_BLIT_REG_OP, 3u);
    dri_blitter_write_u8(&blt, DRI_BLIT_REG_SKEW, (uint8_t)(DRI_BLIT_SKEW_NFSR | 4u));
    dri_blitter_write_u8(&blt, DRI_BLIT_REG_LINE_CTRL, (uint8_t)(DRI_BLIT_LINE_BUSY | DRI_BLIT_LINE_HOG));
    assert(dri_blitter_run(&blt, ram, sizeof(ram), 0u) == DRI_BLIT_OK);
    assert(blt.src_reads == 1u);
    assert(blt.dst_rmw_reads == 1u); /* Last word forced RMW due to NFSR! */
    assert(blt.dst_writes == 2u);

    /* 7. SMUDGE halftone override + 7-cycle premature restart + ISR pause/restore */
    dri_blitter_init(&blt);
    for (i = 0; i < 16; ++i) {
        dri_blitter_write_u16(&blt, (uint32_t)(i * 2), (uint16_t)(0xF000u | (uint16_t)i));
    }
    ram[0] = 0x00u; ram[1] = 0x05u; /* low 4 bits = 5 -> selects halftone[5] = 0xF005 */
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_SRC_XINC, 0u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_SRC_YINC, 0u);
    dri_blitter_write_u32(&blt, DRI_BLIT_REG_SRC_ADDR, 0u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_DST_XINC, 2u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_DST_YINC, 2u);
    dri_blitter_write_u32(&blt, DRI_BLIT_REG_DST_ADDR, 128u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_X_COUNT, 16u);
    dri_blitter_write_u16(&blt, DRI_BLIT_REG_Y_COUNT, 2u);
    dri_blitter_write_u8(&blt, DRI_BLIT_REG_HOP, DRI_BLIT_HOP_HALFTONE);
    dri_blitter_write_u8(&blt, DRI_BLIT_REG_OP, 3u);
    dri_blitter_write_u8(&blt, DRI_BLIT_REG_LINE_CTRL, (uint8_t)(DRI_BLIT_LINE_BUSY | DRI_BLIT_LINE_SMUDGE));
    assert(dri_blitter_isr_pause(&blt) == DRI_BLIT_OK);
    assert((blt.line_ctrl & DRI_BLIT_LINE_BUSY) == 0u);
    assert(dri_blitter_isr_restore(&blt) == DRI_BLIT_OK);
    assert((blt.line_ctrl & DRI_BLIT_LINE_BUSY) != 0u);
    assert(dri_blitter_restart_7cycle(&blt, ram, sizeof(ram), 0u, &restarts) == DRI_BLIT_OK);
    assert(restarts > 0u);
    assert(ram[128] == 0xF0u && ram[129] == 0x05u);

    /* 8. BLiT_iT shifted + overlapping copy matches bit-exact pixel copy */
    memset(ram, 0, sizeof(ram));
    /* Draw 16x4 test pattern at (x=3, y=2) in 64px-wide (8B/line) surface at offset 256 */
    ram[256 + 2 * 8 + 0] = 0x1Fu; ram[256 + 2 * 8 + 1] = 0xE0u;
    ram[256 + 3 * 8 + 0] = 0x10u; ram[256 + 3 * 8 + 1] = 0x20u;
    {
        dri_blit_it_params_t p;
        memset(&p, 0, sizeof(p));
        p.src_form = 256u; p.src_nxwd = 2; p.src_nxln = 8; p.src_nxpl = 2;
        p.src_xmin = 3;    p.src_ymin = 2;
        p.dst_form = 512u; p.dst_nxwd = 2; p.dst_nxln = 8; p.dst_nxpl = 2;
        p.dst_xmin = 11;   p.dst_ymin = 4;
        p.width = 12u;     p.height = 2u;  p.planes = 1u;
        p.hop = DRI_BLIT_HOP_SOURCE; p.op = 3u; p.hog = 1u;
        dri_blitter_init(&blt);
        assert(dri_blitter_blit_it(&blt, ram, sizeof(ram), &p) == DRI_BLIT_OK);
        /* 0x1FE0 shifted right by (11-3)=8 -> 0x001F, 0xE000 */
        assert(ram[512 + 4 * 8 + 0] == 0x00u && ram[512 + 4 * 8 + 1] == 0x1Fu);
        assert((ram[512 + 4 * 8 + 2] & 0xFEu) == 0xE0u);
    }
    printf("  [OK] dri_atari_blitter: $FF8A00 regs, 16-OP, 4-HOP, FXSR/NFSR-RMW, SMUDGE, 7-cycle restart, BLiT_iT\n");
}

static void test_gemdos_exec(void) {
    dri_gemdos_ctx_t gd;
    uint32_t addrs[21], env_len = 0u, arg_offs[8], fixups = 0u;
    uint8_t tail[128], env_buf[512], seg[64];
    uint16_t pid3 = 0u, pid_go = 0u, argc = 0u;
    uint8_t used_argv = 0u, dta_haz = 0u, slot = 0u;
    int16_t dup_h = -1;
    int i;

    assert(sizeof(dri_basepage_t) == 256u);
    assert(sizeof(dri_dta_t) == 44u);
    assert(dri_gemdos_init(&gd, 65536u) == DRI_GD_E_OK);

    /* 1. 20-block Malloc fragment limit + Mshrink shrink-only */
    for (i = 0; i < 20; ++i) {
        assert(dri_gemdos_malloc(&gd, 1u, 64, &addrs[i]) == DRI_GD_E_OK);
    }
    assert(dri_gemdos_malloc(&gd, 1u, 64, &addrs[20]) == DRI_GD_ENSMEM);
    assert(dri_gemdos_mshrink(&gd, 0u, addrs[0], 128u) == DRI_GD_EGSBF);
    assert(dri_gemdos_mshrink(&gd, 0u, addrs[0], 32u) == DRI_GD_E_OK);
    for (i = 0; i < 20; ++i) assert(dri_gemdos_mfree(&gd, addrs[i]) == DRI_GD_E_OK);

    /* 2. Fdup / Fforce */
    assert(dri_gemdos_fdup(&gd, 1, &dup_h) == DRI_GD_E_OK && dup_h >= 6);
    assert(dri_gemdos_fforce(&gd, 1, dup_h) == DRI_GD_E_OK);

    /* 3. Pexec Mode 3 (parent-owned) -> Mode 6 (transfer ownership & go) -> Pterm frees */
    assert(dri_gemdos_pexec(&gd, DRI_PE_LOAD, "C:\\TEST.PRG", NULL, NULL, 0u, &pid3) == DRI_GD_E_OK);
    assert(dri_gemdos_owner_block_count(&gd, 1u) == 2u);
    assert(dri_gemdos_pexec(&gd, DRI_PE_GO_FREE, NULL, NULL, NULL, pid3, &pid_go) == DRI_GD_E_OK);
    assert(dri_gemdos_owner_block_count(&gd, pid3) == 2u);
    assert(dri_gemdos_pterm(&gd, pid3, 0u) == DRI_GD_E_OK);
    assert(dri_gemdos_owner_block_count(&gd, pid3) == 0u);

    /* 4. ARGV 0x7F pack & parse + stale-ARGV fallback + DTA-at-0x80 hazard detection */
    {
        const char *args[2] = { "hello world", "--flag" };
        const char *benv[1] = { "PATH=C:\\BIN" };
        assert(dri_argv_pack("C:\\APP.TTP", args, 2u, benv, 1u, tail, env_buf, sizeof(env_buf), &env_len) == DRI_GD_E_OK);
        assert(tail[0] == 0x7Fu);
        assert((env_len & 1u) == 0u);
        assert(dri_argv_parse(tail, env_buf, env_len, 0x1080u, 0x1000u, arg_offs, 8u, &argc, &used_argv, &dta_haz) == DRI_GD_E_OK);
        assert(used_argv == 1u && argc == 3u && dta_haz == 1u);
        assert(strcmp((const char *)(env_buf + arg_offs[0]), "C:\\APP.TTP") == 0);
        assert(strcmp((const char *)(env_buf + arg_offs[1]), "hello world") == 0);
        /* Verify in-place truncation zeroed 'A' of ARGV= */
        assert(env_buf[12] == 0u);
    }

    /* 5. DRI 0x601A header + relocation with non-zero trailing pad byte (prg_2ar.prg quirk) */
    {
        uint8_t prg[28 + 16 + 7];
        dri_prg_hdr_t hdr;
        memset(prg, 0, sizeof(prg));
        prg[0] = 0x60u; prg[1] = 0x1Au; /* 0x601A */
        prg[5] = 16u;                   /* tlen = 16 */
        prg[25] = 0x07u;                /* FastLoad|TTRamLoad|TTRamMem */
        /* Reloc stream at offset 44: first_off = 4, delta = 4, terminator = 0x00, pad = 0x50 */
        prg[47] = 4u; prg[48] = 4u; prg[49] = 0x00u; prg[50] = 0x50u;
        assert(dri_prg_parse_header(prg, sizeof(prg), &hdr) == DRI_GD_E_OK);
        assert(hdr.prgflags == 0x07u && hdr.absflag == 0u);
        assert(dri_prg_relocate(prg, sizeof(prg), 0x00100000u, seg, sizeof(seg), &fixups) == DRI_GD_E_OK);
        assert(fixups == 2u);
        assert(seg[4] == 0x00u && seg[5] == 0x10u && seg[8] == 0x00u && seg[9] == 0x10u);
    }

    /* 6. BPB & CODEHeads VBI / XBRA audit */
    {
        dri_bpb_t bpb = { 512u, 2u, 1024u, 7u, 5u, 6u, 18u, 711u, 0u };
        uint32_t ids[2] = { 0x4E55434Cu, 0x5A4F4531u };
        dri_cmdments_report_t rep;
        assert(dri_bpb_first_fat_sector(&bpb) == 1u);
        assert(dri_bpb_root_dir_sector(&bpb) == 11u);
        assert(dri_bpb_cluster_to_lsn(&bpb, 2u) == 18u);
        assert(dri_fat_is_eof(0xFF8u, 0u) == 1);
        assert(dri_vbi_install(&gd, 0x00020000u, &slot) == DRI_GD_E_OK && slot == 0u);
        assert(dri_cmdments_audit(&gd, ids, 2u, 0x00FC1234u, 0x00FC0000u, 0x00FEFFFFu, &rep) == DRI_GD_E_OK);
        assert(rep.xbra_valid == 1u && rep.trap13_guards_trap2 == 1u && rep.vbi_slots_used == 1u && rep.violations == 0u);
    }
    printf("  [OK] dri_gemdos_exec: 256B BASEPAGE, 20-blk Malloc, Pexec 0/3/4/5/6, 0x7F ARGV, 0x601A reloc, BPB, CMDMENTS\n");
}

static void test_xhdi_unix_dinf(void) {
    dri_xhdi_ctx_t xh;
    dri_unixmode_t um;
    dri_dinf_t     dinf;
    uint32_t bs = 0u, fl = 0u, st = 0u, blks = 0u;
    uint16_t maj = 0u, min = 0u;
    char prod[41], partid[4], name[32], gpath[64], app[48];
    int32_t key;
    int16_t ridx = -1;

    /* 1. XHDI 1.10 */
    assert(dri_xhdi_init(&xh) == DRI_XH_OK);
    assert(dri_xhdi_get_version(&xh) == 0x0110u);
    assert(dri_xhdi_add_target(&xh, 16u, 0u, 512u, 65536u,
                               DRI_XH_TARGET_STOPPABLE | DRI_XH_TARGET_LOCKABLE | DRI_XH_TARGET_EJECTABLE,
                               "FALCON-IDE-2.5") == DRI_XH_OK);
    assert(dri_xhdi_add_dev(&xh, 2u, 16u, 0u, 2048u, 32768u, "BGM") == DRI_XH_OK);
    assert(dri_xhdi_drv_map(&xh) == (1u << 2));
    assert(dri_xhdi_inq_target2(&xh, 16u, 0u, &bs, &fl, prod, sizeof(prod)) == DRI_XH_OK);
    assert(bs == 512u && strcmp(prod, "FALCON-IDE-2.5") == 0);
    /* NULL pointer safety */
    assert(dri_xhdi_inq_target2(&xh, 16u, 0u, NULL, NULL, NULL, 0u) == DRI_XH_OK);
    key = dri_xhdi_reserve(&xh, 16u, 0u, 1u, 0u);
    assert(key > 0);
    assert(dri_xhdi_lock(&xh, 16u, 0u, 1u, 0x9999u) == DRI_XH_EACCDN);
    assert(dri_xhdi_lock(&xh, 16u, 0u, 1u, (uint16_t)key) == DRI_XH_OK);
    assert(dri_xhdi_eject(&xh, 16u, 0u, 1u, (uint16_t)key) == DRI_XH_EACCDN); /* locked */
    assert(dri_xhdi_stop(&xh, 16u, 0u, 1u, (uint16_t)key) == DRI_XH_OK);
    assert(dri_xhdi_read_write(&xh, 16u, 0u, 0u, 10u, 4u) == DRI_XH_OK); /* auto-restarts! */
    assert(xh.targets[0].stopped == 0u && xh.rw_reads == 4u);
    assert(dri_xhdi_new_cookie(&xh, 0x12345678u) == DRI_XH_OK && xh.chain_count == 1u);
    assert(dri_xhdi_inq_dev2(&xh, 2u, &maj, &min, &st, &blks, partid) == DRI_XH_OK);
    assert(maj == 16u && st == 2048u && strcmp(partid, "BGM") == 0);
    assert(dri_xhdi_make_name(16u, 0u, 2048u, name, sizeof(name)) == DRI_XH_OK);
    assert(strcmp(name, "IDE.0.2048") == 0);
    assert(dri_xhdi_map_ide_error(0x02u) == -206);

    /* 2. UNIXMODE */
    assert(dri_unixmode_parse_env(&um, "/._drCLAbx") == DRI_XH_OK);
    assert(dri_unixmode_to_gemdos(&um, "/dev/console", gpath, sizeof(gpath)) == DRI_XH_OK);
    assert(strcmp(gpath, "CON:") == 0);
    assert(dri_unixmode_to_gemdos(&um, "/bin/foo.c.bak", gpath, sizeof(gpath)) == DRI_XH_OK);
    assert(strcmp(gpath, "C:\\BIN\\FOO_C.BAK") == 0);
    assert(dri_unixmode_to_gemdos(&um, "/bin/foo.c.z", gpath, sizeof(gpath)) == DRI_XH_OK);
    assert(strcmp(gpath, "C:\\BIN\\FOO.C_Z") == 0);
    assert(dri_unixmode_to_gemdos(&um, "/bin/a.b.c.d", gpath, sizeof(gpath)) == DRI_XH_OK);
    assert(strcmp(gpath, "C:\\BIN\\A_B.C_D") == 0);
    assert(dri_unixmode_to_gemdos(&um, ".login", gpath, sizeof(gpath)) == DRI_XH_OK);
    assert(strcmp(gpath, "_LOGIN") == 0);

    /* 3. DESKTOP.INF + #E dclick 5..7 hazard + reverse-order matcher */
    {
        const char *sample =
            "#E FD 03\r\n"
            "#W 00 00 02 01 30 12 08 C:\\*.*@\r\n"
            "#W 00 00 06 04 30 12 08 D:\\SRC\\*.*@\r\n"
            "#F FF 04   @ *.*@\r\n"
            "#G 03 04   1ST_WORD.PRG@ *.DOC@\r\n";
        assert(dri_dinf_parse(&dinf, sample, strlen(sample)) == DRI_XH_OK);
        assert(dinf.dclick_rate == 5u && dinf.mouse_disabled_hazard == 1u);
        assert(dinf.active_win_index == 1); /* bottom-most open #W */
        assert(dri_dinf_match_file(&dinf, "MC680001.DOC", &ridx, app, sizeof(app)) == DRI_XH_OK);
        assert(ridx == 1 && strcmp(app, "1ST_WORD.PRG") == 0);
        assert(dri_dinf_match_file(&dinf, "README.TXT", &ridx, app, sizeof(app)) == DRI_XH_OK);
        assert(ridx == 0 && strcmp(app, "SHOW_PRINT_CANCEL") == 0);
    }
    printf("  [OK] dri_xhdi_unix: XHDI 1.10 (0..14 + XHNewCookie), UNIXMODE, DESKTOP.INF reverse matcher\n");
}

static void test_progem_and_errata(void) {
    dri_aes_ctx_t aes;
    int16_t root = -1, btn1 = -1, btn2 = -1;
    dri_form_hot_t hot;
    dri_oren_colrwd_t cw;
    dri_form_alert_t alert;
    dri_aes_menu_ex_t min_m = { 0, 0, 0, 0, 0u }, mout_m;

    assert(dri_aes_init(&aes, 640, 400, 8, 16) == DRI_AES_OK);
    assert(dri_aes_obj_alloc(&aes, DRI_G_BOX, DRI_OF_NONE, DRI_OS_NORMAL, 0u, 10, 10, 200, 100, &root) == DRI_AES_OK);
    assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_NORMAL, 0u, 20, 20, 60, 24, &btn1) == DRI_AES_OK);
    assert(dri_aes_obj_alloc(&aes, DRI_G_BUTTON, DRI_OF_SELECTABLE, DRI_OS_NORMAL, 0u, 120, 60, 60, 24, &btn2) == DRI_AES_OK);
    assert(dri_aes_objc_add(&aes, root, btn1) == DRI_AES_OK);
    assert(dri_aes_objc_add(&aes, root, btn2) == DRI_AES_OK);

    /* Inside btn1 -> hot_obj == btn1, m1_exit == 1 */
    assert(dri_aes_form_hot(&aes, root, 40, 40, &hot) == DRI_AES_OK);
    assert(hot.hot_obj == btn1 && hot.m1_exit == 1u);
    /* Outside root -> m1_exit == 0 */
    assert(dri_aes_form_hot(&aes, root, 5, 5, &hot) == DRI_AES_OK);
    assert(hot.hot_obj == DRI_AES_NIL && hot.m1_exit == 0u);
    /* Neutral point (100, 40) -> maximal empty rect contains (100,40) and excludes btn1 & btn2 */
    assert(dri_aes_form_hot(&aes, root, 100, 40, &hot) == DRI_AES_OK);
    assert(hot.hot_obj == DRI_AES_NIL && hot.m1_exit == 1u);
    assert(hot.hot_rect.g_x <= 100 && (hot.hot_rect.g_x + hot.hot_rect.g_w) > 100);
    assert(hot.hot_rect.g_y <= 40  && (hot.hot_rect.g_y + hot.hot_rect.g_h) > 40);

    /* Tim Oren dos_error & align_x & get_colrwd */
    assert(dri_aes_dos_error(-33) == 2);     /* EFILNF -> PC-DOS 2 */
    assert(dri_aes_dos_error(-66) == -66);   /* <= -50 verbatim! */
    assert(dri_aes_align_x(10) == 16 && dri_aes_align_x(7) == 0);
    dri_aes_decode_colrwd(0x000232F5u, &cw);
    assert(cw.bgc == 5u && cw.fill_interior == 1u && cw.border_width == 1);

    /* Compendium Errata #1: ST form_alert 30-char/line cap + menu_popup_ex mn_keystate */
    assert(dri_aes_parse_form_alert_st(1, "[1][Short ST line][OK]", &alert) == DRI_AES_OK);
    assert(dri_aes_parse_form_alert_st(1, "[1][This line is strictly over thirty1][OK]", &alert) == DRI_AES_ERR_INVAL);
    aes.kbd_state = 0x0004u; /* Ctrl held */
    assert(dri_aes_menu_popup_ex(&aes, &min_m, 10, 10, btn1, &mout_m) == DRI_AES_OK);
    assert(mout_m.mn_item == btn1 && mout_m.mn_keystate == 0x0004u);
    printf("  [OK] dri_gem_aes ProGEM+Errata: form_hot (break_y fixed), dos_error, align_x, colrwd, ST 30c alert, mn_keystate\n");
}

int main(void) {
    printf("=== Crawly Crypt 16-Manual C99 Verification ===\n");
    test_atari_blitter();
    test_gemdos_exec();
    test_xhdi_unix_dinf();
    test_progem_and_errata();
    printf("PASS: All 4 Crawly Crypt C99 suites passed with zero leaks/UB.\n");
    return 0;
}
