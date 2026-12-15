"""Exercise production UDP packet delivery/sending against fixed 960-byte packet storage."""
from pathlib import Path
import os, subprocess, tempfile

ROOT = Path(__file__).resolve().parents[1]
s = (ROOT / "t7_share.cpp").read_text()

def body(marker):
    start = s.index(marker)
    opening = s.index('{',start)
    depth = 0
    for idx in range(opening,len(s)):
        if s[idx] == '{': depth+=1
        elif s[idx] == '}':
            depth-=1
            if not depth: return s[start:idx+1]
    raise RuntimeError('broken function '+marker)

inbox_check=body('static bool InboxPacketFits(') if 'static bool InboxPacketFits(' in s else ''
send=body('static void SendUdp(')
deliver=body('static void Deliver(')
collect=body('static bool Collect(')

fixture=r'''
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <vector>
constexpr size_t kUdpChunk=960;
constexpr int kUdpInbox=2;
constexpr int kUdpSendTries=1;
constexpr int kUdpSendWaitUs=0;
constexpr int SCE_NET_ERROR_ENOBUFS=-3, SCE_NET_ERROR_EWOULDBLOCK=-4;
struct UdpHeader { uint32_t magic; uint8_t version,type; uint16_t size; uint32_t token; int32_t object; uint64_t offset,total; };
static_assert(sizeof(UdpHeader)==32);
constexpr size_t kUdpPacket=sizeof(UdpHeader)+kUdpChunk;
struct Arrival { uint32_t from; int size; uint8_t bytes[kUdpPacket]; };
struct Spin {
    std::atomic<bool>& flag;
    explicit Spin(std::atomic<bool>& taken):flag(taken){while(flag.exchange(true,std::memory_order_acquire)) {}}
    ~Spin(){flag.store(false,std::memory_order_release);}
};
static std::atomic<bool> g_inboxLock{false};
static Arrival* g_inbox=nullptr;
static int g_inboxCount=0,g_inboxHead=0;
static int sent=0;
using SceNetId=int;
struct SceNetSockaddr {char v[16];};
struct SceNetSockaddrIn {uint8_t sin_len=0,sin_family=0;uint16_t sin_port=0;struct {uint32_t s_addr=0;} sin_addr;};
constexpr uint8_t SCE_NET_AF_INET=2;
static uint16_t sceNetHtons(uint16_t p){return p;}
static int sceNetSendto(SceNetId,const void* packet,size_t n,int,const SceNetSockaddr*,int){
    assert(packet && n<=kUdpPacket);++sent;return (int)n;
}
static void sceKernelUsleep(int){}
SEND_BODY
INBOX_CHECK
DELIVER_BODY
COLLECT_BODY
int main(){
    UdpHeader hdr{};hdr.magic=0xAABBCCDD;hdr.size=8;
    std::vector<uint8_t> packet(kUdpPacket+64,0x3c);
    memcpy(packet.data(),&hdr,sizeof hdr);
    g_inbox=new Arrival[1];
    // The game's receiver can supply more than the private 992-byte packet.
    Deliver(0x1234,packet.data(),(int)packet.size());
    assert(g_inboxCount==0 && "oversized incoming packet was incorrectly queued");
    Deliver(0x1234,packet.data(),(int)sizeof hdr+7);
    assert(g_inboxCount==0 && "truncated incoming packet was incorrectly queued");
    Deliver(0x1234,packet.data(),(int)sizeof hdr-1);
    Deliver(0x1234,packet.data(),-1);
    assert(g_inboxCount==0);
    Deliver(0x1234,packet.data(),(int)sizeof hdr+8);
    assert(g_inboxCount==1);
    Arrival arrival{};assert(Collect(arrival));
    assert(arrival.from==0x1234 && arrival.size==(int)sizeof hdr+8);
    assert(memcmp(arrival.bytes,packet.data(),(size_t)arrival.size)==0 && g_inboxCount==0);
    hdr.size=(uint16_t)(kUdpChunk+64);
    SendUdp(1,0x11223344,3333,hdr,packet.data(),kUdpChunk+64);
    assert(sent==0 && "oversized outgoing packet was incorrectly accepted");
    hdr.size=1;
    SendUdp(1,0x11223344,3333,hdr,packet.data(),8);
    assert(sent==0 && "mismatched outgoing packet was incorrectly accepted");
    hdr.size=8;
    SendUdp(1,0x11223344,3333,hdr,packet.data(),8);
    assert(sent==1);
    delete[] g_inbox;
    std::puts("PASS: private UDP inbox/outbox drop oversized and malformed datagrams; valid packets survive");
}
'''.replace('SEND_BODY',send).replace('INBOX_CHECK',inbox_check).replace('DELIVER_BODY',deliver).replace('COLLECT_BODY',collect)
with tempfile.TemporaryDirectory(prefix='bo3-share-packet-') as d:
    cpp,exe=Path(d)/'test.cpp',Path(d)/'test'
    cpp.write_text(fixture)
    subprocess.run([os.environ.get('CXX','g++'),'-std=c++20','-Wall','-Wextra','-Werror',
                    '-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=30)
