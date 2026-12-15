"""Exercise production HKS StringArgument rejection of invalid C-string names."""
from pathlib import Path
import os, subprocess, tempfile

ROOT=Path(__file__).resolve().parents[1]
s=(ROOT/'t7_mapimages.cpp').read_text()
start=s.index('static const char* StringArgument(')
end=s.index('static uint64_t RegisterImage_h(',start)
body=s[start:end]
assert "bytes[length] != 0" in body and "memchr(bytes" in body

fixture=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <climits>
#include <initializer_list>
static constexpr size_t kStateBase=80, kStateTop=72;
static constexpr uint32_t kTypeString=4;
static unsigned char state[128]{},stack[64]{},imageName[64]{};
static bool RangeReadable(uintptr_t p,size_t n){
    for(auto base : {(uintptr_t)state,(uintptr_t)stack,(uintptr_t)imageName}){
        const size_t size=base==(uintptr_t)state ? sizeof state : base==(uintptr_t)stack ? sizeof stack : sizeof imageName;
        if(p>=base && p-base<=size && n<=size-(p-base))return true;
    }
    return false;
}
PRODUCTION
static char* Setup(uint64_t length){
    memset(state,0,sizeof state);memset(stack,0,sizeof stack);memset(imageName,0,sizeof imageName);
    *(uint64_t*)(state+kStateBase)=(uintptr_t)stack;
    *(uint64_t*)(state+kStateTop)=(uintptr_t)(stack+16);
    *(uint32_t*)stack=kTypeString;
    *(uint64_t*)(stack+8)=(uintptr_t)imageName;
    *(uint64_t*)(imageName+8)=length;
    return (char*)imageName+20;
}
int main(){
    char* name=Setup(4);memcpy(name,"test\0",5);
    assert(StringArgument((uintptr_t)state,0)==name);
    name=Setup(4);memcpy(name,"testX",5);
    assert(StringArgument((uintptr_t)state,0)==nullptr && "unterminated Lua names cannot enter strlen/strncmp");
    name=Setup(4);memcpy(name,"te\0t\0",5);
    assert(StringArgument((uintptr_t)state,0)==nullptr && "embedded NUL cannot truncate the Lua name");
    name=Setup(0);name[0]=0;
    assert(StringArgument((uintptr_t)state,0)==name);
    name=Setup(256);name[0]=0;
    assert(StringArgument((uintptr_t)state,0)==nullptr);
    printf("PASS: native image-name Lua strings require a bounded, exact NUL terminator\n");
}
'''.replace('PRODUCTION',body)
with tempfile.TemporaryDirectory(prefix='bo3-image-string-') as d:
    cpp,exe=Path(d)/'test.cpp',Path(d)/'test';cpp.write_text(fixture)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror',
                    '-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=30)
