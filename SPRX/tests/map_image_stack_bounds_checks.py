"""Exercise the production image registration hook at the native HKS stack limit."""
from pathlib import Path
import os, subprocess, tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 't7_mapimages.cpp').read_text()
START = SOURCE.index('static uint64_t RegisterImage_h(')
END = SOURCE.index('static uint64_t ElementArgument(', START)
HOOK = SOURCE[START:END]
assert 'kStateStackLast' in HOOK and 'last - top < 16' in HOOK

FIXTURE = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <climits>
using Hook_t = uint64_t (*)(uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,
                            double,double,double,double,double,double,double,double);
using FindAsset_t = uint64_t(*)(uint64_t,const char*,uint64_t,uint64_t);
static constexpr size_t kStateTop=72, kStateBase=80, kStateStackLast=88, kStateStack=96;
static constexpr uint32_t kTypeLightUserdata=2;
static constexpr int kImageType=9;
static constexpr uintptr_t kFindAsset=0;
static uintptr_t g_base=0;
static int nativeCalls=0;
static uint64_t nativeReturn=0xC0FFEE;
static uint64_t Native(uint64_t, uint64_t a2, uint64_t a3, uint64_t a4, uint64_t a5, uint64_t a6,
                       double x0,double x1,double x2,double x3,double x4,double x5,double x6,double x7) {
    ++nativeCalls;
    assert(a2==2 && a3==3 && a4==4 && a5==5 && a6==6);
    assert(x0==0.5 && x1==1.5 && x2==2.5 && x3==3.5 && x4==4.5 && x5==5.5 && x6==6.5 && x7==7.5);
    return nativeReturn;
}
static void* g_registerOriginal=(void*)&Native;
static const char* StringArgument(uint64_t,int){return "custom_preview_test";}
static bool IsPictureName(const char*) {return true;}
static uint64_t PictureFor(const char*) {return 0x12345678;}
static bool RangeReadable(uintptr_t address,size_t size){return address>0x10000 && size>0;}
HOOK_BODY
static uint8_t state[128]{};
static uint8_t stack[64]{};
static void Place(size_t pos,size_t end) {
    memset(state,0,sizeof state);memset(stack,0xCD,sizeof stack);
    *(uint64_t*)(state+kStateTop)=(uintptr_t)(stack+pos);
    *(uint64_t*)(state+kStateBase)=(uintptr_t)stack;
    *(uint64_t*)(state+kStateStackLast)=(uintptr_t)(stack+end);
    *(uint64_t*)(state+kStateStack)=(uintptr_t)stack;
}
static uint64_t Call() {
    return RegisterImage_h((uintptr_t)state,2,3,4,5,6,.5,1.5,2.5,3.5,4.5,5.5,6.5,7.5);
}
int main() {
    Place(32,32);
    assert(Call()==nativeReturn && nativeCalls==1 && "full HKS stack must use native registration");
    assert(*(uint64_t*)(state+kStateTop)==(uintptr_t)(stack+32));
    for(int i=32;i<48;++i)assert(stack[i]==0xCD);
    Place(16,24);
    assert(Call()==nativeReturn && nativeCalls==2 && "8-byte remainder is not one HKS slot");
    assert(*(uint64_t*)(state+kStateTop)==(uintptr_t)(stack+16));
    Place(16,32);
    assert(Call()==1 && nativeCalls==2 && "one complete free HKS slot is valid");
    assert(*(uint32_t*)(stack+16)==kTypeLightUserdata);
    assert(*(uint64_t*)(stack+24)==0x12345678);
    assert(*(uint64_t*)(state+kStateTop)==(uintptr_t)(stack+32));
    Place(32,16);
    assert(Call()==nativeReturn && nativeCalls==3 && "inverted stack boundary is invalid");
    assert(*(uint64_t*)(state+kStateTop)==(uintptr_t)(stack+32));
    puts("PASS: custom image registration bounds writes by native HKS stackLast and preserves fallback ABI");
}
'''.replace('HOOK_BODY',HOOK)
with tempfile.TemporaryDirectory(prefix='bo3-image-stack-') as folder:
    cpp,exe=Path(folder)/'test.cpp',Path(folder)/'test'
    cpp.write_text(FIXTURE)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror',
                    '-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=30)
