#include <string.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>
#include <errno.h>
static int fds[2] = {-1,-1};
int ReadProcessMemory(void* p, const void* addr, void* buf, size_t n, size_t* done){
  if (fds[0] < 0) pipe(fds);
  size_t off = 0; *done = 0;
  while (off < n) { size_t k = n - off > 4096 ? 4096 : n - off;
    ssize_t w = write(fds[1], (const char*)addr + off, k);
    if (w != (ssize_t)k) return 0;
    char tmp[4096]; read(fds[0], tmp, k); memcpy((char*)buf + off, tmp, k); off += k; }
  *done = n; return 1; }
void* GetCurrentProcess(void){ return (void*)-1; }
int GetModuleHandleExA(uint32_t f, const void* a, void** m){ *m = 0; return 0; }
uint32_t GetModuleFileNameA(void* m, char* p, uint32_t c){ return 0; }
int QueryPerformanceCounter(int64_t* v){ struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); *v = t.tv_sec*1000000000LL+t.tv_nsec; return 1; }
int QueryPerformanceFrequency(int64_t* v){ *v = 1000000000LL; return 1; }
size_t VirtualQuery(const void* a, void* m, size_t l){ return 0; }
