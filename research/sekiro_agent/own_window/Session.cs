using System;
using System.Diagnostics;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;

internal static unsafe partial class Rig {
    const int T=1,C=2,EX=3,SUP=4,GUARD=5,BACK=6;
#if WINDOW_KEYBOARD
    static readonly bool live=true;
#else
    static readonly bool live=false;
#endif
#if CRASH_TEST
    static readonly bool crash=true;   // K goes down, then the pressing process dies on purpose while it is held.
    const string stage="window_crash";
#elif WINDOW_KEYBOARD
    static readonly bool crash=false;
    const string stage="window_keyboard";
#else
    static readonly bool crash=false;
    const string stage="window_isolation";
#endif
    static string session,privateName,record;
    static int role;
    static MemoryMappedFile map;
    static MemoryMappedViewAccessor view;
    static byte* memory;
    static ref Book B => ref *(Book*)memory;
    static long Q()=>Stopwatch.GetTimestamp();
    static readonly long Hz=Stopwatch.Frequency;
    static long Ms(int num)=>num*Hz/1000;
    static long S=>Hz/120;
    static long Read(ref long x)=>Volatile.Read(ref x);
    static long Stamp(ref long dest,long now)=>Interlocked.CompareExchange(ref dest,now,0);
    struct Member {
        public int pid,tid;
        public long born,ready,hwnd,tick,armed,warm,gap,ticks,exited;
        public long sealAt,sealStop,sealPermit,sealT,sealC;
    }
    struct Edge {
        public long at,token,bits,observed;
        public int code,order,pid;
    }
    struct Dispatch {
        public long claim,pass,enter,returned,token;
        public int role,inserted;
    }
    struct Cpu { public long at,idle,kernel,user; }
    struct Book {
        public Member owner,target,control,executor,supervisor,guardian,restore;
        public long born,until,switched,restored,backReady,readyAt,operatorAt;
        public long switchReturned,inputReady,restoreBegin,restoreReturned;
        public int switchResult,switchError,firstFlags,lastFlags,restoreResult,restoreError;
        public long created,permitAt,permitUntil,request,stop,alarm,routeLost;
        public long quarantine,ending,done,consumed,seal0,seal50,seal100;
        public int mode,stopCode,alarmCode,close,failed,block;
        public long planned,expires,arm,approved,epoch,sample,lease,call,progress,status,pressure;
        public long sourceGap,statusGap,sourceLast,statusLast,ask;
        public long signatureDown,signatureEx,signatureSup,signatureGuard;
        public long witness,upOwner,proofLimit,upLimit,stopSeen;
        public int tCount,cCount,held,neutral,wasReady,cpus;
        public Edge first,second,extra;
        public Dispatch down,up;
        public Cpu a,b,c;
    }
    static ref Member Role(int i) {
        switch(i){
            case 0:return ref B.owner; case T:return ref B.target; case C:return ref B.control;
            case EX:return ref B.executor; case SUP:return ref B.supervisor;
            case GUARD:return ref B.guardian; case BACK:return ref B.restore;
            default:throw new InvalidDataException("role");
        }
    }
    static long Born()=>Process.GetCurrentProcess().StartTime.ToUniversalTime().Ticks;
    static void Join(bool creator) {
        privateName="A2W_"+session;
        string name=@"Local\"+privateName;
        map=creator?MemoryMappedFile.CreateNew(name,sizeof(Book)):MemoryMappedFile.OpenExisting(name);
        view=map.CreateViewAccessor(0,sizeof(Book));
        view.SafeMemoryMappedViewHandle.AcquirePointer(ref memory);
        if(creator) {
            B.born=Q(); B.until=B.born+Hz*100; B.mode=live?1:0;
            B.owner.pid=Environment.ProcessId;
            B.owner.born=Born(); B.owner.tid=GetCurrentThreadId();
            long marker=RandomNumberGenerator.GetInt32(1<<24,1<<28);
            B.signatureDown=(marker<<3)|1; B.signatureEx=(marker<<3)|2;
            B.signatureSup=(marker<<3)|3; B.signatureGuard=(marker<<3)|4;
        } else {
            ref Member m=ref Role(role);
            long end=Q()+2*Hz;
            while(Volatile.Read(ref m.pid)==0 && Q()<end) Thread.Sleep(1);
            Need(m.pid==Environment.ProcessId && m.born==0 && B.mode==(live?1:0)
                 && Q()<B.until && B.owner.pid>0 && B.owner.born>0 && B.close==0,"unauthorized role");
            using var parent=Process.GetProcessById(B.owner.pid);
            Need(parent.StartTime.ToUniversalTime().Ticks==B.owner.born,"stale owner");
            m.tid=GetCurrentThreadId(); m.born=Born();
        }
    }
    // Authorization and revocation race on one word. A stopped session cannot become eligible again.
    const int SEALED=2,SPENT=1;
    static void Stop(long at,int reason) {
        Interlocked.Or(ref B.block,SEALED);
        if(Stamp(ref B.stop,at)==0) Volatile.Write(ref B.stopCode,reason);
        long prior;
        while((prior=Read(ref B.stop))>at && Interlocked.CompareExchange(ref B.stop,at,prior)!=prior){}
        Stamp(ref B.quarantine,at);
    }
    static void Alarm(int code) {
        long at=Q(); Stop(at,code);
        if(Stamp(ref B.alarm,at)==0) Volatile.Write(ref B.alarmCode,code);
    }
    static void Lost(int code) {
        long now=Q(); Stamp(ref B.routeLost,now); Stop(now,code);
        if(Read(ref B.down.enter)!=0 && Read(ref B.witness)==0) Alarm(code);
    }
    static bool Stopped()=> (Volatile.Read(ref B.block)&SEALED)!=0;
    static bool Closing()=>Volatile.Read(ref B.close)!=0 || Q()>=B.until;
    static bool PauseTo(long target) {
        while(Q()<target) {
            if(Stopped() || Closing())return false;
            Thread.Sleep(1);
        }
        return !Stopped();
    }
    static long D()=>Math.Min(Math.Min(B.call+Ms(50)+S,B.call+Ms(100)),B.permitUntil);
    static long L() {
        long stop=Read(ref B.stop);
        long last=Math.Min(Read(ref B.progress),Read(ref B.status));
        long due=Math.Min(D(),last+Hz*5/120);
        return stop==0?due:Math.Min(due,stop+Hz/30);
    }
    static long Lead(int r)=>Math.Min(L(),B.planned+Ms(50)+S)-(r==GUARD?Ms(6):Hz*65/10000);
    static long Token(int r)=>r==EX?B.signatureEx:r==SUP?B.signatureSup:r==GUARD?B.signatureGuard:0;
    static void Seal(ref Member m) {
        m.sealStop=Read(ref B.stop); m.sealPermit=Volatile.Read(ref B.block);
        m.sealT=Volatile.Read(ref B.tCount); m.sealC=Volatile.Read(ref B.cCount);
        Volatile.Write(ref m.sealAt,Q());
    }
    static int Main(string[] args) {
        try {
            Need(Environment.Is64BitProcess && OperatingSystem.IsWindows() && Hz==10000000,"requires native x64 QPC 10 MHz");
            here=GetThreadDesktop(GetCurrentThreadId());
            Need(ObjName(GetProcessWindowStation())=="WinSta0","interactive window station");
            if(args.Length==0) {
                Need(ObjName(here)=="Default" && InputIs(here,true),"start only on Default");
                return Parent();
            }
            Need(args.Length==2 && Guid.TryParseExact(args[0],"N",out _) &&
                 int.TryParse(args[1],out role) && role>=T && role<=BACK,"no options, targets or fault injection");
            session=args[0]; Join(false);
            Need(ObjName(here)==(role==BACK?"Default":privateName),"unexpected desktop");
            if(live)VerifyGrant();
            if(role==T||role==C) Window();
            else if(role==BACK) Backup();
            else Worker();
            Volatile.Write(ref Role(role).exited,Q());
            return 0;
        } catch(Exception e) {
            if(memory!=null && role>0 && role<=BACK && Role(role).pid==Environment.ProcessId) {
                Interlocked.CompareExchange(ref B.failed,role,0); Alarm(90+role);
            }
            Console.Error.WriteLine(e.ToString()); return 2;
        }
    }
}
