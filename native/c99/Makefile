# Nuclide Research ||| - Silicon-Down Distillation C99 Verification Gate
#
# Deterministic 0-token maintenance gate for freestanding zero-heap GEM Core
# modules. Verifies:
#   1. Freestanding C99 compilation (-std=c99 -ffreestanding -nostdlib -Werror)
#   2. Zero libc imports (nm -u == 0) for strict zero-libc cores
#   3. Strict .text byte ceiling per core
#   4. Host ASan + UBSan execution (-fsanitize=address,undefined -Werror)
#   5. Shared FFI .so build for live OS/Python/GTK3 adapters

CC ?= gcc
C99_STD := -std=c99 -O2 -Wall -Wextra -Werror
FREESTANDING_FLAGS := $(C99_STD) -ffreestanding -nostdlib -fno-tree-loop-distribute-patterns
ASAN_FLAGS := -std=c99 -O2 -g -fsanitize=address,undefined -Wall -Wextra -Werror
HOST_ARCH := $(shell uname -m)
ifeq ($(HOST_ARCH),x86_64)
  HOST_ISA_FLAGS := -msse4.2 -mpopcnt -mbmi -mbmi2
else
  HOST_ISA_FLAGS :=
endif
SHARED_FLAGS := -std=c99 -O3 -Wall -Wextra -Werror -fPIC -shared -fno-semantic-interposition -Wl,-Bsymbolic-functions $(HOST_ISA_FLAGS)
FREESTANDING_SHARED_FLAGS := $(SHARED_FLAGS) -ffreestanding -nostdlib -fno-stack-protector -fno-tree-loop-distribute-patterns
BUILD_DIR := /tmp/gem_foundry_build

# Strict zero-libc freestanding cores (nm -u MUST equal 0) and their .text ceilings (bytes)
STRICT_CORES := gem_reactor dri_unified_ring dri_cb80_bcd dri_gem_vdi_opt dri_scan_raster gem_vdi dri_gem_storage
CEIL_gem_reactor      := 10240
CEIL_dri_unified_ring := 4096
CEIL_dri_cb80_bcd     := 8192
CEIL_dri_gem_vdi_opt  := 12288
CEIL_dri_scan_raster  := 8192
CEIL_gem_vdi          := 81920
CEIL_dri_gem_storage  := 16384

.PHONY: all verify verify-reactor verify-vdi verify-aes verify-storage verify-strict shared clean list-cores

all: verify

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

list-cores:
	@echo "Strict zero-libc freestanding cores: $(STRICT_CORES)"

verify-reactor: $(BUILD_DIR)
	@echo "[GATE] gem_reactor.c (freestanding + nm -u == 0 + ceiling <= $(CEIL_gem_reactor) B + ASan/UBSan)"
	@$(CC) $(FREESTANDING_FLAGS) -c gem_reactor.c -o $(BUILD_DIR)/gem_reactor.o
	@sz=$$(size $(BUILD_DIR)/gem_reactor.o | awk 'NR==2{print $$1}'); \
	 un=$$(nm -u $(BUILD_DIR)/gem_reactor.o | wc -l); \
	 echo "  text=$${sz}B / $(CEIL_gem_reactor)B | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: gem_reactor has $${un} undefined symbols"; nm -u $(BUILD_DIR)/gem_reactor.o; exit 1; }; \
	 test "$${sz}" -le "$(CEIL_gem_reactor)" || { echo "FAIL: gem_reactor .text $${sz}B exceeds $(CEIL_gem_reactor)B"; exit 1; }
	@$(CC) $(ASAN_FLAGS) gem_reactor.c test_gem_reactor.c -o $(BUILD_DIR)/test_gem_reactor
	@$(BUILD_DIR)/test_gem_reactor

verify-strict: $(BUILD_DIR)
	@$(foreach core,$(STRICT_CORES), \
	  if [ -f "$(core).c" ]; then \
	    echo "[GATE] $(core).c (ceiling <= $(CEIL_$(core)) B)"; \
	    $(CC) $(FREESTANDING_FLAGS) -c "$(core).c" -o "$(BUILD_DIR)/$(core).o" || exit 1; \
	    sz=$$(size "$(BUILD_DIR)/$(core).o" | awk 'NR==2{print $$1}'); \
	    un=$$(nm -u "$(BUILD_DIR)/$(core).o" | wc -l); \
	    echo "  text=$${sz}B / $(CEIL_$(core))B | undef=$${un}"; \
	    test "$${un}" -eq 0 || { echo "FAIL: $(core) has $${un} undefined symbols"; nm -u "$(BUILD_DIR)/$(core).o"; exit 1; }; \
	    test "$${sz}" -le "$(CEIL_$(core))" || { echo "FAIL: $(core) .text $${sz}B exceeds $(CEIL_$(core))B"; exit 1; }; \
	  fi; )

verify-vdi: $(BUILD_DIR)
	@echo "[GATE] gem_vdi.c (freestanding + nm -u == 0 + ceiling <= $(CEIL_gem_vdi) B + ASan/UBSan)"
	@$(CC) $(FREESTANDING_FLAGS) -Wpedantic -c gem_vdi.c -o $(BUILD_DIR)/gem_vdi.o
	@sz=$$(size $(BUILD_DIR)/gem_vdi.o | awk 'NR==2{print $$1}'); \
	 un=$$(nm -u $(BUILD_DIR)/gem_vdi.o | wc -l); \
	 echo "  text=$${sz}B / $(CEIL_gem_vdi)B | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: gem_vdi has $${un} undefined symbols"; nm -u $(BUILD_DIR)/gem_vdi.o; exit 1; }; \
	 test "$${sz}" -le "$(CEIL_gem_vdi)" || { echo "FAIL: gem_vdi .text $${sz}B exceeds $(CEIL_gem_vdi)B"; exit 1; }
	@$(CC) $(ASAN_FLAGS) -Wpedantic gem_vdi.c test_gem_vdi.c -o $(BUILD_DIR)/test_gem_vdi
	@$(BUILD_DIR)/test_gem_vdi
	@$(CC) $(ASAN_FLAGS) -pedantic gem_vdi.c test_gem_vdi_fsm_nvdi_metacog.c -lm -o $(BUILD_DIR)/test_gem_vdi_fsm_nvdi_metacog
	@$(BUILD_DIR)/test_gem_vdi_fsm_nvdi_metacog

verify-aes: $(BUILD_DIR)
	@echo "[GATE] dri_gem_aes.c + dri_gem_vdi.c (C99 strict + ASan/UBSan)"
	@$(CC) $(ASAN_FLAGS) dri_gem_aes.c dri_gem_vdi.c test_dri_gem_aes_vdi.c -o $(BUILD_DIR)/test_dri_gem_aes_vdi
	@$(BUILD_DIR)/test_dri_gem_aes_vdi

libgem_vdi.so: gem_vdi.c gem_vdi.h gem_vdi_tables.h
	@$(CC) $(FREESTANDING_SHARED_FLAGS) gem_vdi.c -o libgem_vdi.so
	@un=$$(nm -u libgem_vdi.so | wc -l); bss=$$(size libgem_vdi.so | awk 'NR==2{print $$3}'); \
	 echo "[OK] libgem_vdi.so: $$(size libgem_vdi.so | awk 'NR==2{printf "text=%sB data=%sB bss=%sB", $$1, $$2, $$3}') | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: libgem_vdi.so has $${un} undefined symbols"; nm -u libgem_vdi.so; exit 1; }; \
	 test "$${bss}" -eq 0 || { echo "FAIL: libgem_vdi.so has bss=$${bss}"; size libgem_vdi.so; exit 1; }

libdri_gem_storage.so: dri_gem_storage.c dri_gem_storage.h
	@$(CC) $(FREESTANDING_SHARED_FLAGS) dri_gem_storage.c -o libdri_gem_storage.so
	@un=$$(nm -u libdri_gem_storage.so | wc -l); bss=$$(size libdri_gem_storage.so | awk 'NR==2{print $$3}'); \
	 echo "[OK] libdri_gem_storage.so: $$(size libdri_gem_storage.so | awk 'NR==2{printf "text=%sB data=%sB bss=%sB", $$1, $$2, $$3}') | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: libdri_gem_storage.so has $${un} undefined symbols"; nm -u libdri_gem_storage.so; exit 1; }; \
	 test "$${bss}" -eq 0 || { echo "FAIL: libdri_gem_storage.so has bss=$${bss}"; size libdri_gem_storage.so; exit 1; }

verify-storage: $(BUILD_DIR) libdri_gem_storage.so
	@echo "[GATE] dri_gem_storage.c (freestanding + nm -u == 0 + bss == 0 + ceiling <= $(CEIL_dri_gem_storage) B + ASan/UBSan)"
	@$(CC) $(FREESTANDING_FLAGS) -Wpedantic -c dri_gem_storage.c -o $(BUILD_DIR)/dri_gem_storage.o
	@sz=$$(size $(BUILD_DIR)/dri_gem_storage.o | awk 'NR==2{print $$1}'); \
	 un=$$(nm -u $(BUILD_DIR)/dri_gem_storage.o | wc -l); \
	 echo "  text=$${sz}B / $(CEIL_dri_gem_storage)B | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: dri_gem_storage has $${un} undefined symbols"; nm -u $(BUILD_DIR)/dri_gem_storage.o; exit 1; }; \
	 test "$${sz}" -le "$(CEIL_dri_gem_storage)" || { echo "FAIL: dri_gem_storage .text $${sz}B exceeds $(CEIL_dri_gem_storage)B"; exit 1; }
	@$(CC) $(ASAN_FLAGS) -Wpedantic dri_gem_storage.c test_dri_gem_storage.c -o $(BUILD_DIR)/test_dri_gem_storage
	@$(BUILD_DIR)/test_dri_gem_storage

shared: libgem_vdi.so libdri_gem_storage.so
	@$(CC) $(SHARED_FLAGS) gem_reactor.c -o libgem_reactor.so
	@$(CC) $(SHARED_FLAGS) dri_gem_aes.c dri_gem_vdi.c -o libdri_gem_aes.so
	@$(CC) $(SHARED_FLAGS) dri_unified_ring.c -o libdri_unified_ring.so
	@$(CC) $(SHARED_FLAGS) dri_aes_vdi_core.c -o libdri_aes_vdi_core.so
	@$(CC) $(SHARED_FLAGS) dri_gem_vdi_opt.c -o libdri_gem_vdi_opt.so
	@$(CC) $(SHARED_FLAGS) dri_ai_intuitive.c -o libdri_ai_intuitive.so
	@$(CC) $(SHARED_FLAGS) dri_cern_primitives.c -o libdri_cern_primitives.so
	@$(CC) $(SHARED_FLAGS) dri_access_btree.c -o libdri_access_btree.so
	@$(CC) $(SHARED_FLAGS) dri_lume_dsp.c -o libdri_lume_dsp.so -lm
	@$(CC) $(SHARED_FLAGS) dri_scan_raster.c -o libdri_scan_raster.so
	@echo "[OK] Built optimized zero-PLT shared C99 libraries"

verify: verify-strict verify-reactor verify-vdi verify-aes verify-storage shared
	@echo "[PASS] All Silicon-Down Distillation C99 gates succeeded."

clean:
	@rm -rf $(BUILD_DIR)
