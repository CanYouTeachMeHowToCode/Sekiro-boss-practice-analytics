using System;
using System.Threading;
using System.Runtime.CompilerServices;
using System.Reflection;

internal static unsafe partial class Rig {
    static void Prepare() {
        // Resolve and JIT local methods before a user can approve. No test keystroke.
        foreach(var f in typeof(Rig).GetMethods(BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.DeclaredOnly))
            if((f.Attributes&MethodAttributes.PinvokeImpl)==0 && !f.ContainsGenericParameters)
                RuntimeHelpers.PrepareMethod(f.MethodHandle);
    }
    static void Worker() {
        ref Member me=ref Role(role);
        Prepare();
        me.tick=Q(); Volatile.Write(ref me.ready,Q());
#if WINDOW_KEYBOARD
        RunKey(ref me);
#else
        while(!Closing() && !Stopped())Thread.Sleep(1);
#endif
        Seal(ref me);
    }
}
