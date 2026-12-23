"""Programs that a test starts end with it, also when the test itself is killed."""
import os


def _linux():
    import ctypes
    import signal
    # PR_SET_PDEATHSIG
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)


# For subprocess.Popen(..., preexec_fn=children.WITH_ME).
WITH_ME = None if os.name == "nt" else _linux
_job = None


def end_with_me():
    """Windows: puts this program into a job that ends all of its members with its last handle."""
    global _job
    if os.name != "nt" or _job:
        return
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _job = k.CreateJobObjectW(None, None)
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE at LimitFlags.
    info = (ctypes.c_byte * 144)()
    ctypes.c_uint32.from_buffer(info, 16).value = 0x2000
    if k.SetInformationJobObject(_job, 9, info, 144):
        k.AssignProcessToJobObject(_job, k.GetCurrentProcess())
