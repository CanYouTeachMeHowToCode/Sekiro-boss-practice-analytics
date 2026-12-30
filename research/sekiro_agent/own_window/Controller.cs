using System;
using System.IO;
using System.Diagnostics;
using System.Threading;
using System.Text;
using System.Text.Json;
using System.Security.Cryptography;
using System.Runtime.InteropServices;

internal static unsafe partial class Rig {
    static readonly string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
        "Documents","ChatGPT","只狼boss分析项目","A2_W00_20261230");
    static readonly string stopFile=Path.Combine(root,"STOP");
    static readonly JsonSerializerOptions json=new JsonSerializerOptions { IncludeFields=true,WriteIndented=true };
    static string Digest(string p)=>Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(p)));
    static string HostId()=>Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(Environment.MachineName)));
    static void Store(string path,object data) {
        byte[] bytes=JsonSerializer.SerializeToUtf8Bytes(data,json);
        using var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read);
        f.Write(bytes); f.Flush(true);
    }
    static bool StopAbsent() {
        try { File.GetAttributes(stopFile); return false; }
        catch(FileNotFoundException) { return true; }
        catch { return false; }
    }
#if CRASH_TEST
    const string scope="window_crash|private_desktop|T:K|C:none|S04-H|manual|budget=1|50ms|cap=100ms|D2|no_game|no_retry";
    const string signer="2026-12-30 / S04-H / local confirmation required",fault="executor_dies_20ms";
    static bool FaultGranted(JsonElement f)=>f.ValueKind==JsonValueKind.String && f.GetString()==fault;
#else
    const string scope="window_keyboard|private_desktop|T:K|C:none|W00|manual|budget=1|50ms|cap=100ms|D2|no_game|no_retry";
    const string signer="2026-12-30 / W00 / local confirmation required";
    static bool FaultGranted(JsonElement f)=>f.ValueKind==JsonValueKind.False;
#endif
    static long grantEnd;
    static string grantHash;
    static void VerifyGrant() {
        Need(!File.Exists(Path.Combine(root,"SEALED")) && !File.Exists(Path.Combine(root,"LOCKOUT"))
             && StopAbsent(),"spent, locked or stopped");
        string grant=Path.Combine(root,"owner.json");
        byte[] raw=File.ReadAllBytes(grant);
        using var doc=JsonDocument.Parse(raw);
        var f=doc.RootElement;
        long now=DateTimeOffset.UtcNow.ToUnixTimeSeconds(), start=f.GetProperty("from").GetInt64();
        grantEnd=f.GetProperty("until").GetInt64();
        Need(f.GetProperty("scope").GetString()==scope && f.GetProperty("machine").GetString()==HostId()
          && f.GetProperty("assembly").GetString()==Digest(typeof(Rig).Assembly.Location)
          && f.GetProperty("runtime").GetString()==Digest(Path.ChangeExtension(typeof(Rig).Assembly.Location,"runtimeconfig.json"))
          && f.GetProperty("stage").GetString()==stage && f.GetProperty("budget").GetInt32()==1
          && f.GetProperty("owner").GetString()==signer
          && f.GetProperty("switch").GetBoolean() && FaultGranted(f.GetProperty("faults"))
          && f.GetProperty("session").GetString()==session
          && start<=now && now+120<grantEnd && grantEnd-start<=900,"grant conditions");
        int count=0; foreach(var item in f.EnumerateObject())count++;
        Need(count==12,"unknown grant field");
        grantHash=Convert.ToHexString(SHA256.HashData(raw));
    }
    static bool NoExit(nint[] ps) {
        for(int i=T;i<=BACK;i++)if(ps[i]==0 || WaitForSingleObject(ps[i],0)!=258)return false;
        return true;
    }
    static bool Ready(nint[] ps) {
        if(!NoExit(ps)||Stopped())return false;
        for(int i=T;i<=BACK;i++)if(Read(ref Role(i).ready)==0)return false;
        return Read(ref B.backReady)>0;
    }
    static void Monitor(nint[] ps) {
        long last=Q();
        while(!Closing() && !Stopped() && Read(ref B.done)==0) {
            long now=Q(); Volatile.Write(ref B.owner.tick,now);
            if(!NoExit(ps)) {
                if(Read(ref B.done)==0 && !Stopped())Stop(last,30);
                break;
            }
            if(!StopAbsent()) {Stop(last,31);break;}
            if(now>B.readyAt+Hz*45 && B.operatorAt==0){Stop(now,32);break;}
            if(now>B.until-Hz*10) {Stop(now,33);break;}
            last=now;
            if(B.arm==0)Thread.Sleep(1);
            else while(Q()-now<Hz/2000)Thread.SpinWait(60);
        }
    }
    static void ProbeStop() {
        // Exercise the independent C stop listener with no permit and no input API in this build.
        Volatile.Write(ref B.request,Q());
        long limit=B.request+Hz/30;
        while(Read(ref B.stopSeen)==0 && Q()<limit)Thread.SpinWait(50);
        if(B.stopSeen==0 || B.stopSeen>=limit || B.stop!=B.request || !Stopped())Alarm(34);
    }
    static void LockAndCheck() {
        if(B.stop==0)return;
        string file=Path.Combine(live?root:record,"LOCKOUT");
        Store(file,new {session,stage,B.stop,B.stopCode,B.alarm,B.alarmCode,B.quarantine,at=Q()});
        long begin=Q();
        for(int i=0;i<3;i++) {
            while(Q()<begin+i*Ms(50))Thread.Sleep(1);
            long at=Q();
            Need(Stopped() && File.Exists(file) && B.quarantine!=0,"lost lockout");
            if(i==0)B.seal0=at; else if(i==1)B.seal50=at;else B.seal100=at;
        }
    }
    static bool SendersExited() {
        for(int i=EX;i<=GUARD;i++) {
            ref Member m=ref Role(i);
            if(m.pid==0 || Read(ref m.exited)!=0)continue;
            try {
                using var p=Process.GetProcessById(m.pid);
                if(p.StartTime.ToUniversalTime().Ticks==m.born && !p.HasExited)return false;
            } catch(ArgumentException) {} catch {return false;}
        }
        return true;
    }
#if WINDOW_KEYBOARD
    static int ActiveFlags(nint want,nint old,string name) {
        int flags=(InputIs(want,true)?1:0)|(InputIs(old,false)?2:0);
        nint input=OpenInputDesktop(0,false,1);
        if(input!=0) {
            try { if(ObjName(input)==name)flags|=4; }
            finally {CloseDesktop(input);}
        }
        return flags;
    }
    static void Activate(nint desk,nint home,nint[] ps) {
        B.owner.tick=Q(); B.switched=Q();
        bool switched=SwitchDesktop(desk);
        B.switchError=switched?0:Marshal.GetLastWin32Error();
        B.switchResult=switched?1:-1; B.switchReturned=Q();
        B.firstFlags=B.lastFlags=ActiveFlags(desk,home,privateName);
        Need(switched,"SwitchDesktop returned false, last error "+B.switchError);
        // No automatic switch retry. A successful request does not arm a window. Enter
        // operator confirmation only after both desktop handles and the input name agree.
        long until=Q()+2*Hz,stable=0;
        while(Q()<until && Ready(ps) && StopAbsent()) {
            B.owner.tick=Q();
            B.lastFlags=ActiveFlags(desk,home,privateName);
            if(B.lastFlags==7 && Both(desk)) {
                if(stable==0)stable=Q();
                if(Q()-stable>=Ms(100)){B.inputReady=Q();return;}
            } else stable=0;
            Thread.Sleep(5);
        }
        throw new InvalidOperationException("input desktop not confirmed, flags="+B.lastFlags);
    }
#endif
    static void Restore(nint desk,nint home) {
#if WINDOW_KEYBOARD
        // Keep T/C in place until no live process can still enter SendInput.
        long safety=Q()+Hz;
        while(!SendersExited() && Q()<safety)Thread.Sleep(2);
        if(!SendersExited()) {
            Alarm(35);
            // Stop only the three exact child instances created by this session.
            for(int i=EX;i<=GUARD;i++) {
                ref Member m=ref Role(i);
                if(m.pid==0 || m.exited!=0)continue;
                try {
                    using var p=Process.GetProcessById(m.pid);
                    if(p.StartTime.ToUniversalTime().Ticks==m.born && !p.HasExited) {
                        p.Kill(false); p.WaitForExit(1000);
                    }
                } catch(ArgumentException) {} catch(InvalidOperationException) {}
            }
        }
        if(!SendersExited()){ Alarm(35); return; }
        if(InputIs(desk,true)) {
            B.restoreBegin=Q();
            bool restored=SwitchDesktop(home);
            B.restoreError=restored?0:Marshal.GetLastWin32Error();
            B.restoreResult=restored?1:-1; B.restoreReturned=Q();
            if(!restored) { Alarm(35); return; }
        }
        long end=Q()+2*Hz;
        while(Q()<end) {
            if(ActiveFlags(home,desk,"Default")==7) {Stamp(ref B.restored,Q());return;}
            Thread.Sleep(5);
        }
        Alarm(36);
#endif
    }
    static void Backup() {
        nint home=OpenInputDesktop(0,false,0x101),desk=OpenDesktopW(privateName,0,false,1);
        try {
            Need(home!=0 && desk!=0 && ObjName(home)=="Default" && ObjName(desk)==privateName,
                 "restore handle");
            B.backReady=Q(); Volatile.Write(ref B.restore.ready,Q());
            long last=Q();
            while(!Closing()) {
                long now=Q(); Volatile.Write(ref B.restore.tick,now);
                if(live && B.switched!=0 && B.restored==0 &&
                   (now-B.owner.tick>2*Hz || now>B.until-Hz*3)) {
                    Stop(last,37);
                    Thread.Sleep(250);
                    Restore(desk,home); break;
                }
                last=now; Thread.Sleep(4);
            }
            Seal(ref B.restore);
        } finally { if(home!=0)CloseDesktop(home); if(desk!=0)CloseDesktop(desk); }
    }
    static bool Completed() {
        if(B.failed!=0 || B.alarm!=0 || B.cCount!=0 || B.target.exited==0 || B.control.exited==0)return false;
        for(int i=1;i<=BACK;i++) {
            bool ended=Role(i).sealAt!=0 && Role(i).exited!=0;
            if(ended==(crash && i==EX))return false;   // Everyone ends in order, except the one killed on purpose.
        }
        if(!live)return B.stopCode==21 && B.seal100!=0 && B.stopSeen>0 && B.tCount==0
                        && B.down.enter==0 && B.up.enter==0 && B.switched==0;
        return B.restored!=0 && B.operatorAt>0 && B.witness!=0 && B.done!=0 &&
               B.tCount==2 && B.held==0 && B.neutral==1 && B.proofLimit>B.witness &&
               (crash?B.stop!=0 && (B.up.role==SUP || B.up.role==GUARD):B.stop==0 && B.up.role==EX);
    }
    static int Parent() {
        Need(Directory.Exists(root) && StopAbsent(),"unavailable state or STOP");
        session=Guid.NewGuid().ToString("N");
        if(live) {
            using var d=JsonDocument.Parse(File.ReadAllBytes(Path.Combine(root,"owner.json")));
            session=d.RootElement.GetProperty("session").GetString();
            Need(Guid.TryParseExact(session,"N",out _),"invalid one-use id");
            VerifyGrant();
        }
        Join(true);
        record=Path.Combine(root,stage+"_"+session);
        Need(!Directory.Exists(record),"repeated session");
        Directory.CreateDirectory(record);
        var ps=new nint[7]; nint home=0,desk=0;
        string build=Digest(typeof(Rig).Assembly.Location),error=null;
        object others=null,othersEnd=null;
        try {
            home=OpenInputDesktop(0,false,0x101);
            Need(ObjName(home)=="Default","unexpected input desktop");
            desk=CreateDesktopW(privateName,0,0,0,0x1c3,0);
            Need(ObjName(desk)==privateName && InputIs(desk,false),"isolated desktop");
            B.created=Q();
            for(int i=T;i<=BACK;i++)ps[i]=Launch(i);
            while(!Ready(ps) && !Stopped() && NoExit(ps) && Q()<B.born+Hz*15)Thread.Sleep(3);
            Need(Ready(ps),"private roles not ready");
            for(int i=T;i<=BACK;i++) {
                using var p=Process.GetProcessById(Role(i).pid);
                Need(p.StartTime.ToUniversalTime().Ticks==Role(i).born,"role identity changed");
            }
            Need(BothOnly(desk) && InputIs(home,true) && InputIs(desk,false) && StopAbsent()
                 && B.tCount==0 && B.cCount==0,"desktop not private");
            B.wasReady=1; B.permitUntil=live?B.until-5*Hz:0;
            Store(Path.Combine(record,"binding.json"),new {stage,session,build,Hz,scope=live?scope:"NO_INPUT",
                grantHash,grantEnd,pc=HostId(),start=Q(),B.permitUntil, B.target,B.control,B.executor,B.supervisor,
                B.guardian,B.restore,B.owner,B.signatureDown,B.signatureEx,B.signatureSup,B.signatureGuard});
#if WINDOW_KEYBOARD
            string prior=grantHash;
            VerifyGrant();
            Need(prior==grantHash && Ready(ps) && BothOnly(desk) && InputIs(home,true),"grant changed");
            // Fixed, never-deleted one-use barrier covers a crash even before the operator clicks.
            Store(Path.Combine(root,"SEALED"),new {stage,session,build,grantHash,at=Q()});
            try { Activate(desk,home,ps); } finally { others=Others(desk); }
            B.readyAt=Q(); Monitor(ps);
#else
            others=Others(desk);
            B.readyAt=Q(); ProbeStop();
#endif
        } catch(Exception e) {
            error=e.ToString(); Stop(Q(),38);
        } finally {
            if(live && (Volatile.Read(ref B.block)&SPENT)!=0 && B.done==0) {
                // T proves the release shortly after the key is up. Ending in between would lose that proof.
                long until=Q()+Ms(110);
                while(B.done==0 && Q()<until && !(B.neutral!=0 && B.alarm!=0) &&
                    !(B.executor.exited!=0 && B.down.enter==0))Thread.Sleep(1);
                if(B.witness==0 && B.down.enter!=0)Alarm(39);
            }
            B.ending=Q();
            if(desk!=0 && B.wasReady!=0)othersEnd=Others(desk);
            if(B.wasReady!=0)Thread.Sleep(140); // Late edges remain observable, never cure a lock.
            try {LockAndCheck();} catch(Exception e){error=e.ToString();Alarm(40);}
            if(live && B.switched!=0)Restore(desk,home);
            Volatile.Write(ref B.close,1);
            for(int i=1;i<=BACK;i++)if(ps[i]!=0) {
                if(WaitForSingleObject(ps[i],3000)!=0 || Role(i).exited==0)Stop(Q(),41);
                CloseHandle(ps[i]);
            }
            if(desk!=0)CloseDesktop(desk); if(home!=0)CloseDesktop(home);
        }
        bool ok=Completed() && error==null;
        string result=ok?(crash?"CRASH_RELEASE_PENDING_RECOUNT":live?"PAIR_PENDING_RECOUNT":"INACTIVE_STOP_OK"):
            B.alarm!=0?"ALARM_LOCKED":B.down.enter==0?"NO_PRESS":"INCOMPLETE";
        Store(Path.Combine(record,"session.json"),new {session,stage,Hz,build,grantHash,result,error,others,othersEnd,state=B});
        Console.WriteLine(record); Console.WriteLine(result+" stop="+B.stopCode+" alarm="+B.alarmCode);
        if(error!=null)Console.Error.WriteLine(error);
        return ok?0:3;
    }
}
