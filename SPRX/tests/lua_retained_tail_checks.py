#!/usr/bin/env python3
"""Exercise the real retained-bytecode allocator with a host mapping boundary."""
from pathlib import Path
import os
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / 't7_lua.cpp').read_text(encoding='utf-8')
body = source[source.index('struct RetainedLuaBlock'):source.index('static uint64_t RetainLuaFailure(')]
fixture = r'''
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <limits>
constexpr size_t kRetainedLuaBudget = 32u * 1024u * 1024u;
static bool deny = false;
static unsigned maps = 0;
static int32_t sceKernelMmap(int, size_t bytes, int, int, int, int, void** out) {
    ++maps;
    *out = deny ? nullptr : std::aligned_alloc(16, bytes);
    return *out ? 0 : -1;
}
''' + body + r'''
static void Reset() {
    while (g_retainedLuaBlocks) {
        auto* next = g_retainedLuaBlocks->next;
        std::free(g_retainedLuaBlocks);
        g_retainedLuaBlocks = next;
    }
    g_retainedLuaMapped.store(0);
    deny = false;
    maps = 0;
}
int main() {
    assert(AllocateRetainedLua(128u*1024u));
    auto* older = g_retainedLuaBlocks;
    assert(AllocateRetainedLua(160u*1024u));
    auto* newest = g_retainedLuaBlocks;
    assert(newest != older && newest->next == older && maps == 2);
    const size_t oldUsed = older->used, newUsed = newest->used;
    const size_t mapped = g_retainedLuaMapped.load();
    deny = true;
    assert(AllocateRetainedLua(100u*1024u) == reinterpret_cast<char*>(older)+oldUsed);
    assert(older->used == oldUsed+100u*1024u && newest->used == newUsed);
    assert(maps == 2 && g_retainedLuaMapped.load() == mapped);
    std::puts("PASS: older mapped tail reused despite kernel mapping refusal");
    const auto remaining = newest->size-newest->used;
    assert(AllocateRetainedLua(remaining) == reinterpret_cast<char*>(newest)+newUsed);
    assert(newest->used == newest->size && maps == 2);
    const auto before = older->used;
    assert(!AllocateRetainedLua(older->size-older->used+1));
    assert(older->used == before && maps == 3);
    std::puts("PASS: exact fit and no-fit failure preserve previous allocations");
    Reset();
    assert(!AllocateRetainedLua(std::numeric_limits<size_t>::max()));
    assert(!AllocateRetainedLua(std::numeric_limits<size_t>::max()-15));
    assert(maps == 0 && !g_retainedLuaBlocks);
    g_retainedLuaMapped.store(kRetainedLuaBudget);
    assert(!AllocateRetainedLua(16));
    assert(maps == 0);
    g_retainedLuaMapped.store(kRetainedLuaBudget-0x4000);
    void* p = AllocateRetainedLua(17);
    assert(p && reinterpret_cast<uintptr_t>(p)%16 == 0 && maps == 1);
    assert(g_retainedLuaMapped.load() == kRetainedLuaBudget);
    assert(g_retainedLuaBlocks->used == 64);
    assert(AllocateRetainedLua(16) && maps == 1);
    std::puts("PASS: overflow checks, alignment, mapping cap, reuse at cap");
    Reset();
}
'''
with tempfile.TemporaryDirectory(prefix='bo3-retained-tail-') as directory:
    cpp, binary = Path(directory) / 'check.cpp', Path(directory) / 'check'
    cpp.write_text(fixture, encoding='utf-8')
    subprocess.run([os.environ.get('CXX', 'g++'), '-std=c++20', '-Wall', '-Wextra', '-Werror',
                    '-g', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-no-pie',
                    str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=30)
