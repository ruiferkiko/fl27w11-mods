#include <string.h>
int lzss(const unsigned char*src,int L,unsigned char*out,int outlen){
 unsigned char buf[4096]; memset(buf,0,4096); int r=4078,i=0,o=0;
 while(o<outlen && i<L){ int flags=src[i++];
  for(int b=0;b<8;b++){ if(o>=outlen||i>=L)break;
   if(flags&(1<<b)){unsigned char c=src[i++];out[o++]=c;buf[r]=c;r=(r+1)&4095;}
   else{ if(i+1>=L)break; int p=src[i]|((src[i+1]&0xF0)<<4); int n=(src[i+1]&15)+3; i+=2;
     for(int k=0;k<n&&o<outlen;k++){unsigned char c=buf[(p+k)&4095];out[o++]=c;buf[r]=c;r=(r+1)&4095;} } } }
 return o;}
