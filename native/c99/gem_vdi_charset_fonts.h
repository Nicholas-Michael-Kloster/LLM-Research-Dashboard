/*
 * Nuclide Research ||| - Freestanding Clean-Room GEM Appendix A GDOS Font Strikes
 *
 * Pre-packed 88-byte GEM 2.0 GDOS bitmap font blobs (.rodata, zero heap, nm -u == 0,
 * bss == 0) covering all 574 populated Appendix A slots across:
 *   - Font ID   1: International (ADE 32..225, 8x8 & 8x16; incl. PT 2.0 slot 225 sharp-s)
 *   - Font ID 128: Symbol (ADE 33..254, 8x8 & 8x16; 187 math/Greek slots)
 *   - Font ID 129: Wombats (ADE 33..254, 8x8 & 8x16; 201 dingbat slots incl. 129..142)
 *
 * Generated deterministically by tools/gen_cleanroom_vdi_charset_fonts.py.
 * Zero third-party copyrighted font data. Zero literal U+2014 em dashes.
 */
#ifndef NUCLIDE_GEM_VDI_CHARSET_FONTS_H
#define NUCLIDE_GEM_VDI_CHARSET_FONTS_H

#include <stddef.h>
#include <stdint.h>
#include "gem_vdi.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef int32_t (*gem_vdi_font_loader_fn)(
    gem_vdi_ctx_t *ctx, const uint8_t *data, size_t len, uint16_t *out_font_id
);

uint16_t       gem_vdi_builtin_gdos_font_count(void);
const uint8_t *gem_vdi_builtin_gdos_font_at(
    uint16_t index, uint16_t *out_font_id, uint16_t *out_point_size, size_t *out_len
);
const uint8_t *gem_vdi_builtin_gdos_font_blob(
    uint16_t font_id, uint16_t point_size, size_t *out_len
);
int32_t        gem_vdi_register_charset_fonts_via(
    gem_vdi_ctx_t *ctx, gem_vdi_font_loader_fn loader
);

static inline int32_t gem_vdi_register_charset_fonts(gem_vdi_ctx_t *ctx) {
    return gem_vdi_register_charset_fonts_via(ctx, gem_vdi_load_gdos_font);
}

#ifdef __cplusplus
}
#endif

#endif /* NUCLIDE_GEM_VDI_CHARSET_FONTS_H */
