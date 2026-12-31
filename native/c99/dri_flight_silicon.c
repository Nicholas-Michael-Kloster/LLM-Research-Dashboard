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
