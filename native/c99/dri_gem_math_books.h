/* Nuclide Research ||| - Freestanding C99 GEM & Atari Reference Books Mathematical Core
 *
 * Pure integer / fixed-point / Q-format C99 mathematical formulas distilled from
 * Digital Research GEM/3.1, GSX-86, FSM-GDOS, NVDI 2.10, Atari ST/STE/TT/Falcon030
 * hardware manuals, Atari ST BLiTTER (15 June 1987), Line-A, GEMDOS FAT12/Boot,
 * Motorola 68000 multi-precision arithmetic, AES 4.0, Tim Oren (ProGEM), and
 * Balma & Fitler (1986).
 *
 * Strict constraints:
 *   - Freestanding C99 (-std=c99 -ffreestanding -nostdlib -fno-builtin)
 *   - Zero libc imports (nm -u == 0), zero heap allocation, zero FPU/libm
 *   - Constitutional bitmask 0x09 (advisory_only=1, clinical_action_authorized=0,
 *     cure_claim=0, wet_lab_validation_required=1, sentience_claimed=0,
 *     zoe_clone_claimed=0, l5_agi_qualified=0)
 */
#ifndef DRI_GEM_MATH_BOOKS_H
#define DRI_GEM_MATH_BOOKS_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_MATH_BOOKS_MAGIC                0x474D4231u /* "GMB1" */
#define DRI_MATH_BOOKS_ABI_VERSION          0x00010000u /* v1.0.0 */
#define DRI_MATH_BOOKS_CONSTITUTIONAL_MASK  0x09u

/* Group F: Canonical AES 1.0..4.1 / GEM 3.x Window Kind Flags */
#define DRI_MATH_WK_NAME        0x0001u
#define DRI_MATH_WK_CLOSER      0x0002u
#define DRI_MATH_WK_FULLER      0x0004u
#define DRI_MATH_WK_MOVER       0x0008u
#define DRI_MATH_WK_INFO        0x0010u
#define DRI_MATH_WK_SIZER       0x0020u
#define DRI_MATH_WK_UPARROW     0x0040u
#define DRI_MATH_WK_DNARROW     0x0080u
#define DRI_MATH_WK_VSLIDE      0x0100u
#define DRI_MATH_WK_LFARROW     0x0200u
#define DRI_MATH_WK_RTARROW     0x0400u
#define DRI_MATH_WK_HSLIDE      0x0800u
#define DRI_MATH_WK_HOTCLOSE    0x1000u
#define DRI_MATH_WK_BACKDROP    0x2000u
#define DRI_MATH_WK_SMALLER     0x4000u

/* Group F: AES 3.3 / 4.0 3D Object Flags & Standard OB_FLAGS / OB_STATE */
#define DRI_MATH_OF_SELECTABLE  0x0001u
#define DRI_MATH_OF_DEFAULT     0x0002u
#define DRI_MATH_OF_EXIT        0x0004u
#define DRI_MATH_OF_EDITABLE    0x0008u
#define DRI_MATH_OF_RBUTTON     0x0010u
#define DRI_MATH_OF_LASTOB      0x0020u
#define DRI_MATH_OF_TOUCHEXIT   0x0040u
#define DRI_MATH_OF_HIDETREE    0x0080u
#define DRI_MATH_OF_INDIRECT    0x0100u
#define DRI_MATH_FL3DNONE       0x0000u
#define DRI_MATH_FL3DIND        0x0200u
#define DRI_MATH_FL3DBAK        0x0400u
#define DRI_MATH_FL3DACT        0x0600u
#define DRI_MATH_FL3DMASK       0x0600u

#define DRI_MATH_OS_NORMAL      0x0000u
#define DRI_MATH_OS_SELECTED    0x0001u
#define DRI_MATH_OS_CROSSED     0x0002u
#define DRI_MATH_OS_CHECKED     0x0004u
#define DRI_MATH_OS_DISABLED    0x0008u
#define DRI_MATH_OS_OUTLINED    0x0010u
#define DRI_MATH_OS_SHADOWED    0x0020u

/* Group F: AES wind_calc request modes & Iconify dimensions */
#define DRI_MATH_WC_BORDER      0u
#define DRI_MATH_WC_WORK        1u
#define DRI_MATH_ICON_W         72
#define DRI_MATH_ICON_H         72

/* Group D: Atari ST BLiTTER SKEW flags */
#define DRI_MATH_BLIT_FXSR      0x80u
#define DRI_MATH_BLIT_NFSR      0x40u

/* ABI & Constitutional Probes */
uint32_t dri_math_books_abi_version(void);
uint32_t dri_math_books_constitutional_mask(void);

/* =========================================================================
 * Group A: GEM/3.1 & GSX Coordinates / Fixed-Point
 * ========================================================================= */
int32_t dri_math_x_mul_div(int32_t m1, int32_t m2, int32_t d1);
void    dri_math_ndc_to_rc(
    int16_t x_ndc, int16_t y_ndc,
    int16_t max_x, int16_t max_y,
    int16_t *ox, int16_t *oy
);
void    dri_math_rc_to_ndc_debiased(
    int16_t x_rc, int16_t y_rc,
    int16_t max_x, int16_t max_y,
    int16_t *ox, int16_t *oy
);
int32_t dri_math_aspect_ry(int32_t rx, int32_t pixel_w_um, int32_t pixel_h_um);
int32_t dri_math_submicron_dpi(int32_t um_val, int32_t unit_k);
int32_t dri_math_fix31_round_px(int32_t fix31);
int32_t dri_math_fsm_q14_round(int32_t v, int32_t rem);

/* =========================================================================
 * Group B: FSM-GDOS Conic-to-Cubic, Bezier & Typography
 * ========================================================================= */
int32_t dri_math_conic_to_cubic_q16(
    int32_t p0x, int32_t p0y,
    int32_t tx,  int32_t ty,
    int32_t p2x, int32_t p2y,
    uint32_t sharp_q14,
    int32_t *c1x, int32_t *c1y,
    int32_t *c2x, int32_t *c2y
);
int32_t dri_math_vst_skew_dx(int32_t dy, int16_t skew_10);
int32_t dri_math_v_bez_qual_parse(const int16_t *intin, int32_t n_intin);
int32_t dri_math_v_justified_distribute(
    int32_t diff_px, int32_t n_gaps, int32_t *out_deltas, int32_t cap
);

/* =========================================================================
 * Group C: Atari ST / STE / TT / Falcon Palette & VDI<->HW Index Codecs
 * ========================================================================= */
uint8_t  dri_math_st_vdi_to_hw3(uint16_t vdi_1000);
uint16_t dri_math_st_hw3_to_vdi(uint8_t c3);
uint16_t dri_math_st_hw3_to_vdi_p178(uint8_t c3);
uint8_t  dri_math_st_hw3_to_u8(uint8_t c3);
uint8_t  dri_math_ste_encode_nibble(uint8_t v4);
uint8_t  dri_math_ste_decode_nibble(uint8_t nib);
uint16_t dri_math_ste_pack_rgb12(uint8_t r4, uint8_t g4, uint8_t b4);
void     dri_math_ste_unpack_rgb12(uint16_t reg12, uint8_t *r4, uint8_t *g4, uint8_t *b4);
uint16_t dri_math_falcon_rgb565_pack(uint8_t r8, uint8_t g8, uint8_t b8, uint8_t ovl);
void     dri_math_falcon_rgb565_unpack(
    uint16_t px, uint8_t *r8, uint8_t *g8, uint8_t *b8, uint8_t *ovl
);
uint16_t dri_math_falcon_vsetmask_apply(
    uint16_t pixel, uint16_t andmask, uint16_t ormask, uint8_t overlay_force
);
uint8_t  dri_math_vdi_to_hw_index(uint8_t vdi_idx, uint8_t planes);
uint8_t  dri_math_hw_to_vdi_index(uint8_t hw_idx, uint8_t planes);
int32_t  dri_math_mono_2x2_downsample_row(
    const uint16_t *row0,
    const uint16_t *row1,
    uint32_t out_words,
    uint16_t *out_plane0,
    uint16_t *out_plane1,
    uint16_t *out_plane2
);
int32_t  dri_math_ste_hscroll_linewid(
    uint16_t virt_w_words,
    uint16_t vis_w_words,
    uint8_t planes,
    uint16_t x_px,
    uint8_t *out_hscroll,
    uint16_t *out_linewid
);

/* =========================================================================
 * Group D: Atari ST BLiTTER Reference Engine (Wing-3 Fixed) & Line-A
 * ========================================================================= */
uint8_t  dri_math_blitter_skew_flags(
    uint8_t src_x_mod16,
    uint8_t dst_x_mod16,
    uint16_t src_span_words,
    uint16_t dst_span_words,
    uint8_t reverse_scan
);
int32_t  dri_math_blitter_span_1bpp(
    const uint16_t *src_words,
    uint32_t src_len_words,
    uint16_t *dst_words,
    uint32_t dst_len_words,
    uint16_t sx,
    uint16_t dx,
    uint16_t width_px,
    uint8_t hop,
    uint8_t op,
    uint16_t halftone_word,
    uint8_t reverse_scan
);
uint16_t dri_math_linea_ddainc(uint16_t src_h, uint16_t dst_h, uint8_t *out_scale_up);
uint32_t dri_math_linea_sprite_save_bytes(uint8_t planes);

/* =========================================================================
 * Group E: Atari Hardware Clocks, GEMDOS FAT12/Boot/DOS Date-Time & 68000
 * ========================================================================= */
uint32_t dri_math_mfp_timer_hz_x100(uint16_t prescaler, uint8_t data_reg);
uint32_t dri_math_ym2149_tone_hz_x100(uint16_t tp);
uint32_t dri_math_ym2149_env_hz_x100(uint16_t ep);
uint32_t dri_math_ste_dma_rate_hz(uint8_t rate_idx);
uint16_t dri_math_lmc1992_word(uint8_t cmd3, uint8_t data6);
uint32_t dri_math_falcon_devconnect_hz(uint8_t prescale);
int32_t  dri_math_fat12_next_cluster(const uint8_t *fat, uint32_t fat_bytes, uint16_t cl);
uint16_t dri_math_boot_checksum_calc(const uint8_t sector[512]);
uint16_t dri_math_boot_checksum_fix(uint8_t sector[512]);
uint32_t dri_math_dos_datetime_pack(
    uint16_t year, uint8_t month, uint8_t day,
    uint8_t hour, uint8_t minute, uint8_t second,
    uint16_t *out_date, uint16_t *out_time
);
void     dri_math_dos_datetime_unpack(
    uint16_t dos_date, uint16_t dos_time,
    uint16_t *year, uint8_t *month, uint8_t *day,
    uint8_t *hour, uint8_t *minute, uint8_t *second
);
int32_t  dri_math_m68k_divu_32_16(uint32_t n, uint16_t d, uint32_t *q, uint16_t *r);
uint32_t dri_math_m68k_mulu_32x32_mod32(uint32_t a, uint32_t b);

/* =========================================================================
 * Group F: AES 4.0 / Tim Oren / Balma & Fitler Exact Helpers
 * ========================================================================= */
void     dri_math_wind_calc(
    uint16_t kind, uint8_t req_work,
    int16_t x, int16_t y, int16_t w, int16_t h,
    int16_t *ox, int16_t *oy, int16_t *ow, int16_t *oh
);
int32_t  dri_math_slider_size(int32_t visible, int32_t total);
int32_t  dri_math_slider_pos(int32_t offset, int32_t visible, int32_t total);
int32_t  dri_math_slider_offset(int32_t pos_1000, int32_t visible, int32_t total);
int16_t  dri_math_rsrc_obfix_coord(uint16_t raw, int16_t cell_px, int16_t screen_w, uint8_t is_width);
void     dri_math_form_center_margin(
    uint16_t ob_state, int16_t *dx, int16_t *dy, int16_t *dw, int16_t *dh
);
int32_t  dri_math_button_border_px(uint16_t ob_flags);
int32_t  dri_math_form_error(int32_t tos_err);
int32_t  dri_math_iconify_slot(
    int32_t slot, int16_t dx, int16_t dy, int16_t dw, int16_t dh,
    int16_t *ox, int16_t *oy
);

/* =========================================================================
 * Group G: Digital Research Artline 2.0 Math & Appendix A Charset LUTs
 * ========================================================================= */
#define DRI_ARTLINE_CHARSET_INTERNATIONAL 0u
#define DRI_ARTLINE_CHARSET_SYMBOL        1u
#define DRI_ARTLINE_CHARSET_WOMBATS       2u
#define DRI_ARTLINE_MAX_ELEMENT_POINTS    255u

uint32_t dri_math_artline_charset_to_unicode(uint8_t charset_id, uint8_t code);
int32_t  dri_math_artline_unicode_to_code(uint8_t charset_id, uint32_t codepoint);
uint16_t dri_math_artline_element_points(
    uint16_t n_t_int, uint16_t n_t_end, uint16_t n_j, uint16_t n_c,
    uint8_t *out_within_cap
);
uint16_t dri_math_artline_metric_width_milli_in(uint32_t d_mm_x100);
uint32_t dri_math_artline_halftone_grays(uint32_t dpi, uint32_t lpi);
uint32_t dri_math_artline_halftone_lpi(uint32_t dpi, uint32_t grays);
void     dri_math_artline_cmyk_ucr_x10(
    int32_t c_x10, int32_t m_x10, int32_t y_x10,
    int32_t *out_m_x10, int32_t *out_y_x10
);
void     dri_math_artline_cmyk_to_cmy_x10(
    int32_t c_x10, int32_t m_x10, int32_t y_x10, int32_t k_x10,
    int32_t *out_c_x10, int32_t *out_m_x10, int32_t *out_y_x10
);
uint16_t dri_math_artline_auto_leading_pt(uint16_t pt_size);
uint32_t dri_math_artline_cnf_margin_dev_units(uint32_t milli_in);
uint8_t  dri_math_artline_font_weight_mask(uint8_t bold, uint8_t italic);
uint8_t  dri_math_artline_fallback_font_id(uint8_t k);
uint32_t dri_math_artline_endcap_len_milli_in(
    uint32_t len_milli_in, uint32_t width_milli_in, uint8_t n_ext
);

#ifdef __cplusplus
}
#endif

#endif /* DRI_GEM_MATH_BOOKS_H */
