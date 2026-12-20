using System.Security.Cryptography;

namespace SekiroCompanion.Core;

/// <summary>
/// The running sekiro.exe, opened for reading only (see Native). A port of research/game_state/sekiro_state.py's Game.
/// </summary>
public sealed class GameProcess : IDisposable
{
    public const string ExeName = "sekiro.exe";

    private readonly IntPtr _handle;
    public uint Pid { get; }
    public ulong Base { get; }
    public string ExePath { get; }

    private GameProcess(uint pid, IntPtr handle, ulong moduleBase, string exePath)
    {
        Pid = pid;
        _handle = handle;
        Base = moduleBase;
        ExePath = exePath;
    }

    /// <summary>The running game, or null when it is not running or cannot be opened for reading.</summary>
    public static GameProcess? TryOpen()
    {
        uint? pid = FindPid();
        if (pid is null) return null;
        IntPtr h = Native.OpenProcess(Native.PROCESS_VM_READ | Native.PROCESS_QUERY_LIMITED_INFORMATION, false, pid.Value);
        if (h == IntPtr.Zero) return null;
        ulong? moduleBase = null;
        foreach (var m in ListModules(pid.Value))
        {
            if (string.Equals(m.Name, ExeName, StringComparison.OrdinalIgnoreCase))
            {
                moduleBase = m.Base;
                break;
            }
        }
        var buf = new char[1024];
        uint n = (uint)buf.Length;
        string exe = Native.QueryFullProcessImageNameW(h, 0, buf, ref n) ? new string(buf, 0, (int)n) : "";
        if (moduleBase is null || exe.Length == 0)
        {
            Native.CloseHandle(h);
            return null;
        }
        return new GameProcess(pid.Value, h, moduleBase.Value, exe);
    }

    private static uint? FindPid()
    {
        IntPtr snap = Native.CreateToolhelp32Snapshot(Native.TH32CS_SNAPPROCESS, 0);
        if (snap == Native.INVALID_HANDLE_VALUE) return null;
        try
        {
            var pe = new Native.PROCESSENTRY32W { dwSize = (uint)System.Runtime.InteropServices.Marshal.SizeOf<Native.PROCESSENTRY32W>() };
            for (bool ok = Native.Process32FirstW(snap, ref pe); ok; ok = Native.Process32NextW(snap, ref pe))
            {
                if (string.Equals(pe.szExeFile, ExeName, StringComparison.OrdinalIgnoreCase)) return pe.th32ProcessID;
            }
            return null;
        }
        finally
        {
            Native.CloseHandle(snap);
        }
    }

    public readonly record struct Module(string Name, string Path, ulong Base);

    /// <summary>Every module the game has loaded (name, path), from a Toolhelp snapshot.</summary>
    public IReadOnlyList<Module> Modules() => ListModules(Pid);

    private static List<Module> ListModules(uint pid)
    {
        var list = new List<Module>();
        IntPtr snap = Native.CreateToolhelp32Snapshot(Native.TH32CS_SNAPMODULE | Native.TH32CS_SNAPMODULE32, pid);
        if (snap == Native.INVALID_HANDLE_VALUE) return list;
        try
        {
            var me = new Native.MODULEENTRY32W { dwSize = (uint)System.Runtime.InteropServices.Marshal.SizeOf<Native.MODULEENTRY32W>() };
            for (bool ok = Native.Module32FirstW(snap, ref me); ok; ok = Native.Module32NextW(snap, ref me))
            {
                list.Add(new Module(me.szModule, me.szExePath, (ulong)me.modBaseAddr.ToInt64()));
            }
        }
        finally
        {
            Native.CloseHandle(snap);
        }
        return list;
    }

    public bool Running => Native.GetExitCodeProcess(_handle, out uint code) && code == Native.STILL_ACTIVE;

    /// <summary>SHA-256 of the game's executable, lowercase hex (the version check: only 1.06 is supported).</summary>
    public string ExeSha256()
    {
        using var f = File.OpenRead(ExePath);
        return Convert.ToHexStringLower(SHA256.HashData(f));
    }

    public static bool PointerLike(ulong? p) => p is >= 0x10000 and < 0x7FFF_FFFF_FFFF;

    public byte[]? Read(ulong? addr, int n)
    {
        if (!PointerLike(addr)) return null;
        var buf = new byte[n];
        if (!Native.ReadProcessMemory(_handle, (IntPtr)(long)addr!.Value, buf, (nuint)n, out nuint got) || got != (nuint)n)
            return null;
        return buf;
    }

    public ulong? U64(ulong? addr)
    {
        var b = Read(addr, 8);
        return b is null ? null : BitConverter.ToUInt64(b, 0);
    }

    public int? I32(ulong? addr)
    {
        var b = Read(addr, 4);
        return b is null ? null : BitConverter.ToInt32(b, 0);
    }

    public float[]? F32s(ulong? addr, params int[] offsets)
    {
        if (addr is null) return null;
        var vals = new float[offsets.Length];
        for (int i = 0; i < offsets.Length; i++)
        {
            var b = Read(addr.Value + (ulong)offsets[i], 4);
            if (b is null) return null;
            vals[i] = BitConverter.ToSingle(b, 0);
        }
        return vals;
    }

    public ulong Static(int offset) => Base + (ulong)offset;

    /// <summary>deref(deref(...deref(base + offs[0]) + offs[1]...) + offs[^1]), as SekiroNumbersMod's deref_chain.</summary>
    public ulong? Chain(params int[] offsets)
    {
        ulong? p = U64(Static(offsets[0]));
        for (int i = 1; i < offsets.Length; i++)
        {
            if (!PointerLike(p)) return null;
            p = U64(p!.Value + (ulong)offsets[i]);
        }
        return PointerLike(p) ? p : null;
    }

    public void Dispose() => Native.CloseHandle(_handle);
}
