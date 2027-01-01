// ============================================================================
// Verilator Lockstep Verification Harness: Atari ST BLiTTER RTL vs C99 Golden
// Track 2 of the Crawly Crypt 16-Manual GEM Port
//
// Links directly against native/c99/dri_atari_blitter.c and verifies 5,600+
// deterministic exhaustive + PRNG blits bit-for-bit across RAM, registers,
// and exact telemetry counters (src_reads, dst_rmw_reads, dst_writes, yields).
// ============================================================================

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "Vatari_blitter_core.h"
#include "verilated.h"
#include "dri_atari_blitter.h"

namespace {

constexpr uint32_t kRamSize = 4096u;
constexpr uint32_t kMaxBlitCycles = 250000u;

struct XorShift64 {
    uint64_t state;
    explicit XorShift64(uint64_t seed) : state(seed ? seed : 0x9E3779B97F4A7C15ULL) {}
    uint64_t next() {
        uint64_t x = state;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        state = x;
        return x;
    }
    uint32_t range(uint32_t lo, uint32_t hi) {
        return lo + static_cast<uint32_t>(next() % (hi - lo + 1u));
    }
    int16_t signed_even(int16_t lo, int16_t hi) {
        uint32_t span = static_cast<uint32_t>(static_cast<int32_t>(hi) - static_cast<int32_t>(lo) + 1);
        int32_t raw = static_cast<int32_t>(lo) + static_cast<int32_t>(next() % span);
        return static_cast<int16_t>(raw & ~1);
    }
};

struct BlitCfg {
    uint16_t halftone[16];
    int16_t  src_xinc;
    int16_t  src_yinc;
    uint32_t src_addr;
    uint16_t endmask1;
    uint16_t endmask2;
    uint16_t endmask3;
    int16_t  dst_xinc;
    int16_t  dst_yinc;
    uint32_t dst_addr;
    uint16_t x_count;
    uint16_t y_count;
    uint8_t  hop;
    uint8_t  op;
    uint8_t  line_ctrl; // BUSY bit set to trigger
    uint8_t  skew;
    uint32_t mem_wait_cycles;
    bool     reset_before;
};

struct Harness {
    Vatari_blitter_core *dut;
    uint8_t ram_rtl[kRamSize];
    uint8_t ram_c99[kRamSize];
    dri_blitter_t c99;
    uint64_t total_cycles = 0;
    uint64_t total_vectors = 0;
    uint64_t total_src_reads = 0;
    uint64_t total_dst_rmw_reads = 0;
    uint64_t total_dst_writes = 0;
    uint64_t total_bus_yields = 0;

    Harness() {
        dut = new Vatari_blitter_core();
        std::memset(ram_rtl, 0, sizeof(ram_rtl));
        std::memset(ram_c99, 0, sizeof(ram_c99));
        dri_blitter_init(&c99);
        reset_both();
    }

    ~Harness() {
        dut->final();
        delete dut;
    }

    void fail(const char *msg, uint64_t vec_idx) {
        std::fprintf(stderr, "FAIL [vector %llu]: %s\n",
                     static_cast<unsigned long long>(vec_idx), msg);
        std::exit(1);
    }

    void tick_idle() {
        dut->clk_i = 1;
        dut->eval();
        dut->clk_i = 0;
        dut->eval();
        total_cycles++;
    }

    void reset_both() {
        dri_blitter_init(&c99);
        dut->clk_i       = 0;
        dut->rst_ni      = 0;
        dut->reg_cs_i    = 0;
        dut->reg_we_i    = 0;
        dut->reg_byte_i  = 0;
        dut->reg_addr_i  = 0;
        dut->reg_wdata_i = 0;
        dut->mem_rdata_i = 0;
        dut->mem_ack_i   = 0;
        dut->eval();
        for (int i = 0; i < 4; ++i) {
            tick_idle();
        }
        dut->rst_ni = 1;
        dut->eval();
        tick_idle();
    }

    void mmio_write16(uint8_t off, uint16_t val) {
        dut->reg_cs_i    = 1;
        dut->reg_we_i    = 1;
        dut->reg_byte_i  = 0;
        dut->reg_addr_i  = off & 0x3Fu;
        dut->reg_wdata_i = val;
        dut->eval();
        if (dut->reg_err_o) {
            std::fprintf(stderr, "FAIL: unexpected reg_err_o on write16(0x%02x)\n", off);
            std::exit(1);
        }
        tick_idle();
        dut->reg_cs_i = 0;
        dut->reg_we_i = 0;
        dut->eval();
    }

    void mmio_write8(uint8_t off, uint8_t val) {
        dut->reg_cs_i    = 1;
        dut->reg_we_i    = 1;
        dut->reg_byte_i  = 1;
        dut->reg_addr_i  = off & 0x3Fu;
        dut->reg_wdata_i = val;
        dut->eval();
        if (dut->reg_err_o) {
            std::fprintf(stderr, "FAIL: unexpected reg_err_o on write8(0x%02x)\n", off);
            std::exit(1);
        }
        tick_idle();
        dut->reg_cs_i = 0;
        dut->reg_we_i = 0;
        dut->eval();
    }

    uint16_t mmio_read16(uint8_t off) {
        dut->reg_cs_i    = 1;
        dut->reg_we_i    = 0;
        dut->reg_byte_i  = 0;
        dut->reg_addr_i  = off & 0x3Fu;
        dut->reg_wdata_i = 0;
        dut->eval();
        if (dut->reg_err_o) {
            std::fprintf(stderr, "FAIL: unexpected reg_err_o on read16(0x%02x)\n", off);
            std::exit(1);
        }
        uint16_t v = dut->reg_rdata_o;
        dut->reg_cs_i = 0;
        dut->eval();
        return v;
    }

    uint8_t mmio_read8(uint8_t off) {
        dut->reg_cs_i    = 1;
        dut->reg_we_i    = 0;
        dut->reg_byte_i  = 1;
        dut->reg_addr_i  = off & 0x3Fu;
        dut->reg_wdata_i = 0;
        dut->eval();
        if (dut->reg_err_o) {
            std::fprintf(stderr, "FAIL: unexpected reg_err_o on read8(0x%02x)\n", off);
            std::exit(1);
        }
        uint8_t v = static_cast<uint8_t>(dut->reg_rdata_o & 0xFFu);
        dut->reg_cs_i = 0;
        dut->eval();
        return v;
    }

    void check_mmio_protocol_and_csr() {
        reset_both();

        // Constitutional CSR 0x3E must return 0x0009 and ignore writes
        uint16_t csr = mmio_read16(0x3Eu);
        if (csr != 0x0009u) {
            std::fprintf(stderr, "FAIL: CSR 0x3E expected 0x0009, got 0x%04x\n", csr);
            std::exit(1);
        }
        mmio_write16(0x3Eu, 0xFFFFu);
        csr = mmio_read16(0x3Eu);
        if (csr != 0x0009u) {
            std::fprintf(stderr, "FAIL: CSR 0x3E not read-only, got 0x%04x\n", csr);
            std::exit(1);
        }

        // Byte access to word-only register (< 0x3A) must assert reg_err_o
        dut->reg_cs_i    = 1;
        dut->reg_we_i    = 1;
        dut->reg_byte_i  = 1;
        dut->reg_addr_i  = 0x20u;
        dut->reg_wdata_i = 0x5Au;
        dut->eval();
        if (!dut->reg_err_o) fail("byte write to 0x20 did not assert reg_err_o", 0);
        tick_idle();
        dut->reg_cs_i = 0;
        dut->reg_we_i = 0;
        dut->eval();
        if (mmio_read16(0x20u) != 0x0000u) fail("illegal byte write modified SRC_XINC", 0);

        // Odd word address must assert reg_err_o
        dut->reg_cs_i   = 1;
        dut->reg_we_i   = 0;
        dut->reg_byte_i = 0;
        dut->reg_addr_i = 0x21u;
        dut->eval();
        if (!dut->reg_err_o) fail("odd word read 0x21 did not assert reg_err_o", 0);
        dut->reg_cs_i = 0;
        dut->eval();

        // 23-bit high address mask + odd increment bit-0 masking
        mmio_write16(0x20u, 0xFFFFu); // -1 -> masked to 0xFFFE (-2)
        mmio_write16(0x24u, 0xFFFFu); // HI -> masked to 0x00FF
        mmio_write16(0x26u, 0xFFFFu); // LO -> masked to 0xFFFE
        if (mmio_read16(0x20u) != 0xFFFEu) fail("SRC_XINC odd mask failed", 0);
        if (mmio_read16(0x24u) != 0x00FFu) fail("SRC_ADDR_HI 23-bit mask failed", 0);
        if (mmio_read16(0x26u) != 0xFFFEu) fail("SRC_ADDR_LO even mask failed", 0);

        // Y_COUNT == 0 start must immediately clear BUSY
        mmio_write16(0x38u, 0x0000u);
        mmio_write8(0x3Cu, 0xFFu); // BUSY=1, unused bit 4=1
        if (dut->busy_o != 0) fail("BUSY stayed 1 with Y_COUNT==0", 0);
        if (mmio_read8(0x3Cu) != 0x6Fu) fail("LINE_CTRL mask failed with Y_COUNT==0", 0);

        // SKEW unused bits 5:4 must read 0
        mmio_write8(0x3Du, 0xFFu);
        if (mmio_read8(0x3Du) != 0xCFu) fail("SKEW unused bits mask failed", 0);

        reset_both();
    }

    void run_lockstep_vector(const BlitCfg &cfg, XorShift64 &rng) {
        total_vectors++;
        if (cfg.reset_before) {
            reset_both();
        }

        // Fill both RAM buffers identically
        for (uint32_t i = 0; i < kRamSize; i += 8u) {
            uint64_t r = rng.next();
            std::memcpy(&ram_rtl[i], &r, 8u);
        }
        std::memcpy(ram_c99, ram_rtl, kRamSize);

        // Program identical registers into BOTH C99 golden model and RTL
        for (uint32_t i = 0; i < 16u; ++i) {
            dri_blitter_write_u16(&c99, i * 2u, cfg.halftone[i]);
            mmio_write16(static_cast<uint8_t>(i * 2u), cfg.halftone[i]);
        }

        dri_blitter_write_u16(&c99, DRI_BLIT_REG_SRC_XINC, static_cast<uint16_t>(cfg.src_xinc));
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_SRC_YINC, static_cast<uint16_t>(cfg.src_yinc));
        dri_blitter_write_u32(&c99, DRI_BLIT_REG_SRC_ADDR, cfg.src_addr);
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_ENDMASK1, cfg.endmask1);
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_ENDMASK2, cfg.endmask2);
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_ENDMASK3, cfg.endmask3);
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_DST_XINC, static_cast<uint16_t>(cfg.dst_xinc));
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_DST_YINC, static_cast<uint16_t>(cfg.dst_yinc));
        dri_blitter_write_u32(&c99, DRI_BLIT_REG_DST_ADDR, cfg.dst_addr);
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_X_COUNT,  cfg.x_count);
        dri_blitter_write_u16(&c99, DRI_BLIT_REG_Y_COUNT,  cfg.y_count);
        dri_blitter_write_u8(&c99,  DRI_BLIT_REG_HOP,      cfg.hop);
        dri_blitter_write_u8(&c99,  DRI_BLIT_REG_OP,       cfg.op);
        dri_blitter_write_u8(&c99,  DRI_BLIT_REG_SKEW,     cfg.skew);

        mmio_write16(DRI_BLIT_REG_SRC_XINC, static_cast<uint16_t>(cfg.src_xinc));
        mmio_write16(DRI_BLIT_REG_SRC_YINC, static_cast<uint16_t>(cfg.src_yinc));
        mmio_write16(DRI_BLIT_REG_SRC_ADDR, static_cast<uint16_t>((cfg.src_addr >> 16) & 0xFFFFu));
        mmio_write16(DRI_BLIT_REG_SRC_ADDR + 2u, static_cast<uint16_t>(cfg.src_addr & 0xFFFFu));
        mmio_write16(DRI_BLIT_REG_ENDMASK1, cfg.endmask1);
        mmio_write16(DRI_BLIT_REG_ENDMASK2, cfg.endmask2);
        mmio_write16(DRI_BLIT_REG_ENDMASK3, cfg.endmask3);
        mmio_write16(DRI_BLIT_REG_DST_XINC, static_cast<uint16_t>(cfg.dst_xinc));
        mmio_write16(DRI_BLIT_REG_DST_YINC, static_cast<uint16_t>(cfg.dst_yinc));
        mmio_write16(DRI_BLIT_REG_DST_ADDR, static_cast<uint16_t>((cfg.dst_addr >> 16) & 0xFFFFu));
        mmio_write16(DRI_BLIT_REG_DST_ADDR + 2u, static_cast<uint16_t>(cfg.dst_addr & 0xFFFFu));
        mmio_write16(DRI_BLIT_REG_X_COUNT,  cfg.x_count);
        mmio_write16(DRI_BLIT_REG_Y_COUNT,  cfg.y_count);
        mmio_write8(DRI_BLIT_REG_HOP,       cfg.hop);
        mmio_write8(DRI_BLIT_REG_OP,        cfg.op);
        mmio_write8(DRI_BLIT_REG_SKEW,      cfg.skew);

        // Trigger BUSY on both C99 and RTL
        uint32_t c99_src_before = c99.src_reads;
        uint32_t c99_rmw_before = c99.dst_rmw_reads;
        uint32_t c99_wr_before  = c99.dst_writes;
        uint32_t c99_yld_before = c99.bus_yields;

        dri_blitter_write_u8(&c99, DRI_BLIT_REG_LINE_CTRL, cfg.line_ctrl);
        int32_t rc = dri_blitter_run(&c99, ram_c99, kRamSize, 0u);
        if (rc != DRI_BLIT_OK) {
            std::fprintf(stderr, "FAIL [vector %llu]: C99 dri_blitter_run returned %d\n",
                         static_cast<unsigned long long>(total_vectors), rc);
            std::exit(1);
        }

        mmio_write8(DRI_BLIT_REG_LINE_CTRL, cfg.line_ctrl);

        // Clock RTL with synchronous 16-bit big-endian RAM + wait-state model
        uint32_t wait_rem = cfg.mem_wait_cycles;
        uint32_t cyc = 0;
        uint32_t yield_streak = 0;

        while (dut->busy_o && cyc < kMaxBlitCycles) {
            if (dut->bus_yield_o) {
                if (dut->mem_req_o) {
                    fail("mem_req_o asserted during ST_YIELD_64", total_vectors);
                }
                yield_streak++;
            } else if (yield_streak != 0u) {
                if (yield_streak != 64u) {
                    std::fprintf(stderr, "FAIL [vector %llu]: yield streak %u != 64\n",
                                 static_cast<unsigned long long>(total_vectors), yield_streak);
                    std::exit(1);
                }
                yield_streak = 0u;
            }

            bool do_write = false;
            uint32_t wr_baddr = 0;
            uint16_t wr_data = 0;

            if (dut->mem_req_o) {
                uint32_t baddr = static_cast<uint32_t>(dut->mem_addr_o) << 1;
                if (baddr + 1u >= kRamSize) {
                    std::fprintf(stderr, "FAIL [vector %llu]: RTL OOB mem addr 0x%06x\n",
                                 static_cast<unsigned long long>(total_vectors), baddr);
                    std::exit(1);
                }
                if (wait_rem == 0u) {
                    dut->mem_ack_i = 1;
                    if (dut->mem_we_o) {
                        dut->mem_rdata_i = 0xCAFEu;
                        do_write = true;
                        wr_baddr = baddr;
                        wr_data  = dut->mem_wdata_o;
                    } else {
                        dut->mem_rdata_i = static_cast<uint16_t>(
                            (static_cast<uint16_t>(ram_rtl[baddr]) << 8) |
                            static_cast<uint16_t>(ram_rtl[baddr + 1u])
                        );
                    }
                } else {
                    dut->mem_ack_i   = 0;
                    dut->mem_rdata_i = 0xDEADu;
                    wait_rem--;
                }
            } else {
                dut->mem_ack_i   = 0;
                dut->mem_rdata_i = 0xBEEFu;
                wait_rem = cfg.mem_wait_cycles;
            }

            dut->eval();
            if (do_write) {
                ram_rtl[wr_baddr]      = static_cast<uint8_t>((wr_data >> 8) & 0xFFu);
                ram_rtl[wr_baddr + 1u] = static_cast<uint8_t>(wr_data & 0xFFu);
            }
            if (dut->mem_req_o && dut->mem_ack_i) {
                wait_rem = cfg.mem_wait_cycles;
            }

            dut->clk_i = 1;
            dut->eval();
            dut->clk_i = 0;
            dut->eval();
            cyc++;
            total_cycles++;
        }

        dut->mem_ack_i = 0;
        dut->eval();

        if (dut->busy_o) {
            fail("RTL timed out while busy_o == 1", total_vectors);
        }
        if (yield_streak != 0u) {
            fail("RTL exited while still inside ST_YIELD_64", total_vectors);
        }

        // 1. Bit-for-bit RAM comparison across entire 4 KB buffer
        if (std::memcmp(ram_rtl, ram_c99, kRamSize) != 0) {
            for (uint32_t i = 0; i < kRamSize; ++i) {
                if (ram_rtl[i] != ram_c99[i]) {
                    std::fprintf(stderr,
                        "FAIL [vector %llu]: RAM mismatch at byte 0x%04x: RTL=0x%02x C99=0x%02x "
                        "(x=%u y=%u hop=%u op=%u skew=0x%02x ctrl=0x%02x sx=%d sy=%d dx=%d dy=%d)\n",
                        static_cast<unsigned long long>(total_vectors), i,
                        ram_rtl[i], ram_c99[i],
                        cfg.x_count, cfg.y_count, cfg.hop, cfg.op, cfg.skew, cfg.line_ctrl,
                        cfg.src_xinc, cfg.src_yinc, cfg.dst_xinc, cfg.dst_yinc);
                    std::exit(1);
                }
            }
        }

        // 2. Exact register readback parity
        auto check_u16 = [&](uint8_t off, const char *name) {
            uint16_t cval = 0;
            dri_blitter_read_u16(&c99, off, &cval);
            uint16_t rval = mmio_read16(off);
            if (rval != cval) {
                std::fprintf(stderr,
                    "FAIL [vector %llu]: reg %s (0x%02x) mismatch: RTL=0x%04x C99=0x%04x\n",
                    static_cast<unsigned long long>(total_vectors), name, off, rval, cval);
                std::exit(1);
            }
        };
        auto check_u8 = [&](uint8_t off, const char *name) {
            uint8_t cval = 0;
            dri_blitter_read_u8(&c99, off, &cval);
            uint8_t rval = mmio_read8(off);
            if (rval != cval) {
                std::fprintf(stderr,
                    "FAIL [vector %llu]: reg %s (0x%02x) mismatch: RTL=0x%02x C99=0x%02x\n",
                    static_cast<unsigned long long>(total_vectors), name, off, rval, cval);
                std::exit(1);
            }
        };

        check_u16(DRI_BLIT_REG_SRC_XINC, "SRC_XINC");
        check_u16(DRI_BLIT_REG_SRC_YINC, "SRC_YINC");
        check_u16(DRI_BLIT_REG_SRC_ADDR, "SRC_ADDR_HI");
        check_u16(DRI_BLIT_REG_SRC_ADDR + 2u, "SRC_ADDR_LO");
        check_u16(DRI_BLIT_REG_ENDMASK1, "ENDMASK1");
        check_u16(DRI_BLIT_REG_ENDMASK2, "ENDMASK2");
        check_u16(DRI_BLIT_REG_ENDMASK3, "ENDMASK3");
        check_u16(DRI_BLIT_REG_DST_XINC, "DST_XINC");
        check_u16(DRI_BLIT_REG_DST_YINC, "DST_YINC");
        check_u16(DRI_BLIT_REG_DST_ADDR, "DST_ADDR_HI");
        check_u16(DRI_BLIT_REG_DST_ADDR + 2u, "DST_ADDR_LO");
        check_u16(DRI_BLIT_REG_X_COUNT,  "X_COUNT");
        check_u16(DRI_BLIT_REG_Y_COUNT,  "Y_COUNT");
        check_u8(DRI_BLIT_REG_HOP,       "HOP");
        check_u8(DRI_BLIT_REG_OP,        "OP");
        check_u8(DRI_BLIT_REG_LINE_CTRL, "LINE_CTRL");
        check_u8(DRI_BLIT_REG_SKEW,      "SKEW");

        // 3. Exact telemetry counter parity (src_reads, dst_rmw_reads, dst_writes, bus_yields)
        if (dut->src_reads_o != c99.src_reads ||
            dut->dst_rmw_reads_o != c99.dst_rmw_reads ||
            dut->dst_writes_o != c99.dst_writes ||
            dut->bus_yields_o != c99.bus_yields) {
            std::fprintf(stderr,
                "FAIL [vector %llu]: counter mismatch "
                "RTL(src=%u rmw=%u wr=%u yld=%u) vs C99(src=%u rmw=%u wr=%u yld=%u) "
                "(x=%u y=%u hop=%u op=%u skew=0x%02x ctrl=0x%02x em=%04x/%04x/%04x)\n",
                static_cast<unsigned long long>(total_vectors),
                dut->src_reads_o, dut->dst_rmw_reads_o, dut->dst_writes_o, dut->bus_yields_o,
                c99.src_reads, c99.dst_rmw_reads, c99.dst_writes, c99.bus_yields,
                cfg.x_count, cfg.y_count, cfg.hop, cfg.op, cfg.skew, cfg.line_ctrl,
                cfg.endmask1, cfg.endmask2, cfg.endmask3);
            std::exit(1);
        }

        // 4. Constitutional CSR invariance after every blit
        if (mmio_read16(0x3Eu) != 0x0009u) {
            fail("Constitutional CSR mutated after blit", total_vectors);
        }

        total_src_reads     += (c99.src_reads - c99_src_before);
        total_dst_rmw_reads += (c99.dst_rmw_reads - c99_rmw_before);
        total_dst_writes    += (c99.dst_writes - c99_wr_before);
        total_bus_yields    += (c99.bus_yields - c99_yld_before);
    }
};

void fill_halftone(BlitCfg &cfg, XorShift64 &rng) {
    for (int i = 0; i < 16; ++i) {
        cfg.halftone[i] = static_cast<uint16_t>(rng.next() & 0xFFFFu);
    }
}

} // namespace

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Harness h;
    XorShift64 rng(0xA7A21B1177E20001ULL);

    // Phase 0: MMIO register width/mask/error/CSR checks
    h.check_mmio_protocol_and_csr();

    // Phase 1: Exhaustive 16 OP x 4 HOP x 4 FXSR/NFSR x {1-word, 3-word} = 512 vectors
    // Explicitly uses ENDMASK=0xFFFF to verify NFSR forces RMW even on OP in {0,3,C,F}
    for (uint8_t op = 0; op < 16u; ++op) {
        for (uint8_t hop = 0; hop < 4u; ++hop) {
            for (uint8_t fn = 0; fn < 4u; ++fn) {
                for (uint16_t xc : {uint16_t(1u), uint16_t(3u)}) {
                    BlitCfg cfg{};
                    fill_halftone(cfg, rng);
                    cfg.src_xinc  = 2;
                    cfg.src_yinc  = 8;
                    cfg.src_addr  = 0x0400u;
                    cfg.endmask1  = 0xFFFFu;
                    cfg.endmask2  = 0xFFFFu;
                    cfg.endmask3  = 0xFFFFu;
                    cfg.dst_xinc  = 2;
                    cfg.dst_yinc  = 8;
                    cfg.dst_addr  = 0x0800u;
                    cfg.x_count   = xc;
                    cfg.y_count   = 3u;
                    cfg.hop       = hop;
                    cfg.op        = op;
                    cfg.line_ctrl = static_cast<uint8_t>(DRI_BLIT_LINE_BUSY | DRI_BLIT_LINE_HOG | (op & 0x0Fu));
                    cfg.skew      = static_cast<uint8_t>(
                        ((fn & 1u) ? DRI_BLIT_SKEW_FXSR : 0u) |
                        ((fn & 2u) ? DRI_BLIT_SKEW_NFSR : 0u) |
                        ((op + hop) & 0x0Fu)
                    );
                    cfg.mem_wait_cycles = (fn & 1u);
                    cfg.reset_before    = true;
                    h.run_lockstep_vector(cfg, rng);
                }
            }
        }
    }

    // Phase 2: Exhaustive SKEW 0..15 x {forward, reverse} x {SMUDGE off, SMUDGE on} = 64 vectors
    for (uint8_t skew = 0; skew < 16u; ++skew) {
        for (int dir = 0; dir < 2; ++dir) {
            for (int smudge = 0; smudge < 2; ++smudge) {
                BlitCfg cfg{};
                fill_halftone(cfg, rng);
                cfg.src_xinc  = dir ? -2 : 2;
                cfg.src_yinc  = dir ? -10 : 10;
                cfg.src_addr  = dir ? 0x0900u : 0x0400u;
                cfg.endmask1  = 0x0FFFu;
                cfg.endmask2  = 0xFFFFu;
                cfg.endmask3  = 0xFFF0u;
                cfg.dst_xinc  = dir ? -2 : 2;
                cfg.dst_yinc  = dir ? -10 : 10;
                cfg.dst_addr  = dir ? 0x0904u : 0x0800u; // Reverse also tests overlap!
                cfg.x_count   = 4u;
                cfg.y_count   = 4u;
                cfg.hop       = smudge ? DRI_BLIT_HOP_HALFTONE : DRI_BLIT_HOP_SRC_AND_HT;
                cfg.op        = static_cast<uint8_t>(skew);
                cfg.line_ctrl = static_cast<uint8_t>(
                    DRI_BLIT_LINE_BUSY |
                    (smudge ? DRI_BLIT_LINE_SMUDGE : 0u) |
                    (dir ? 0u : DRI_BLIT_LINE_HOG) |
                    (skew & 0x0Fu)
                );
                cfg.skew      = static_cast<uint8_t>(DRI_BLIT_SKEW_FXSR | skew);
                cfg.mem_wait_cycles = static_cast<uint32_t>(dir + smudge);
                cfg.reset_before    = true;
                h.run_lockstep_vector(cfg, rng);
            }
        }
    }

    // Phase 3: Shared-bus (HOG=0) multi-yield stress vectors (24 vectors)
    for (int i = 0; i < 24; ++i) {
        BlitCfg cfg{};
        fill_halftone(cfg, rng);
        cfg.src_xinc  = (i & 1) ? -2 : 2;
        cfg.src_yinc  = (i & 1) ? -4 : 4;
        cfg.src_addr  = (i & 1) ? 0x0C00u : 0x0300u;
        cfg.endmask1  = (i & 2) ? 0xFFFFu : 0x3FFFu;
        cfg.endmask2  = 0xFFFFu;
        cfg.endmask3  = (i & 4) ? 0xFFFFu : 0xFFFCu;
        cfg.dst_xinc  = (i & 1) ? -2 : 2;
        cfg.dst_yinc  = (i & 1) ? -4 : 4;
        cfg.dst_addr  = (i & 1) ? 0x0C08u : 0x0700u;
        cfg.x_count   = static_cast<uint16_t>(6u + (i % 5));
        cfg.y_count   = static_cast<uint16_t>(4u + (i % 4));
        cfg.hop       = static_cast<uint8_t>(i & 3);
        cfg.op        = static_cast<uint8_t>(i & 15);
        cfg.line_ctrl = static_cast<uint8_t>(DRI_BLIT_LINE_BUSY | ((i & 8) ? DRI_BLIT_LINE_SMUDGE : 0u) | (i & 15));
        cfg.skew      = static_cast<uint8_t>(
            ((i % 3 == 0) ? DRI_BLIT_SKEW_FXSR : 0u) |
            ((i % 3 == 1) ? DRI_BLIT_SKEW_NFSR : 0u) |
            (i & 15)
        );
        cfg.mem_wait_cycles = static_cast<uint32_t>(i % 3);
        cfg.reset_before    = (i % 4 == 0); // Also tests back-to-back continuity without reset!
        h.run_lockstep_vector(cfg, rng);
    }

    // Phase 4: 5,000 deterministic randomized blits covering full parameter space
    for (int v = 0; v < 5000; ++v) {
        BlitCfg cfg{};
        fill_halftone(cfg, rng);

        cfg.x_count  = static_cast<uint16_t>(rng.range(1u, 8u));
        cfg.y_count  = static_cast<uint16_t>(rng.range(1u, 6u));
        cfg.src_xinc = rng.signed_even(-12, 12);
        cfg.src_yinc = rng.signed_even(-32, 32);
        cfg.dst_xinc = rng.signed_even(-12, 12);
        cfg.dst_yinc = rng.signed_even(-32, 32);

        // Occasionally inject odd increments to verify bit-0 masking parity
        if ((v & 15) == 0) {
            cfg.src_xinc = static_cast<int16_t>(cfg.src_xinc | 1);
            cfg.dst_yinc = static_cast<int16_t>(cfg.dst_yinc | 1);
        }

        cfg.src_addr = (rng.range(1024u, 3072u)) & 0xFFFFFFFEu;
        // 25% of random vectors force close src/dst overlap
        if ((v & 3) == 0) {
            int32_t delta = rng.signed_even(-24, 24);
            cfg.dst_addr = static_cast<uint32_t>(static_cast<int32_t>(cfg.src_addr) + delta) & 0xFFFFFFFEu;
        } else {
            cfg.dst_addr = (rng.range(1024u, 3072u)) & 0xFFFFFFFEu;
        }

        // Frequently hit 0xFFFF endmasks to exercise RMW skip vs NFSR forced RMW
        cfg.endmask1 = (rng.range(0u, 2u) == 0u) ? 0xFFFFu : static_cast<uint16_t>(rng.next() & 0xFFFFu);
        cfg.endmask2 = (rng.range(0u, 1u) == 0u) ? 0xFFFFu : static_cast<uint16_t>(rng.next() & 0xFFFFu);
        cfg.endmask3 = (rng.range(0u, 2u) == 0u) ? 0xFFFFu : static_cast<uint16_t>(rng.next() & 0xFFFFu);

        cfg.hop = static_cast<uint8_t>(rng.range(0u, 3u));
        cfg.op  = static_cast<uint8_t>(rng.range(0u, 15u));

        uint8_t hog    = (rng.range(0u, 3u) == 0u) ? 0u : DRI_BLIT_LINE_HOG; // 25% shared bus
        uint8_t smudge = (rng.range(0u, 3u) == 0u) ? DRI_BLIT_LINE_SMUDGE : 0u;
        uint8_t lnum   = static_cast<uint8_t>(rng.range(0u, 15u));
        cfg.line_ctrl  = static_cast<uint8_t>(DRI_BLIT_LINE_BUSY | hog | smudge | lnum);

        uint8_t fxsr = (rng.range(0u, 1u)) ? DRI_BLIT_SKEW_FXSR : 0u;
        uint8_t nfsr = (rng.range(0u, 1u)) ? DRI_BLIT_SKEW_NFSR : 0u;
        uint8_t sk   = static_cast<uint8_t>(rng.range(0u, 15u));
        cfg.skew     = static_cast<uint8_t>(fxsr | nfsr | sk);

        cfg.mem_wait_cycles = rng.range(0u, 2u);
        cfg.reset_before    = (v % 10 != 9); // 10% back-to-back without reset (latch continuity)

        h.run_lockstep_vector(cfg, rng);
    }

    std::printf(
        "VERILATOR_LOCKSTEP_PASS: vectors=%llu cycles=%llu "
        "src_reads=%llu dst_rmw_reads=%llu dst_writes=%llu bus_yields=%llu mismatches=0\n",
        static_cast<unsigned long long>(h.total_vectors),
        static_cast<unsigned long long>(h.total_cycles),
        static_cast<unsigned long long>(h.total_src_reads),
        static_cast<unsigned long long>(h.total_dst_rmw_reads),
        static_cast<unsigned long long>(h.total_dst_writes),
        static_cast<unsigned long long>(h.total_bus_yields)
    );
    return 0;
}
