# CERN GEM Console

A standalone, offline CERN research console with a Digital Research GEM-style desktop. GEM and Digital Research supply the interface references; CERN supplies the evidence. The runtime does not import or call Zoe, Ablation, an AI service, or a third-party web framework.

## Start

Requirements: Python 3.10 or newer and a modern browser. No package installation is needed.

```bash
cd /media/cowboy/research/GEM/cern-console
python3 run.py
```

The server opens `http://127.0.0.1:8765/`. To start without opening a browser:

```bash
python3 run.py --no-browser --port 8765
```

Only loopback connections are accepted. Stop with Ctrl+C. The server exposes no write API and no hardware operations.

## What works

- Search and filter all 9,968 Boutique inventory records, with original paths, descriptions, sizes, digests, topics, and classification provenance.
- Browse all 226 document previews in bounded pages. The gallery's C/N/color/purpose assignments are preserved exactly.
- Open original evidence and download it through read-only, ID-allowlisted routes. PDF and image byte ranges are supported.
- Decode all 64 LCB data symbols and four control symbols, including tags, BCR/L0A fields, ABC/HCC command filtering, and K3 fields.
- Decode STAR/Flink nibbles and assemble PR/LP eight-bit L0IDs from three data symbols.
- Play, step, reset, import, and export explicitly synthetic logical replays.
- Inspect 43 FELIX build groups and 117 artifacts without collapsing timestamp variants.
- Add evidence, notes, and a replay to a JSON evidence capsule.
- Enable optional Web Audio sonification; audio starts only after a user action.
- Use desktop or mobile layouts, window controls, taskbar restoration, and Alt+1 through Alt+8 application shortcuts.

## CLI

```bash
python3 cli.py lcb 72 AA
python3 cli.py lcb 78 C5 --asic HCC --hcc-id 5
python3 cli.py star 1 5 A C D
python3 cli.py search FELIX --complexity 4 --limit 10
python3 cli.py search regmap --topic "Register maps"
python3 cli.py verify
python3 run.py --check
```

LCB command-line inputs are encoded hexadecimal bytes, not six-bit values. For example, `72` decodes to D02 and `AA` decodes to D42, producing tag 42 with L0A map `0001`.

## Complexity model

- C1 foundational: vocabulary, orientation, reference, and provenance.
- C2 subsystem: a bounded component or mechanism.
- C3 integrated: interacting protocol, timing, firmware, software, or validation concerns.
- C4 cross-domain: end-to-end relationships across detector, FPGA, transport, host, and evidence.

Novelty describes the idea or integration within this collection. Colors describe purpose, not quality or health. Non-document entries use deterministic path/metadata heuristics and are labeled as such; this is not a claim that every file has been read and understood. Pagination and filtering change navigation only, never catalogue membership.

## Rebuild the compact indexes

```bash
python3 build.py --cern-root /media/cowboy/research/CERN/Boutique
```

The builder reads the original inventory, gallery index, FELIX filenames, and HTML-wrapped HDL. It verifies all 226 preview hashes and checks the protocol tables against the HDL. Original inventory digests remain attached to evidence records; the build does not rehash the full 35.5 GB corpus. Rebuilding produces byte-identical `catalog.json` when the source indexes are unchanged.

The console does not duplicate the corpus. `data/catalog.json` is a compact index, and `data/runtime.json` identifies the read-only evidence root. Original evidence remains in place.

## Verification

```bash
python3 -m unittest discover -s tests -v
node --check app.js
node --check vdi.js
```

The tests cover protocol round trips, invalid input, complete catalogue counts, preserved document classifications, FELIX variants, reproducible builds, source-index identity, static MIME types, byte ranges, symlink handling, and the read-only HTTP boundary.

## Files

- `index.html`, `styles.css`, `app.js`: desktop, research navigation, replay, and capsules.
- `vdi.js`: small VDI-inspired canvas drawing interface and observation scope.
- `protocols.py`: independent logical LCB and STAR/Flink models.
- `build.py`: deterministic catalogue builder and HDL verification.
- `server.py`, `run.py`: loopback-only evidence/static server.
- `cli.py`: command-line search, decoding, and verification.
- `tests/`: standard-library regression suite.
- `assets/`: three original GEM pixel assets copied from `GEM/Images`.

Historical references are `GEM/Gem/vdi.html`, `GEM/Gem/aes.html`, `GEM/Gem/filefmt.html`, and `DigitalResearch/gsx80_86_src.zip`. The canvas implements VDI-inspired operations; it is not a GEM/GSX binary emulator.

## Evidence boundaries

Previews represent first pages, not complete documents. Protocol replays are logical, HDL-derived demonstrations, not detector captures or cycle-accurate simulations. Sonification is a representation, not live detector sound or a health alarm. No firmware flashing, register writes, driver loading, protocol translation, or autonomous detector action is implemented.

## HELIOS: our own virtual collider laboratory

Open **HELIOS Lab** from the desktop or press Alt+7. The laboratory contains three original virtual systems:

- **HELIOS**: an inject → ramp → stabilize beam sequence, nominal 25 ns crossing labels, configurable beam energy, bunch count, and β*.
- **MERIDIAN**: an ATLAS-inspired but original cylindrical detector with pixel, strip, electromagnetic, hadronic, and muon layers. Charged tracks use `r = pT / (0.299792458 · B)` with pT in GeV, B in tesla, and r in metres.
- **FLINT**: a FELIX-inspired logical readout with up to 24 links, synthetic channels and ADC values, 16-byte logical words, bounded DMA-style descriptors, a persistent virtual output buffer, and explicit backpressure accounting.

The browser engine in `helios.js` and Python engine in `helios.py` produce exactly matching reference events. Regenerate those references with:

```bash
python3 helios.py --output data/helios-reference.json
node tests/test_helios.js
```

For one event from the command line:

```bash
python3 helios.py --seed 20261106 --crossing 0
```

HELIOS events can be exported independently or added to evidence capsules. Each event carries its seed, machine configuration, particles, analytic tracks, detector hits, trigger reasons, FLINT frames, DMA descriptors, virtual status values, assumptions, and links to the original CERN blueprints that informed the design. The six blueprint cards open the original TIM3C, FELIX Phase-II, ITk, ABC130, and Wupper evidence through the existing read-only viewer.

These are original educational models, not replicas of CERN systems. Final-state particles are independently sampled rather than generated by a physical hard-scatter model. The detector does not simulate energy loss, multiple scattering, calibrated responses, or ATLAS engineering geometry. FLINT is not binary-compatible with FELIX or Wupper. Deferred records remain in exported event JSON but are not re-queued by the runtime. No hardware action, physical register address, or CERN affiliation is implied.

## Atelier: virtual keyboard, mouse, and drawing tablet

Open **Atelier Input Lab** from the desktop or press Alt+8. It provides three coordinated input devices feeding one editable vector document:

- **Absolute tablet:** SummaSketch 961, 1201, and MM1812 profiles derived from `IMOUSE.A86`, including dimensions, 508/1016 LPI limits, upper-left origin, and the 961 X/Y swap. Configurable work-area and screen rectangles support independent X/Y scaling, aspect preservation, clipping, and presets.
- **Relative mouse:** shared virtual cursor, motion gain, left-button click/drag behavior, double-click, and wheel zoom.
- **Virtual keyboard:** generated on-screen keys, physical-keyboard capture while Atelier is active, text/tool targets, modifiers, request/sample string input, and keyboard navigation.

Drawing tools include Selector, freehand Sketch, Quill anchors with smoothing, rectangles and rounded rectangles, ellipses and circles, lines, and text. Objects retain stroke/fill attributes, width, layers, pressure samples, and selection state. Undo/redo, layer visibility, grid display, snapping, JSON import/export, SVG export, and PNG rendering are implemented in `atelier.js` and `atelier-ui.js`.

Historical modifier behavior follows the supplied Artline manual: Ctrl constrains squares, circles, and 45-degree lines; Shift draws from center; Sketch never snaps to grid. Quill anchors use single clicks, Backspace removes the latest anchor, Enter finishes an open path, and double-click closes the element without adding extra anchors.

The Tablet tab visualizes the work-area-to-screen mapping from the supplied tablet diagram. All three devices emit a common logical event stream, also available to local components as the browser `atelier-input` event. This is application-local input, not Linux/uinput injection, serial emulation, or a loaded DOS driver.

The original five Artline manuals are available read-only under `/artline/*`. `IMOUSE.A86`, `geminput.c`, and the GEM VDI reference are served as plain text under `/driver/*`. Atelier documents are original JSON vectors. The separate system backends add specification-based .GEM, .COO, and .EPS exports; full Artline import and round-trip fidelity is not claimed.

### Atelier verification

```bash
python3 -m unittest discover -s tests -p 'test_atelier.py' -v
node tests/test_atelier.js
node --check atelier.js
node --check atelier-ui.js
```

The tests cover driver-derived profiles, mapping and clipping, aspect preservation, modifiers, drawing, selection, movement, undo/redo, Quill closure, keyboard buffering, input events, and document validation. Browser verification additionally exercises real pointer input, on-screen keys, relative mouse motion, double-click behavior, exports/imports, reference routes, persistence, and mobile overflow.

## Opt-in system backends

The browser remains application-local. Separate opt-in tools implement real system behavior without requiring physical devices or sudo.

### X11 input events

`system/xtest.py` uses X11 XTEST. Dry runs only build an event plan; actual injection requires `--emit`.

```bash
python3 system_input.py demo
python3 system_input.py --display :91 --emit demo
python3 system_input.py --display :91 --emit replay /path/to/atelier-input-events.json
```

The live test starts a private Xephyr server and verifies motion, button, and Shift events with `xev`. XTEST does not create `/dev/input/event*` nodes. `/dev/uinput` is root-only on this machine, so no kernel device or privilege escalation is attempted.

### Summa serial firmware and DOS driver

`system/summa.py` provides userspace firmware, a five-byte packet decoder, and a PTY-backed host driver. The packet contains sync/button state and 14-bit X/Y coordinates. Firmware preserves stylus position across reset and clamps scale values to each profile's limits.

```bash
python3 system_input.py serial-demo
python3 system_input.py --display :91 --emit serial-demo --x11
```

`system/dos/atelier.s` is a real 16-bit DOS program that configures COM1, exchanges reset/scale/stream commands, validates a packet, and installs a resident INT 33h mouse handler. Function 0 reports availability, function 3 returns current buttons and coordinates, function 4 sets the cursor, and functions 7/8 constrain horizontal and vertical ranges. The test also injects a second live packet with a new position and button state and verifies it through the API. It is a testable driver subset, not a complete Microsoft mouse replacement or an Artline integration.

```bash
python3 system/dos/build.py
python3 system/dos/build.py --run
```

The QEMU test copies the original DR-DOS disk, adds the COM program and AUTOEXEC entry, boots it, and verifies the driver through the emulated serial port and its INT 33h API. Original disk archives are not modified.

### GEM, COO, and EPS

The browser's **Export GEM**, **Export COO**, and **Export EPS** buttons generate real formats:

- `.GEM`: a 24-word header with magic `0xFFFF`, Artline-era version 400, raster coordinates, little-endian VDI records, and a proper terminator. Arbitrary RGB colors are mapped to a 16-color GEM palette; exact colors remain in JSON. Full Artline import compatibility is not asserted without an Artline binary to test it.
- `.COO`: standard PostScript, as described by the supplied Artline manual. The extension is `.COO`, not a separate binary `.C00` format.
- `.EPS`: encapsulated PostScript with EPSF headers and bounding boxes.

Python and JavaScript encoders produce byte-identical reference files. The GEM parser also reads the original `EVENTS.GEM` sample. Ghostscript renders both PostScript variants; this Ghostscript build requires a `.ps` filename for validation even though the historical `.COO` suffix is preserved in the actual export.

```bash
python3 -m system.formats tests/atelier_fixture.json \
  --gem _work/drawing.gem --coo _work/drawing.coo --eps _work/drawing.eps
node tests/test_formats.js
```

### Live verification

Normal tests never open a display or boot QEMU. Opt into the isolated integration tests explicitly:

```bash
ATELIER_LIVE_TESTS=1 python3 -m unittest tests.test_xtest_live tests.test_dos_live -v
```

Temporary images, logs, and screenshots live under `_work/` and can be removed after verification. No test emits into the user's desktop, opens physical serial devices, loads a kernel driver, or requires elevated privileges.

### Vector re-import and round trips

**Import vectors** now accepts JSON, GEM, COO, and EPS. Files are detected by content as well as by extension, so extensionless downloads work. The GEM reader supports attribute and drawing records, including merging a fill record and its matching outline into one object. It also converts the original `EVENTS.GEM` sample into Atelier objects.

```bash
python3 -m system.formats /path/to/drawing.gem --import-gem > /tmp/atelier-imported.json
```

COO/EPS re-import uses a bounded parser for the exact vector subset emitted by Atelier. It recognizes paths, colors, widths, fills, and text but does not execute PostScript, evaluate arbitrary operators, or claim general Illustrator compatibility. A filled shape and its outline remain one logical object during round trips. `node tests/test_formats.js` checks Python/JavaScript byte parity and all three import paths.
