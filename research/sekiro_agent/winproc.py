"""Windows process plumbing for A2.1: a kill-on-close job, inherited process handles, termination and the timer.

Process management only. Nothing here reads, sends or hooks input, and nothing touches the game.
"""
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
REPO = Path(__file__).resolve().parents[2]

SYNCHRONIZE = 0x00100000
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WAIT_TIMEOUT = 0x102
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JOB_EXTENDED_LIMIT_INFORMATION = 9

if WINDOWS:
    import _winapi
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _winmm = ctypes.WinDLL("winmm")

    class _Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class _Io(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _Basic), ("IoInfo", _Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    _kernel32.SetInformationJobObject.restype = wintypes.BOOL
    _kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _kernel32.IsProcessInJob.restype = wintypes.BOOL
    _kernel32.IsProcessInJob.argtypes = (wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL))
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel32.GetProcessTimes.restype = wintypes.BOOL
    _kernel32.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4


def new_address(tag):
    if WINDOWS:
        return rf"\\.\pipe\sekiro-a2-{tag}-{secrets.token_hex(8)}"
    raise OSError("A2.1 process runs need Windows")


def timer_resolution():
    """1 ms waits, until timer_resolution_end() or the end of the process."""
    if WINDOWS:
        _winmm.timeBeginPeriod(1)
        return True
    return False


def timer_resolution_end():
    if WINDOWS:
        _winmm.timeEndPeriod(1)


def created(pid):
    """When a process was created (100 ns units), to tell it from a later process that reuses its id; None if the
    system will not say."""
    if not WINDOWS:
        return None
    try:
        handle = _winapi.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    except OSError:
        return None
    try:
        return created_handle(handle)
    finally:
        _winapi.CloseHandle(handle)


def created_handle(handle):
    times = [wintypes.FILETIME() for _ in range(4)]
    if not _kernel32.GetProcessTimes(int(handle), *(ctypes.byref(t) for t in times)):
        return None
    return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime


def process_identity(pid, handle):
    stamp = created_handle(handle)
    if not stamp or not alive(handle):
        raise OSError("unverified or exited simulation process")
    return dict(pid=pid, created=stamp)


def read_config():
    """A launcher or redirect must fail before a child can use any role capability."""
    cfg = json.loads(sys.stdin.read())
    who = cfg["spawn_identity"]
    if who["pid"] != os.getpid() or not who["created"] or who["created"] != created(os.getpid()):
        raise OSError("simulation child is not the spawned interpreter")
    return cfg


class Job:
    """A job that kills every process in it when its last handle closes. Only the supervisor holds that handle, so
    the supervisor's death, however it happens, also ends the executor. The guardian is not in it."""

    def __init__(self):
        handle = _kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _Extended()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not _kernel32.SetInformationJobObject(handle, JOB_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
                                                 ctypes.sizeof(info)):
            error = ctypes.get_last_error()
            _kernel32.CloseHandle(handle)
            raise ctypes.WinError(error)
        self.handle = handle

    def assign(self, process_handle):
        if not _kernel32.AssignProcessToJobObject(self.handle, int(process_handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        """Close this holder's handle: with no other holder, every process in the job ends."""
        if self.handle:
            _kernel32.CloseHandle(self.handle)
            self.handle = None

    def contains(self, process_handle):
        result = wintypes.BOOL()
        if not _kernel32.IsProcessInJob(int(process_handle), self.handle, ctypes.byref(result)):
            raise ctypes.WinError(ctypes.get_last_error())
        return bool(result.value)


def inheritable(handle, access):
    """A duplicate the next child can inherit, with only the rights it needs."""
    me = _winapi.GetCurrentProcess()
    return _winapi.DuplicateHandle(me, int(handle), me, access, True, 0)


def own_handle(access=SYNCHRONIZE):
    return inheritable(_winapi.GetCurrentProcess(), access)


def close(handle):
    try:
        _winapi.CloseHandle(int(handle))
    except OSError:
        pass


def alive(handle):
    # Only a signalled handle proves death. A failed wait cannot authorize final cleanup.
    try:
        return _winapi.WaitForSingleObject(int(handle), 0) != 0
    except OSError:
        return True


def terminate(handle):
    """Asynchronous: the death is confirmed only by the handle, see alive(). Returns None or the error, which is kept
    in the journal (an exited process refuses with access denied)."""
    try:
        _winapi.TerminateProcess(int(handle), 1)
        return None
    except OSError as exc:
        return f"{type(exc).__name__}:{getattr(exc, 'winerror', None)}:{'exited' if not alive(handle) else 'alive'}"


def open_process(pid, access=SYNCHRONIZE | PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION):
    return _winapi.OpenProcess(access, False, pid)


def spawn(module, config, inherit=(), stderr_path=None):
    """Start `python -m module` from the repository root. The configuration, which holds the session keys, goes in
    on stdin (never on the command line), and only the listed handles are inherited."""
    info = subprocess.STARTUPINFO(lpAttributeList={"handle_list": [int(h) for h in inherit]})
    err = open(stderr_path, "x", encoding="utf-8") if stderr_path else subprocess.DEVNULL
    try:
        # On Windows the venv Scripts executable can be a redirector. These modules need
        # only the standard library and the repo root (cwd). Ignore venv/site startup hooks.
        interpreter = sys._base_executable if WINDOWS else sys.executable
        if not interpreter or not os.path.isabs(interpreter):
            raise OSError("absolute base interpreter required")
        proc = subprocess.Popen([interpreter, "-E", "-S", "-m", module], stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=err, cwd=REPO, close_fds=True, startupinfo=info,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    finally:
        if stderr_path:
            err.close()
    proc.config = config
    return proc


def feed(proc):
    """Send the child its configuration. Kept apart from spawn() so a job can be assigned first."""
    proc.config["spawn_identity"] = process_identity(proc.pid, proc._handle)
    proc.stdin.write(json.dumps(proc.config).encode("utf-8"))
    proc.stdin.close()


class Proc:
    """A process seen through one handle: alive, terminate."""

    def __init__(self, handle):
        self.handle = int(handle)

    def alive(self):
        return alive(self.handle)

    def terminate(self):
        return terminate(self.handle)


def pid():
    return os.getpid()
