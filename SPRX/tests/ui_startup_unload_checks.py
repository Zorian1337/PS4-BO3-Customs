"""Exercise production startup gating, frame ordering and retention ownership."""
from pathlib import Path
import os, subprocess, tempfile
root=Path(__file__).resolve().parents[1]
lua=(root/'t7_lua.cpp').read_text()
maps=(root/'t7_maps.cpp').read_text()
main=(root/'main.cpp').read_text()
def section(s,a,b): return s[s.index(a):s.index(b,s.index(a))]
gate=section(lua,'static bool FrontendReadyForInjection()','static void HookAddMenu()')
check_menus=section(lua,'static void CheckMenus()','static uint64_t Require_h(')
reset=section(lua,'void T7Lua_FrontendWillLoad()','void T7Lua_OnUiLuaError(')
ui_error=section(lua,'void T7Lua_OnUiLuaError(','void T7Lua_Tick()')
owner=section(maps,'bool T7Maps_NeedsLuaRetention(','bool T7Maps_UiTransitionBusy()')
frame=section(main,'uint64_t Frame_h(','bool IsBlackOps3(')
add_menu=section(lua,'static uint64_t AddMenu_h(','static bool FrontendReadyForInjection()')
fixture=r'''
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <strings.h>
#include "mod_load_context.hpp"
#include <string>
#include <cstdio>
static bool inLevel=false,uiReady=true,locked=false,menuExists=false;
static unsigned probes=0,recoveries=0, unlocks=0;
static bool busy=false, busyOnLock=false;
[[maybe_unused]] static bool T7Maps_UiTransitionBusy(){return busy;}
static int probeEvent=0;
static bool usingMods=false;
static unsigned builtMenus=0;
static bool T7Maps_UsingMods(){return usingMods;}
static bool T7Maps_MenusBroken(){++recoveries;return true;}
static void T7Maps_MenusBuilt(){++builtMenus;}
static bool T7Maps_InLevel(){return inLevel;}
void T7Lua_OnUiLuaError(uintptr_t state);
void T7Lua_FrontendWillLoad();
namespace T7Lua {
static uintptr_t state=0x10000,g_base=(uintptr_t)&state;
constexpr uintptr_t kLuaState=0;
using Passthrough_t=uint64_t(*)(uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,double,double,double,double,double,double,double,double);
static bool InMenus(){return true;}
static bool RangeReadable(uintptr_t p,size_t){return p!=0;}
static int nativeMenuEvent=0;
static uint64_t NativeAddMenu(uint64_t a1,uint64_t a2,uint64_t,uint64_t,uint64_t,uint64_t,double x,double,double,double,double,double,double,double){assert(a1==17 && a2!=0 && x==1.25);
 if(nativeMenuEvent==1) T7Lua_OnUiLuaError(state);
 if(nativeMenuEvent==2) T7Lua_FrontendWillLoad();
 if(nativeMenuEvent==3) state+=16;
 return 0xC0FFEE;}
static void* g_addMenuOriginal=(void*)&NativeAddMenu;
static std::atomic<uintptr_t> g_completedMainState{0};
static std::atomic<uint32_t> g_frontendGeneration{0};
static std::atomic<uint64_t> g_frontendErrorEpoch{0};
static std::atomic<bool> g_frontendInjectionBlocked{false};
static std::atomic<bool> g_menuInitPending{false};
static uintptr_t g_pcUtilState=0,g_mouseState=0;
static const char* k_menusProbeLua="probe";
static int checkEvent=0;
static bool RunLua(const char*,const char*){
    if(checkEvent==1)g_frontendGeneration.fetch_add(1);
    if(checkEvent==2){g_frontendErrorEpoch.fetch_add(1);g_frontendInjectionBlocked=true;}
    if(checkEvent==3)state+=16;
    return true;
}
static void T7Log_Write(const char*, ...){}
static bool UiUp(){return uiReady;}
static bool UiTryLock(){if(locked) return false; if(busyOnLock) busy=true; return true;}
static void UiUnlock(){++unlocks;}
static int dvarStage=0,dvarEvent=0;
static void DvarTransition(int stage){
 if(dvarStage!=stage)return;
 if(dvarEvent==1)state+=16;
 if(dvarEvent==2)T7Lua_FrontendWillLoad();
 if(dvarEvent==3)T7Lua_OnUiLuaError(state);
 if(dvarEvent==4)busy=true;
}
static void SetDvar(const char*,const char*){DvarTransition(1);}
static bool RunLuaOn(uintptr_t,const char*,const char*){++probes;
 if(probeEvent==1) T7Lua_OnUiLuaError(state);
 if(probeEvent==2) T7Lua_FrontendWillLoad();
 if(probeEvent==3) state+=16;
 return true;}
static uintptr_t FindDvar(const char*){DvarTransition(2);return 1;}
static const char* DvarText(uintptr_t){DvarTransition(3);return menuExists?"1":"2";}
GATE
CHECK_MENUS
}
RESET
UI_ERROR
namespace T7Lua {
ADD_MENU
}
#include "t7_lua_ownership.hpp"
namespace T7Maps {
static T7LuaOwnership::Index g_modLuaOwnership;
static ActiveModLuaRetentionScopes g_activeModLuaRetentionScopes;
static std::atomic<uint32_t> g_modLuaFallbackRetains{0};
static bool IsLuaUiFileName(const char* name,size_t* length) {
    if(!name) return false;
    const size_t n=strlen(name);
    if(length) *length=n;
    return n>=4 && strcasecmp(name+n-4,".lua")==0;
}
}
OWNER
static std::string order;
static void T7Maps_FrameWork(){order+='M';}
static void T7Share_Tick(){order+='S';}
static void T7Builtins_Tick(){order+='B';}
static void T7Lua_Tick(){order+='L';}
using Hook_t=uint64_t(*)(uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,double,double,double,double,double,double,double,double);
static uint64_t Native(uint64_t a,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,double x,double,double,double,double,double,double,double){assert(a==17 && x==1.25);order+='N';return 0xDEADBEEF;}
static void* g_frameOriginal=(void*)&Native;
FRAME
int main(){
 using namespace T7Lua;
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(probes==0);
 assert(!FrontendReadyForInjection() && probes==1);
 menuExists=true;
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(FrontendReadyForInjection() && probes==2);
 assert(g_completedMainState==state);
 auto before=probes;assert(FrontendReadyForInjection() && probes==before);
 g_pcUtilState=state;g_mouseState=state;
 T7Lua_FrontendWillLoad(); // The engine reuses the same VM address after Complex.
 assert(g_pcUtilState==0 && g_mouseState==0 && "stale helpers must not be ready in a new frontend generation");
 menuExists=false;assert(g_completedMainState==0);
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(!FrontendReadyForInjection() && probes==before+1);
 state+=16;before=probes;
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(probes==before);
 g_completedMainState=state;assert(FrontendReadyForInjection());
 uiReady=false;assert(!FrontendReadyForInjection());uiReady=true;
 inLevel=true;g_completedMainState=0;assert(FrontendReadyForInjection());inLevel=false;
 usingMods=true;
 T7Maps::g_modLuaOwnership.Mark("ui/mod.lua");
 T7Maps::g_modLuaOwnership.Mark("lua/shared/mod.lua");
 assert(!T7Maps_NeedsLuaRetention("ui/stock.lua"));
 assert(T7Maps_NeedsLuaRetention("UI/MOD.LUA"));
 assert(T7Maps_NeedsLuaRetention("lua/shared/mod.lua"));
 usingMods=false;
 {
     ActiveModLuaRetentionScopes::Scope transition(T7Maps::g_activeModLuaRetentionScopes,true);
     assert(T7Maps_NeedsLuaRetention("ui/stock.lua"));
     assert(!T7Maps_NeedsLuaRetention("ui/stock.ff"));
 }
 assert(T7Maps::g_modLuaFallbackRetains.load()==1);
 usingMods=true;
 T7Lua_FrontendWillLoad();menuExists=false;usingMods=true;
 g_completedMainState=state;g_menuInitPending=true;g_frontendInjectionBlocked=false;
 T7Lua_OnUiLuaError(state);
 assert(g_frontendInjectionBlocked && g_completedMainState==0 && !g_menuInitPending);
 assert(g_pcUtilState==0 && g_mouseState==0 && usingMods);
 const auto failedGenerationProbes=probes;
 for(int i=0;i<60;++i)assert(!FrontendReadyForInjection());
 assert(probes==failedGenerationProbes);
 T7Lua_OnUiLuaError(state);assert(probes==failedGenerationProbes);
 T7Lua_FrontendWillLoad();
 assert(!g_frontendInjectionBlocked);
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(!FrontendReadyForInjection());
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(!FrontendReadyForInjection());
 assert(recoveries==1); // A failed required module cannot strand the Mods menu.
 // Do not resume after an error until the engine successfully re-adds main.
 g_frontendInjectionBlocked=true;g_completedMainState=0;g_menuInitPending=false;
 g_pcUtilState=0x1234;g_mouseState=0x5678;const char mainName[]="main";
 assert(AddMenu_h(17,(uint64_t)mainName,0,0,0,0,1.25,2,3,4,5,6,7,8)==0xC0FFEE);
 assert(!g_frontendInjectionBlocked && g_completedMainState==state && g_menuInitPending);
 assert(g_pcUtilState==0 && g_mouseState==0 && builtMenus==1);
 const char otherName[]="Lobby";g_frontendInjectionBlocked=true;
 assert(AddMenu_h(17,(uint64_t)otherName,0,0,0,0,1.25,2,3,4,5,6,7,8)==0xC0FFEE);
 assert(g_frontendInjectionBlocked && builtMenus==1);
 // Reentrant native callbacks must not publish readiness for a failed or replaced frontend.
 T7Lua_FrontendWillLoad(); T7Lua_OnUiLuaError(state);
 nativeMenuEvent=1; // A fresh error while already blocked must not be lost.
 assert(AddMenu_h(17,(uint64_t)mainName,0,0,0,0,1.25,2,3,4,5,6,7,8)==0xC0FFEE);
 assert(g_frontendInjectionBlocked && !g_completedMainState && !g_menuInitPending && builtMenus==1);
 nativeMenuEvent=2; // Frontend generation changes during the native call, even at the same address.
 assert(AddMenu_h(17,(uint64_t)mainName,0,0,0,0,1.25,2,3,4,5,6,7,8)==0xC0FFEE);
 assert(!g_completedMainState && !g_menuInitPending && builtMenus==1);
 nativeMenuEvent=3;
 assert(AddMenu_h(17,(uint64_t)mainName,0,0,0,0,1.25,2,3,4,5,6,7,8)==0xC0FFEE);
 assert(!g_completedMainState && !g_menuInitPending && builtMenus==1);
 nativeMenuEvent=0;
 assert(AddMenu_h(17,(uint64_t)mainName,0,0,0,0,1.25,2,3,4,5,6,7,8)==0xC0FFEE);
 assert(!g_frontendInjectionBlocked && g_completedMainState==state && g_menuInitPending && builtMenus==2);
 puts("PASS: main registration does not clear reentrant errors or publish stale generation readiness");
 // A transition can start while acquiring the lock, before the late-start probe.
 T7Lua_FrontendWillLoad(); menuExists=true;
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 before=probes; const auto beforeUnlock=unlocks; busyOnLock=true;
 assert(!FrontendReadyForInjection() && probes==before && unlocks==beforeUnlock+1);
 busyOnLock=false;busy=false;
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(FrontendReadyForInjection() && probes==before+1);
 // A probe can itself invoke native UI errors or replace its generation/state.
 for(int event=1;event<=3;++event){
    T7Lua_FrontendWillLoad(); probeEvent=event;
    for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
    assert(!FrontendReadyForInjection() && !g_completedMainState);
 }
 probeEvent=0; T7Lua_FrontendWillLoad();
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(FrontendReadyForInjection() && g_completedMainState==state);
 puts("PASS: startup probe defers busy transitions and rejects reentrant error/state changes");
 // Native Dvar calls bracket the probe and may also reenter frontend handling.
 for(dvarStage=1;dvarStage<=3;++dvarStage)for(dvarEvent=1;dvarEvent<=4;++dvarEvent){
    T7Lua_FrontendWillLoad();busy=false;
    for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
    const auto p=probes,u=unlocks;
    assert(!FrontendReadyForInjection() && !g_completedMainState && unlocks==u+1);
    assert(probes==p+(dvarStage==1?0:1));
 }
 dvarStage=dvarEvent=0;busy=false;T7Lua_FrontendWillLoad();
 for(int i=0;i<29;++i)assert(!FrontendReadyForInjection());
 assert(FrontendReadyForInjection() && g_completedMainState==state);
 puts("PASS: Dvar boundaries reject stale VM calls and stale readiness, with normal recovery");
 g_frontendInjectionBlocked=false;inLevel=true;T7Lua_OnUiLuaError(state);assert(!g_frontendInjectionBlocked);inLevel=false;
 assert(Frame_h(17,2,3,4,5,6,1.25,2,3,4,5,6,7,8)==0xDEADBEEF);
 assert(order=="MSBNL");
 menuExists=false;usingMods=true;g_frontendInjectionBlocked=false;busy=false;
 for(int event=1;event<=3;++event){
    checkEvent=event;const auto beforeRecoveries=recoveries;
    const auto savedState=state;
    CheckMenus();
    assert(recoveries==beforeRecoveries && "old menu probe cannot diagnose the next frontend");
    state=savedState;g_frontendInjectionBlocked=false;
 }
 checkEvent=0;
 const auto beforeNormal=recoveries;
 CheckMenus();assert(recoveries==beforeNormal+1);
 puts("PASS: menu diagnosis rejects reentrant state, generation and error changes");
 puts("PASS: delayed menu readiness, same-address frontend reset, late injection, conservative ownership, native-first Lua work and native result preservation");
}
'''
for key,value in [('GATE',gate),('CHECK_MENUS',check_menus),('RESET',reset),('UI_ERROR',ui_error),('ADD_MENU',add_menu),('OWNER',owner),('FRAME',frame)]:fixture=fixture.replace(key,value)
with tempfile.TemporaryDirectory(prefix='bo3-startup-') as d:
 cpp=Path(d)/'test.cpp';exe=Path(d)/'test';cpp.write_text(fixture)
 subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(root),str(cpp),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True,timeout=30)
