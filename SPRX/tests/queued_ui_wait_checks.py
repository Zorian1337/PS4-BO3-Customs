#!/usr/bin/env python3
"""Execute the actual zone wait producer, frame consumer and UI busy predicate."""
from pathlib import Path
import os
import subprocess
import tempfile

source = (Path(__file__).resolve().parents[1] / 't7_maps.cpp').read_text()
def extract(start, end):
    pos = source.index(start)
    return source[pos:source.index(end, pos)]

wait = extract('static void WaitForModZones(', 'static void TraceModTransition(')
frame = extract('void T7Maps_FrameWork()', 'bool T7Maps_DllModLoaded()')
busy = extract('bool T7Maps_UiTransitionBusy()', 'static_assert(T7Maps::kNameMax')
prune = extract('static void PruneWaitZones()', 'static bool StackModReady(')
# Extract new publication state if present, so the baseline compiles too.
state = '\n'.join(line for line in source.splitlines() if line.startswith('constexpr uint8_t kUiZoneWait') or 'static std::atomic<uint8_t>     g_uiZoneWaitState' in line)
fixture = r'''
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <strings.h>
namespace T7Maps {
constexpr int kNameMax=56, kMaxZoneCall=32;
struct ZoneInfo {const char* name; int allocFlags; int freeFlags;};
struct Entry {struct {char name[kNameMax];} mod;};
static uintptr_t g_base=1;
static bool g_reloadCheck=false,g_reloadHeld=true,g_reloadForced=false,g_inLevel=false;
static bool g_frontendApplyPending=false,g_frontendApplying=false,g_frontendApplyLoading=false;
static bool g_loadOriginal=true;
static uint64_t g_frontendApplySince=0,g_reloadSince=0,now=0;
static constexpr uint64_t kModLoadWaitUs=60000000;
static std::atomic<bool> g_applyWanted{false},g_prefetchWanted{false},g_modsLuaDirty{false};
static char g_waitZones[64][kNameMax];
static int g_waitZoneCount=0,g_waitFrom=0,g_unshownCount=0,g_stackCount=0,g_readyZones=-1;
static Entry g_stack[1];
static bool loading=false,allReady=false,inspectProducer=false,producerBusy=false,afterFrameBusy=false;
static int comparisons=0,refreshes=0,reloads=0;
static bool refresh=false;
static uint64_t sceKernelGetProcessTime(){return now;}
static void T7Log_Write(const char*,...){}
static bool AnyZoneLoading(){return loading;}
static bool ModHooksReady(){return true;}
static void ApplyModsNow(){}
static void PrefetchMods(){}
static void SetRefreshOnClose(bool on){refresh=on;++refreshes;}
static int ZoneStateOf(const char*){return allReady?2:0;}
static bool IsUiMod(const char*){return true;}
static void ReloadFrontend(const char*){++reloads;}
PUBLICATION_STATE
}
void T7Maps_FrameWork();
bool T7Maps_UiTransitionBusy();
namespace T7Maps {
static bool EqualsNoCase(const char* a,const char* b){
    if(inspectProducer){
        ++comparisons;
        producerBusy=T7Maps_UiTransitionBusy();
        // Model a frame observing the old false reload flag while the loader
        // is still constructing the first wait list.
        assert(!g_reloadCheck);
        T7Maps_FrameWork();
        afterFrameBusy=T7Maps_UiTransitionBusy();
    }
    return strcasecmp(a,b)==0;
}
WAIT_BODY
PRUNE_BODY
}
FRAME_BODY
BUSY_BODY
int main(){
    using namespace T7Maps;
    assert(!T7Maps_UiTransitionBusy());
    ZoneInfo zones[]={{"core_mod",0,0},{"zm_mod",0,0}};
    inspectProducer=true;
    WaitForModZones(zones,2,0);
    inspectProducer=false;
    assert(comparisons==1);
    assert(producerBusy && afterFrameBusy && "queued UI must remain busy before native loading starts");
    assert(g_reloadCheck && T7Maps_UiTransitionBusy());
    T7Maps_FrameWork();
    assert(T7Maps_UiTransitionBusy() && !refresh);
    allReady=true; loading=true;
    T7Maps_FrameWork(); assert(T7Maps_UiTransitionBusy());
    loading=false;g_stackCount=1;
    T7Maps_FrameWork(); assert(!T7Maps_UiTransitionBusy() && refresh && g_reloadCheck);
    // A second request invalidates the held-ready state immediately.
    allReady=false;ZoneInfo another{"new_mod",0,0};
    WaitForModZones(&another,1,0);assert(T7Maps_UiTransitionBusy());
    allReady=true;g_reloadHeld=false;
    T7Maps_FrameWork(); assert(!g_reloadCheck && !T7Maps_UiTransitionBusy() && reloads==1);
    // Timeout follows the existing policy and does not permanently block UI.
    allReady=false;now=0;WaitForModZones(zones,2,0);
    now=kModLoadWaitUs+1;T7Maps_FrameWork();assert(!g_reloadCheck && !T7Maps_UiTransitionBusy());
    WaitForModZones(zones,2,0);g_inLevel=true;T7Maps_FrameWork();assert(!T7Maps_UiTransitionBusy());g_inLevel=false;
    g_frontendApplyPending=true;assert(T7Maps_UiTransitionBusy());g_frontendApplyPending=false;
    loading=true;assert(T7Maps_UiTransitionBusy());loading=false;
    // Oversized and null producer requests must not read a single-element
    // source array or disturb an established wait.
    WaitForModZones(&another,1,0); assert(T7Maps_UiTransitionBusy());
    const int previousCount=g_waitZoneCount;
    WaitForModZones(&another,kMaxZoneCall+1,0);
    WaitForModZones(nullptr,1,0);
    WaitForModZones(&another,-1,0);
    assert(g_waitZoneCount==previousCount && T7Maps_UiTransitionBusy());
    // Corrupt counters may not cause an array overrun or false-ready result.
    g_reloadHeld=true; allReady=true;
    g_waitZoneCount=65; T7Maps_FrameWork(); assert(T7Maps_UiTransitionBusy());
    g_waitZoneCount=-1; PruneWaitZones(); assert(g_waitZoneCount==-1);
    T7Maps_FrameWork(); assert(T7Maps_UiTransitionBusy());
    WaitForModZones(&another,1,0); assert(g_waitZoneCount==-1);
    g_reloadHeld=false; now+=kModLoadWaitUs+1;
    T7Maps_FrameWork(); assert(!g_reloadCheck && !T7Maps_UiTransitionBusy());
    WaitForModZones(&another,1,0); assert(g_waitZoneCount==1 && T7Maps_UiTransitionBusy());
    allReady=false; PruneWaitZones(); assert(g_waitZoneCount==0);
    g_base=0;assert(!T7Maps_UiTransitionBusy());
    std::puts("PASS: queued producer, early frame, held overlay readiness, repeat request, timeout, invalid counts and native handoff");
}
'''.replace('PUBLICATION_STATE', state).replace('WAIT_BODY', wait).replace('PRUNE_BODY', prune).replace('FRAME_BODY', frame).replace('BUSY_BODY', busy)
with tempfile.TemporaryDirectory(prefix='bo3-queued-ui-') as folder:
    cpp, exe = Path(folder)/'test.cpp', Path(folder)/'test'
    cpp.write_text(fixture)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
