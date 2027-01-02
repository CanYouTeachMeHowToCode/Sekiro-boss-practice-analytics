using System;
using System.Threading;

internal static unsafe partial class Rig {
    const uint DOWN=0x100,UP=0x101,SYSDOWN=0x104,SYSUP=0x105;
    static readonly WndProc wnd=Receive;
    static nint main,label,button;
    static int order;
    static bool armedView;
    static nint Receive(nint h,uint msg,nint wp,nint lp) {
        try {
            if(msg==0x10) { Stop(Q(),10); return 0; }  // Keep T alive through cleanup.
            if(role==C && (msg==0x21 || msg==0x201 || msg==0xa1)) {
                Stop(Q(),11); return msg==0x21?4:0; // MA_NOACTIVATEANDEAT
            }
            if(role==T && msg==0x111 && lp==button && button!=0 && wp==1) {
                if(live && !Stopped() && B.readyAt>0 && B.switched>0 && B.operatorAt==0) {
                    SetFocus(h); EnableWindow(button,false);
                    SetWindowTextW(label,"已确认。请勿碰触键盘。约 3 秒后尝试一次 K。\r\n点击下方独立停止区可立即取消，结束后自动返回。");
                    if(!Route(true)) Lost(12);
                    else Stamp(ref B.operatorAt,Q());
                }
                return 0;
            }
            if(role==T && (msg==8 || (msg==0x6 && ((long)wp&65535)==0) ||
                (msg==0x1c && wp==0) || (msg==5 && wp==1)) && B.operatorAt!=0 && B.ending==0)
                Lost(13);
            if(msg==DOWN || msg==UP || msg==SYSDOWN || msg==SYSUP) {
                if(wp==0x4b) EdgeReceived(h,msg,lp);
                return 0;
            }
            return DefWindowProcW(h,msg,wp,lp);
        } catch { Alarm(14); return 0; }
    }
    static void EdgeReceived(nint h,uint msg,nint lp) {
        long at=Q(),token=GetMessageExtraInfo(),bits=(long)lp&0xffffffffL;
        bool down=msg==DOWN;
        int n=++order;
        var ev=new Edge{at=at,token=token,bits=bits,order=n,code=(int)msg,pid=Environment.ProcessId};
        if(role==C) {
            if(Interlocked.Increment(ref B.cCount)==1)B.extra=ev;
            Alarm(15); return;
        }
        Interlocked.Increment(ref B.tCount);
        if(n==1)B.first=ev; else if(n==2)B.second=ev; else B.extra=ev;
        if(!live || h!=main || msg==SYSDOWN || msg==SYSUP || n>2 || down!=(n==1) ||
            bits!=(down?0x00250001L:0xc0250001L) || B.operatorAt==0 || B.down.enter==0 ||
            B.down.role!=EX || !Route(false)) { Alarm(16); return; }
        // Markers are one-use correlations, never an independent statement by the sender.
        if(down) {
            if(token!=B.signatureDown || B.held!=0 || at<=B.down.enter+1) { Alarm(17); return; }
            B.first.observed=Q();
            Volatile.Write(ref B.held,1);
            if(at>=B.expires || (Read(ref B.stop)>0 && at+1>=B.stop))Alarm(17);
        } else {
            if(B.held!=1 || B.up.enter==0 || B.upOwner!=8*B.up.claim+B.up.role || token!=Token(B.up.role)
                || token==0 || at<=B.up.enter+1 || at<=B.first.observed+1) { Alarm(18); return; }
            Volatile.Write(ref B.held,0);
            B.second.observed=Q();
            Volatile.Write(ref B.neutral,1);
        }
    }
    static nint Child(string cls,string title,int id,int y,int height) {
        nint h=CreateWindowExW(0,cls,title,0x50000000,24,y,546,height,main,id,GetModuleHandleW(0),0);
        Need(h!=0,"child control"); return h;
    }
    static void Window() {
        Prepare();
        // An active Chinese or Japanese input method would take K before this window sees it.
        Need(ImmDisableIME(0),"input method still on");
        ref Member me=ref Role(role);
        bool target=role==T;
        string cls=privateName+(target?"T":"C");
        var spec=new WC {proc=wnd,instance=GetModuleHandleW(0),name=cls,
                         background=16,cursor=LoadCursorW(0,32512)};
        Need(RegisterClassW(ref spec)!=0,"window class");
        int w=GetSystemMetrics(0),h=GetSystemMetrics(1);
        Need(w>=660 && h>=480,"display too small");
        main=CreateWindowExW(target?0:0x08000008,cls,
              target?"A2   /   T     仅一次 K · 独立验证":"A2   /   C     停止并返回   ·   STOP",
              0x80c00000,(w-610)/2,(h-384)/2+(target?0:248),610,target?230:128,
              0,0,spec.instance,0);
        Need(main!=0,"own window");
        label=Child("STATIC",target?"正在检查隔离与停止通道，请稍候。":
            "点击此区域立即停止。取消后不会重试。\r\n请勿切换窗口。结束或等待超时会自动返回原桌面。",2,18,target?100:60);
        if(target) {
            button=Child("BUTTON","我已松开所有键并在场值守，开始一次 K 验证",1,122,43);
            EnableWindow(button,false);
        }
        me.hwnd=main;
        ShowWindow(main,target?5:4); UpdateWindow(main);
        me.tick=Q(); Volatile.Write(ref me.ready,Q());
        long last=0;
        while(!Closing()) {
            while(PeekMessageW(out Msg m,0,0,0,1)) {
                if(m.msg==0x12){ Stop(Q(),19); break; }
                if((m.msg==DOWN || m.msg==UP || m.msg==SYSDOWN || m.msg==SYSUP) && m.hwnd!=main) {
                    if(m.wp==0x4b) Alarm(20);
                    continue;
                }
                DispatchMessageW(ref m); // Deliberately no TranslateMessage or text input.
            }
            long now=Q();
            if(!target && Read(ref B.request)>0 && !Stopped()) {
                Stop(B.request,21); B.stopSeen=Q();
            }
            if(target && live && !armedView && Read(ref B.readyAt)!=0 && B.switched!=0 && !Stopped()) {
                SetWindowTextW(label,(crash?"独立桌面  /  按下 K 后故意让按键程序崩溃，检查 K 会不会自动松开。":
                    "独立桌面  /  一次 K 按下与松开，计划 50 毫秒。")+
                    "\r\n请确认游戏未运行、无键被按住，测试时请勿操作键盘。\r\n点击开始后有 3 秒可取消。未确认将自动返回。");
                EnableWindow(button,true); armedView=true;
            }
            if(now-last>=Hz/8000) {
                last=now;
                if(main!=(nint)me.hwnd || !IsWindowVisible(main) || IsIconic(main))Lost(22);
                Volatile.Write(ref me.tick,now);
                if(target && B.operatorAt!=0 && B.ending==0 && !Stopped()) {
                    if(!Route(false))Lost(23);
                    else if(Read(ref B.ask)>0 && now>B.ask && B.sample==0) {
                        B.progress=now; B.epoch=1;
                        Volatile.Write(ref B.sample,now);
                    }
                    else if(B.arm!=0 && B.down.inserted==1 && B.held==1 && B.neutral==0){
                        // Publish fresh input-target observations, not a timer or parent's heartbeat.
                        long prior=Read(ref B.progress);
                        if(now-prior>Hz/40) Stop(prior+Hz/40,24);
                        else { B.sourceGap=Math.Max(B.sourceGap,now-prior); B.sourceLast=prior;
                               Volatile.Write(ref B.progress,now); }
                    }
                }
#if WINDOW_KEYBOARD
                if(target && B.neutral==1 && B.witness==0 && B.ending==0) Confirm();
#endif
            }
            if(B.arm==0 || B.ending!=0) Thread.Sleep(1); else Thread.SpinWait(20);
        }
        Seal(ref me); DestroyWindow(main);
    }
}
