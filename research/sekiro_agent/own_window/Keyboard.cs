// Present only in the one-use window_keyboard build. No arbitrary key, HWND or injection controls.
using System;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;

internal static unsafe partial class Rig {
    [StructLayout(LayoutKind.Explicit, Size=40)]
    struct Input {
        [FieldOffset(0)] public uint type;
        [FieldOffset(10)] public ushort scan;
        [FieldOffset(12)] public uint flags;
        [FieldOffset(24)] public long marker;
    }
    [DllImport(U,ExactSpelling=true)]
    static extern uint SendInput(uint count,Input* events,int size);
    static Input keyDown,keyUp;
#if CRASH_TEST
    [DllImport(K)] static extern bool TerminateProcess(nint process,uint code);
#endif

    static bool CpuSample(out Cpu s) {
        s=default; s.at=Q();
        return GetSystemTimes(out s.idle,out s.kernel,out s.user);
    }
    static bool Enough(Cpu a,Cpu b) {
        long dt=b.at-a.at,idle=b.idle-a.idle,k=b.kernel-a.kernel,u=b.user-a.user;
        return dt>=Ms(180) && dt<=Ms(350) && idle>=0 && k>=idle && u>=0 && k+u>0
            && B.cpus>0 && 2*B.cpus*idle>=k+u;
    }
    static bool Fit(ref Member m,long now) =>
        m.warm>B.arm && m.ticks>=2 && m.gap>0 && m.gap<=Ms(4) &&
        now-Read(ref m.tick)<=Ms(4) && now-m.warm>=2*S+1;
    static bool Eligible(long now) =>
        !Stopped() && B.owner.tick>0 && now-B.owner.tick<=Hz/40 &&
        now-B.restore.tick<=Hz/20 && now-B.target.tick<Ms(4) && now-B.control.tick<Ms(4) &&
        B.target.exited==0 && B.control.exited==0 && B.cCount==0 && B.tCount==0 &&
        B.held==0 && B.neutral==0 && B.switched>0 && B.wasReady==1 && B.backReady>0 &&
        B.operatorAt>B.switched && B.permitAt>=B.operatorAt && now<B.permitUntil &&
        B.c.at<=now && now-B.c.at<=Ms(350) && Enough(B.a,B.b) && Enough(B.b,B.c) &&
        Fit(ref B.supervisor,now) && Fit(ref B.guardian,now) && B.epoch==1 &&
        B.sample>B.ask && B.sample==B.progress && B.planned==B.sample &&
        B.supervisor.armed>=B.sample && B.guardian.armed>=B.sample &&
        B.approved>=Math.Max(B.supervisor.armed,B.guardian.armed) &&
        B.approved<=now && now+Hz/2000<B.expires && B.expires<=B.lease &&
        B.expires+Ms(50)+S<B.permitUntil && B.alarm==0 && B.routeLost==0;

    static void ReadyPress() {
        if(!PauseTo(B.operatorAt+Ms(2370)))return;
        B.cpus=Environment.ProcessorCount;
        if(!Route(true) || !CpuSample(out B.a) || !PauseTo(B.a.at+Ms(250)) ||
           !CpuSample(out B.b) || !PauseTo(B.b.at+Ms(250)) || !CpuSample(out B.c) ||
           !Enough(B.a,B.b) || !Enough(B.b,B.c) || !StopAbsent()){
            Stop(Q(),42); return;
        }
        B.permitAt=Q();
        Volatile.Write(ref B.arm,Q());
        long plannedAt=B.operatorAt+Ms(3000);
        while(!Stopped() && Q()<plannedAt) {
            B.executor.tick=Q();
            if(B.executor.tick>B.arm+Ms(200)){ Stop(Q(),43);return; }
            Thread.SpinWait(45);
        }
        if(Stopped())return;
        if(!Route(true) || !StopAbsent() || !Fit(ref B.supervisor,Q()) || !Fit(ref B.guardian,Q())) {
            Stop(Q(),44);return;
        }
        Volatile.Write(ref B.ask,Q());
        while(!Stopped() && Read(ref B.sample)==0 && Q()-B.ask<Ms(4))Thread.SpinWait(24);
        if(B.sample==0 || Stopped()){Stop(Q(),45);return;}
        B.lease=B.sample+Hz/40;
        B.expires=Math.Min(B.sample+S,Math.Min(B.lease,B.permitUntil-Ms(50)-S));
        Volatile.Write(ref B.planned,B.sample);
        while(!Stopped() && Read(ref B.approved)==0 && Q()<B.expires)Thread.SpinWait(24);
        if(!Eligible(Q()) || !Route(true) || !StopAbsent()) {Stop(Q(),46);return;}
        // Register exactly once, even if the final check vetoes. There is no second down path.
        if(Interlocked.CompareExchange(ref B.block,SPENT,0)!=0)return;
        B.consumed=Q(); B.status=B.consumed; B.down.role=EX; B.down.token=keyDown.marker;
        B.down.claim=B.consumed; B.call=Q();
        if(!Route(true) || !Eligible(Q())) {Stop(Q(),47);return;}
        B.down.pass=Q();
        if(Stopped() || Q()+Hz/2000>=B.expires) {Stop(Q(),48);return;}
        Input item=keyDown;
        long enter=Q();
        if(enter+Hz/2000>=B.expires || Stopped()) {Stop(enter,48);return;}
        Volatile.Write(ref B.down.enter,enter);
        uint count=SendInput(1,&item,40);
        B.down.returned=Q();
        Volatile.Write(ref B.down.inserted,(int)count);
        if(count!=1 || B.down.returned>=B.expires || (B.stop>0 && B.stop<=B.down.returned+1))Alarm(49);
    }
    static void Timer(ref Member me) {
        me.warm=me.tick=Q();
        while(!Closing() && Read(ref B.down.enter)==0) {
            if(Stopped()) {
                if((Volatile.Read(ref B.block)&SPENT)==0 || B.executor.exited!=0 || B.ending!=0)break;
                Thread.SpinWait(40);
                continue;
            }
            long n=Q(); me.gap=Math.Max(me.gap,n-me.tick); ++me.ticks;
            Volatile.Write(ref me.tick,n);
            if(Read(ref B.planned)>0 && me.armed==0 && B.epoch==1 && B.sample==B.progress &&
               B.sample==B.planned && B.expires<=B.lease && n<B.expires && Route(true))
                Volatile.Write(ref me.armed,Q());
            if(role==SUP && B.approved==0 && me.armed>0 && Read(ref B.guardian.armed)>0 &&
               B.progress==B.sample && n<B.expires && !Stopped())
                Volatile.Write(ref B.approved,Q());
            if(n>B.arm+Ms(300)) {Stop(n,50);break;}
            Thread.SpinWait(40);
        }
    }
    static void TryUp(long now) {
        if(B.upOwner!=0 || B.held!=1 || B.neutral!=0 ||
           B.first.token!=B.signatureDown || B.first.observed==0 || B.first.order!=1 ||
           B.tCount!=1 || B.cCount!=0 || B.routeLost!=0 || !Route(true))return;
        long claim=Q();
        if(claim>=L() || (role==EX && (Stopped() || claim<B.call+Ms(50) ||
           claim+Hz/2000>=Lead(SUP))) || (role!=EX && !Stopped() && claim<Lead(role)))return;
        // Publish owner and original claim time together. A suspended winner cannot hide its age.
        long word=checked(claim*8+role);
        if(Interlocked.CompareExchange(ref B.upOwner,word,0)!=0)return;
        if(role!=EX && !Stopped())Stop(claim,51);
        B.up.role=role; B.up.token=keyUp.marker;
        Volatile.Write(ref B.up.claim,claim);
        Input item=keyUp;
        if(!Route(true) || B.neutral!=0 || B.held!=1 || B.upOwner!=word){Lost(52);return;}
        B.up.pass=Q(); B.upLimit=L();
        long entry=Q();
        // A subsequent ordinary stop only revokes new downs. It never cancels paired cleanup.
        if(entry>=B.upLimit || entry-claim>=Ms(2) || B.routeLost!=0 ||
           (role==EX && entry>=Lead(SUP))) {Alarm(53);return;}
        Volatile.Write(ref B.up.enter,entry);
        uint count=SendInput(1,&item,40);
        B.up.returned=Q();
        Volatile.Write(ref B.up.inserted,(int)count);
        if(count!=1 || B.up.returned>=L() || B.up.returned-claim>=Ms(2) ||
           (role==EX && B.up.returned>=Lead(SUP)))Alarm(54);
    }
    static void Confirm() {
        // Called only by T after its own message loop observed and applied both transitions.
        if(B.down.inserted!=1 || Volatile.Read(ref B.up.inserted)!=1)return;
        long limit=L();
        if(B.tCount!=2 || B.cCount!=0 || B.held!=0 || B.neutral!=1 || B.second.order!=2 ||
           B.second.token!=B.up.token || B.first.token!=B.down.token ||
           B.first.pid!=Environment.ProcessId || B.second.pid!=Environment.ProcessId ||
           B.first.at<=B.down.enter+1 || B.first.at>=B.expires ||
           B.second.at<=B.up.enter+1 || B.up.returned-B.up.claim>=Ms(2) ||
           !Route(true)) {Alarm(55);return;}
        long at=Q();
        if(at>=limit || B.alarm!=0){Alarm(56);return;}
        B.proofLimit=limit;
        Volatile.Write(ref B.witness,at);
    }
    static void Watch(ref Member me) {
        while(!Closing() && Read(ref B.witness)==0 && B.ending==0) {
            long n=Q(),prior=Read(ref me.tick);
            if(B.down.enter==0)return;
#if CRASH_TEST
            // The one fault of this build: no clean-up, no message, the process is simply gone while K is held.
            if(role==EX && B.held==1 && n>=B.call+Ms(20))TerminateProcess(-1,99);
#endif
            if(B.alarm!=0 && (B.routeLost!=0 || B.upOwner!=0))return;
            if(n>=L()){if(B.witness==0)Alarm(57);return;}
            if(n>=B.expires && B.held==0 && B.first.observed==0 && B.alarm==0)Alarm(67);
            long word=Read(ref B.upOwner);
            if(word!=0 && B.up.inserted==0 && n-(word>>3)>=Ms(2)){Alarm(58);return;}
            long p=Read(ref B.progress),s=Read(ref B.status);
            if(n-p>Hz/40)Stop(p+Hz/40,59);
            if(n-s>Hz/60)Stop(s+Hz/60,60);
            if(n-B.target.tick>Hz/60 || n-B.control.tick>Hz/60 ||
               n-B.owner.tick>Hz/40 || n-B.restore.tick>Hz/20)Stop(n,61);
            long old=Math.Min(Read(ref B.supervisor.tick),Read(ref B.guardian.tick));
            if(n-old>Ms(4) || (role!=EX && n-prior>Ms(4))) {
                Stamp(ref B.pressure,n);Stop(n,62);
            }
            if(n-prior>=Hz/8000) {
                if(n-prior>=Hz/8000 && !Route(false)){Lost(63);return;}
                if(role==EX && !Stopped()) {
                    B.statusGap=Math.Max(B.statusGap,n-s);
                    B.statusLast=s;
                    Volatile.Write(ref B.status,n);
                }
                Volatile.Write(ref me.tick,n);
            }
            if(B.upOwner==0 && (role==EX ? n>=B.call+Ms(50) && !Stopped() :
                         Stopped() || n>=Lead(role)))TryUp(n);
            Thread.SpinWait(35);
        }
        if(B.witness!=0 && B.alarm==0 && B.up.inserted==1)Stamp(ref B.done,Q());
    }
    static void RunKey(ref Member me) {
        while(!Closing() && !Stopped() && Read(ref B.operatorAt)==0)Thread.Sleep(1);
        if(Stopped() || Closing())return;
        if(!Route(true) || !StopAbsent() || B.mode!=1 || B.wasReady!=1 || B.readyAt==0 ||
           B.operatorAt<B.readyAt || B.permitUntil<=Q()+Hz*4 || B.block!=0 ||
           B.target.hwnd==B.control.hwnd || B.target.pid==B.control.pid || B.backReady==0) {
            Stop(Q(),64);return;
        }
        // The fixed Win32 import is resolved only behind the authenticated local operator gate.
        Marshal.Prelink(typeof(Rig).GetMethod(nameof(SendInput),BindingFlags.NonPublic|BindingFlags.Static));
        keyDown=new Input{type=1,scan=0x25,flags=8,marker=B.signatureDown};
        keyUp=new Input{type=1,scan=0x25,flags=10,marker=Token(role)};
        if(role==EX)ReadyPress();
        else {
            while(!Closing() && !Stopped() && Read(ref B.arm)==0)Thread.Sleep(1);
            if(!Stopped() && !Closing())Timer(ref me);
        }
        if(B.down.enter>0)Watch(ref me);
        // No background resume. The controller keeps the receipt windows alive until sealing.
        if(B.witness==0 && B.down.enter==0 && !Stopped()) Stop(Q(),65);
    }
}
