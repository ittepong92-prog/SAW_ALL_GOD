"""Explicit local, read-only device diagnostics. No network or input injection.

Screen metrics are Windows API logical metrics, not a screenshot or proof of
a live remote session. The CLI is local only; it is not an authorization
boundary and must not be exposed directly as a remote endpoint.
"""
import argparse
import ctypes
import json
import platform

def valid_metrics(width, height, monitors):
    return all(type(v) is int and v > 0 for v in (width,height,monitors))

def _windows_screen():
    from ctypes import wintypes
    user32=ctypes.WinDLL("user32",use_last_error=True)
    user32.GetSystemMetrics.argtypes=[ctypes.c_int]
    user32.GetSystemMetrics.restype=ctypes.c_int
    width=user32.GetSystemMetrics(0)
    height=user32.GetSystemMetrics(1)
    monitors=user32.GetSystemMetrics(80)
    if not valid_metrics(width,height,monitors):
        return {"status":"unavailable","reason":"invalid_metrics"}
    user32.OpenInputDesktop.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    user32.OpenInputDesktop.restype=wintypes.HANDLE
    user32.CloseDesktop.argtypes=[wintypes.HANDLE]
    user32.CloseDesktop.restype=wintypes.BOOL
    desktop=user32.OpenInputDesktop(0,False,1)  # DESKTOP_READOBJECTS only
    accessible=bool(desktop)
    if desktop:
        user32.CloseDesktop(desktop)
    return {"status":"available","width":width,"height":height,"monitors":monitors,
            "input_desktop_accessible":accessible}

def collect(*, include_screen=False):
    system=platform.system()
    result={"platform":system,"python":platform.python_version(),
            "screen":{"status":"not_requested"}}
    if include_screen is not True:
        return result
    if system!="Windows":
        result["screen"]={"status":"unsupported"}
        return result
    try:
        result["screen"]=_windows_screen()
    except (OSError,AttributeError,ValueError):
        result["screen"]={"status":"unavailable","reason":"probe_failed"}
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screen",action="store_true",help="explicitly include local screen metadata")
    args=parser.parse_args()
    print(json.dumps(collect(include_screen=args.screen),sort_keys=True))

if __name__=="__main__":
    main()
