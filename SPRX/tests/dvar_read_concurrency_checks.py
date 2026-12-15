#!/usr/bin/env python3
"""Exercise production DEBUG first-read table with concurrent script workers.

The native error path is untouched. This host fixture tests only the bounded
debug trace key table, using the actual production storage and helper bodies.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "t7_maps.cpp"
text = source.read_text(encoding="utf-8")
start = text.index("static uint64_t               g_dvarReadKeys")
end = text.index("struct Dispatch", start)
state = text[start:end]
start = text.index("static bool FirstDvarRead(")
end = text.index("#endif", start)
helper = text[start:end]
# Native script callbacks can hold nonsleeping locks; the DEBUG key guard
# must not call a kernel sleep API while contended.
if "struct DvarReadGuard" in state:
    guard_body = state.split("struct DvarReadGuard", 1)[1]
    assert "sceKernelUsleep(" not in guard_body
# Allows exact old production body to be run as a red-test control.
reset = "ResetDvarReadKeys()" if "static void ResetDvarReadKeys()" in state else "g_dvarReads.store(0, std::memory_order_release)"
fixture = r'''
#include <atomic>
#include <barrier>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <vector>
static constexpr uint32_t kDvarReadsLogged=64;
[[maybe_unused]] static void sceKernelUsleep(int){std::this_thread::yield();}
STATE
HELPER
static void RunRound(bool sameKey){
    RESET;
    std::barrier gate(65);
    std::vector<std::thread> threads;
    std::atomic<int> accepted{0};
    for(uint64_t i=0;i<64;++i)threads.emplace_back([&,i]{
        gate.arrive_and_wait();
        if(FirstDvarRead(sameKey ? 42 : i+1))accepted.fetch_add(1);
    });
    gate.arrive_and_wait();
    for(auto& thread:threads)thread.join();
    const uint32_t count=g_dvarReads.load(std::memory_order_acquire);
    if(!sameKey){
        if(count!=64 || accepted.load()!=64){
            std::fprintf(stderr,"FAIL: unique keys count=%u accepted=%d (want 64/64)\n",count,accepted.load());
            std::abort();
        }
        bool seen[64]{};
        for(uint32_t i=0;i<count;++i){
            const uint64_t key=g_dvarReadKeys[i];
            if(key==0 || key>64 || seen[key-1]){
                std::fprintf(stderr,"FAIL: lost/corrupted key %llu\n",(unsigned long long)key);
                std::abort();
            }
            seen[key-1]=true;
        }
    } else if(count!=1 || accepted.load()!=1 || g_dvarReadKeys[0]!=42){
        std::fprintf(stderr,"FAIL: duplicate key count=%u accepted=%d\n",count,accepted.load());
        std::abort();
    }
}
int main(){
    for(int i=0;i<32;++i)RunRound(false);
    for(int i=0;i<8;++i)RunRound(true);
    RunRound(false); // Reset must make capacity reusable by the next level.
    assert(!FirstDvarRead(65)); // A full table cannot overrun.
    std::puts("PASS: 64 concurrent DEBUG keys retained, same-key duplicates emitted once, level reset and capacity");
}
'''.replace("STATE",state).replace("HELPER",helper).replace("RESET",reset)
with tempfile.TemporaryDirectory(prefix="bo3-dvar-trace-") as folder:
    cpp=Path(folder)/"test.cpp"
    exe=Path(folder)/"test"
    cpp.write_text(fixture,encoding="utf-8")
    subprocess.run([os.environ.get("CXX","g++"),"-std=c++20","-Wall","-Wextra","-Werror",
                    "-O1","-pthread","-fsanitize=address,undefined","-fno-omit-frame-pointer",
                    "-no-pie",str(cpp),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=60)
