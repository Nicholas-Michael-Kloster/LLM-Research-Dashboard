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
STRICT_CORES := gem_reactor dri_unified_ring dri_cb80_bcd dri_gem_vdi_opt dri_scan_raster gem_vdi gem_vdi_charset_fonts gem_gsx_metacog dri_atari_blitter dri_gemdos_exec dri_xhdi_unix dri_gem_storage gem_cpm_mpm_brain
CEIL_gem_reactor       := 10240
CEIL_dri_unified_ring  := 4096
CEIL_dri_cb80_bcd      := 8192
CEIL_dri_gem_vdi_opt   := 12288
CEIL_dri_scan_raster   := 8192
CEIL_gem_vdi           := 81920
CEIL_gem_vdi_charset_fonts := 24576
CEIL_gem_gsx_metacog   := 16384
CEIL_dri_atari_blitter := 16384
CEIL_dri_gemdos_exec   := 24576
CEIL_dri_xhdi_unix     := 16384
CEIL_dri_gem_storage   := 16384
CEIL_gem_cpm_mpm_brain := 24576

.PHONY: all verify verify-reactor verify-vdi verify-charset-fonts verify-aes verify-gsx-metacog verify-crawlycrypt verify-storage verify-cpm-mpm-brain verify-strict shared clean list-cores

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

verify-charset-fonts: $(BUILD_DIR)
	@echo "[GATE] gem_vdi_charset_fonts.c (freestanding + nm -u == 0 + ceiling <= $(CEIL_gem_vdi_charset_fonts) B + ASan/UBSan)"
	@$(CC) $(FREESTANDING_FLAGS) -Wpedantic -c gem_vdi_charset_fonts.c -o $(BUILD_DIR)/gem_vdi_charset_fonts.o
	@sz=$$(size $(BUILD_DIR)/gem_vdi_charset_fonts.o | awk 'NR==2{print $$1}'); \
	 un=$$(nm -u $(BUILD_DIR)/gem_vdi_charset_fonts.o | wc -l); \
	 echo "  text=$${sz}B / $(CEIL_gem_vdi_charset_fonts)B | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: gem_vdi_charset_fonts has $${un} undefined symbols"; nm -u $(BUILD_DIR)/gem_vdi_charset_fonts.o; exit 1; }; \
	 test "$${sz}" -le "$(CEIL_gem_vdi_charset_fonts)" || { echo "FAIL: gem_vdi_charset_fonts .text $${sz}B exceeds $(CEIL_gem_vdi_charset_fonts)B"; exit 1; }
	@$(CC) $(ASAN_FLAGS) -Wpedantic gem_vdi.c gem_vdi_charset_fonts.c test_gem_vdi_charset_fonts.c -o $(BUILD_DIR)/test_gem_vdi_charset_fonts
	@$(BUILD_DIR)/test_gem_vdi_charset_fonts

verify-aes: $(BUILD_DIR)
	@echo "[GATE] dri_gem_aes.c + dri_gem_vdi.c (C99 strict + ASan/UBSan)"
	@$(CC) $(ASAN_FLAGS) dri_gem_aes.c dri_gem_vdi.c test_dri_gem_aes_vdi.c -o $(BUILD_DIR)/test_dri_gem_aes_vdi
	@$(BUILD_DIR)/test_dri_gem_aes_vdi

verify-gsx-metacog: $(BUILD_DIR)
	@echo "[GATE] gem_gsx_metacog.c (freestanding + nm -u == 0 + ceiling <= $(CEIL_gem_gsx_metacog) B + ASan/UBSan)"
	@$(CC) $(FREESTANDING_FLAGS) -Wpedantic -c gem_gsx_metacog.c -o $(BUILD_DIR)/gem_gsx_metacog.o
	@sz=$$(size $(BUILD_DIR)/gem_gsx_metacog.o | awk 'NR==2{print $$1}'); \
	 un=$$(nm -u $(BUILD_DIR)/gem_gsx_metacog.o | wc -l); \
	 echo "  text=$${sz}B / $(CEIL_gem_gsx_metacog)B | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: gem_gsx_metacog has $${un} undefined symbols"; nm -u $(BUILD_DIR)/gem_gsx_metacog.o; exit 1; }; \
	 test "$${sz}" -le "$(CEIL_gem_gsx_metacog)" || { echo "FAIL: gem_gsx_metacog .text $${sz}B exceeds $(CEIL_gem_gsx_metacog)B"; exit 1; }
	@$(CC) $(ASAN_FLAGS) -Wpedantic gem_gsx_metacog.c gem_vdi.c test_gem_gsx_metacog.c -o $(BUILD_DIR)/test_gem_gsx_metacog
	@$(BUILD_DIR)/test_gem_gsx_metacog

libgem_vdi.so: gem_vdi.c gem_vdi.h gem_vdi_tables.h
	@$(CC) $(FREESTANDING_SHARED_FLAGS) gem_vdi.c -o libgem_vdi.so
	@un=$$(nm -u libgem_vdi.so | wc -l); bss=$$(size libgem_vdi.so | awk 'NR==2{print $$3}'); \
	 echo "[OK] libgem_vdi.so: $$(size libgem_vdi.so | awk 'NR==2{printf "text=%sB data=%sB bss=%sB", $$1, $$2, $$3}') | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: libgem_vdi.so has $${un} undefined symbols"; nm -u libgem_vdi.so; exit 1; }; \
	 test "$${bss}" -eq 0 || { echo "FAIL: libgem_vdi.so has bss=$${bss}"; size libgem_vdi.so; exit 1; }

libgem_vdi_charset_fonts.so: gem_vdi_charset_fonts.c gem_vdi_charset_fonts.h gem_vdi.h
	@$(CC) $(FREESTANDING_SHARED_FLAGS) gem_vdi_charset_fonts.c -o libgem_vdi_charset_fonts.so
	@un=$$(nm -u libgem_vdi_charset_fonts.so | wc -l); bss=$$(size libgem_vdi_charset_fonts.so | awk 'NR==2{print $$3}'); \
	 echo "[OK] libgem_vdi_charset_fonts.so: $$(size libgem_vdi_charset_fonts.so | awk 'NR==2{printf "text=%sB data=%sB bss=%sB", $$1, $$2, $$3}') | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: libgem_vdi_charset_fonts.so has $${un} undefined symbols"; nm -u libgem_vdi_charset_fonts.so; exit 1; }; \
	 test "$${bss}" -eq 0 || { echo "FAIL: libgem_vdi_charset_fonts.so has bss=$${bss}"; size libgem_vdi_charset_fonts.so; exit 1; }

libdri_gem_storage.so: dri_gem_storage.c dri_gem_storage.h
	@$(CC) $(FREESTANDING_SHARED_FLAGS) dri_gem_storage.c -o libdri_gem_storage.so
	@un=$$(nm -u libdri_gem_storage.so | wc -l); bss=$$(size libdri_gem_storage.so | awk 'NR==2{print $$3}'); \
	 echo "[OK] libdri_gem_storage.so: $$(size libdri_gem_storage.so | awk 'NR==2{printf "text=%sB data=%sB bss=%sB", $$1, $$2, $$3}') | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: libdri_gem_storage.so has $${un} undefined symbols"; nm -u libdri_gem_storage.so; exit 1; }; \
	 test "$${bss}" -eq 0 || { echo "FAIL: libdri_gem_storage.so has bss=$${bss}"; size libdri_gem_storage.so; exit 1; }

libgem_cpm_mpm_brain.so: gem_cpm_mpm_brain.c gem_cpm_mpm_brain.h gem_vdi.h
	@$(CC) $(FREESTANDING_SHARED_FLAGS) gem_cpm_mpm_brain.c -o libgem_cpm_mpm_brain.so
	@un=$$(nm -u libgem_cpm_mpm_brain.so | wc -l); bss=$$(size libgem_cpm_mpm_brain.so | awk 'NR==2{print $$3}'); \
	 echo "[OK] libgem_cpm_mpm_brain.so: $$(size libgem_cpm_mpm_brain.so | awk 'NR==2{printf "text=%sB data=%sB bss=%sB", $$1, $$2, $$3}') | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: libgem_cpm_mpm_brain.so has $${un} undefined symbols"; nm -u libgem_cpm_mpm_brain.so; exit 1; }; \
	 test "$${bss}" -eq 0 || { echo "FAIL: libgem_cpm_mpm_brain.so has bss=$${bss}"; size libgem_cpm_mpm_brain.so; exit 1; }

shared: libgem_vdi.so libgem_vdi_charset_fonts.so libdri_gem_storage.so libgem_cpm_mpm_brain.so
	@$(CC) $(SHARED_FLAGS) gem_reactor.c -o libgem_reactor.so
	@$(CC) $(SHARED_FLAGS) gem_gsx_metacog.c -o libgem_gsx_metacog.so
	@$(CC) $(SHARED_FLAGS) dri_gem_aes.c dri_gem_vdi.c -o libdri_gem_aes.so
	@$(CC) $(SHARED_FLAGS) dri_unified_ring.c -o libdri_unified_ring.so
	@$(CC) $(SHARED_FLAGS) dri_aes_vdi_core.c -o libdri_aes_vdi_core.so
	@$(CC) $(SHARED_FLAGS) dri_gem_vdi_opt.c -o libdri_gem_vdi_opt.so
	@$(CC) $(SHARED_FLAGS) dri_ai_intuitive.c -o libdri_ai_intuitive.so
	@$(CC) $(SHARED_FLAGS) dri_cern_primitives.c -o libdri_cern_primitives.so
	@$(CC) $(SHARED_FLAGS) dri_access_btree.c -o libdri_access_btree.so
	@$(CC) $(SHARED_FLAGS) dri_lume_dsp.c -o libdri_lume_dsp.so -lm
	@$(CC) $(SHARED_FLAGS) dri_scan_raster.c -o libdri_scan_raster.so
	@$(CC) $(SHARED_FLAGS) dri_atari_blitter.c -o libdri_atari_blitter.so
	@$(CC) $(SHARED_FLAGS) dri_gemdos_exec.c -o libdri_gemdos_exec.so
	@$(CC) $(SHARED_FLAGS) dri_xhdi_unix.c -o libdri_xhdi_unix.so
	@echo "[OK] Built optimized zero-PLT shared C99 libraries"

verify-crawlycrypt: $(BUILD_DIR)
	@echo "[GATE] Crawly Crypt Atari ST cores (dri_atari_blitter + dri_gemdos_exec + dri_xhdi_unix + dri_gem_aes ProGEM/Errata ASan/UBSan)"
	@$(CC) $(ASAN_FLAGS) dri_atari_blitter.c dri_gemdos_exec.c dri_xhdi_unix.c dri_gem_aes.c dri_gem_vdi.c test_dri_crawlycrypt.c -o $(BUILD_DIR)/test_dri_crawlycrypt
	@$(BUILD_DIR)/test_dri_crawlycrypt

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

verify-cpm-mpm-brain: $(BUILD_DIR) libgem_cpm_mpm_brain.so
	@echo "[GATE] gem_cpm_mpm_brain.c (freestanding + nm -u == 0 + bss == 0 + ceiling <= $(CEIL_gem_cpm_mpm_brain) B + ASan/UBSan)"
	@$(CC) $(FREESTANDING_FLAGS) -Wpedantic -c gem_cpm_mpm_brain.c -o $(BUILD_DIR)/gem_cpm_mpm_brain.o
	@sz=$$(size $(BUILD_DIR)/gem_cpm_mpm_brain.o | awk 'NR==2{print $$1}'); \
	 un=$$(nm -u $(BUILD_DIR)/gem_cpm_mpm_brain.o | wc -l); \
	 echo "  text=$${sz}B / $(CEIL_gem_cpm_mpm_brain)B | undef=$${un}"; \
	 test "$${un}" -eq 0 || { echo "FAIL: gem_cpm_mpm_brain has $${un} undefined symbols"; nm -u $(BUILD_DIR)/gem_cpm_mpm_brain.o; exit 1; }; \
	 test "$${sz}" -le "$(CEIL_gem_cpm_mpm_brain)" || { echo "FAIL: gem_cpm_mpm_brain .text $${sz}B exceeds $(CEIL_gem_cpm_mpm_brain)B"; exit 1; }
	@$(CC) $(ASAN_FLAGS) -Wpedantic gem_cpm_mpm_brain.c gem_vdi.c test_gem_cpm_mpm_brain.c -o $(BUILD_DIR)/test_gem_cpm_mpm_brain
	@$(BUILD_DIR)/test_gem_cpm_mpm_brain

verify: verify-strict verify-reactor verify-vdi verify-charset-fonts verify-aes verify-gsx-metacog verify-crawlycrypt verify-storage verify-cpm-mpm-brain shared
	@echo "[PASS] All Silicon-Down Distillation C99 gates succeeded."

clean:
	@rm -rf $(BUILD_DIR)
