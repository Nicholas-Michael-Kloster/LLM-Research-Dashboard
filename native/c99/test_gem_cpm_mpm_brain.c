/*
 * ASan + UBSan Host Verification Test for gem_cpm_mpm_brain.c + gem_vdi.c
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "gem_cpm_mpm_brain.h"
#include "gem_vdi.h"

static gem_cpm_mpm_brain_t g_brain;
static gem_vdi_ctx_t g_vdi;
static uint32_t g_fb[640 * 400];

static int32_t vdi_bridge(void *ctx, gem_vdi_pb_t *pb) {
    return gem_vdi_dispatch((gem_vdi_ctx_t *)ctx, pb);
}

int main(void) {
    uint16_t idx_th, idx_qw, idx_qw_echo, idx_gm, idx_dup, idx_slerp, idx_cold;
    uint16_t pid_qwen, pid_gemma, pid_aborted;
    uint8_t bank_th, bank_qw, bank_gm;
    uint8_t dig[16] = {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
    uint8_t com_buf[512], prl_buf[1024], cat_buf[2048];
    size_t com_len = 0, prl_len = 0, cat_len = 0;
    uint32_t relocs = 0, reclaimed = 0;
    cpm_mpm_summary_t sum;
    int16_t rect[4] = {0, 0, 639, 399};
    int16_t vh = -1;

    assert(gem_cpm_mpm_sector_size() == 128u);
    assert(gem_cpm_mpm_constitutional_mask() == 0x09u);
    assert(gem_cpm_mpm_init(&g_brain, 16384u) == CPM_MPM_OK);

    /* Add representative sectors across all 6 rewrite kinds */
    assert(gem_cpm_mpm_add_sector(&g_brain, 3u, "FUNCGEM ", "GGF", "functiongemma",
        CPM_WKIND_HOT_BASE, CPM_FAM_GEMMA, CPM_LOBE_THALAMUS, 0u, CPM_STORE_OLLAMA, 40u,
        300ull*1024*1024, 300ull*1024*1024, 0ull, 0xFFFFu, 0xFFFFu, 0u, 31300u, 0u, 450u,
        CPM_SFLAG_PINNED_THALAMUS | CPM_SFLAG_VERIFIED_DIGEST, dig, &idx_th) == CPM_MPM_OK);

    assert(gem_cpm_mpm_add_sector(&g_brain, 3u, "QWEN35B4", "GGF", "qwen3.5:4b",
        CPM_WKIND_HOT_BASE, CPM_FAM_QWEN, CPM_LOBE_CODE_MATH, 6u, CPM_STORE_OLLAMA, 40u,
        3400ull*1024*1024, 3400ull*1024*1024, 0ull, 0xFFFFu, 0xFFFFu, 0u, 31378u, 0u, 4200u,
        CPM_SFLAG_VERIFIED_DIGEST, dig, &idx_qw) == CPM_MPM_OK);

    assert(gem_cpm_mpm_add_sector(&g_brain, 3u, "CLAIRE8 ", "REC", "claire:q8",
        CPM_WKIND_SLERP_RECIPE, CPM_FAM_QWEN, CPM_LOBE_CODE_MATH, 6u, CPM_STORE_OLLAMA, 80u,
        5200ull*1024*1024, 0ull, 0ull, idx_qw, idx_qw, 16384u, 31378u, 0u, 5600u,
        CPM_SFLAG_VERIFIED_DIGEST, dig, &idx_slerp) == CPM_MPM_OK);
    idx_qw_echo = idx_slerp;

    assert(gem_cpm_mpm_add_sector(&g_brain, 3u, "GEMMA4E4", "GGF", "gemma4:e4b",
        CPM_WKIND_HOT_BASE, CPM_FAM_GEMMA, CPM_LOBE_BIOMED_SAFETY, 1u, CPM_STORE_OLLAMA, 40u,
        6600ull*1024*1024, 6600ull*1024*1024, 0ull, 0xFFFFu, 0xFFFFu, 0u, 31400u, 0u, 7200u,
        CPM_SFLAG_VERIFIED_DIGEST, dig, &idx_gm) == CPM_MPM_OK);

    assert(gem_cpm_mpm_add_sector(&g_brain, 3u, "DUPCLAIR", "DUP", "dup-claire",
        CPM_WKIND_EXACT_DUP, CPM_FAM_QWEN, CPM_LOBE_CODE_MATH, 6u, CPM_STORE_BICAMERAL, 80u,
        4477ull*1024*1024, 0ull, 0ull, idx_slerp, 0xFFFFu, 0u, 31378u, 0u, 0u,
        CPM_SFLAG_VERIFIED_DIGEST, dig, &idx_dup) == CPM_MPM_OK);

    assert(gem_cpm_mpm_add_sector(&g_brain, 7u, "GEMMA26B", "STB", "gemma4:26b",
        CPM_WKIND_COLD_STUB, CPM_FAM_GEMMA, CPM_LOBE_HEAVY_COLD, 7u, CPM_STORE_OLLAMA, 40u,
        18000ull*1024*1024, 0ull, 18000ull*1024*1024, 0xFFFFu, 0xFFFFu, 0u, 31500u, 0u, 19500u,
        CPM_SFLAG_COLD_STUB_G | CPM_SFLAG_VERIFIED_DIGEST, dig, &idx_cold) == CPM_MPM_OK);

    /* Verify every sector CRC-32C & exact 128-byte export */
    for (uint32_t i = 0; i < g_brain.sector_count; ++i) {
        assert(gem_cpm_mpm_verify_sector(&g_brain.sectors[i]) == CPM_MPM_OK);
    }
    assert(gem_cpm_mpm_export_catalog(&g_brain, cat_buf, sizeof(cat_buf), &cat_len) == CPM_MPM_OK);
    assert(cat_len == 6u * 128u);

    /* Spawn MP/M-II PDs and test bank paging + F16 echo block + RAM ceiling */
    assert(gem_cpm_mpm_spawn_pd(&g_brain, "QWEN_PD ", 100u, 0u, 1u, 0u, &pid_qwen) == CPM_MPM_OK);
    assert(gem_cpm_mpm_spawn_pd(&g_brain, "GEMMA_PD",  90u, 0u, 2u, 0u, &pid_gemma) == CPM_MPM_OK);
    assert(gem_cpm_mpm_spawn_pd(&g_brain, "FAULT_PD",  80u, 0u, 3u, 1u, &pid_aborted) == CPM_MPM_OK);

    assert(gem_cpm_mpm_page_in_lobe(&g_brain, 1u, idx_th, 0u, 0u, &bank_th) == CPM_MPM_OK);
    assert(bank_th == 0u);
    assert(gem_cpm_mpm_page_in_lobe(&g_brain, pid_qwen, idx_qw, 0u, 0u, &bank_qw) == CPM_MPM_OK);
    /* Same-family F16 echo MUST be rejected */
    assert(gem_cpm_mpm_page_in_lobe(&g_brain, pid_gemma, idx_qw_echo, 1u, bank_qw, &bank_gm) == CPM_MPM_ERR_F16_ECHO);
    /* Distinct-family zero-lineage Gemma verifier succeeds */
    assert(gem_cpm_mpm_page_in_lobe(&g_brain, pid_gemma, idx_gm, 1u, bank_qw, &bank_gm) == CPM_MPM_OK);
    /* Oversized 19.5 GiB cold model blocked by 16 GiB RAM ceiling */
    assert(gem_cpm_mpm_page_in_lobe(&g_brain, pid_aborted, idx_cold, 0u, 0u, &bank_gm) == CPM_MPM_ERR_RAM_CEILING);

    /* Invariant I1: MXRAM acquired by FAULT_PD, QWEN_PD waits, FAULT_PD aborts -> QWEN_PD wakes */
    assert(gem_cpm_mpm_mx_acquire(&g_brain, "MXRAM   ", pid_aborted) == CPM_MPM_OK);
    assert(gem_cpm_mpm_mx_acquire(&g_brain, "MXRAM   ", pid_qwen) == CPM_MPM_ERR_MX_BUSY);
    assert(gem_cpm_mpm_abort_pd(&g_brain, pid_aborted, &reclaimed) == CPM_MPM_OK);
    assert(reclaimed >= 1u);
    assert(gem_cpm_mpm_mx_release(&g_brain, "MXRAM   ", pid_qwen) == CPM_MPM_OK);

    /* Invariant I6: RPL Fn 151 Kloster gate */
    assert(gem_cpm_mpm_call_rpl(&g_brain, pid_qwen, 2u, 25000u, idx_qw) == CPM_MPM_ERR_RPL_GATE);
    assert(gem_cpm_mpm_call_rpl(&g_brain, pid_aborted, 1u, 28000u, idx_qw) == CPM_MPM_ERR_RPL_GATE);
    assert(gem_cpm_mpm_call_rpl(&g_brain, pid_qwen, 1u, 28000u, idx_qw) == CPM_MPM_OK);

    /* Attach freestanding VDI 3.1 ARGB32 workstation */
    {
        int16_t work_in[11] = {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2};
        int16_t work_out[57];
        assert(gem_vdi_ctx_init(&g_vdi) == GEM_VDI_OK);
        assert(gem_v_opnwk(&g_vdi, work_in, &vh, work_out) > 0 && vh > 0);
        assert(gem_vdi_attach_framebuffer(&g_vdi, vh, g_fb, 640u, 400u, 32u) == GEM_VDI_OK);
    }
    assert(gem_cpm_mpm_attach_vdi(&g_brain, &g_vdi, vdi_bridge, vh, rect, 0u) == CPM_MPM_OK);

    /* Emit and execute real Intel 8080 BRAIN.COM in Bank 0 @ 0x0100 */
    assert(gem_cpm_mpm_emit_com(com_buf, sizeof(com_buf), &com_len) == CPM_MPM_OK);
    assert(com_len == 256u);
    assert(gem_cpm_mpm_load_com_bank(&g_brain, 0u, com_buf, com_len) == CPM_MPM_OK);
    assert(gem_cpm_mpm_run_8080_bank(&g_brain, 0u, 0x0100u, 1024u) == CPM_MPM_OK);
    assert(g_brain.vdi_render_ok == 1u);

    /* Emit, relocate to 0x4000 (Page 0x40) in Bank 2, and execute genuine MP/M-II BRAIN.PRL */
    assert(gem_cpm_mpm_emit_prl(prl_buf, sizeof(prl_buf), &prl_len) == CPM_MPM_OK);
    assert(prl_len == 256u + 384u + 48u);
    assert(gem_cpm_mpm_load_relocate_prl(&g_brain, 2u, 0x40u, prl_buf, prl_len, &relocs) == CPM_MPM_OK);
    assert(relocs == 6u);
    assert(gem_cpm_mpm_run_8080_bank(&g_brain, 2u, 0x4000u, 1024u) == CPM_MPM_OK);
    assert(strstr(g_brain.console_buf, "MP/M-II PRL COMPLETE") != NULL);

    /* Verify all aggregate invariants */
    assert(gem_cpm_mpm_compute_summary(&g_brain, &sum) == CPM_MPM_OK);
    assert(sum.inv_i1_mx_conservation == 1u);
    assert(sum.inv_i4_ram_and_common == 1u);
    assert(sum.inv_b1_mass_conserved == 1u);
    assert(sum.f16_echo_blocks == 1u);
    assert(sum.rpl_gate_blocks == 2u);
    assert(sum.prl_relocations_applied == 6u);

    /* Verify v2.0 Zero-log() EQ-18 Phi_4, Base-Free D_JS Cliff Gate & CSPC Tensor Codec */
    {
        uint16_t p_sharp[4]   = {31000u, 1000u, 500u, 268u};
        uint16_t p_split[4]   = {16384u, 16384u, 0u, 0u};
        uint16_t q_near[4]    = {30000u, 1800u, 600u, 368u};
        uint16_t q_flipped[4] = {200u, 31500u, 700u, 368u};
        cpm_eq18_result_t eq_s, eq_u;
        uint16_t djs_near, djs_flip;
        int8_t w_in[4096], w_out[4096];
        uint8_t cspc_buf[8192];
        size_t cspc_len = 0;
        uint32_t dec_n = 0;
        cpm_spectral_stats_t st0, st2;

        assert(gem_cpm_mpm_eq18_eval_q15(p_sharp, 4u, 3932u, &eq_s) == CPM_MPM_OK);
        assert(eq_s.a_tau == 1u && eq_s.phi4_q15 > 30000u);
        assert(gem_cpm_mpm_eq18_eval_q15(p_split, 4u, 3932u, &eq_u) == CPM_MPM_OK);
        assert(eq_u.a_tau == 2u && eq_u.phi4_q15 > 19400u && eq_u.phi4_q15 < 19550u);

        djs_near = gem_cpm_mpm_djs_q15(p_sharp, q_near, 4u);
        djs_flip = gem_cpm_mpm_djs_q15(p_sharp, q_flipped, 4u);
        assert(djs_near < CPM_MPM_DJS_CLIFF_Q15);
        assert(djs_flip > 25000u);

        /* Certify sector: safe passes, flipped returns CPM_MPM_ERR_CLIFF_FLIP & preserves CRC-32C */
        assert(gem_cpm_mpm_certify_sector(&g_brain, idx_qw, eq_s.phi4_q15, djs_near,
                                          CPM_CODEC_SVD_CSPC_CPW, 1u, 32600u) == CPM_MPM_OK);
        assert(gem_cpm_mpm_verify_sector(&g_brain.sectors[idx_qw]) == CPM_MPM_OK);
        assert((g_brain.sectors[idx_qw].flags & CPM_SFLAG_CLIFF_CERTIFIED) != 0u);
        assert(gem_cpm_mpm_certify_sector(&g_brain, idx_slerp, eq_u.phi4_q15, djs_flip,
                                          CPM_CODEC_GGUF_QUANT, 2u, 28000u) == CPM_MPM_ERR_CLIFF_FLIP);
        assert(gem_cpm_mpm_verify_sector(&g_brain.sectors[idx_slerp]) == CPM_MPM_OK);

        /* Build synthetic sparse + small-nibble + outlier neural delta tensor */
        memset(w_in, 0, sizeof(w_in));
        for (uint32_t k = 0; k < 4096u; ++k) {
            if (k % 37u == 0u) w_in[k] = (int8_t)((k % 11u) - 5);
            if (k >= 100u && k < 140u) w_in[k] = (int8_t)(((int)(k % 13) - 6) ? ((int)(k % 13) - 6) : 3);
            if (k % 512u == 17u) w_in[k] = 73;
            if (k % 512u == 19u) w_in[k] = -64;
        }
        /* Lossless tau=0 round-trip must be 100% bit-exact */
        assert(gem_cpm_mpm_spectral_compress_i8(w_in, 4096u, 0u, cspc_buf, sizeof(cspc_buf), &cspc_len, &st0) == CPM_MPM_OK);
        assert(cspc_len < 400u); /* >10x lossless compression on sparse neural delta */
        assert(st0.energy_retained_q15 == CPM_MPM_Q15_ONE);
        assert(gem_cpm_mpm_spectral_decompress_i8(cspc_buf, cspc_len, w_out, 4096u, &dec_n) == CPM_MPM_OK);
        assert(dec_n == 4096u && memcmp(w_in, w_out, 4096u) == 0);

        /* Spectral deadzone tau=2 shrinks even further while retaining >95% squared energy */
        assert(gem_cpm_mpm_spectral_compress_i8(w_in, 4096u, 2u, cspc_buf, sizeof(cspc_buf), &cspc_len, &st2) == CPM_MPM_OK);
        assert(cspc_len < st0.compressed_bytes && st2.energy_retained_q15 > 31000u);
        assert(gem_cpm_mpm_spectral_decompress_i8(cspc_buf, cspc_len, w_out, 4096u, &dec_n) == CPM_MPM_OK);
        assert(dec_n == 4096u);

        /* Flip 1 bit -> Castagnoli CRC-32C MUST catch corruption */
        cspc_buf[cspc_len - 1u] ^= 0x01u;
        assert(gem_cpm_mpm_spectral_decompress_i8(cspc_buf, cspc_len, w_out, 4096u, &dec_n) == CPM_MPM_ERR_CRC);

        printf("PASS v2 spectral: phi4_s=%u phi4_u=%u djs_near=%u djs_flip=%u cspc0=%uB cspc2=%uB E_ret=%u\n",
               eq_s.phi4_q15, eq_u.phi4_q15, djs_near, djs_flip,
               st0.compressed_bytes, st2.compressed_bytes, st2.energy_retained_q15);
    }

    printf("PASS test_gem_cpm_mpm_brain: sectors=%u cat=%uB relocs=%u steps=%u bdos=%u gsx=%u\n",
           sum.sector_count, sum.catalog_cpm_bytes, sum.prl_relocations_applied,
           sum.cpu_steps_executed, sum.bdos_xdos_calls, sum.gsx_vdi_calls);
    return 0;
}
