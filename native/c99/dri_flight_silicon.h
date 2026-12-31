/*
 * GEM Planetary Flight Simulator - Physical Core-3 Intel Silicon Coprocessor ABI
 *
 * Reboot-volatile, zero-BIOS/UEFI-write native C99 engine compiled with
 * -O3 -march=native for Physical Core 3 (sched_setaffinity -> CPU 3).
 * Provides:
 *   1. Sub-nanosecond Halbwachs flight-envelope + Kloster A_tau/Phi_4 Q15 gate
 *      benchmark executing directly on Physical Core 3 with RDTSC + CLOCK_MONOTONIC_RAW.
 *   2. Deterministic 6-DOF aerodynamics, planetary geodesic, and terrain-clearance
 *      step matching the OpenGL 4.6 GLSL terrain heightfield.
 *
 * Constitutional invariants:
 *   advisory_only=True, clinical_action_authorized=False, cure_claim=False,
 *   wet_lab_validation_required=True, sentience_claimed=False,
 *   zoe_clone_claimed=False, l5_agi_qualified=False.
 */
#ifndef DRI_FLIGHT_SILICON_H
#define DRI_FLIGHT_SILICON_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_FLIGHT_SILICON_MAGIC 0x464C5433u /* 'FLT3' */
#define DRI_FLIGHT_CONSTITUTIONAL_MASK 0x09u /* advisory_only | wet_lab_req */

/* Halbwachs flight-envelope states */
#define DRI_FLIGHT_GATE_C0_NOMINAL    0u
#define DRI_FLIGHT_GATE_C1_ADVISORY   1u
#define DRI_FLIGHT_GATE_C2_TERRAIN    2u

typedef struct {
    uint32_t magic;
    uint32_t constitutional_mask;
    uint32_t pinned_cpu;
    uint32_t pin_ok;
    uint32_t core3_khz;
    uint32_t avx512_enabled;
    uint64_t iterations;
    uint64_t elapsed_ns;
    uint64_t elapsed_cycles;
    double   ns_per_op;
    double   cycles_per_op;
    double   mops_per_sec;
    uint64_t gate_digest;
    uint32_t c0_count;
    uint32_t c1_count;
    uint32_t c2_count;
    uint32_t reboot_volatile;
} dri_flight_core3_bench_t;

typedef struct {
    /* World position (km): x = east, y = altitude above sea level, z = north */
    double pos_x;
    double pos_y;
    double pos_z;
    /* Orientation (radians) */
    double pitch;
    double roll;
    double yaw;
    /* Velocities */
    double speed_km_s;     /* forward speed in km/s */
    double throttle;       /* 0.05 .. 1.0 */
    double g_load;
    double vsi_fpm;        /* vertical speed in feet per minute */
    double ground_alt_km;  /* analytical terrain height under aircraft */
    double agl_km;         /* height above ground */
    double mach;
    double lat_deg;
    double lon_deg;
    /* Operational Metacognition + Halbwachs flight gate */
    uint32_t gate_state;
    uint32_t a_tau;
    double   phi4;
    double   sim_time;
    uint64_t tick_count;
    uint64_t state_digest;
} dri_flight_state_t;

typedef struct {
    double pitch_in;   /* -1..+1 */
    double roll_in;    /* -1..+1 */
    double yaw_in;     /* -1..+1 */
    double throttle_in;/* -1..+1 delta */
    uint32_t autopilot;/* 1 = smooth canyon-following telemetry autopilot */
    uint32_t level_wings;
    double cpu_pct;
    double phi4_live;
    uint32_t a_tau_live;
} dri_flight_input_t;

/* Run live Physical Core-3 pinned sub-nanosecond Halbwachs + Kloster gate benchmark. */
int dri_flight_bench_core3(uint64_t iterations, int target_cpu, dri_flight_core3_bench_t *out);

/* Analytical ridged alpine heightfield (km) synchronized with GLSL shader. */
double dri_flight_terrain_height(double x, double z);

/* Initialize deterministic 6-DOF flight state. */
void dri_flight_state_init(dri_flight_state_t *st, uint32_t preset_mode);

/* Step 6-DOF physics + Halbwachs terrain-clearance gate by dt seconds. */
void dri_flight_step_6dof(dri_flight_state_t *st, const dri_flight_input_t *inp, double dt);

#ifdef __cplusplus
}
#endif

#endif /* DRI_FLIGHT_SILICON_H */
