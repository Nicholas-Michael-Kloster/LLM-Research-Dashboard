#!/usr/bin/env bash
# Non-destructive Linux x86_64 host provisioning helper for GEM v2.7.0 Bicameral OS.
# NEVER modifies BIOS/UEFI firmware, Intel Boot Guard fuses, or processor microcode.
#
# Usage:
#   ./scripts/setup_intel_silicon.sh --check    # Non-root read-only audit (default)
#   sudo ./scripts/setup_intel_silicon.sh --apply    # Reserve 16x2 MiB hugepages & mount /sys/fs/resctrl
#   sudo ./scripts/setup_intel_silicon.sh --persist  # Also install /etc/sysctl.d/99-gem-bicameral-hugepages.conf

set -euo pipefail

MODE="${1:---check}"

print_status() {
  echo "=== GEM v2.7.0 Intel Silicon & KVM Status ==="
  echo "Kernel : $(uname -r)"
  echo "CPU    : $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs || true)"
  echo "Flags  : $(grep -oE '\b(avx512f|avx512_vnni|bmi2|sse4_2|sha_ni|vmx|ept|cat_l2|cdp_l2|rdt_a)\b' /proc/cpuinfo | sort -u | tr '\n' ' ')"
  if [[ -r /sys/module/kvm_intel/parameters/unrestricted_guest ]]; then
    echo "KVM UG : $(cat /sys/module/kvm_intel/parameters/unrestricted_guest)"
  else
    echo "KVM UG : unavailable (load kvm_intel for Core-0 16-bit real-mode KVM)"
  fi
  grep -E '^(HugePages_Total|HugePages_Free|Hugepagesize):' /proc/meminfo || true
  if [[ -f /sys/fs/resctrl/info/L2/cbm_mask ]]; then
    echo "resctrl: MOUNTED (cbm_mask=$(cat /sys/fs/resctrl/info/L2/cbm_mask), closids=$(cat /sys/fs/resctrl/info/L2/num_closids))"
  else
    echo "resctrl: UNMOUNTED (reboot-volatile; run 'sudo $0 --apply' to mount L2 CAT)"
  fi
  echo "Notice : Advisory computational research only. Never modifies UEFI/Boot Guard."
}

case "${MODE}" in
  --check)
    print_status
    ;;
  --apply|--persist)
    if [[ "${EUID}" -ne 0 ]]; then
      echo "Error: ${MODE} requires root privileges (run with sudo)." >&2
      exit 1
    fi
    sysctl -w vm.nr_hugepages=16
    if [[ -d /dev/hugepages ]]; then
      if getent group kvm >/dev/null 2>&1; then
        chgrp kvm /dev/hugepages
      fi
      chmod 0775 /dev/hugepages
    fi
    if [[ ! -f /sys/fs/resctrl/info/L2/cbm_mask ]]; then
      mkdir -p /sys/fs/resctrl
      mount -t resctrl resctrl /sys/fs/resctrl || echo "Warning: resctrl mount unsupported on this CPU/kernel."
    fi
    if [[ "${MODE}" == "--persist" ]]; then
      cat >/etc/sysctl.d/99-gem-bicameral-hugepages.conf <<'EOF'
# Persistent 16 x 2 MiB (32 MiB) hugepages for GEM Bicameral OS Core-0 KVM enclave
vm.nr_hugepages = 16
EOF
      echo "Installed /etc/sysctl.d/99-gem-bicameral-hugepages.conf"
    fi
    print_status
    echo ""
    echo "Optional Core-0 16-way L2 CAT CLOSID split (when cat_l2 is mounted):"
    echo "  sudo mkdir -p /sys/fs/resctrl/core0_kvm"
    echo "  echo 'L2:0=0ffff;1=fffff;2=fffff;3=fffff' | sudo tee /sys/fs/resctrl/core0_kvm/schemata"
    echo "  echo 'L2:0=f0000;1=fffff;2=fffff;3=fffff' | sudo tee /sys/fs/resctrl/schemata"
    ;;
  *)
    echo "Usage: $0 [--check | --apply | --persist]" >&2
    exit 2
    ;;
esac
