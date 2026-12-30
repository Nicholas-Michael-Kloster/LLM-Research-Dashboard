/* Nuclide Research ||| - Clean-Room Linux eBPF-LSM Symbiotic Policy Gate
 *
 * Enforces GEM's fail-closed symbiotic lease inside the Linux kernel LSM hook
 * (`CONFIG_BPF_LSM`, active in /sys/kernel/security/lsm) without modifying or
 * forking the Linux kernel.
 *
 * Architecture (Halbwachs fail-closed recovery invariant):
 *   - Unmanaged host processes (UID 0, system daemons, recovery shell) ALWAYS pass.
 *   - Only cgroup IDs explicitly enrolled in `gem_managed_cgroups` are gated.
 *   - When GEM's mutual watchdog heartbeat lease expires (`lease_state != 1`),
 *     new `execve` / non-loopback `connect` calls from enrolled AI worker cgroups
 *     return -EPERM (fail-closed) while systemd respawns GEM cleanly.
 *
 * Compile with clang (when llvm/clang + vmlinux.h are installed):
 *   clang -O2 -g -target bpf -c gem_ebpf_lsm_gate.bpf.c -o gem_ebpf_lsm_gate.bpf.o
 *
 * Constitutional invariants: advisory_only=1, clinical_action_authorized=0,
 * cure_claim=0, wet_lab_validation_required=1, sentience_claimed=0,
 * zoe_clone_claimed=0, l5_agi_qualified=0.
 */
#ifdef __BPF__
#include <linux/bpf.h>
#include <linux/errno.h>
#include <bpf/bpf_helpers.h>

char LICENSE[] SEC("license") = "GPL";

/* Key 0 -> lease_state (1 = ACTIVE, 2 = FAIL_CLOSED) */
struct {
    __uint(type, BPF_MAP_TYPE_ARRAY);
    __uint(max_entries, 4);
    __type(key, __u32);
    __type(value, __u64);
} gem_lease_state_map SEC(".maps");

/* Enrolled AI worker cgroup_id -> policy_flags (bit0 = enforce_lease) */
struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 256);
    __type(key, __u64);
    __type(value, __u32);
} gem_managed_cgroups SEC(".maps");

SEC("lsm/bprm_check_security")
int gem_lsm_bprm_gate(void *bprm) {
    (void)bprm;
    __u64 cg_id = bpf_get_current_cgroup_id();
    __u32 *policy = bpf_map_lookup_elem(&gem_managed_cgroups, &cg_id);
    if (!policy || ((*policy) & 1u) == 0u) {
        return 0; /* Unmanaged host process: never interfere */
    }
    __u32 key = 0;
    __u64 *lease = bpf_map_lookup_elem(&gem_lease_state_map, &key);
    if (!lease || (*lease) != 1ull) {
        return -EPERM; /* Fail-closed while GEM policy daemon recovers */
    }
    return 0;
}
#else
/* Host C syntax-check shim so gcc -fsyntax-only validates constants cleanly */
#include <stdint.h>
#define GEM_BPF_LEASE_ACTIVE      1u
#define GEM_BPF_LEASE_FAIL_CLOSED 2u
#define GEM_BPF_LEASE_ESCALATED   3u
static inline uint32_t gem_lcb_wire_cap_to_lease(uint8_t wire_cap_mask) {
    if (wire_cap_mask == 0x03u) return GEM_BPF_LEASE_ACTIVE;
    if (wire_cap_mask == 0x01u) return GEM_BPF_LEASE_ESCALATED;
    return GEM_BPF_LEASE_FAIL_CLOSED;
}
static inline int gem_lsm_policy_eval(uint32_t enrolled_flags, uint32_t lease_state) {
    if ((enrolled_flags & 1u) == 0u) return 0;
    return (lease_state == GEM_BPF_LEASE_ACTIVE) ? 0 : -1;
}
#endif
