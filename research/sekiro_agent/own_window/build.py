"""Build only. No execution, ticket creation, NuGet restore or external dependencies."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("inspect", "window_keyboard"):
        raise SystemExit("build.py inspect|window_keyboard NEW_DIRECTORY")
    live = sys.argv[1] == "window_keyboard"
    dst = Path(sys.argv[2]).resolve()
    dst.mkdir(parents=True, exist_ok=False)
    src = Path(__file__).resolve().parent
    sdkroot = Path(os.environ["ProgramFiles"]) / "dotnet"
    compiler = sdkroot / "sdk/8.0.428/Roslyn/bincore/csc.dll"
    refs = sdkroot / "packs/Microsoft.NETCore.App.Ref/8.0.34/ref/net8.0"
    source = [src / name for name in ("Native.cs", "Session.cs", "Controller.cs", "Windows.cs", "Roles.cs")]
    if live:
        source.append(src / "Keyboard.cs")
    cmd = [str(sdkroot / "dotnet.exe"), str(compiler), "/noconfig", "/nostdlib+", "/unsafe+",
           "/platform:x64", "/nologo", "/target:exe", "/deterministic+", "/optimize+", "/out:Window.dll",
           "/define:" + ("WINDOW_KEYBOARD" if live else "INSPECT"),
           *("/reference:" + str(x) for x in sorted(refs.glob("*.dll"))), *map(str, source)]
    subprocess.run(cmd, cwd=dst, check=True)
    runtime = {"runtimeOptions": {"tfm": "net8.0", "rollForward": "Disable",
               "framework": {"name": "Microsoft.NETCore.App", "version": "8.0.34"},
               "configProperties": {"System.Runtime.TieredCompilation": False,
                                    "System.GC.Server": False}}}
    conf = dst / "Window.runtimeconfig.json"
    conf.write_text(json.dumps(runtime, indent=2), encoding="utf-8")
    binary = dst / "Window.dll"
    dll = binary.read_bytes()
    if (b"SendInput" in dll) != live or (b"SwitchDesktop" in dll) != live:
        raise RuntimeError("unexpected binary imports")
    summary = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in [*source, Path(__file__), binary, conf]}
    (dst / "hashes.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(sys.argv[1], dst, summary[binary.name])


if __name__ == "__main__":
    main()
