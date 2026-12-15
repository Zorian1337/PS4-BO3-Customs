#!/usr/bin/env python3
"""Run real UI helper bodies across the lock-entry/zone-transition boundary."""
from pathlib import Path
import os
import subprocess
import tempfile

source = (Path(__file__).resolve().parents[1] / 't7_lua.cpp').read_text()
markers = ['static void ShowShare()', 'static void InjectScripts()', 'static void CheckMenus()', 'static void AddPcUtil()']
def body(marker):
    start = source.rindex(marker)
    return source[start:source.index('\n}', start)+2]
helpers = '\n'.join(body(m) for m in markers)
trace = body('void T7Lua_TraceState(')
fixture = r'''
#include <atomic>
#include <cassert>
#include <cstring>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <initializer_list>
#define _DEBUG 1
namespace T7Lua {
struct T7ShareStatus { const char *title="", *name="", *detail="", *file="", *speeds=""; float fraction=0; bool failed=false; };
static bool busy=false, busyOnLock=false, ready=true, lockAvailable=true;
static int depth=0, locks=0, unlocks=0, luaCalls=0, dvars=0, traces=0, menusBroken=0, handlers=0;
static uintptr_t state=0x1234, g_base=(uintptr_t)&state, g_pcUtilState=0, g_mouseState=0;
static std::atomic<uint32_t> g_frontendGeneration{0};
static std::atomic<uint64_t> g_frontendErrorEpoch{0};
static std::atomic<bool> g_frontendInjectionBlocked{false};
static int probeReentry=0;
constexpr uintptr_t kLuaState=0,kCurrentMap=0;
static uint32_t g_ticks=30;static bool g_forceInject=false;
[[maybe_unused]] static bool T7Maps_UiTransitionBusy(){return busy;}
static bool UiUp(){return ready;}
static bool UiTryLock(){if(!lockAvailable)return false; ++depth;++locks;if(busyOnLock)busy=true;return true;}
static void UiUnlock(){assert(depth==1);--depth;++unlocks;}
static bool T7Share_Status(T7ShareStatus*){return true;}
static bool T7Maps_InLevel(){return false;}
static bool DvarOn(const char*){return false;}
static void SetDvar(const char*,const char*){++dvars;}
static bool RunLua(const char*,const char* chunk){
    assert(depth==1);++luaCalls;
    if(std::strcmp(chunk,"=bo3customs_menus_probe")==0){
        if(probeReentry==1)g_frontendGeneration.fetch_add(1);
        if(probeReentry==2)g_frontendErrorEpoch.fetch_add(1);
        if(probeReentry==3)state+=16;
    }
    return true;
}
static void T7Share_Cancel(){}
static void AppendLuaFormat(char*,size_t,size_t*,const char*,...){}
static void AppendQuoted(char*,size_t,size_t*,const char*){}
static char* ReadScript(const char*){return nullptr;}
static const char* T7Maps_CustomMapsLua(){return "";}
static bool T7Maps_Refresh(){return true;}
static bool T7Share_TakeMapsChanged(){return false;}
static void HandleUninstall(){++handlers;}
static void HandleModChoice(){++handlers;}
static void HandleModApply(){++handlers;}
static void HandleQuit(){++handlers;}
static void FlushLuaLog(){}
static uintptr_t FindDvar(const char*){return 1;}
static const char* DvarText(uintptr_t){return "2";}
static void T7Maps_MenusBroken(){++menusBroken;}
static void T7Log_Write(const char*,...){}
static void TraceStateLocked(const char*){assert(depth==1);++traces;}
static bool T7Maps_ModsChanged(){return false;}
static const char* T7Maps_ModsLua(){return "";}
LUA_CONSTANTS
HELPERS
}
TRACE
int main(){
    using namespace T7Lua;
    for(auto fn : {ShowShare,InjectScripts,CheckMenus,AddPcUtil}){
        busy=false;busyOnLock=true;
        const auto beforeLocks=locks,beforeUnlocks=unlocks;
        const auto beforeLua=luaCalls,beforeDvar=dvars,beforeTrace=traces,beforeHandlers=handlers,beforeBroken=menusBroken;
        fn();
        assert(locks==beforeLocks+1 && unlocks==beforeUnlocks+1 && depth==0);
        assert(luaCalls==beforeLua && dvars==beforeDvar && traces==beforeTrace && handlers==beforeHandlers && menusBroken==beforeBroken && "transition started at lock entry");
        busy=false;busyOnLock=false;fn();
        assert(luaCalls>beforeLua && depth==0 && locks==unlocks);
    }
    busy=false;busyOnLock=true;const auto old=traces;
    T7Lua_TraceState("test");assert(traces==old && locks==unlocks && depth==0);
    busy=false;busyOnLock=false;T7Lua_TraceState("test");assert(traces==old+1 && locks==unlocks);
    lockAvailable=false;const auto before=luaCalls;for(auto fn:{ShowShare,InjectScripts,CheckMenus,AddPcUtil})fn();
    T7Lua_TraceState("test");assert(luaCalls==before && traces==old+1 && depth==0);
    lockAvailable=true;busy=false;
    const auto beforeBroken=menusBroken;
    for(int event=1;event<=3;++event){
        probeReentry=event;const auto previousState=state;
        CheckMenus();assert(menusBroken==beforeBroken);
        state=previousState;g_frontendInjectionBlocked=false;
    }
    probeReentry=0;CheckMenus();assert(menusBroken==beforeBroken+1);
    std::puts("PASS: reentrant frontend generation/error/state changes cannot report an obsolete broken menu");
    std::puts("PASS: five UI entry points defer queued transitions, preserve lock balance and resume when safe");
}
'''
import re
constants = '\n'.join('static const char '+name+'[]="";' for name in sorted(set(re.findall(r'\bk_\w+Lua\b',helpers))))
fixture = fixture.replace('LUA_CONSTANTS',constants).replace('HELPERS',helpers).replace('TRACE',trace)
with tempfile.TemporaryDirectory(prefix='bo3-ui-entry-') as folder:
    cpp, exe = Path(folder)/'test.cpp', Path(folder)/'test'
    cpp.write_text(fixture)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
