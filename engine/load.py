"""How busy this computer is: processor and memory, as percentages. Cheap enough to ask every few seconds."""
import ctypes
import os
import re
import subprocess
import sys
import threading
import time

_lock = threading.Lock()
_ticks, _last, _at = None, dict(cpu=None, memory=None, low=False), 0.0


def _count():
    """Processor time used and idle since the computer started."""
    if sys.platform == "darwin":
        c = ctypes.CDLL(None)
        c.mach_host_self.restype = ctypes.c_uint
        ticks, n = (ctypes.c_uint * 4)(), ctypes.c_uint(4)      # user, system, idle, nice
        if c.host_statistics(ctypes.c_uint(_host(c)), 3, ticks, ctypes.byref(n)):
            return None
        return ticks[0] + ticks[1] + ticks[3], ticks[2]
    with open("/proc/stat") as f:
        t = [int(x) for x in f.readline().split()[1:9]]
    return sum(t) - t[3] - t[4], t[3] + t[4]


def _host(c, kept=[]):
    if not kept:
        kept.append(c.mach_host_self())
    return kept[0]


def _memory():
    """Memory in use, without files the computer only keeps around in case."""
    total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    if sys.platform == "darwin":
        text = subprocess.run(["/usr/bin/vm_stat"], capture_output=True, text=True, timeout=2).stdout
        page = int(re.search(r"page size of (\d+)", text)[1])
        n = lambda name: int(re.search(rf"{name}:\s+(\d+)", text)[1])
        used = page * (n("Anonymous pages") + n("Pages wired down") + n("Pages occupied by compressor") - n("Pages purgeable"))
    else:
        with open("/proc/meminfo") as f:
            used = total - 1024 * int(re.search(r"MemAvailable:\s+(\d+)", f.read())[1])
    return round(100 * used / total)


def _low():
    """True when the computer itself says it is running out of memory. A high percentage alone doesn't mean that."""
    if sys.platform == "darwin":
        level, size = ctypes.c_int(), ctypes.c_size_t(4)
        ctypes.CDLL(None).sysctlbyname(b"kern.memorystatus_vm_pressure_level", ctypes.byref(level), ctypes.byref(size), None, ctypes.c_size_t(0))
        return level.value > 1          # 1 is normal, 2 a warning, 4 critical
    return _memory() > 92


def use():
    """Measured at most every two seconds, however many people have the page open."""
    global _ticks, _last, _at
    with _lock:
        if time.time() - _at < 2:
            return _last
        try:
            before, _ticks = _ticks, _count()
            if before is None:                  # the first time there is nothing to compare with yet
                time.sleep(0.2)
                before, _ticks = _ticks, _count()
            used, idle = ((b - a) % 2 ** 32 for a, b in zip(before, _ticks))
            _last = dict(cpu=round(100 * used / max(1, used + idle)), memory=_memory(), low=_low())
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            _last = dict(cpu=None, memory=None, low=False)
        _at = time.time()
        return _last
