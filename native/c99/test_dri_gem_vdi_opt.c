/* Nuclide Research ||| - Standalone C99 Unit Test Suite for dri_gem_vdi_opt */
#include "dri_gem_vdi_opt.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_grect_and_rectlist(void) {
    assert(dri_vdi_opt_constitutional_mask() == 0x09u);
    assert(dri_vdi_opt_object_size() == 24u);

    /* Balma DEMO.C p. 451 word alignment */
    assert(dri_align_x(0) == 0);
    assert(dri_align_x(3) == 0);
    assert(dri_align_x(4) == 16);
    assert(dri_align_x(16) == 16);
    assert(dri_align_x(20) == 32);
    assert(dri_align_window_x(20) == 31);

    /* Balma DEMO.C YSCALE aspect preservation */
    assert(dri_yscale(16, 200, 400) == 8);
    assert(dri_yscale(16, 400, 200) == 32);

    /* Rectangle subtraction: center occluder splits work into 4 non-overlapping bands */
    dri_grect_t work = {0, 0, 100, 100};
    dri_grect_t occ[1] = {{25, 25, 50, 50}};
    dri_grect_t vis[16];
    int32_t n = dri_rectlist_subtract(&work, occ, 1, vis, 16);
    assert(n == 4);
    int64_t area = 0;
    for (int32_t i = 0; i < n; ++i) {
        area += (int64_t)vis[i].w * (int64_t)vis[i].h;
        for (int32_t j = i + 1; j < n; ++j) {
            dri_grect_t ov;
            assert(dri_rc_intersect(&vis[i], &vis[j], &ov) == 0);
        }
    }
    assert(area == 10000 - 2500);

    /* Double rc_intersect dirty clip list */
    dri_grect_t dirty[2] = {{10, 10, 30, 30}, {20, 20, 30, 30}};
    dri_grect_t blits[16];
    int64_t clipped_px = 0;
    int32_t nb = dri_dirty_clip_list(dirty, 2, vis, n, &work, blits, 16, &clipped_px);
    assert(nb >= 2);
    /* Union of dirty is (10,10,40,40)=1600 px; occluded overlap (25,25,25,25)=625 px -> 975 px visible */
    assert(clipped_px == 975);
}

static void test_object_tree(void) {
    /* Root 0 (0,0,400,300) -> child 1 (20,20,100,80), child 2 overlapping (80,40,100,80), child 3 hidden */
    dri_object_t tree[4];
    memset(tree, 0, sizeof(tree));
    tree[0] = (dri_object_t){-1, 1, 3, 20, 0, 0, 0, 0, 0, 400, 300};
    tree[1] = (dri_object_t){2, -1, -1, 20, DRI_OF_SELECTABLE, DRI_OS_OUTLINED, 1, 20, 20, 100, 80};
    tree[2] = (dri_object_t){3, -1, -1, 20, DRI_OF_SELECTABLE, 0, 2, 80, 40, 100, 80};
    tree[3] = (dri_object_t){0, -1, -1, 20, DRI_OF_SELECTABLE | DRI_OF_HIDETREE | DRI_OF_LASTOB, 0, 3, 80, 40, 100, 80};

    assert(dri_objc_parent(tree, 4, 1) == 0);
    assert(dri_objc_parent(tree, 4, 2) == 0);
    assert(dri_objc_parent(tree, 4, 3) == 0);
    /* Overlap point (90, 50): child 2 sits on top of child 1, child 3 is HIDETREE */
    assert(dri_objc_find(tree, 4, 0, 4, 90, 50) == 2);
    /* Non-overlap point (30, 30): hits child 1 */
    assert(dri_objc_find(tree, 4, 0, 4, 30, 30) == 1);
    /* Outside children: hits root 0 */
    assert(dri_objc_find(tree, 4, 0, 4, 350, 250) == 0);
    /* Outlined dirty bbox expands by 3 px on every side (Balma App D p. 476) */
    dri_grect_t bb;
    assert(dri_objc_dirty_bbox(tree, 4, 1, &bb) == 1);
    assert(bb.x == 17 && bb.y == 17 && bb.w == 106 && bb.h == 86);
}

static void test_mfdb_rop16_and_trnfm(void) {
    uint32_t src[16];
    uint32_t dst[16];
    for (int i = 0; i < 16; ++i) {
        src[i] = 0xFF112233u;
        dst[i] = 0xFF112233u;
    }
    src[5] = 0xFFAABBCCu;
    /* XOR diff detects exactly 1 changed pixel */
    int64_t diff = dri_vro_cpyfm_argb32(DRI_S_XOR_D, src, 4, 4, 4, 0, 0, dst, 4, 4, 4, 0, 0, 4, 4);
    assert(diff == 1);
    assert(dst[0] == 0xFF000000u);
    assert(dst[5] == (0xFF000000u | (0x112233u ^ 0xAABBCCu)));

    /* Overlap-safe scroll down by 1 row */
    uint32_t scroll[16];
    for (int i = 0; i < 16; ++i) { scroll[i] = 0xFF000000u + (uint32_t)i; }
    dri_vro_cpyfm_argb32(DRI_S_ONLY, scroll, 4, 4, 4, 0, 0, scroll, 4, 4, 4, 0, 1, 4, 3);
    assert(scroll[4] == 0xFF000000u && scroll[8] == 0xFF000004u && scroll[12] == 0xFF000008u);

    /* 1-bit monochrome vrt_cpyfm transparent expansion */
    uint16_t mono[2] = {0xF000u, 0x0F00u};
    uint32_t out[32];
    memset(out, 0, sizeof(out));
    int64_t w = dri_vrt_cpyfm_mono1_to_argb32(
        DRI_MD_TRANS, mono, 1, 2, 0, 0, out, 16, 16, 2, 0, 0, 16, 2, 0xFF3B82F6u, 0xFF000000u
    );
    assert(w == 8);
    assert(out[0] == 0xFF3B82F6u && out[4] == 0u && out[20] == 0xFF3B82F6u);

    /* 2-plane vr_trnfm standard -> packed */
    uint16_t planes[2] = {0x8000u, 0xC000u}; /* px0: plane0=1,plane1=1 => 3; px1: plane0=0,plane1=1 => 2 */
    uint8_t packed[16];
    assert(dri_vr_trnfm_plane_to_packed(planes, 1, 1, 2, packed) == 16);
    assert(packed[0] == 3u && packed[1] == 2u && packed[2] == 0u);
}

static void test_attr_cache_and_world_to_rc(void) {
    dri_vdi_attr_state_t st;
    dri_vdi_attr_init(&st);
    assert(dri_vdi_attr_should_emit(&st, DRI_ATTR_LINE_COLOR, 4, 0, 0, 0, 0) == 1);
    assert(dri_vdi_attr_should_emit(&st, DRI_ATTR_LINE_COLOR, 4, 0, 0, 0, 0) == 0);
    assert(dri_vdi_attr_should_emit(&st, DRI_ATTR_LINE_COLOR, 7, 0, 0, 0, 0) == 1);
    assert(st.total_queries == 3u && st.skipped_redundant == 1u);

    int32_t in_pts[4] = {-4000, -2668, 4000, 2668};
    int32_t out_pts[4] = {0};
    assert(dri_world_to_rc_batch(in_pts, out_pts, 2, -4000, -2668, 4000, 2668, 0, 0, 800, 534, 1, 1, 1) == 2);
    assert(out_pts[0] == 0 && out_pts[1] == 0);
    assert(out_pts[2] >= 799 && out_pts[3] >= 533);
}

int main(void) {
    test_grect_and_rectlist();
    test_object_tree();
    test_mfdb_rop16_and_trnfm();
    test_attr_cache_and_world_to_rc();
    printf("dri_gem_vdi_opt C99 tests: ALL PASS\n");
    return 0;
}
