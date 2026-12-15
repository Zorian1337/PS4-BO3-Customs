# BO3 executable evidence — 2026-12-15

Scope: static inspection of the user-supplied ELF, not a live console capture. The executable itself is not included in this repository.

- File size: 25,154,574 bytes.
- SHA-256: `280c465354eab22136653083e2b533a1bdcf1988e2d407527ec9d2ef4537b616`.
- ELF64, little endian, x86-64, FreeBSD OS ABI, type 0xfe10; entry 0xa0.
- Executable PT_LOAD has RVA 0, file offset 0x4000, file size 0x151e1d4.
- The GNU EH frame header yields 30,793 distinct function-start entries. These boundaries were used to disassemble candidate references using objdump, rather than decoding from arbitrary bytes.
- Existing LinkXAsset (0x857a10, 20 bytes), ZonePriority (0x858dc0, 23 bytes) and BG-cache compare (0x7c928e, 10 bytes) signatures match. This supports the repository's PS4 1.33 offset layout; it does not prove the crashing PS5 process used this exact image.

## #30 — allocator contract

| RVA | Observation |
|---|---|
| 0x8583b0 | Native allocator; two observed direct call sites 0x857c11 and 0x85809e. |
| 0x8583d4 | Loads shared free-list head at 0x5d26718. |
| 0x8583e7 | References the exhaustion message at 0x12d54b5. |
| 0x8583fa–0x858413 | Increments allocated counter at 0x5d26720 and updates high-water counter at 0x5d26724. |
| 0x858485–0x85848b | Dereferences the selected free node and updates the shared head. |
| 0x8585fe | Later lock acquisition at 0xcf60bb4, on a separate per-type fallback path. |
| 0x8578ee–0x857926 | A caller takes the same lock using a thread-local recursion counter and subsequently calls 0x857a10. This is one caller contract, not proof for every caller. |
| 0x85f696 / 0x85f6e1 | Initialization sets the head to entry base + 32. |
| 0x857c8e, 0x863280, 0x863400, 0x863f0b | Four return-to-free-list stores, with allocated-counter decrements immediately before the head accesses. |

The RIP-relative scan and instruction disassembly identified 11 direct references to the free-list head across 5 functions, 54 candidate references to the entry table across 32 function-start regions, and 40 candidate references to the hash table across 29 regions. These counts are a direct-reference inventory, not proof that indirect references are absent.

The existing entry base 0x587e710, hash base 0x57e9710, 32-byte stride, +0x11 in-use byte and +0x14 hash-chain link are corroborated by the executable. Example native hash traversal at 0xef06f0 uses a zero-extended index and clears +0x11; the link insertion at 0x85816e subtracts the base, shifts by 5 and stores a 32-bit index. Other chain consumers still require review. The stock 152,576-entry span ends at 0x5d26710, immediately before allocator globals; extending the static array in place is not safe.

Do not add reserve nodes using a shared lock-state flag or relocate the registry. Direct caller evidence narrows the audit, but all native ownership, index consumers, cleanup and reentrancy paths must be verified before introducing a runtime reserve mechanism.

The repair branch adds a DEBUG-only, signature/range-guarded read-only snapshot of allocated/high-water counters to existing transition diagnostics. It makes no allocation decisions and never writes native memory. GCC and Clang ASan/UBSan tests passed for mismatched signatures, inaccessible counters and read-only mappings; the existing transition hook checks passed with Clang. This is a measurement improvement, not an exhaustion fix.

## #20 — BG cache mismatch

The existing checksum comparison signature at 0x7c928e matches. At 0x7c9212 the native function loads both received and computed words from 0x1f276e0, then compares low/high words. The failure string EXE_ERR_BG_CACHE is referenced at 0x7c93e9. The function beginning 0x549b60 updates both words at 0x549cb2/0x549cb9 and 0x549ce2/0x549ce9; the latter path calls 0x53abe0 for the calculated value. No checksum is modified or bypassed. Compare exact host/client content and automatic/manual transition logs before changing the preparation sequence.

## #2 — clientfield registration

The registration-related function at 0x56a410 references duplicate-registration and allocation-limit errors. Its set selection uses stride 0x4018, count at +0x8, pointer list at +0x10, and checks the 0x800-entry limit. A new descriptor allocation requests 0x38 bytes; writes include field identifier at +0x18, bit width at +0x28 and other fields at +0x25–0x31. Finalization at 0x569d70 traverses the same set layout. Both obtain their active registry via a thread-local context. The exact server/client context selection, pointer lifetime, and complete schema comparison remain unverified; no native reader or schema mutation is installed.

## #33 / #28 — crash attribution

The recorded Buried RIP 0xfa2a98 is inside the instruction beginning at 0xfa2a97 in this ELF (a store, not the reported null-relative read). The separate Main-thread RIP 0xfefd49 also lands inside an instruction beginning at 0xfefd46. Neither is an exact instruction-boundary match. The loaded module base, executable fingerprint, and full fault report from the failing console are required before attributing these crashes to a function. No crash patch is justified by these offsets alone.

## Validation boundary

The executable is useful static evidence but does not include the affected mod/map packages or reproduce a console crash. No issues are closed on the strength of this audit alone.
