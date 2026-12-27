"""Isolate the board loader with synthetic return codes, never real keybag data."""
from pathlib import Path
import subprocess,tempfile
src=Path('device/package/KeyStoreProbe.cpp').read_text()
a=src.index('static void native_aks_keybag_try_load(')
b=src.index('\n}',a)+2
stub=r'''
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cerrno>
volatile uint32_t native_aks_load_phase, native_aks_read_errno, native_aks_load_rc;
int native_owner_data_device=0, ioerr=0, rc=0, loaded=0, freed=0;
bool ready=false, oom=false;
bool keybag_data_ready(){return ready;}
int native_aks_keybag_enabled(){return 1;}
void* IOMallocData(size_t n){return oom?nullptr:malloc(n);}
void native_aks_keybag_free_scratch(void* p,size_t){++freed;free(p);}
__attribute__((weak)) int32_t native_aks_keybag_load_slots(const uint8_t*,const uint8_t*){++loaded;return rc;}
namespace unixnu {
namespace aks_keybag { constexpr size_t kDualSlotBytes=8192,kSlotSize=4096; }
namespace aks_keybag_file { int loadDualSlots(int,uint8_t*){return ioerr;} }
}
'''
test=r'''
int main(int argc,char** argv){
 assert(argc==3);ioerr=atoi(argv[1]);rc=atoi(argv[2]);
 native_aks_keybag_try_load();
 assert(native_aks_load_phase==0 && !loaded);
 ready=true;oom=true;native_aks_keybag_try_load();
 assert(native_aks_load_phase==2 && !loaded);
 oom=false;native_aks_keybag_try_load();native_aks_keybag_try_load();
 assert(freed==1 && native_aks_read_errno==(uint32_t)ioerr);
 if(ioerr && ioerr!=ENOENT) assert(!loaded && native_aks_load_phase==3);
 else assert(loaded==1 && native_aks_load_phase==4 && native_aks_load_rc==(uint32_t)rc);
}
'''
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'load'
 subprocess.run(['clang++','-x','c++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-','-o',exe],input=stub+src[a:b]+test,text=True,check=True)
 for e,r in [(0,0),(2,0),(5,0),(13,0),(0,-2),(2,-2)]:
  subprocess.run([exe,str(e),str(r)],check=True)
 print('PASS: six synthetic read/load cases; readiness, allocation retry, once-only dispatch and cleanup')
