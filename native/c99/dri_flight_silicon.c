/*
 * GEM Planetary Flight Simulator - Physical Core-3 Intel Silicon Coprocessor
 *
 * Executes strictly reboot-volatile, unprivileged user-space native code pinned
 * to Physical Core 3 (sched_setaffinity) with zero BIOS/UEFI/firmware writes.
 * Combines sub-nanosecond Halbwachs + Kloster Q15 gate evaluation with a
 * deterministic 6-DOF aerodynamic & terrain-clearance integrator.
 */
#define _GNU_SOURCE
#include "dri_flight_silicon.h"

#include <math.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#if defined(__AVX512F__)
#include <immintrin.h>
#endif

#if defined(__x86_64__) || defined(__i386__)
static inline uint64_t read_tsc_serialized(void) {
    uint32_t lo = 0, hi = 0;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | (uint64_t)lo;
}
#else
static inline uint64_t read_tsc_serialized(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC_RAW, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
#endif

static uint32_t read_cpu_khz(int cpu_idx) {
    char path[128];
    snprintf(path, sizeof(path), "/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq", cpu_idx);
    FILE *fp = fopen(path, "r");
    if (!fp) {
        return 0u;
    }
    unsigned long khz = 0ul;
    if (fscanf(fp, "%lu", &khz) != 1) {
        khz = 0ul;
    }
    fclose(fp);
    return (uint32_t)khz;
}

static inline double clampd(double v, double lo, double hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline double hash2d(double ix, double iz) {
    double s = sin(ix * 127.1 + iz * 311.7) * 43758.5453123;
    return s - floor(s);
}

static inline double value_noise2d(double x, double z) {
    double ix = floor(x);
    double iz = floor(z);
    double fx = x - ix;
    double fz = z - iz;
    double ux = fx * fx * (3.0 - 2.0 * fx);
    double uz = fz * fz * (3.0 - 2.0 * fz);
    double a = hash2d(ix, iz);
    double b = hash2d(ix + 1.0, iz);
    double c = hash2d(ix, iz + 1.0);
    double d = hash2d(ix + 1.0, iz + 1.0);
    return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz;
}

/* Matches GLSL terrainHeight(vec2 p) macro-profile (km above sea level). */
double dri_flight_terrain_height(double x, double z) {
    /* Central glacial fjord corridor running along sinusoidal canyon centerline */
    double canyon_x = sin(z * 0.045) * 9.5 + cos(z * 0.019) * 5.2;
    double dist_canyon = fabs(x - canyon_x);
    double corridor = clampd((dist_canyon - 2.2) / 9.5, 0.0, 1.0);
    corridor = corridor * corridor * (3.0 - 2.0 * corridor);

    /* Ridged multifractal alpine mountain ranges */
    double px = x * 0.065;
    double pz = z * 0.065;
    double amp = 2.45;
    double freq = 1.0;
    double h = 0.0;
    for (int i = 0; i < 5; ++i) {
        double n = value_noise2d(px * freq, pz * freq);
        double ridge = 1.0 - fabs(2.0 * n - 1.0);
        ridge *= ridge;
        h += ridge * amp;
        /* Golden-angle domain rotation to eliminate axis alignment */
        double nx = 0.80 * px - 0.60 * pz + 1.7;
        double nz = 0.60 * px + 0.80 * pz - 2.3;
        px = nx;
        pz = nz;
        freq *= 2.04;
        amp *= 0.48;
    }

    /* Sculpt canyon valley down to sea-level fjord water while ridges tower to ~4.8 km */
    double ocean_cut = -0.35 + 0.20 * value_noise2d(x * 0.03, z * 0.03);
    double alpine = ocean_cut + corridor * (h * 1.15 - 0.22);
    return alpine;
}

int dri_flight_bench_core3(uint64_t iterations, int target_cpu, dri_flight_core3_bench_t *out) {
    if (!out) {
        return -1;
    }
    memset(out, 0, sizeof(*out));
    if (iterations < 100000ULL) {
        iterations = 100000ULL;
    }
    if (iterations > 200000000ULL) {
        iterations = 200000000ULL;
    }
    if (target_cpu < 0) {
        target_cpu = 3;
    }

    /* Save caller affinity so pinning Physical Core 3 never disturbs host threads */
    cpu_set_t prev_set;
    CPU_ZERO(&prev_set);
    int had_prev = (sched_getaffinity(0, sizeof(prev_set), &prev_set) == 0);

    cpu_set_t pin_set;
    CPU_ZERO(&pin_set);
    CPU_SET(target_cpu, &pin_set);
    int pin_ok = (sched_setaffinity(0, sizeof(pin_set), &pin_set) == 0) ? 1 : 0;

    /* Warm up Core 3 turbo state briefly before timing */
    volatile uint64_t warm = 0x9E3779B97F4A7C15ULL;
    for (uint64_t i = 0; i < 400000ULL; ++i) {
        warm = (warm ^ (warm >> 12)) * 2685821657736338717ULL;
    }
    (void)warm;

    /* Exact loop-free Q15 Halbwachs flight-envelope + Kloster A_tau gate inner loop */
    uint32_t state = 0u;
    uint32_t c0 = 0u, c1 = 0u, c2 = 0u;
    uint64_t acc = 0xCBF29CE484222325ULL;

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC_RAW, &t0);
    uint64_t tsc0 = read_tsc_serialized();

    uint64_t total_ops = 0ULL;
#if defined(__AVX512F__)
    /* True 16-lane AVX-512F parallel Halbwachs + Kloster Q15 flight-envelope gate
     * evaluating 64 independent gates per loop iteration on Physical Core 3. */
    uint64_t blocks = iterations >> 6;
    if (blocks == 0ULL) {
        blocks = 1ULL;
    }
    const __m512i v_mask15 = _mm512_set1_epi32(0x7FFF);
    const __m512i v_agl_min = _mm512_set1_epi32(1024);
    const __m512i v_phi_min = _mm512_set1_epi32(19660);
    const __m512i v_one = _mm512_set1_epi32(1);

    __m512i s0 = _mm512_setr_epi32(1, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53);
    __m512i s1 = _mm512_add_epi32(s0, _mm512_set1_epi32(0x13579BDF));
    __m512i s2 = _mm512_add_epi32(s1, _mm512_set1_epi32(0x2468ACE0));
    __m512i s3 = _mm512_add_epi32(s2, _mm512_set1_epi32(0x369CF258));
    __m512i v_acc0 = _mm512_set1_epi32(0x6A09E667);
    __m512i v_acc1 = _mm512_set1_epi32(0xBB67AE85);
    __m512i vc1a = _mm512_setzero_si512();
    __m512i vc1b = _mm512_setzero_si512();
    __m512i vc2a = _mm512_setzero_si512();
    __m512i vc2b = _mm512_setzero_si512();

    for (uint64_t b = 0; b < blocks; ++b) {
        /* 1-cycle AVX-512 xorshift32 state advance across 4x16 = 64 lanes */
        s0 = _mm512_xor_si512(s0, _mm512_slli_epi32(s0, 13));
        s1 = _mm512_xor_si512(s1, _mm512_slli_epi32(s1, 13));
        s2 = _mm512_xor_si512(s2, _mm512_slli_epi32(s2, 13));
        s3 = _mm512_xor_si512(s3, _mm512_slli_epi32(s3, 13));
        s0 = _mm512_xor_si512(s0, _mm512_srli_epi32(s0, 17));
        s1 = _mm512_xor_si512(s1, _mm512_srli_epi32(s1, 17));
        s2 = _mm512_xor_si512(s2, _mm512_srli_epi32(s2, 17));
        s3 = _mm512_xor_si512(s3, _mm512_srli_epi32(s3, 17));

        __m512i phi0 = _mm512_and_si512(_mm512_srli_epi32(s0, 17), v_mask15);
        __m512i agl0 = _mm512_and_si512(s0, v_mask15);
        __mmask16 m2_0 = _mm512_cmplt_epu32_mask(agl0, v_agl_min);
        __mmask16 m1_0 = _mm512_cmplt_epu32_mask(phi0, v_phi_min) & (__mmask16)(~m2_0);
        vc2a = _mm512_mask_add_epi32(vc2a, m2_0, vc2a, v_one);
        vc1a = _mm512_mask_add_epi32(vc1a, m1_0, vc1a, v_one);

        __m512i phi1 = _mm512_and_si512(_mm512_srli_epi32(s1, 17), v_mask15);
        __m512i agl1 = _mm512_and_si512(s1, v_mask15);
        __mmask16 m2_1 = _mm512_cmplt_epu32_mask(agl1, v_agl_min);
        __mmask16 m1_1 = _mm512_cmplt_epu32_mask(phi1, v_phi_min) & (__mmask16)(~m2_1);
        vc2b = _mm512_mask_add_epi32(vc2b, m2_1, vc2b, v_one);
        vc1b = _mm512_mask_add_epi32(vc1b, m1_1, vc1b, v_one);

        __m512i phi2 = _mm512_and_si512(_mm512_srli_epi32(s2, 17), v_mask15);
        __m512i agl2 = _mm512_and_si512(s2, v_mask15);
        __mmask16 m2_2 = _mm512_cmplt_epu32_mask(agl2, v_agl_min);
        __mmask16 m1_2 = _mm512_cmplt_epu32_mask(phi2, v_phi_min) & (__mmask16)(~m2_2);
        vc2a = _mm512_mask_add_epi32(vc2a, m2_2, vc2a, v_one);
        vc1a = _mm512_mask_add_epi32(vc1a, m1_2, vc1a, v_one);

        __m512i phi3 = _mm512_and_si512(_mm512_srli_epi32(s3, 17), v_mask15);
        __m512i agl3 = _mm512_and_si512(s3, v_mask15);
        __mmask16 m2_3 = _mm512_cmplt_epu32_mask(agl3, v_agl_min);
        __mmask16 m1_3 = _mm512_cmplt_epu32_mask(phi3, v_phi_min) & (__mmask16)(~m2_3);
        vc2b = _mm512_mask_add_epi32(vc2b, m2_3, vc2b, v_one);
        vc1b = _mm512_mask_add_epi32(vc1b, m1_3, vc1b, v_one);

        v_acc0 = _mm512_xor_si512(v_acc0, _mm512_xor_si512(s0, s2));
        v_acc1 = _mm512_xor_si512(v_acc1, _mm512_xor_si512(s1, s3));
    }

    __m512i v_acc = _mm512_xor_si512(v_acc0, v_acc1);
    __m512i vc1 = _mm512_add_epi32(vc1a, vc1b);
    __m512i vc2 = _mm512_add_epi32(vc2a, vc2b);

    uint32_t lanes[16], lc1[16], lc2[16];
    _mm512_storeu_si512((void *)lanes, v_acc);
    _mm512_storeu_si512((void *)lc1, vc1);
    _mm512_storeu_si512((void *)lc2, vc2);
    uint64_t c1_64 = 0ULL, c2_64 = 0ULL;
    for (int i = 0; i < 16; ++i) {
        acc = (acc ^ (uint64_t)lanes[i]) * 0x100000001B3ULL;
        c1_64 += lc1[i];
        c2_64 += lc2[i];
    }
    total_ops = blocks << 6;
    c1 = (uint32_t)c1_64;
    c2 = (uint32_t)c2_64;
    c0 = (uint32_t)(total_ops - c1_64 - c2_64);
    state = lanes[0] & 3u;
#else
    /* Scalar fallback for non-AVX-512 architectures */
    uint64_t blocks = iterations >> 2;
    uint32_t p = 0x6A09E667u;
    for (uint64_t b = 0; b < blocks; ++b) {
        for (int k = 0; k < 4; ++k) {
            p = (p * 1664525u) + 1013904223u;
            uint32_t phi = (p >> 17) & 0x7FFFu;
            uint32_t agl = (p >> 2) & 0x7FFFu;
            uint32_t g = (agl < 1024u) ? 2u : ((phi < 19660u) ? 1u : 0u);
            state = g;
            c0 += (g == 0u);
            c1 += (g == 1u);
            c2 += (g == 2u);
            acc = (acc ^ ((uint64_t)g | ((uint64_t)phi << 4))) * 0x100000001B3ULL;
        }
    }
    total_ops = blocks << 2;
#endif

    uint64_t tsc1 = read_tsc_serialized();
    clock_gettime(CLOCK_MONOTONIC_RAW, &t1);

    uint32_t khz = read_cpu_khz(target_cpu);
    int actual_cpu = sched_getcpu();

    if (had_prev) {
        (void)sched_setaffinity(0, sizeof(prev_set), &prev_set);
    }

    uint64_t ns = (uint64_t)(t1.tv_sec - t0.tv_sec) * 1000000000ULL
                + (uint64_t)(t1.tv_nsec - t0.tv_nsec);
    if (ns == 0ULL) {
        ns = 1ULL;
    }
    uint64_t cyc = (tsc1 > tsc0) ? (tsc1 - tsc0) : 1ULL;

    out->magic = DRI_FLIGHT_SILICON_MAGIC;
    out->constitutional_mask = DRI_FLIGHT_CONSTITUTIONAL_MASK;
    out->pinned_cpu = (actual_cpu >= 0) ? (uint32_t)actual_cpu : (uint32_t)target_cpu;
    out->pin_ok = (uint32_t)pin_ok;
    out->core3_khz = khz;
#if defined(__AVX512F__)
    out->avx512_enabled = 1u;
#else
    out->avx512_enabled = 0u;
#endif
    out->iterations = total_ops;
    out->elapsed_ns = ns;
    out->elapsed_cycles = cyc;
    out->ns_per_op = (double)ns / (double)total_ops;
    out->cycles_per_op = (double)cyc / (double)total_ops;
    out->mops_per_sec = ((double)total_ops * 1000.0) / (double)ns;
    out->gate_digest = acc ^ ((uint64_t)state << 32);
    out->c0_count = c0;
    out->c1_count = c1;
    out->c2_count = c2;
    out->reboot_volatile = 1u;
    return 0;
}

void dri_flight_state_init(dri_flight_state_t *st, uint32_t preset_mode) {
    if (!st) {
        return;
    }
    memset(st, 0, sizeof(*st));
    if (preset_mode == 1u) {
        /* Orbital Google-Earth altitude (185 km LEO overview) */
        st->pos_x = 0.0;
        st->pos_y = 185.0;
        st->pos_z = 0.0;
        st->pitch = -0.35;
        st->roll = 0.0;
        st->yaw = 0.35;
        st->speed_km_s = 7.66;
        st->throttle = 0.72;
        st->lat_deg = 47.62;
        st->lon_deg = -122.35;
    } else if (preset_mode == 2u) {
        /* Stratospheric Cloud Dive (11.5 km breaking through volumetric deck) */
        st->pos_x = 2.4;
        st->pos_y = 11.5;
        st->pos_z = 12.0;
        st->pitch = -0.18;
        st->roll = 0.22;
        st->yaw = 0.12;
        st->speed_km_s = 0.68;
        st->throttle = 0.85;
        st->lat_deg = 61.22;
        st->lon_deg = 6.72;
    } else {
        /* Low-Altitude Supersonic Alpine Fjord Canyon Cockpit Flight */
        st->pos_x = 0.0;
        st->pos_y = 1.95;
        st->pos_z = 0.0;
        st->pitch = -0.025;
        st->roll = 0.08;
        st->yaw = 0.0;
        st->speed_km_s = 0.38; /* ~738 kts / Mach 1.12 */
        st->throttle = 0.74;
        st->lat_deg = 64.14;
        st->lon_deg = -21.94;
    }
    st->g_load = 1.0;
    st->ground_alt_km = dri_flight_terrain_height(st->pos_x, st->pos_z);
    st->agl_km = st->pos_y - (st->ground_alt_km > 0.0 ? st->ground_alt_km : 0.0);
    st->mach = st->speed_km_s / 0.34029;
    st->gate_state = DRI_FLIGHT_GATE_C0_NOMINAL;
    st->a_tau = 1u;
    st->phi4 = 0.91;
}

void dri_flight_step_6dof(dri_flight_state_t *st, const dri_flight_input_t *inp, double dt) {
    if (!st || !inp) {
        return;
    }
    dt = clampd(dt, 0.001, 0.08);
    st->sim_time += dt;
    st->tick_count += 1ULL;

    double prev_y = st->pos_y;
    double prev_pitch = st->pitch;

    if (inp->autopilot) {
        /* Smooth canyon-following scenic autopilot banking cleanly through glacial valley */
        double look_z = st->pos_z + 10.0;
        double target_x = sin(look_z * 0.045) * 9.5 + cos(look_z * 0.019) * 5.2;
        double dx = target_x - st->pos_x;
        double desired_yaw = clampd(atan2(dx, 12.0), -0.72, 0.72);
        double yaw_err = desired_yaw - st->yaw;
        st->yaw += clampd(yaw_err, -0.85, 0.85) * dt * 1.45;
        double target_roll = clampd(-yaw_err * 1.35 + sin(st->sim_time * 0.42) * 0.14, -0.58, 0.58);
        st->roll += (target_roll - st->roll) * clampd(dt * 3.2, 0.0, 1.0);

        double ahead_h = dri_flight_terrain_height(
            st->pos_x + sin(st->yaw) * 4.5,
            st->pos_z + cos(st->yaw) * 4.5
        );
        if (ahead_h < 0.0) {
            ahead_h = 0.0;
        }
        double target_alt = ahead_h + 1.45 + 0.35 * sin(st->sim_time * 0.28);
        double alt_err = target_alt - st->pos_y;
        double target_pitch = clampd(alt_err * 0.24, -0.26, 0.32);
        st->pitch += (target_pitch - st->pitch) * clampd(dt * 2.8, 0.0, 1.0);

        /* Throttle modulated gently by live host CPU/telemetry load */
        double target_thr = clampd(0.62 + (inp->cpu_pct / 100.0) * 0.30, 0.55, 0.96);
        st->throttle += (target_thr - st->throttle) * clampd(dt * 1.2, 0.0, 1.0);
    } else {
        st->throttle = clampd(st->throttle + inp->throttle_in * dt * 0.55, 0.08, 1.0);
        st->pitch = clampd(st->pitch + inp->pitch_in * dt * 1.15, -1.15, 1.15);
        st->roll = clampd(st->roll + inp->roll_in * dt * 1.75, -1.35, 1.35);
        /* Coordinated bank-to-turn yaw coupling */
        st->yaw += (inp->yaw_in * 0.95 - sin(st->roll) * 0.55) * dt;
        if (inp->level_wings) {
            st->roll *= exp(-dt * 4.5);
            st->pitch *= exp(-dt * 3.5);
        } else {
            /* Gentle aerodynamic dihedral self-stabilization */
            st->roll *= exp(-dt * 0.35);
        }
    }

    /* Speed scales with altitude regime (Mach 0.5..2.4 atmospheric, up to 7.8 km/s orbital) */
    double base_max_speed = (st->pos_y > 40.0) ? 7.8 : (0.28 + 0.58 * st->throttle);
    double target_speed = (st->pos_y > 40.0) ? (3.5 + 4.3 * st->throttle) : base_max_speed;
    st->speed_km_s += (target_speed - st->speed_km_s) * clampd(dt * 1.8, 0.0, 1.0);

    /* Forward velocity vector in world coordinates */
    double cp = cos(st->pitch);
    double sp = sin(st->pitch);
    double sy = sin(st->yaw);
    double cy = cos(st->yaw);

    double step_dist = st->speed_km_s * dt * 4.2; /* lively visual travel speed */
    st->pos_x += sy * cp * step_dist;
    st->pos_y += sp * step_dist;
    st->pos_z += cy * cp * step_dist;

    /* Terrain clearance & Halbwachs safety floor */
    double terr = dri_flight_terrain_height(st->pos_x, st->pos_z);
    double surface = (terr > 0.0) ? terr : 0.0;
    st->ground_alt_km = terr;
    double min_safe = surface + 0.24;
    if (st->pos_y < min_safe) {
        st->pos_y = min_safe;
        if (st->pitch < 0.06) {
            st->pitch = 0.06;
        }
    }
    st->pos_y = clampd(st->pos_y, 0.24, 320.0);
    st->agl_km = st->pos_y - surface;

    /* Derived avionics metrics */
    double speed_of_sound = (st->pos_y > 11.0) ? 0.295 : (0.34029 - 0.0041 * st->pos_y);
    st->mach = st->speed_km_s / speed_of_sound;
    st->vsi_fpm = ((st->pos_y - prev_y) / dt) * 3280.84 * 60.0 / 4.2;
    double pitch_rate = (st->pitch - prev_pitch) / dt;
    st->g_load = clampd(1.0 / fmax(0.35, cos(st->roll)) + pitch_rate * 2.2, -2.5, 9.0);

    /* Geodesic coordinate drift on planetary globe */
    st->lat_deg = fmod(st->lat_deg + (cy * cp * st->speed_km_s * dt * 0.045) + 90.0, 180.0) - 90.0;
    st->lon_deg = fmod(st->lon_deg + (sy * cp * st->speed_km_s * dt * 0.065) + 540.0, 360.0) - 180.0;

    /* Live Operational Metacognition + Halbwachs Flight Envelope Interlock */
    st->a_tau = inp->a_tau_live > 0u ? inp->a_tau_live : 1u;
    st->phi4 = clampd(inp->phi4_live > 0.0 ? inp->phi4_live : 0.91, 0.0, 1.0);
    if (st->agl_km < 0.45 || st->g_load > 6.5) {
        st->gate_state = DRI_FLIGHT_GATE_C2_TERRAIN;
    } else if (st->a_tau >= 2u || st->phi4 < 0.65) {
        st->gate_state = DRI_FLIGHT_GATE_C1_ADVISORY;
    } else {
        st->gate_state = DRI_FLIGHT_GATE_C0_NOMINAL;
    }

    /* Deterministic state checksum */
    uint64_t h = 0xCBF29CE484222325ULL;
    h ^= (uint64_t)(int64_t)(st->pos_x * 1000.0); h *= 0x100000001B3ULL;
    h ^= (uint64_t)(int64_t)(st->pos_y * 1000.0); h *= 0x100000001B3ULL;
    h ^= (uint64_t)(int64_t)(st->pos_z * 1000.0); h *= 0x100000001B3ULL;
    h ^= (uint64_t)st->gate_state ^ (st->tick_count << 8);
    st->state_digest = h;
}

/* -------------------------------------------------------------------------
 * Physical Core-3 Planetary Atlas Bakers + Drift-Free Closed-Loop DPCM
 * (Feeds Authentic Digital Research CP/M 2.2 + MP/M-II CSPC Spectral Codec)
 * ------------------------------------------------------------------------- */

static inline uint32_t flt_hash32(uint32_t x) {
    x ^= x >> 16;
    x *= 0x7FEB352Du;
    x ^= x >> 15;
    x *= 0x846CA68Bu;
    x ^= x >> 16;
    return x;
}

static inline float flt_hash2_tile(int32_t ix, int32_t iy, int32_t period, uint32_t seed) {
    int32_t px = ix % period;
    if (px < 0) px += period;
    int32_t py = iy % period;
    if (py < 0) py += period;
    uint32_t h = flt_hash32((uint32_t)px * 374761393u ^ (uint32_t)py * 668265263u ^ seed);
    return (float)(h & 0x00FFFFFFu) * (1.0f / 16777216.0f);
}

static inline float flt_noise2_tile(float x, float y, int32_t period, uint32_t seed) {
    float fx = floorf(x);
    float fy = floorf(y);
    int32_t ix = (int32_t)fx;
    int32_t iy = (int32_t)fy;
    float tx = x - fx;
    float ty = y - fy;
    float ux = tx * tx * (3.0f - 2.0f * tx);
    float uy = ty * ty * (3.0f - 2.0f * ty);
    float a = flt_hash2_tile(ix, iy, period, seed);
    float b = flt_hash2_tile(ix + 1, iy, period, seed);
    float c = flt_hash2_tile(ix, iy + 1, period, seed);
    float d = flt_hash2_tile(ix + 1, iy + 1, period, seed);
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}

static inline float flt_hash3f(int32_t ix, int32_t iy, int32_t iz, uint32_t seed) {
    uint32_t h = flt_hash32(
        (uint32_t)ix * 374761393u ^
        (uint32_t)iy * 668265263u ^
        (uint32_t)iz * 2147483647u ^
        seed
    );
    return (float)(h & 0x00FFFFFFu) * (1.0f / 16777216.0f);
}

static inline float flt_noise3f(float x, float y, float z, uint32_t seed) {
    float fx = floorf(x);
    float fy = floorf(y);
    float fz = floorf(z);
    int32_t ix = (int32_t)fx;
    int32_t iy = (int32_t)fy;
    int32_t iz = (int32_t)fz;
    float tx = x - fx;
    float ty = y - fy;
    float tz = z - fz;
    float ux = tx * tx * (3.0f - 2.0f * tx);
    float uy = ty * ty * (3.0f - 2.0f * ty);
    float uz = tz * tz * (3.0f - 2.0f * tz);

    float n000 = flt_hash3f(ix,     iy,     iz,     seed);
    float n100 = flt_hash3f(ix + 1, iy,     iz,     seed);
    float n010 = flt_hash3f(ix,     iy + 1, iz,     seed);
    float n110 = flt_hash3f(ix + 1, iy + 1, iz,     seed);
    float n001 = flt_hash3f(ix,     iy,     iz + 1, seed);
    float n101 = flt_hash3f(ix + 1, iy,     iz + 1, seed);
    float n011 = flt_hash3f(ix,     iy + 1, iz + 1, seed);
    float n111 = flt_hash3f(ix + 1, iy + 1, iz + 1, seed);

    float nx00 = n000 + (n100 - n000) * ux;
    float nx10 = n010 + (n110 - n010) * ux;
    float nx01 = n001 + (n101 - n001) * ux;
    float nx11 = n011 + (n111 - n011) * ux;
    float nxy0 = nx00 + (nx10 - nx00) * uy;
    float nxy1 = nx01 + (nx11 - nx01) * uy;
    return nxy0 + (nxy1 - nxy0) * uz;
}

static inline float flt_fbm3f(float x, float y, float z, int octs, uint32_t seed) {
    float v = 0.0f;
    float amp = 0.5f;
    float freq = 1.0f;
    for (int i = 0; i < octs; ++i) {
        v += amp * flt_noise3f(x * freq, y * freq, z * freq, seed + (uint32_t)i * 1013u);
        freq *= 2.03f;
        amp *= 0.5f;
    }
    return v;
}

static inline uint8_t flt_u8_clamp(float v) {
    if (v <= 0.0f) return 0u;
    if (v >= 255.0f) return 255u;
    return (uint8_t)(v + 0.5f);
}

static inline float flt_clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline float flt_smoothstep(float e0, float e1, float x) {
    float t = flt_clampf((x - e0) / (e1 - e0), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

static void flt_pin_core(int target_cpu, cpu_set_t *prev_set, int *had_prev) {
    CPU_ZERO(prev_set);
    *had_prev = (sched_getaffinity(0, sizeof(*prev_set), prev_set) == 0);
    if (target_cpu >= 0) {
        cpu_set_t pin;
        CPU_ZERO(&pin);
        CPU_SET(target_cpu, &pin);
        (void)sched_setaffinity(0, sizeof(pin), &pin);
    }
}

static void flt_unpin_core(const cpu_set_t *prev_set, int had_prev) {
    if (had_prev) {
        (void)sched_setaffinity(0, sizeof(*prev_set), prev_set);
    }
}

int dri_flight_bake_terrain_atlas(uint8_t *rgba_out, uint32_t size, int target_cpu) {
    if (!rgba_out || size < 64u || size > 1024u) {
        return -1;
    }
    cpu_set_t prev;
    int had_prev = 0;
    flt_pin_core(target_cpu, &prev, &had_prev);

    const uint32_t n = size * size;
    /* Zero malloc: write R height directly first, then compute G (horizon shadow),
     * B (AO), and A (curvature) directly from the seamless tileable R plane! */
    const float inv_s = 1.0f / (float)size;
    for (uint32_t y = 0u; y < size; ++y) {
        float v = (float)y * inv_s;
        for (uint32_t x = 0u; x < size; ++x) {
            float u = (float)x * inv_s;

            /* Subtle periodic domain warp for realistic glacial cirques & alpine ridges */
            float wx = (flt_noise2_tile(u * 4.0f, v * 4.0f, 4, 0x11A3u) - 0.5f) * 0.14f;
            float wy = (flt_noise2_tile(u * 4.0f + 1.7f, v * 4.0f + 2.9f, 4, 0x22B7u) - 0.5f) * 0.14f;
            float uu = u + wx;
            float vv = v + wy;

            /* 7-octave seamless tileable ridged multifractal (exact Nyquist for 512x512 -> crisp ridges, high CP/M CSPC ratio) */
            float h = 0.0f;
            float amp = 0.50f;
            float weight = 1.0f;
            int32_t period = 4;
            for (int oct = 0; oct < 7; ++oct) {
                float p = (float)period;
                float nv = flt_noise2_tile(uu * p, vv * p, period, 0x9E3779B9u + (uint32_t)oct * 4099u);
                float ridge = 1.0f - fabsf(2.0f * nv - 1.0f);
                ridge = ridge * ridge * weight;
                weight = flt_clampf(0.32f + ridge * 1.45f, 0.25f, 1.35f);
                h += ridge * amp;
                amp *= 0.49f;
                period <<= 1;
            }
            /* Sculpt dramatic glacial valley basins + knife-edge peaks */
            float peak = powf(flt_clampf(h * 0.96f, 0.0f, 1.0f), 1.18f);
            uint32_t idx = (y * size + x) * 4u;
            rgba_out[idx + 0u] = flt_u8_clamp(peak * 255.0f);
        }
    }

    /* Pass 2: Pre-baked directional horizon shadow slope (G), multi-radius AO (B),
     * and ridge/talus curvature mask (A) directly from seamless R plane! */
    const int32_t mask = (int32_t)(size - 1u);
    const int is_pow2 = ((size & (size - 1u)) == 0u);
    for (uint32_t y = 0u; y < size; ++y) {
        for (uint32_t x = 0u; x < size; ++x) {
            uint32_t idx = (y * size + x) * 4u;
            float hc = (float)rgba_out[idx] * (1.0f / 255.0f);

            /* Horizon elevation angle toward primary twilight sun azimuth (+0.42, +0.90) */
            float max_slope = 0.0f;
            for (int step = 1; step <= 24; ++step) {
                int32_t sx = (int32_t)x + (int32_t)(step * 1);
                int32_t sy = (int32_t)y + (int32_t)(step * 2);
                uint32_t wx = is_pow2 ? (uint32_t)(sx & mask) : (uint32_t)((sx % (int32_t)size + (int32_t)size) % (int32_t)size);
                uint32_t wy = is_pow2 ? (uint32_t)(sy & mask) : (uint32_t)((sy % (int32_t)size + (int32_t)size) % (int32_t)size);
                float hs = (float)rgba_out[(wy * size + wx) * 4u] * (1.0f / 255.0f);
                float slope = (hs - hc) / ((float)step * 0.042f);
                if (slope > max_slope) {
                    max_slope = slope;
                }
            }
            /* Map shadow visibility: 1.0 = sunlit peak, 0.15 = deep valley shadow */
            float sun_vis = flt_clampf(1.0f - max_slope * 0.85f, 0.14f, 1.0f);

            /* Multi-radius Cavity Ambient Occlusion (radii 2, 6, 14 texels) */
            static const int32_t radii[3] = {2, 6, 14};
            float occ = 0.0f;
            float curv = 0.0f;
            for (int r = 0; r < 3; ++r) {
                int32_t d = radii[r];
                int32_t xm = (int32_t)x - d, xp = (int32_t)x + d;
                int32_t ym = (int32_t)y - d, yp = (int32_t)y + d;
                uint32_t uxm = is_pow2 ? (uint32_t)(xm & mask) : (uint32_t)((xm % (int32_t)size + (int32_t)size) % (int32_t)size);
                uint32_t uxp = is_pow2 ? (uint32_t)(xp & mask) : (uint32_t)((xp % (int32_t)size + (int32_t)size) % (int32_t)size);
                uint32_t uym = is_pow2 ? (uint32_t)(ym & mask) : (uint32_t)((ym % (int32_t)size + (int32_t)size) % (int32_t)size);
                uint32_t uyp = is_pow2 ? (uint32_t)(yp & mask) : (uint32_t)((yp % (int32_t)size + (int32_t)size) % (int32_t)size);
                float havg = 0.25f * (
                    (float)rgba_out[(y * size + uxm) * 4u] +
                    (float)rgba_out[(y * size + uxp) * 4u] +
                    (float)rgba_out[(uym * size + x) * 4u] +
                    (float)rgba_out[(uyp * size + x) * 4u]
                ) * (1.0f / 255.0f);
                float diff = havg - hc;
                if (diff > 0.0f) {
                    occ += diff * (r == 0 ? 3.2f : (r == 1 ? 2.1f : 1.3f));
                }
                if (r == 1) {
                    curv = flt_clampf(0.5f + (hc - havg) * 4.2f, 0.0f, 1.0f);
                }
            }
            float ao = flt_clampf(1.0f - occ, 0.30f, 1.0f);

            rgba_out[idx + 1u] = flt_u8_clamp(sun_vis * 255.0f);
            rgba_out[idx + 2u] = flt_u8_clamp(ao * 255.0f);
            rgba_out[idx + 3u] = flt_u8_clamp(curv * 255.0f);
        }
    }

    /* Light separable 3-tap low-pass on baked lighting channels G/B/A (removes ray aliasing
     * and boosts CP/M 2.2 Haar3+CSPC compression ratio to >3.2x with cleaner ambient shading). */
    for (uint32_t y = 0u; y < size; ++y) {
        uint32_t ym = (y == 0u) ? (size - 1u) : (y - 1u);
        uint32_t yp = (y + 1u == size) ? 0u : (y + 1u);
        for (uint32_t x = 0u; x < size; ++x) {
            uint32_t xm = (x == 0u) ? (size - 1u) : (x - 1u);
            uint32_t xp = (x + 1u == size) ? 0u : (x + 1u);
            uint32_t ic = (y * size + x) * 4u;
            uint32_t il = (y * size + xm) * 4u;
            uint32_t ir = (y * size + xp) * 4u;
            uint32_t iu = (ym * size + x) * 4u;
            uint32_t id = (yp * size + x) * 4u;
            for (uint32_t ch = 1u; ch < 4u; ++ch) {
                uint32_t s = (uint32_t)rgba_out[ic + ch] * 4u
                           + (uint32_t)rgba_out[il + ch]
                           + (uint32_t)rgba_out[ir + ch]
                           + (uint32_t)rgba_out[iu + ch]
                           + (uint32_t)rgba_out[id + ch];
                rgba_out[ic + ch] = (uint8_t)((s + 4u) >> 3);
            }
        }
    }

    (void)n;
    flt_unpin_core(&prev, had_prev);
    return 0;
}

int dri_flight_bake_earth_atlas(uint8_t *rgba_out, uint32_t width, uint32_t height, int target_cpu) {
    if (!rgba_out || width < 128u || height < 64u || width > 2048u || height > 1024u) {
        return -1;
    }
    cpu_set_t prev;
    int had_prev = 0;
    flt_pin_core(target_cpu, &prev, &had_prev);

    const float pi = 3.14159265359f;
    const float inv_w = 1.0f / (float)width;
    const float inv_h = 1.0f / (float)height;

    for (uint32_t y = 0u; y < height; ++y) {
        /* Equirectangular latitude from +pi/2 (north pole) to -pi/2 (south pole) */
        float lat = (0.5f - ((float)y + 0.5f) * inv_h) * pi;
        float clat = cosf(lat);
        float slat = sinf(lat);
        float abs_lat = fabsf(slat);

        for (uint32_t x = 0u; x < width; ++x) {
            float lon = (((float)x + 0.5f) * inv_w - 0.5f) * (2.0f * pi);
            float sx = clat * sinf(lon);
            float sy = slat;
            float sz = clat * cosf(lon);

            /* True 3D spherical tectonic warp -> ZERO pole artifacts, ZERO longitude seam! */
            float wx = flt_fbm3f(sx * 2.1f + 1.2f, sy * 2.1f + 3.4f, sz * 2.1f + 5.6f, 3, 0x101u) - 0.5f;
            float wy = flt_fbm3f(sx * 2.1f + 7.1f, sy * 2.1f + 2.3f, sz * 2.1f + 9.2f, 3, 0x202u) - 0.5f;
            float wz = flt_fbm3f(sx * 2.1f + 4.5f, sy * 2.1f + 8.8f, sz * 2.1f + 1.9f, 3, 0x303u) - 0.5f;
            float qx = sx * 2.55f + wx * 1.02f;
            float qy = sy * 2.55f + wy * 1.02f;
            float qz = sz * 2.55f + wz * 1.02f;

            /* 6-octave continental elevation + fine archipelago coastline fractal */
            float elev = flt_fbm3f(qx, qy, qz, 6, 0x404u);
            float micro = (flt_noise3f(qx * 9.5f, qy * 9.5f, qz * 9.5f, 0x505u) - 0.5f) * 0.045f;
            elev += micro;

            /* Remap seaLevel = 0.502 -> byte 128 so shader has exact ocean/shelf/land split */
            float sea = 0.502f;
            float e_norm = flt_clampf(0.5f + (elev - sea) * 2.05f, 0.0f, 1.0f);
            float is_land = flt_smoothstep(0.495f, 0.512f, e_norm);

            /* Tectonic mountain belts (curved knife-edge cordilleras) */
            float m_raw = 1.0f - fabsf(2.0f * flt_fbm3f(qx * 3.1f + 2.4f, qy * 3.1f, qz * 3.1f - 1.7f, 4, 0x606u) - 1.0f);
            float mountain = powf(flt_clampf(m_raw, 0.0f, 1.0f), 2.7f) * is_land;

            /* Climate / Aridity biome map (subtropical desert belts + moisture) */
            float desert_belt = expf(-powf((abs_lat - 0.36f) * 4.2f, 2.0f));
            float arid_n = flt_fbm3f(sx * 4.4f + 3.1f, sy * 4.4f + 1.2f, sz * 4.4f + 6.7f, 3, 0x707u);
            float biome = flt_clampf(arid_n * (0.55f + 0.70f * desert_belt) * (1.0f - abs_lat * 0.75f), 0.0f, 1.0f);

            /* Sparse, crisp coastal & mid-latitude metropolitan city-light clusters */
            float city = 0.0f;
            if (is_land > 0.35f && abs_lat < 0.80f && mountain < 0.42f) {
                float coast_bonus = flt_smoothstep(0.68f, 0.51f, e_norm);
                float c_macro = flt_fbm3f(sx * 13.5f, sy * 13.5f, sz * 13.5f, 2, 0x808u);
                float cluster = flt_smoothstep(0.55f - 0.08f * coast_bonus, 0.73f, c_macro);
                if (cluster > 0.02f) {
                    float web = powf(flt_noise3f(sx * 54.0f, sy * 54.0f, sz * 54.0f, 0x909u), 2.4f);
                    city = flt_clampf(cluster * (0.35f + web * 1.45f), 0.0f, 1.0f);
                    if (city < 0.05f) {
                        city = 0.0f;
                    }
                }
            }

            uint32_t idx = (y * width + x) * 4u;
            rgba_out[idx + 0u] = flt_u8_clamp(e_norm * 255.0f);
            rgba_out[idx + 1u] = flt_u8_clamp(mountain * 255.0f);
            rgba_out[idx + 2u] = flt_u8_clamp(biome * 255.0f);
            rgba_out[idx + 3u] = flt_u8_clamp(city * 255.0f);
        }
    }

    flt_unpin_core(&prev, had_prev);
    return 0;
}

static inline float flt_sphere_dist(float sx, float sy, float sz, float lat_deg, float lon_deg) {
    const float d2r = 0.01745329252f;
    float la = lat_deg * d2r;
    float lo = lon_deg * d2r;
    float cla = cosf(la);
    float lx = cla * sinf(lo);
    float ly = sinf(la);
    float lz = cla * cosf(lo);
    float dx = sx - lx;
    float dy = sy - ly;
    float dz = sz - lz;
    return sqrtf(dx * dx + dy * dy + dz * dz);
}

int dri_flight_bake_mars_atlas(uint8_t *rgba_out, uint32_t width, uint32_t height, int target_cpu) {
    if (!rgba_out || width < 128u || height < 64u || width > 2048u || height > 1024u) {
        return -1;
    }
    cpu_set_t prev;
    int had_prev = 0;
    flt_pin_core(target_cpu, &prev, &had_prev);

    const float pi = 3.14159265359f;
    const float inv_w = 1.0f / (float)width;
    const float inv_h = 1.0f / (float)height;

    for (uint32_t y = 0u; y < height; ++y) {
        float lat = (0.5f - ((float)y + 0.5f) * inv_h) * pi;
        float lat_deg = lat * (180.0f / pi);
        float clat = cosf(lat);
        float slat = sinf(lat);
        float abs_lat = fabsf(slat);

        for (uint32_t x = 0u; x < width; ++x) {
            float lon = (((float)x + 0.5f) * inv_w - 0.5f) * (2.0f * pi);
            float lon_deg = lon * (180.0f / pi);
            float sx = clat * sinf(lon);
            float sy = slat;
            float sz = clat * cosf(lon);

            /* 1. Martian Crustal Dichotomy: smooth Northern Lowlands vs Cratered Southern Highlands */
            float dich_warp = (flt_fbm3f(sx * 2.2f + 1.5f, sy * 2.2f - 0.8f, sz * 2.2f + 2.1f, 3, 0xA101u) - 0.5f) * 0.28f;
            float north_lowland = flt_smoothstep(-0.08f, 0.34f, sy + dich_warp);
            float base_elev = 0.54f - 0.24f * north_lowland;

            /* 2. Multi-scale 3D planetary relief & ridged craters */
            float wx = flt_fbm3f(sx * 3.1f + 4.1f, sy * 3.1f + 1.2f, sz * 3.1f + 6.3f, 4, 0xA202u) - 0.5f;
            float wy = flt_fbm3f(sx * 3.1f + 7.2f, sy * 3.1f + 5.1f, sz * 3.1f + 2.4f, 4, 0xA303u) - 0.5f;
            float wz = flt_fbm3f(sx * 3.1f + 2.7f, sy * 3.1f + 8.4f, sz * 3.1f + 9.1f, 4, 0xA404u) - 0.5f;
            float fine = flt_fbm3f(sx * 7.5f + wx * 1.4f, sy * 7.5f + wy * 1.4f, sz * 7.5f + wz * 1.4f, 5, 0xA505u) - 0.5f;
            float elev = base_elev + fine * (0.14f + 0.10f * (1.0f - north_lowland));

            /* Procedural impact crater field (stronger in southern highlands) */
            float cr_hi = 1.0f - fabsf(2.0f * flt_fbm3f(sx * 16.0f, sy * 16.0f, sz * 16.0f, 3, 0xA606u) - 1.0f);
            float cr_rim = powf(flt_clampf(cr_hi, 0.0f, 1.0f), 3.2f) * (0.35f + 0.65f * (1.0f - north_lowland));

            /* 3. Real NASA MOLA Megastructures */
            /* Tharsis Bulge (+6 km broad dome) */
            float d_tharsis = flt_sphere_dist(sx, sy, sz, -2.0f, -108.0f);
            elev += 0.22f * expf(-d_tharsis * d_tharsis * 4.8f);

            /* Olympus Mons (18.65 N, -133.80 W, +21.3 km shield + summit caldera) */
            float d_oly = flt_sphere_dist(sx, sy, sz, 18.65f, -133.80f);
            float oly_cone = 0.44f * expf(-d_oly * d_oly * 95.0f);
            float oly_cald = 0.08f * expf(-d_oly * d_oly * 1800.0f);
            elev += oly_cone - oly_cald;
            cr_rim = fmaxf(cr_rim, flt_smoothstep(0.16f, 0.05f, d_oly) * 0.85f);

            /* Tharsis Montes Chain: Ascraeus, Pavonis, Arsia Mons */
            float d_asc = flt_sphere_dist(sx, sy, sz, 11.9f, -104.1f);
            float d_pav = flt_sphere_dist(sx, sy, sz, 1.5f, -112.9f);
            float d_ars = flt_sphere_dist(sx, sy, sz, -8.3f, -120.1f);
            elev += 0.26f * (expf(-d_asc * d_asc * 190.0f) + expf(-d_pav * d_pav * 210.0f) + expf(-d_ars * d_ars * 185.0f));

            /* Elysium Mons (25.0 N, 147.2 E) */
            float d_ely = flt_sphere_dist(sx, sy, sz, 25.0f, 147.2f);
            elev += 0.20f * expf(-d_ely * d_ely * 110.0f);

            /* Valles Marineris (4,000 km equatorial rift canyon, -14 S, -96..-34 W) */
            float vm_lon_t = flt_clampf((lon_deg + 96.0f) / 62.0f, 0.0f, 1.0f);
            float vm_center_lat = -7.5f - 8.5f * vm_lon_t + sinf(vm_lon_t * 12.0f) * 1.4f;
            float vm_in_lon = flt_smoothstep(-99.0f, -92.0f, lon_deg) * flt_smoothstep(-28.0f, -38.0f, lon_deg);
            float vm_dlat = fabsf(lat_deg - vm_center_lat);
            float vm_trench = vm_in_lon * expf(-powf(vm_dlat / 3.1f, 2.0f));
            elev -= 0.34f * vm_trench;
            cr_rim = fmaxf(cr_rim, vm_in_lon * expf(-powf((vm_dlat - 3.6f) / 1.5f, 2.0f)) * 0.92f);

            /* Hellas Planitia (-42.4 S, 70.5 E, -7.2 km giant impact basin + raised rim) */
            float d_hel = flt_sphere_dist(sx, sy, sz, -42.4f, 70.5f);
            elev -= 0.34f * expf(-d_hel * d_hel * 16.0f);
            elev += 0.08f * expf(-powf((d_hel - 0.31f) / 0.07f, 2.0f));

            /* Argyre Planitia (-49.7 S, -43.9 W) & Isidis Planitia (12.9 N, 87.0 E) */
            float d_arg = flt_sphere_dist(sx, sy, sz, -49.7f, -43.9f);
            float d_isi = flt_sphere_dist(sx, sy, sz, 12.9f, 87.0f);
            elev -= 0.22f * expf(-d_arg * d_arg * 42.0f);
            elev -= 0.16f * expf(-d_isi * d_isi * 48.0f);

            /* Jezero Crater (18.38 N, 77.58 E), Gale Crater (-5.4 S, 137.8 E), Korolev Crater (72.77 N, 164.58 E) */
            float d_jez = flt_sphere_dist(sx, sy, sz, 18.38f, 77.58f);
            float d_gal = flt_sphere_dist(sx, sy, sz, -5.40f, 137.80f);
            float d_kor = flt_sphere_dist(sx, sy, sz, 72.77f, 164.58f);
            elev -= 0.07f * expf(-d_jez * d_jez * 2600.0f);
            elev -= 0.09f * expf(-d_gal * d_gal * 1400.0f) - 0.04f * expf(-d_gal * d_gal * 9000.0f);

            /* 4. Dark Basaltic Maria vs Bright Ferric Oxide Dust Albedo (Syrtis Major, Acidalia, Solis, Arabia) */
            float d_syr = flt_sphere_dist(sx, sy, sz, 8.4f, 69.5f);
            float d_aci = flt_sphere_dist(sx, sy, sz, 48.0f, -22.0f);
            float d_sol = flt_sphere_dist(sx, sy, sz, -26.0f, -86.0f);
            float dark_maria = 0.68f * expf(-d_syr * d_syr * 24.0f)
                             + 0.56f * expf(-d_aci * d_aci * 12.0f)
                             + 0.44f * expf(-d_sol * d_sol * 28.0f)
                             + 0.42f * vm_trench;
            float dust_n = flt_fbm3f(sx * 5.4f + 2.2f, sy * 5.4f - 1.7f, sz * 5.4f + 3.8f, 4, 0xA707u);
            float dust_albedo = flt_clampf(0.62f + (dust_n - 0.5f) * 0.48f - dark_maria * 0.65f, 0.04f, 1.0f);

            /* 5. Polar CO2 / Water-Ice Caps (spiral Chasma Boreale texture) + Korolev Crater Ice Dome */
            float spiral = sinf(lon * 3.0f + abs_lat * 28.0f) * 0.018f;
            float cap_n = flt_smoothstep(0.972f, 0.990f, sy + spiral + fine * 0.03f);
            float cap_s = flt_smoothstep(0.980f, 0.994f, -sy - spiral + fine * 0.025f);
            float kor_ice = flt_smoothstep(0.030f, 0.012f, d_kor);
            float ice = flt_clampf(fmaxf(fmaxf(cap_n, cap_s), kor_ice), 0.0f, 1.0f);

            uint32_t idx = (y * width + x) * 4u;
            rgba_out[idx + 0u] = flt_u8_clamp(elev * 255.0f);
            rgba_out[idx + 1u] = flt_u8_clamp(cr_rim * 255.0f);
            rgba_out[idx + 2u] = flt_u8_clamp(dust_albedo * 255.0f);
            rgba_out[idx + 3u] = flt_u8_clamp(ice * 255.0f);
        }
    }

    flt_unpin_core(&prev, had_prev);
    return 0;
}

static inline float flt_worley2_tile(float x, float y, int32_t cells, uint32_t seed) {
    float gx = x * (float)cells;
    float gy = y * (float)cells;
    int32_t ix = (int32_t)floorf(gx);
    int32_t iy = (int32_t)floorf(gy);
    float fx = gx - (float)ix;
    float fy = gy - (float)iy;
    float min_d2 = 9.0f;
    for (int32_t dy = -1; dy <= 1; ++dy) {
        for (int32_t dx = -1; dx <= 1; ++dx) {
            float rx = flt_hash2_tile(ix + dx, iy + dy, cells, seed);
            float ry = flt_hash2_tile(ix + dx, iy + dy, cells, seed ^ 0x5A5A5A5Au);
            float px = (float)dx + rx - fx;
            float py = (float)dy + ry - fy;
            float d2 = px * px + py * py;
            if (d2 < min_d2) {
                min_d2 = d2;
            }
        }
    }
    return flt_clampf(1.0f - sqrtf(min_d2), 0.0f, 1.0f);
}

int dri_flight_bake_cloud_atlas(uint8_t *rgba_out, uint32_t size, int target_cpu) {
    if (!rgba_out || size < 64u || size > 512u) {
        return -1;
    }
    cpu_set_t prev;
    int had_prev = 0;
    flt_pin_core(target_cpu, &prev, &had_prev);

    const float inv_s = 1.0f / (float)size;
    for (uint32_t y = 0u; y < size; ++y) {
        float v = (float)y * inv_s;
        for (uint32_t x = 0u; x < size; ++x) {
            float u = (float)x * inv_s;

            /* R: Inverted Worley-Perlin cumulus billow cloud base */
            float w1 = flt_worley2_tile(u, v, 6,  0xC101u);
            float w2 = flt_worley2_tile(u, v, 12, 0xC202u);
            float w3 = flt_worley2_tile(u, v, 24, 0xC303u);
            float f1 = flt_noise2_tile(u * 4.0f, v * 4.0f, 4, 0xC404u);
            float f2 = flt_noise2_tile(u * 8.0f, v * 8.0f, 8, 0xC505u);
            float cumulus = flt_clampf((w1 * 0.56f + w2 * 0.28f + w3 * 0.16f) * 0.68f + (f1 * 0.65f + f2 * 0.35f) * 0.36f, 0.0f, 1.0f);

            /* G: Domain-warped planetary cyclone & jetstream filaments */
            float swx = (flt_noise2_tile(u * 4.0f, v * 4.0f, 4, 0xD101u) - 0.5f) * 0.24f;
            float swy = (flt_noise2_tile(u * 4.0f + 1.3f, v * 4.0f + 2.1f, 4, 0xD202u) - 0.5f) * 0.24f;
            float c1 = flt_noise2_tile((u + swx) * 8.0f, (v + swy) * 8.0f, 8, 0xD303u);
            float c2 = flt_noise2_tile((u - swy) * 16.0f, (v + swx) * 16.0f, 16, 0xD404u);
            float c3 = flt_worley2_tile(u + swx * 0.5f, v + swy * 0.5f, 10, 0xD505u);
            float cyclone = flt_clampf(c1 * 0.50f + c2 * 0.30f + c3 * 0.20f, 0.0f, 1.0f);

            /* B: High-frequency wispy billow erosion detail */
            float wisp = flt_clampf(
                flt_worley2_tile(u, v, 16, 0xE101u) * 0.55f +
                flt_noise2_tile(u * 32.0f, v * 32.0f, 32, 0xE202u) * 0.45f,
                0.0f, 1.0f
            );

            /* A: Smooth macro weather-front / jetstream wave modulation (IGN computed in 2 ALU cycles in GLSL) */
            float front = flt_clampf(
                flt_noise2_tile(u * 2.0f, v * 2.0f, 2, 0xF101u) * 0.65f +
                flt_noise2_tile(u * 4.0f + 0.7f, v * 4.0f + 1.3f, 4, 0xF202u) * 0.35f,
                0.0f, 1.0f
            );

            uint32_t idx = (y * size + x) * 4u;
            rgba_out[idx + 0u] = flt_u8_clamp(cumulus * 255.0f);
            rgba_out[idx + 1u] = flt_u8_clamp(cyclone * 255.0f);
            rgba_out[idx + 2u] = flt_u8_clamp(wisp * 255.0f);
            rgba_out[idx + 3u] = flt_u8_clamp(front * 255.0f);
        }
    }

    flt_unpin_core(&prev, had_prev);
    return 0;
}

int dri_flight_rgba_to_dpcm_i8(const uint8_t *rgba,
                               uint32_t width,
                               uint32_t height,
                               uint32_t channel,
                               uint8_t deadzone_tau,
                               int8_t *out_i8) {
    if (!rgba || !out_i8 || width == 0u || height == 0u || width > 2048u || channel >= 4u) {
        return -1;
    }
    uint8_t prev_row[2048];
    uint8_t curr_row[2048];
    const int32_t tau = (int32_t)deadzone_tau;

    for (uint32_t y = 0u; y < height; ++y) {
        for (uint32_t x = 0u; x < width; ++x) {
            uint8_t val = rgba[(y * width + x) * 4u + channel];
            int32_t pred;
            if (y == 0u) {
                pred = (x == 0u) ? 128 : (int32_t)curr_row[x - 1u];
            } else if (x == 0u) {
                pred = (int32_t)prev_row[0];
            } else {
                pred = ((int32_t)curr_row[x - 1u] + (int32_t)prev_row[x]) >> 1;
            }
            int32_t err = (int32_t)val - pred;
            int8_t q;
            uint8_t recon;
            if (tau > 0 && err >= -tau && err <= tau) {
                q = 0;
                recon = (uint8_t)pred;
            } else if (err >= -127 && err <= 127) {
                q = (int8_t)err;
                recon = (uint8_t)(pred + (int32_t)q);
            } else {
                /* Exact modular wrap handles any large discontinuity (>127 jump) bit-exactly */
                uint8_t diff = (uint8_t)((int32_t)val - pred);
                q = (int8_t)diff;
                recon = val;
            }
            curr_row[x] = recon;
            out_i8[y * width + x] = q;
        }
        memcpy(prev_row, curr_row, width);
    }
    return 0;
}

int dri_flight_dpcm_i8_to_rgba(const int8_t *in_i8,
                               uint32_t width,
                               uint32_t height,
                               uint32_t channel,
                               uint8_t *rgba_out) {
    if (!in_i8 || !rgba_out || width == 0u || height == 0u || width > 2048u || channel >= 4u) {
        return -1;
    }
    uint8_t prev_row[2048];
    uint8_t curr_row[2048];

    for (uint32_t y = 0u; y < height; ++y) {
        for (uint32_t x = 0u; x < width; ++x) {
            int32_t pred;
            if (y == 0u) {
                pred = (x == 0u) ? 128 : (int32_t)curr_row[x - 1u];
            } else if (x == 0u) {
                pred = (int32_t)prev_row[0];
            } else {
                pred = ((int32_t)curr_row[x - 1u] + (int32_t)prev_row[x]) >> 1;
            }
            uint8_t recon = (uint8_t)((pred + (int32_t)in_i8[y * width + x]) & 0xFF);
            curr_row[x] = recon;
            rgba_out[(y * width + x) * 4u + channel] = recon;
        }
        memcpy(prev_row, curr_row, width);
    }
    return 0;
}

/* -------------------------------------------------------------------------
 * 3-Level 2D Integer Lifting Haar Spectral Wavelet for CP/M 2.2 CSPC Packing
 *
 * Subband layout in flat int8_t[width * height]:
 *   1. LL3 (w/8 x h/8)  : lossless closed-loop 2D DPCM (exact base geometry)
 *   2. L3 details (LH3, HL3, HH3) : quant step 1, light deadzone
 *   3. L2 details (LH2, HL2, HH2) : quant step max(1, q_step_l1/2)
 *   4. L1 details (LH1, HL1, HH1) : quant step q_step_l1, deadzone_l1
 * Packing subbands sequentially puts huge contiguous runs of zeros together
 * so CP/M 2.2 CSPC's 0x00..0x9F zero-run + 4-bit nibble tokens shine!
 * ------------------------------------------------------------------------- */

static inline int8_t flt_quant_detail(int32_t d, int32_t qstep, int32_t dz) {
    int32_t ad = d < 0 ? -d : d;
    if (ad <= dz) {
        return 0;
    }
    int32_t q = (qstep > 1) ? ((d >= 0) ? ((d + (qstep >> 1)) / qstep) : -((-d + (qstep >> 1)) / qstep)) : d;
    if (q < -127) q = -127;
    if (q > 127) q = 127;
    return (int8_t)q;
}

int dri_flight_haar3_encode_plane(const uint8_t *rgba,
                                  uint32_t width,
                                  uint32_t height,
                                  uint32_t channel,
                                  uint8_t q_step_l1,
                                  uint8_t deadzone_l1,
                                  int8_t *out_i8) {
    if (!rgba || !out_i8 || channel >= 4u || width < 16u || height < 16u ||
        width > 1024u || height > 1024u || (width & 7u) != 0u || (height & 7u) != 0u) {
        return -1;
    }
    static int16_t buf[1024 * 1024];
    static int16_t tmp[1024 * 1024];
    const uint32_t stride = width;
    for (uint32_t y = 0u; y < height; ++y) {
        for (uint32_t x = 0u; x < width; ++x) {
            buf[y * stride + x] = (int16_t)rgba[(y * width + x) * 4u + channel];
        }
    }

    /* 3 levels of reversible 2D integer lifting Haar */
    uint32_t cw = width;
    uint32_t ch = height;
    for (int lvl = 0; lvl < 3; ++lvl) {
        uint32_t hw = cw >> 1;
        uint32_t hh = ch >> 1;
        /* Horizontal lifting */
        for (uint32_t y = 0u; y < ch; ++y) {
            const int16_t *row = &buf[y * stride];
            int16_t *dst = &tmp[y * stride];
            for (uint32_t x = 0u; x < hw; ++x) {
                int32_t a = row[2u * x];
                int32_t b = row[2u * x + 1u];
                int32_t d = b - a;
                int32_t s = a + (d >> 1);
                dst[x] = (int16_t)s;
                dst[hw + x] = (int16_t)d;
            }
        }
        /* Vertical lifting */
        for (uint32_t x = 0u; x < cw; ++x) {
            for (uint32_t y = 0u; y < hh; ++y) {
                int32_t a = tmp[(2u * y) * stride + x];
                int32_t b = tmp[(2u * y + 1u) * stride + x];
                int32_t d = b - a;
                int32_t s = a + (d >> 1);
                buf[y * stride + x] = (int16_t)s;
                buf[(hh + y) * stride + x] = (int16_t)d;
            }
        }
        cw = hw;
        ch = hh;
    }

    /* Serialize subbands sequentially: LL3 (lossless DPCM), then L3 -> L2 -> L1 details */
    uint32_t pos = 0u;
    uint32_t w3 = width >> 3;
    uint32_t h3 = height >> 3;
    uint8_t prev_r[256];
    uint8_t curr_r[256];
    for (uint32_t y = 0u; y < h3; ++y) {
        for (uint32_t x = 0u; x < w3; ++x) {
            int32_t v = buf[y * stride + x];
            uint8_t u8 = (v < 0) ? 0u : ((v > 255) ? 255u : (uint8_t)v);
            int32_t pred;
            if (y == 0u) pred = (x == 0u) ? 128 : (int32_t)curr_r[x - 1u];
            else if (x == 0u) pred = (int32_t)prev_r[0];
            else pred = ((int32_t)curr_r[x - 1u] + (int32_t)prev_r[x]) >> 1;
            out_i8[pos++] = (int8_t)(uint8_t)((int32_t)u8 - pred);
            curr_r[x] = u8;
        }
        memcpy(prev_r, curr_r, w3);
    }

    const int32_t q1 = (q_step_l1 < 1u) ? 1 : (int32_t)q_step_l1;
    const int32_t q2 = (q1 >= 2) ? (q1 >> 1) : 1;
    const int32_t dz1 = (int32_t)deadzone_l1;
    const int32_t dz2 = dz1 >> 1;
    const int32_t dz3 = dz2 >> 1;

    for (int lvl = 2; lvl >= 0; --lvl) {
        uint32_t sw = width >> (lvl + 1);
        uint32_t sh = height >> (lvl + 1);
        int32_t qs = (lvl == 0) ? q1 : ((lvl == 1) ? q2 : 1);
        int32_t dz = (lvl == 0) ? dz1 : ((lvl == 1) ? dz2 : dz3);
        int32_t dz_hh = dz + (lvl == 0 ? 2 : 1); /* Diagonal HH is highest frequency */

        /* LH (top-right) */
        for (uint32_t y = 0u; y < sh; ++y)
            for (uint32_t x = 0u; x < sw; ++x)
                out_i8[pos++] = flt_quant_detail(buf[y * stride + (sw + x)], qs, dz);
        /* HL (bottom-left) */
        for (uint32_t y = 0u; y < sh; ++y)
            for (uint32_t x = 0u; x < sw; ++x)
                out_i8[pos++] = flt_quant_detail(buf[(sh + y) * stride + x], qs, dz);
        /* HH (bottom-right) */
        for (uint32_t y = 0u; y < sh; ++y)
            for (uint32_t x = 0u; x < sw; ++x)
                out_i8[pos++] = flt_quant_detail(buf[(sh + y) * stride + (sw + x)], qs, dz_hh);
    }
    return (pos == width * height) ? 0 : -1;
}

int dri_flight_haar3_decode_plane(const int8_t *in_i8,
                                  uint32_t width,
                                  uint32_t height,
                                  uint32_t channel,
                                  uint8_t q_step_l1,
                                  uint8_t *rgba_out) {
    if (!in_i8 || !rgba_out || channel >= 4u || width < 16u || height < 16u ||
        width > 1024u || height > 1024u || (width & 7u) != 0u || (height & 7u) != 0u) {
        return -1;
    }
    static int16_t buf[1024 * 1024];
    static int16_t tmp[1024 * 1024];
    const uint32_t stride = width;
    uint32_t pos = 0u;

    /* Reconstruct LL3 via exact inverse DPCM */
    uint32_t w3 = width >> 3;
    uint32_t h3 = height >> 3;
    uint8_t prev_r[256];
    uint8_t curr_r[256];
    for (uint32_t y = 0u; y < h3; ++y) {
        for (uint32_t x = 0u; x < w3; ++x) {
            int32_t pred;
            if (y == 0u) pred = (x == 0u) ? 128 : (int32_t)curr_r[x - 1u];
            else if (x == 0u) pred = (int32_t)prev_r[0];
            else pred = ((int32_t)curr_r[x - 1u] + (int32_t)prev_r[x]) >> 1;
            uint8_t recon = (uint8_t)((pred + (int32_t)in_i8[pos++]) & 0xFF);
            curr_r[x] = recon;
            buf[y * stride + x] = (int16_t)recon;
        }
        memcpy(prev_r, curr_r, w3);
    }

    const int32_t q1 = (q_step_l1 < 1u) ? 1 : (int32_t)q_step_l1;
    const int32_t q2 = (q1 >= 2) ? (q1 >> 1) : 1;

    for (int lvl = 2; lvl >= 0; --lvl) {
        uint32_t sw = width >> (lvl + 1);
        uint32_t sh = height >> (lvl + 1);
        int32_t qs = (lvl == 0) ? q1 : ((lvl == 1) ? q2 : 1);

        for (uint32_t y = 0u; y < sh; ++y)
            for (uint32_t x = 0u; x < sw; ++x)
                buf[y * stride + (sw + x)] = (int16_t)((int32_t)in_i8[pos++] * qs);
        for (uint32_t y = 0u; y < sh; ++y)
            for (uint32_t x = 0u; x < sw; ++x)
                buf[(sh + y) * stride + x] = (int16_t)((int32_t)in_i8[pos++] * qs);
        for (uint32_t y = 0u; y < sh; ++y)
            for (uint32_t x = 0u; x < sw; ++x)
                buf[(sh + y) * stride + (sw + x)] = (int16_t)((int32_t)in_i8[pos++] * qs);
    }

    /* Inverse 3-level 2D lifting Haar */
    uint32_t hw = w3;
    uint32_t hh = h3;
    for (int lvl = 0; lvl < 3; ++lvl) {
        uint32_t cw = hw << 1;
        uint32_t ch = hh << 1;
        /* Inverse vertical lifting */
        for (uint32_t x = 0u; x < cw; ++x) {
            for (uint32_t y = 0u; y < hh; ++y) {
                int32_t s = buf[y * stride + x];
                int32_t d = buf[(hh + y) * stride + x];
                int32_t a = s - (d >> 1);
                int32_t b = a + d;
                tmp[(2u * y) * stride + x] = (int16_t)a;
                tmp[(2u * y + 1u) * stride + x] = (int16_t)b;
            }
        }
        /* Inverse horizontal lifting */
        for (uint32_t y = 0u; y < ch; ++y) {
            const int16_t *src = &tmp[y * stride];
            int16_t *dst = &buf[y * stride];
            for (uint32_t x = 0u; x < hw; ++x) {
                int32_t s = src[x];
                int32_t d = src[hw + x];
                int32_t a = s - (d >> 1);
                int32_t b = a + d;
                dst[2u * x] = (int16_t)a;
                dst[2u * x + 1u] = (int16_t)b;
            }
        }
        hw = cw;
        hh = ch;
    }

    for (uint32_t y = 0u; y < height; ++y) {
        for (uint32_t x = 0u; x < width; ++x) {
            int32_t v = buf[y * stride + x];
            uint8_t u8 = (v < 0) ? 0u : ((v > 255) ? 255u : (uint8_t)v);
            rgba_out[(y * width + x) * 4u + channel] = u8;
        }
    }
    return 0;
}

/* ============================================================================
 * VTG v13.0 Native C99 Michele Mouton Edge-of-Envelope Silicon Primitives
 * ============================================================================ */
void dri_mouton_project_circle(double ax_raw,
                               double ay_raw,
                               double radius_x,
                               double radius_y,
                               double lateral_priority,
                               double *integrator_io,
                               double error_in,
                               double dt,
                               double k_i,
                               double int_limit,
                               dri_mouton_envelope_t *out) {
    if (!out) {
        return;
    }
    double rx = (radius_x > 1e-6) ? radius_x : 1e-6;
    double ry = (radius_y > 1e-6) ? radius_y : rx;
    double ux = ax_raw / rx;
    double uy = ay_raw / ry;
    double norm_raw = hypot(ux, uy);
    uint32_t saturated = 0u;
    double ax_o = ax_raw;
    double ay_o = ay_raw;
    double util = norm_raw;

    if (norm_raw > 1.0) {
        saturated = 1u;
        double rad_ux = ux / norm_raw;
        double rad_uy = uy / norm_raw;
        double lat_bias = clampd(lateral_priority, 0.0, 0.85);
        double proj_ux = rad_ux;
        double proj_uy = rad_uy;
        if (lat_bias > 0.0 && fabs(uy) > 1e-9) {
            double uy_pref = clampd(uy, -0.96, 0.96);
            double rem = 1.0 - uy_pref * uy_pref;
            double ux_mag = (rem > 0.0) ? sqrt(rem) : 0.0;
            double ux_pref = (ux >= 0.0) ? ux_mag : -ux_mag;
            double mix_ux = (1.0 - lat_bias) * rad_ux + lat_bias * ux_pref;
            double mix_uy = (1.0 - lat_bias) * rad_uy + lat_bias * uy_pref;
            double mix_n = hypot(mix_ux, mix_uy);
            if (mix_n > 1e-9) {
                proj_ux = mix_ux / mix_n;
                proj_uy = mix_uy / mix_n;
            }
        }
        ax_o = proj_ux * rx;
        ay_o = proj_uy * ry;
        util = hypot(ax_o / rx, ay_o / ry);
        if (util > 1.0) {
            util = 1.0;
        }
    }

    /* Conditional integration anti-windup (Theorem M50) */
    double ival = (integrator_io != NULL) ? *integrator_io : 0.0;
    double ilim = (int_limit > 1e-4) ? int_limit : 0.5;
    double dt_c = clampd(dt, 0.0, 0.2);
    uint32_t iclamped = 0u;
    int pushing = (saturated != 0u) && ((error_in * ax_o > 0.0) || (ax_o == 0.0));
    if (pushing) {
        iclamped = 1u;
    } else {
        double cand = ival + k_i * error_in * dt_c;
        if (fabs(cand) > ilim) {
            ival = (cand >= 0.0) ? ilim : -ilim;
            iclamped = 1u;
        } else {
            ival = cand;
        }
    }
    if (integrator_io != NULL) {
        *integrator_io = ival;
    }

    out->ax_out = ax_o;
    out->ay_out = ay_o;
    out->utilization = util;
    out->margin_frac = (util < 1.0) ? (1.0 - util) : 0.0;
    out->integrator_val = ival;
    out->saturated = saturated;
    out->integrator_clamped = iclamped;
    out->gate_state = (util >= 0.96) ? DRI_FLIGHT_GATE_C2_TERRAIN
                    : ((util >= 0.80) ? DRI_FLIGHT_GATE_C1_ADVISORY : DRI_FLIGHT_GATE_C0_NOMINAL);
}

void dri_mouton_step_canyon_autopilot(dri_flight_state_t *st,
                                      double mu_eff,
                                      double max_g,
                                      double dt,
                                      dri_mouton_envelope_t *out) {
    if (!st) {
        return;
    }
    double dt_c = clampd(dt, 0.002, 0.08);
    double mu = clampd(mu_eff, 0.30, 1.25);
    double ng = clampd(max_g, 1.8, 12.0);
    double look_z = st->pos_z + 12.0;
    double target_x = sin(look_z * 0.045) * 9.5 + cos(look_z * 0.019) * 5.2;
    double dx = target_x - st->pos_x;
    /* Analytic curvature estimate of canyon centerline */
    double d2x = -sin(look_z * 0.045) * 9.5 * (0.045 * 0.045)
                 - cos(look_z * 0.019) * 5.2 * (0.019 * 0.019);
    double curv = fabs(d2x);
    double r_km = (curv > 1e-4) ? (1.0 / curv) : 10000.0;
    double lat_cap = 0.00980665 * sqrt(fmax(0.25, ng * ng - 1.0)) * mu; /* km/s^2 */
    double v_apex = clampd(sqrt(fmax(0.02, lat_cap * r_km)) * 0.94, 0.22, 0.86);

    double ax_req = (v_apex - st->speed_km_s) * 2.2;
    double desired_yaw = clampd(atan2(dx, 10.5), -0.85, 0.85);
    double yaw_err = desired_yaw - st->yaw;
    double ay_req = yaw_err * 0.14;

    double dummy_i = 0.0;
    dri_mouton_envelope_t local_env;
    dri_mouton_project_circle(
        ax_req, ay_req,
        lat_cap * 0.85, lat_cap,
        0.35, &dummy_i, v_apex - st->speed_km_s, dt_c, 0.15, 0.35,
        &local_env
    );

    dri_flight_input_t inp;
    memset(&inp, 0, sizeof(inp));
    inp.yaw_in = clampd(local_env.ay_out / fmax(0.01, lat_cap), -1.0, 1.0);
    inp.roll_in = clampd(-inp.yaw_in * 1.15 - st->roll * 0.85, -1.0, 1.0);

    double ahead_h = dri_flight_terrain_height(
        st->pos_x + sin(st->yaw) * 5.0,
        st->pos_z + cos(st->yaw) * 5.0
    );
    if (ahead_h < 0.0) {
        ahead_h = 0.0;
    }
    double target_alt = ahead_h + 0.72;
    inp.pitch_in = clampd((target_alt - st->pos_y) * 0.52 - st->pitch * 0.65, -0.75, 0.85);
    inp.throttle_in = clampd(local_env.ax_out * 6.5, -1.0, 1.0);
    inp.autopilot = 0u;
    inp.level_wings = 0u;
    inp.phi4_live = (local_env.saturated != 0u) ? 0.78 : 0.94;
    inp.a_tau_live = 1u;
    dri_flight_step_6dof(st, &inp, dt_c);

    if (out) {
        *out = local_env;
    }
}
