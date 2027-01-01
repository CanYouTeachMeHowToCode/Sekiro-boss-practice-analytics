// Windows x64 only. No global hook, key-state query, message injection or input blocking.
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;

internal static unsafe partial class Rig {
    const string U = "user32.dll", K = "kernel32.dll";
    [DllImport(U, SetLastError=true, CharSet=CharSet.Unicode)]
    static extern nint CreateDesktopW(string name,nint device,nint mode,uint flags,uint access,nint security);
    [DllImport(U, SetLastError=true, CharSet=CharSet.Unicode)]
    static extern nint OpenDesktopW(string name,uint flags,bool inherit,uint access);
    [DllImport(U, SetLastError=true)] static extern nint OpenInputDesktop(uint flags,bool inherit,uint access);
    [DllImport(U)] static extern bool CloseDesktop(nint desktop);
#if WINDOW_KEYBOARD
    [DllImport(U, SetLastError=true)] static extern bool SwitchDesktop(nint desktop);
#endif
    [DllImport(U)] static extern nint GetProcessWindowStation();
    [DllImport(U)] static extern nint GetThreadDesktop(int tid);
    [DllImport(U, CharSet=CharSet.Unicode)]
    static extern bool GetUserObjectInformationW(nint h,int i,StringBuilder s,int size,out int n);
    [DllImport(U, EntryPoint="GetUserObjectInformationW")]
    static extern bool UserFlag(nint h,int i,out int flag,int size,out int n);
    [DllImport(K)] static extern int GetCurrentThreadId();
    [DllImport(K)] static extern bool GetSystemTimes(out long idle,out long kernel,out long user);
    [DllImport(K)] static extern bool CloseHandle(nint handle);
    [DllImport(K)] static extern uint WaitForSingleObject(nint handle, uint ms);
    [DllImport(K, SetLastError=true,CharSet=CharSet.Unicode)]
    static extern bool CreateProcessW(string app,StringBuilder line,nint pa,nint ta,bool inherit,
        uint flags,nint env,string cwd,ref Startup startup,out ProcessInfo pi);
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct Startup {
        public int size; public string reserved,desktop,title;
        public int x,y,w,h,cols,rows,fill,flags; public short show,len;
        public nint data,input,output,error;
    }
    struct ProcessInfo { public nint process,thread; public int pid,tid; }
    struct GuiThread {
        public int size,flags;
        public nint active,focus,capture,menu,move,caret;
        public int l,t,r,b;
    }
    [DllImport(U)] static extern bool GetGUIThreadInfo(int tid, ref GuiThread info);
    [DllImport(U)] static extern nint GetForegroundWindow();
    [DllImport(U)] static extern int GetWindowThreadProcessId(nint h,out int pid);
    [DllImport(U)] static extern bool IsWindowVisible(nint h);
    [DllImport(U)] static extern bool IsWindowEnabled(nint h);
    [DllImport(U)] static extern bool IsIconic(nint h);
    [DllImport(U,CharSet=CharSet.Unicode)] static extern int GetClassNameW(nint h,StringBuilder s,int size);
    [DllImport("imm32.dll")] static extern bool ImmDisableIME(int tid);
    [DllImport(U)] static extern nint GetKeyboardLayout(int tid); // Layout ID only, never state.
    [DllImport(U)] static extern uint MapVirtualKeyExW(uint code,uint map,nint layout);
    delegate bool EnumProc(nint hwnd,nint ctx);
    [DllImport(U)] static extern bool EnumDesktopWindows(nint desk,EnumProc cb,nint ctx);
    [DllImport(K)] static extern nint GetModuleHandleW(nint name);
    [DllImport(U)] static extern nint LoadCursorW(nint h,nint name);
    [DllImport(U)] static extern int GetSystemMetrics(int what);
    [DllImport(U,SetLastError=true,CharSet=CharSet.Unicode)] static extern ushort RegisterClassW(ref WC wc);
    [DllImport(U,SetLastError=true,CharSet=CharSet.Unicode)]
    static extern nint CreateWindowExW(int ex,string cls,string title,uint style,int x,int y,int w,int h,
                                      nint parent,nint id,nint instance,nint param);
    [DllImport(U)] static extern bool DestroyWindow(nint hwnd);
    [DllImport(U)] static extern bool ShowWindow(nint h,int cmd);
    [DllImport(U)] static extern bool UpdateWindow(nint h);
    [DllImport(U)] static extern nint SetFocus(nint h);
    [DllImport(U)] static extern bool EnableWindow(nint h,bool enable);
    [DllImport(U,CharSet=CharSet.Unicode)] static extern bool SetWindowTextW(nint h,string text);
    [DllImport(U)] static extern bool PeekMessageW(out Msg m,nint h,uint lo,uint hi,uint remove);
    [DllImport(U)] static extern nint DispatchMessageW(ref Msg m);
    [DllImport(U)] static extern nint DefWindowProcW(nint hwnd,uint msg,nint wp,nint lp);
    [DllImport(U)] static extern nint GetMessageExtraInfo();
    delegate nint WndProc(nint hwnd,uint msg,nint wp,nint lp);
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct WC {
        public uint style; public WndProc proc; public int ce,we;
        public nint instance,icon,cursor,background; public string menu,name;
    }
    struct Msg { public nint hwnd; public uint msg; public nint wp,lp; public uint time; public int x,y,priv; }
    static void Need(bool ok,string what) {
        if(!ok) throw new InvalidOperationException(what+" ["+Marshal.GetLastWin32Error()+"]");
    }
    static string ObjName(nint h) {
        var name=new StringBuilder(256);
        Need(h!=0 && GetUserObjectInformationW(h,2,name,512,out _),"desktop identity");
        return name.ToString();
    }
    static bool InputIs(nint h,bool expected) =>
        h!=0 && UserFlag(h,6,out int flag,4,out _) && (flag!=0)==expected;
    static nint here;
    static readonly EnumProc inspect=Inspect;
    static int seen;
    static bool Inspect(nint h,nint _) {
        if(h==(nint)B.target.hwnd) seen|=1;
        else if(h==(nint)B.control.hwnd) seen|=2;
        else if(IsWindowVisible(h)) seen|=4;  // Never collect titles or contents.
        return true;
    }
    static bool Scan(nint desk) { seen=0; return EnumDesktopWindows(desk,inspect,0); }
    static bool BothOnly(nint desk)=>Scan(desk) && seen==3;
    // Windows adds windows of its own once a desktop becomes active, so after the switch other windows are listed
    // in the record instead of blocking. Where K goes is decided by the focus alone, which Route checks.
    static bool Both(nint desk)=>Scan(desk) && (seen&3)==3;
    // For the record only: owner program and window class, never titles. It must not disturb the clean-up around it.
    static List<object> Others(nint desk) {
        var list=new List<object>();
        EnumProc add=(h,_)=>{
            try {
                if(h==(nint)B.target.hwnd || h==(nint)B.control.hwnd)return true;
                GetWindowThreadProcessId(h,out int pid);
                string owner="?"; try{using var p=Process.GetProcessById(pid);owner=p.ProcessName;}catch{}
                var cls=new StringBuilder(128); GetClassNameW(h,cls,128);
                list.Add(new {owner,window=cls.ToString(),visible=IsWindowVisible(h)});
            } catch {}
            return true;
        };
        try { EnumDesktopWindows(desk,add,0); } catch {}
        GC.KeepAlive(add);
        return list;
    }
    static bool Matches(ref Member m) {
        nint h=(nint)m.hwnd;
        return h!=0 && m.born>0 && m.exited==0 && GetWindowThreadProcessId(h,out int pid)==m.tid
            && pid==m.pid && IsWindowVisible(h) && IsWindowEnabled(h) && !IsIconic(h);
    }
    // All callers reside on the ephemeral desktop. Never enumerate the user's Default desktop.
    static bool Route(bool full) {
        nint t=(nint)B.target.hwnd;
        GuiThread g=new GuiThread{size=sizeof(GuiThread)};
        return B.switched!=0 && B.routeLost==0 && InputIs(here,true)
            && Matches(ref B.target) && Matches(ref B.control)
            && (!full || (Both(here) && MapVirtualKeyExW(0x4b,0,GetKeyboardLayout(B.target.tid))==0x25
                && MapVirtualKeyExW(0x25,3,GetKeyboardLayout(B.target.tid))==0x4b))
            && GetForegroundWindow()==t && GetGUIThreadInfo(B.target.tid,ref g)
            && (g.flags & 0x1e)==0 && g.focus==t && g.active==t && g.capture==0
            && g.menu==0 && g.move==0 && InputIs(here,true);
    }
    static nint Launch(int r) {
        var start=new Startup {desktop=@"WinSta0\"+(r==BACK?"Default":privateName)};
        start.size=Marshal.SizeOf<Startup>();
        string host=Environment.ProcessPath;
        string assembly=typeof(Rig).Assembly.Location;
        var cmd=new StringBuilder("\""+host+"\" \""+assembly+"\" "+session+" "+r);
        Need(CreateProcessW(host,cmd,0,0,false,0x08000000,0,AppContext.BaseDirectory,
                            ref start,out ProcessInfo pi),"start role "+r);
        CloseHandle(pi.thread);
        System.Threading.Volatile.Write(ref Role(r).pid,pi.pid);
        return pi.process;
    }
}
