"""Exercise production UdpPull against a same-token packet from a different peer."""
from pathlib import Path
import os, subprocess, tempfile

source=(Path(__file__).resolve().parents[1]/'t7_share.cpp').read_text()
start=source.index('static const char* UdpPull(')
end=source.index('\nstruct ListSink',start)
production=source[start:end]
fixture=r'''
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>
constexpr size_t kUdpChunk=960;
constexpr int kUdpRing=4,kUdpBatch=8,kUdpLowSlots=8;
constexpr uint64_t kUdpRtoMinUs=30000,kUdpRtoMaxUs=1000000,kUdpQuietUs=3000000;
constexpr uint64_t kUdpScanUs=100000,kUdpLowSpanS=10,kUdpStatsEveryUs=1000000,kUdpReportUs=1000000;
constexpr size_t kUdpListMax=4096;
constexpr double kUdpWindowMin=1.0,kUdpWindowMax=8.0;
constexpr int kUdpStats=4,kUdpStatsObject=-3,kUdpRefuse=3,kUdpPiece=2;
struct UdpHeader {uint32_t magic;uint8_t version,type;uint16_t size;uint32_t token;int32_t object;uint64_t offset,total;};
static_assert(sizeof(UdpHeader)==32);
struct Arrival {uint32_t from;int size;uint8_t bytes[sizeof(UdpHeader)+kUdpChunk];};
struct Piece {uint8_t state,tries;uint64_t askedAt;};
struct Link {
 void* stream;int socket;uint16_t port;uint32_t address,token;Piece* pieces;void* slots;
 char* list;size_t listSize,listAt;uint64_t resent;double window;bool starting;
 uint64_t smoothed,fastest,timeout,lows[kUdpLowSlots],lowAt[kUdpLowSlots],reportAt,reportBytes;uint8_t version;
};
using Sink=bool(*)(void*,uint64_t,const uint8_t*,size_t);
static std::atomic<bool> g_stop{false};
static std::atomic<uint64_t> g_received{0},g_hostRead{0},g_hostUpload{0},g_writeUs{0},g_writeBytes{0};
static uint64_t g_now=1000000;
static uint64_t sceKernelGetProcessTime(){g_now+=1000;return g_now;}
static void sceKernelUsleep(int){}
static void T7Log_Write(const char*,...){}
static const char* Refusal(uint64_t){return "other peer refused";}
static UdpHeader AskHeader(Link&,int32_t,uint64_t,uint64_t){return {};}
static void SendUdp(int,uint32_t,uint16_t,const UdpHeader&,const void*,size_t){}
static std::deque<Arrival> g_queue;
static bool Collect(Arrival& a){if(g_queue.empty())return false;a=g_queue.front();g_queue.pop_front();return true;}
static bool Store(void* v,uint64_t off,const uint8_t* data,size_t n){assert(off==0 && n==4);*((std::string*)v)=std::string((const char*)data,n);return true;}
PRODUCTION
static Arrival Make(uint32_t from,uint8_t type,const char* data=""){
 Arrival a{};a.from=from;a.size=sizeof(UdpHeader)+4;
 UdpHeader h{};h.version=2;h.token=42;h.type=type;h.object=3;h.size=4;h.total=4;
 memcpy(a.bytes,&h,sizeof h);memcpy(a.bytes+sizeof h,data,4);return a;
}
int main(){
 constexpr uint32_t good=0xABCDEF01,rogue=0xABCDEF02;
 for(int mode=0;mode<2;++mode){
   g_queue.clear();g_stop=false;g_received=0;
   Piece pieces[kUdpRing]{};Link link{};link.address=good;link.token=42;link.port=1234;link.socket=1;
   link.version=1;link.pieces=pieces;link.window=2.0;link.starting=true;link.reportAt=g_now;link.timeout=300000;
   if(mode==0)g_queue.push_back(Make(rogue,kUdpPiece,"EVIL"));
   if(mode==1)g_queue.push_back(Make(rogue,kUdpRefuse,"XXXX"));
   g_queue.push_back(Make(good,kUdpPiece,"GOOD"));
   std::string contents;uint64_t length=4;
   const char* err=UdpPull(link,3,0,&length,Store,&contents);
   assert(err==nullptr && contents=="GOOD" && "foreign same-token datagram must not poison current download");
   assert(g_received==4);
 }
 std::puts("PASS: UdpPull accepts only selected host; wrong-peer data/refusal cannot alter downloaded bytes");
}
'''.replace('PRODUCTION',production)
with tempfile.TemporaryDirectory(prefix='bo3-share-identity-') as d:
    cpp,exe=Path(d)/'test.cpp',Path(d)/'test';cpp.write_text(fixture)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror',
                    '-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=30)
