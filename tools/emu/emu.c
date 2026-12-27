/* Minimal 64x4 test emulator: runs the real microcode, one step per clock.
 *
 * emu <ucode.bin> <script> <file>... [-s hexaddr] [-stopos] [-speech]
 *   <file>    image to load: Intel HEX (*.hex), or raw binary as name.bin@hexaddr
 *   -s addr   start address (default: lowest address of the first file)
 *   -stopos   end the run when the program calls into 0xF000..0xF0FF. Use it
 *             when MinOS is not loaded. To use OS calls, load an OS image too.
 *   -speech   fit the TMS5220 speech card at 0xFEC0. It consumes speech data
 *             at the speed of the real one, but makes no sound.
 * <script> may be - for stdin: the machine waits for each line, so a test
 * program can peek at the state and decide what to press next.
 * Script lines (cycle counts are absolute, or +n after the previous line;
 * 8,000,000 = 1 second):
 *   <cycle> key <hex> [hex..]   PS/2 bytes, delivered 1 ms apart
 *   <cycle> joy <hex>           closed joystick switches (1 = closed)
 *   <cycle> nojoy               remove the joystick adapter
 *   <cycle> shot <file.pgm>     save the 400x240 viewport
 *   <cycle> poke <addr> <hex>   write a byte
 *   <cycle> peek <addr> <n>     print n bytes
 *   <cycle> speech              print the speech data received since the last time:
 *                               the bytes of each phrase, then "end" (complete),
 *                               "cut" (ran out of data) or "talking"; then the
 *                               number of writes the card would have missed
 *   <cycle> quit
 * The FLASH SSD is not modelled: 0x0000..0x0FFF is always RAM.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
enum { RO=1<<0,II=1<<1,CE=1<<2,ME=1<<3,MZ=1<<4,AO=1<<5,IC=1<<6,AI=1<<7,BI=1<<8,BO=1<<9,
 COH=1<<10,COL=1<<11,EO=1<<12,CIH=1<<13,CIL=1<<14,MIH=1<<15,MIL=1<<16,FI=1<<17,ES=1<<18,
 EC=1<<19,RI=1<<20,MC=1<<21,NI=1<<22,IO=1<<23 };
static uint32_t uc[32][256][16];
static uint8_t ram[65536];
static int kbd=-1, joy=0, hasjoy=1;
typedef struct { uint64_t t; char cmd[8], a[160]; } Ev;
static struct { uint64_t t; uint8_t b; } kq[20000]; static int nkq, ikq;
static uint64_t lost;

/* TMS5220 speech card, Speak External only. 8 kHz, a frame is 200 samples. */
enum { FRAME=200000, SPK_BUSY=200 };
static struct { int fitted, external, talk, stop, irq, n, bit; uint8_t fifo[16];
  uint64_t busy, frame; unsigned missed; char *log; size_t len, cap; } spk;
static void spk_log(const char *s){
  size_t n=strlen(s); if(spk.len+n+1>spk.cap){ spk.cap=2*(spk.len+n+1); spk.log=realloc(spk.log,spk.cap); if(!spk.log)exit(1); }
  strcpy(spk.log+spk.len,s); spk.len+=n;
}
static void spk_end(const char *s){ spk.external=spk.talk=spk.stop=0; spk.irq=1; spk_log(s); }
static int spk_bits(int k){
  int v=0; while(k--&&spk.n){ v=v<<1|(spk.fifo[0]>>spk.bit&1);
    if(++spk.bit==8){ spk.bit=0; memmove(spk.fifo,spk.fifo+1,15); if(--spk.n==8)spk.irq=1; } }
  return v;
}
static void spk_frame(uint64_t cyc){
  spk.frame=cyc+FRAME; if(spk.stop){spk_end(" end");return;}
  int e=spk_bits(4); if(e==15&&spk.n>=0){spk.stop=1;return;}
  if(e){ int rep=spk_bits(1), pitch=spk_bits(6); if(!rep)spk_bits(pitch?39:18); }
  if(!spk.n)spk_end(" cut");
}
static void spk_write(int reg,uint8_t b,uint64_t cyc){
  if(reg>1)return;
  if(cyc<spk.busy){spk.missed++;return;}
  spk.busy=cyc+SPK_BUSY;
  if(reg==1){spk.irq=0;return;}
  if(!spk.external){ if((b&0x70)==0x60){spk.external=1;spk.n=spk.bit=0;spk_log(" ");} return; }
  if(spk.n==16){spk.missed++;return;}
  char s[3]; sprintf(s,"%02x",b); spk_log(s); spk.fifo[spk.n++]=b;
  if(spk.n==9&&!spk.talk){spk.talk=1;spk.frame=cyc+FRAME/2;}
}
static uint8_t spk_read(int reg,uint64_t cyc){
  if(reg==1)return spk.talk<<7|(spk.n<=8)<<6|(spk.n==0)<<5;
  return (cyc<spk.busy)|(!spk.irq)<<1|(cyc<spk.busy)<<2;
}
static void shot(const char *fn){
  FILE *f=fopen(fn,"wb"); if(!f){perror(fn);exit(1);} fprintf(f,"P5\n400 240\n255\n");
  for(int y=0;y<240;y++)for(int x=0;x<400;x++)
    fputc((ram[0x430c+y*64+x/8]>>(x&7))&1?255:0,f);
  fclose(f);
}
static int loadfile(char*fn){
  int lo=65536,hi=-1; char*at=strrchr(fn,'@'); size_t L=strlen(fn);
  if(at){ *at=0; lo=strtol(at+1,0,16); FILE*f=fopen(fn,"rb"); if(!f){perror(fn);exit(2);}
    hi=lo+(int)fread(ram+lo,1,65536-lo,f)-1; fclose(f); }
  else if(L>4&&!strcmp(fn+L-4,".hex")){ FILE*f=fopen(fn,"r"); char l[600]; if(!f){perror(fn);exit(2);}
    while(fgets(l,sizeof l,f)){ unsigned n,a,t,b; if(sscanf(l,":%2x%4x%2x",&n,&a,&t)!=3||t)continue;
      for(unsigned i=0;i<n&&sscanf(l+9+2*i,"%2x",&b)==1;i++){int q=(a+i)&65535;ram[q]=b;if(q<lo)lo=q;if(q>hi)hi=q;} }
    fclose(f); }
  else { fprintf(stderr,"%s: use file.hex or file.bin@hexaddr\n",fn); exit(2); }
  printf("%s: %04x..%04x (%d bytes)\n",fn,lo,hi,hi-lo+1); fflush(stdout); return lo;
}
int main(int c,char**v){
  if(c<4){fprintf(stderr,"usage: emu ucode.bin script file.hex|file.bin@addr ... [-s addr] [-stopos] [-speech]\n");return 2;}
  FILE*f=fopen(v[1],"rb"); if(!f||fread(uc,1,sizeof uc,f)!=sizeof uc){fprintf(stderr,"ucode\n");return 2;} fclose(f);
  for(int i=0;i<65536;i++)ram[i]=(uint8_t)(i*73+(i>>8)*31); /* power-up garbage */
  int start=-1, stopos=0;
  for(int i=3;i<c;i++){
    if(!strcmp(v[i],"-stopos")){stopos=1;continue;}
    if(!strcmp(v[i],"-speech")){spk.fitted=1;continue;}
    if(!strcmp(v[i],"-s")&&i+1<c){start=strtol(v[++i],0,16);continue;}
    int lo=loadfile(v[i]); if(start<0)start=lo;
  }
  if(start<0){fprintf(stderr,"nothing loaded\n");return 2;}
  ram[0xffff]=0xfe;
  FILE*sc_f=strcmp(v[2],"-")?fopen(v[2],"r"):stdin; if(!sc_f){perror(v[2]);return 2;}
  uint64_t last=0; Ev e_={0}; Ev*e=&e_; int have=0, eof=0;
  uint8_t A=0,B=0,IR=0,bank=0x80; int sc=0; uint16_t PC=start,MAR=start; int N=0,C=0,Z=0,K=1,T=1;
  uint64_t cyc=0, uart_t=0; int uart=-1;
  for(;;cyc++){
    for(;;){ if(!have&&!eof){ char line[256], ts[32];
        if(!fgets(line,sizeof line,sc_f)){eof=1;break;}
        e->a[0]=0; if(line[0]=='#'||sscanf(line,"%31s %7s %159[^\n]",ts,e->cmd,e->a)<2)continue;
        e->t=ts[0]=='+'?last+strtoull(ts+1,0,10):strtoull(ts,0,10); last=e->t; have=1; }
      if(!have||e->t>cyc)break;
      have=0; unsigned a=0,b=0;
      if(!strcmp(e->cmd,"key")){char*s=e->a;int off,k=0;while(sscanf(s,"%x%n",&b,&off)==1){if(nkq<20000){kq[nkq].t=cyc+8000ull*k++;kq[nkq++].b=b;}s+=off;}}
      else if(!strcmp(e->cmd,"joy")){sscanf(e->a,"%x",&a);joy=a;hasjoy=1;}
      else if(!strcmp(e->cmd,"nojoy"))hasjoy=0;
      else if(!strcmp(e->cmd,"shot"))shot(e->a);
      else if(!strcmp(e->cmd,"poke")){sscanf(e->a,"%x %x",&a,&b);ram[a&65535]=b;}
      else if(!strcmp(e->cmd,"peek")){sscanf(e->a,"%x %u",&a,&b);printf("%llu %04x:",(unsigned long long)cyc,a);while(b--)printf(" %02x",ram[a++&65535]);puts("");fflush(stdout);}
      else if(!strcmp(e->cmd,"speech")){printf("%llu speech:%s%s missed %u\n",(unsigned long long)cyc,spk.log?spk.log:"",spk.external?" talking":"",spk.missed);
        fflush(stdout);spk.len=0;if(spk.log)*spk.log=0;}
      else if(!strcmp(e->cmd,"quit")){printf("done at %llu, lost key bytes %llu, pc %04x\n",(unsigned long long)cyc,(unsigned long long)lost,PC);return 0;}
    }
    while(ikq<nkq&&kq[ikq].t<=cyc){ if(kbd>=0)lost++; kbd=kq[ikq++].b; }
    int fl=(K<<4)|(T<<3)|(N<<2)|(C<<1)|Z;
    uint32_t w=uc[fl][IR][sc];
    if(stopos&&sc==0&&(MAR>>8)==0xf0){printf("OS call %04x at cycle %llu\n",MAR,(unsigned long long)cyc);return 0;}
    unsigned b2=(w&ES)?(uint8_t)~B:B, sum=A+b2+((w&EC)?1:0); uint8_t bus=0xff;
    if(w&RO){ bus=ram[MAR]; if(MAR==0xfe70&&hasjoy)bus=(uint8_t)(~joy)&0x1f;
      if(spk.fitted&&(MAR&0xfffc)==0xfec0)bus=spk_read(MAR&3,cyc); }
    else if(w&AO)bus=A; else if(w&BO)bus=B; else if(w&COL)bus=PC; else if(w&COH)bus=PC>>8;
    else if(w&EO)bus=sum; else if((w&ES)&&!(w&EC))bus=A&B; else if((w&EC)&&!(w&ES))bus=A|B;
    else if(((w&IO)||((w&MZ)&&!(w&MIH)))&&(w&(BI|AI))){
      if(w&BI){bus=kbd<0?0xff:kbd;kbd=-1;} else if(uart>=0&&cyc>=uart_t){bus=uart;uart=-1;} }
    if((w&IO)&&(w&AO)){uart=A;uart_t=cyc+160;}  /* Redux: OUT waits for its own echo */
    uint16_t npc=PC,nmar=MAR;
    if(w&RI){ ram[MAR]=bus; if(spk.fitted&&(MAR&0xfffc)==0xfec0)spk_write(MAR&3,bus,cyc); }
    if(spk.talk&&cyc>=spk.frame)spk_frame(cyc);
    if(w&CE)npc++; if(w&ME)nmar++;
    if(w&CIL)npc=(npc&0xff00)|bus; if(w&CIH)npc=(npc&0xff)|(bus<<8);
    if(w&MIL)nmar=(nmar&0xff00)|((w&MC)?(PC&0xff):bus);
    if(w&MIH)nmar=(nmar&0xff)|((w&MZ)?0:(w&MC)?(PC&0xff00):(bus<<8));
    if(w&FI){N=(sum>>7)&1;C=sum>255;Z=(sum&255)==0;K=kbd<0;T=!(uart>=0&&cyc>=uart_t);}
    if(w&NI)bank=bus;
    if(w&AI)A=bus; if(w&BI)B=bus; if(w&II)IR=bus;
    PC=npc;MAR=nmar; sc=(w&IC)?0:(sc+1)&15;
  }
  (void)bank;
}
