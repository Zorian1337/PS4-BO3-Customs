#!/usr/bin/env python3
"""Exercise the real guarded, read-only native asset-registry snapshot."""
from pathlib import Path
import os
import subprocess
import tempfile

source = (Path(__file__).resolve().parents[1] / 't7_maps.cpp').read_text()
start = source.index('static void TraceAssetRegistryState(')
end = source.index('static void TraceBgCacheState(', start)
assert 'TraceAssetRegistryState(when);' in source
body = source[start:end]
fixture = r'''
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#define _DEBUG 1
constexpr int kAssetHashSize=152576;
static uintptr_t g_base=0;
// Separate regions instead of allocating the game's entire address space.
static constexpr uintptr_t head=0x8583D4, count=0x8583FA, counters=0x5D26720;
static bool denied=false;
static unsigned logs=0;
static std::string last;
static bool RangeReadable(uintptr_t p,size_t n) {
    if(!g_base || p<g_base) return false;
    auto r=p-g_base;
    return (r==head && n==10) || (r==count && n==31) || (!denied && r==counters && n==8);
}
static void T7Log_Write(const char* fmt,...) {
    char line[256]; va_list args; va_start(args,fmt);
    vsnprintf(line,sizeof(line),fmt,args); va_end(args); last=line; ++logs;
}
#include <sys/mman.h>
BODY
int main() {
    TraceAssetRegistryState("no base"); assert(logs==0);
    constexpr size_t size=counters+4096;
    void* mem=mmap(nullptr,size,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    assert(mem!=MAP_FAILED); g_base=(uintptr_t)mem;
    TraceAssetRegistryState("wrong head"); assert(logs==0);
    const uint8_t headSig[]={0x4c,0x8b,0x3d,0x3d,0xe3,0x4c,0x05,0x4d,0x85,0xff};
    const uint8_t countSig[]={0x8b,0x05,0x20,0xe3,0x4c,0x05,0x8b,0x0d,0x1e,0xe3,0x4c,0x05,0xff,0xc0,0x39,0xc8,0x89,0x05,0x10,0xe3,0x4c,0x05,0x0f,0x4c,0xc1,0x89,0x05,0x0b,0xe3,0x4c,0x05};
    memcpy((void*)(g_base+head),headSig,sizeof(headSig));
    TraceAssetRegistryState("wrong count signature"); assert(logs==0);
    memcpy((void*)(g_base+count),countSig,sizeof(countSig));
    uint32_t values[]={152575,152576}; memcpy((void*)(g_base+counters),values,sizeof(values));
    denied=true; TraceAssetRegistryState("unreadable"); assert(logs==0); denied=false;
    // A write to any native region would fault. The production snapshot must only read.
    assert(mprotect(mem,size,PROT_READ)==0);
    TraceAssetRegistryState("transition");
    assert(logs==1 && last.find("transition: allocated=152575 high-water=152576 stock-slots=152576")!=std::string::npos);
    TraceAssetRegistryState(nullptr); assert(logs==2 && last.find("snapshot:")!=std::string::npos);
    assert(munmap(mem,size)==0);
    std::puts("PASS: asset registry signatures, inaccessible counters and read-only capacity snapshot");
}
'''.replace('BODY',body)
with tempfile.TemporaryDirectory(prefix='bo3-asset-registry-') as folder:
    cpp=Path(folder)/'test.cpp'; exe=Path(folder)/'test'
    cpp.write_text(fixture)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
