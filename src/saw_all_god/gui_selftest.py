"""Opt-in, one-shot local Windows GUI diagnostic, not a remote controller."""
import argparse
import json
import platform

def target_verified(*, window, foreground, hit_root, expected_pid, hit_pid, target, cursor, visible):
    return (bool(window) and visible is True and foreground == window == hit_root
            and expected_pid > 0 and expected_pid == hit_pid and target == cursor)

def classify(verified, received, cursor_restore):
    if cursor_restore == "skipped_cursor_changed":
        return "interrupted"
    if cursor_restore == "failed":
        return "failed"
    if verified is not True:
        return "blocked"
    return "pass" if received is True and cursor_restore == "restored" else "failed"

def run(*, confirmed=False):
    if confirmed is not True:
        return {"status":"not_requested"}
    if platform.system() != "Windows":
        return {"status":"unsupported"}
    try:
        return _run_windows_test()
    except Exception:
        return {"status":"unavailable","reason":"selftest_failed"}

def _run_windows_test():
    import ctypes as c
    from ctypes import wintypes as w
    import os
    import tkinter as tk
    u=c.WinDLL("user32",use_last_error=True)
    signatures={
        "GetAncestor":([w.HWND,w.UINT],w.HWND),
        "GetForegroundWindow":([],w.HWND),
        "WindowFromPoint":([w.POINT],w.HWND),
        "GetWindowThreadProcessId":([w.HWND,c.POINTER(w.DWORD)],w.DWORD),
        "IsWindowVisible":([w.HWND],w.BOOL),
        "GetCursorPos":([c.POINTER(w.POINT)],w.BOOL),
        "SetCursorPos":([c.c_int,c.c_int],w.BOOL),
        "mouse_event":([w.DWORD,w.DWORD,w.DWORD,w.DWORD,c.c_size_t],None),
    }
    for name,(args,ret) in signatures.items():
        fn=getattr(u,name);fn.argtypes=args;fn.restype=ret
    old=w.POINT()
    if not u.GetCursorPos(c.byref(old)):
        return {"status":"unavailable","reason":"cursor_unavailable"}
    root=tk.Tk()
    result={"target_verified":False,"click_received":False,"cursor_restore":"not_needed"}
    moved=None
    sent=False
    fault=False
    try:
        root.title("GOD local GUI self-test")
        root.geometry("400x220+200+200")
        label=tk.Label(root,text="GOD local diagnostic",bg="lightblue")
        label.pack(fill="both",expand=True)
        def received(event):
            if sent:
                result["click_received"]=True
        label.bind("<ButtonRelease-1>",received)
        def probe():
            nonlocal moved,sent,fault
            try:
                hwnd=u.GetAncestor(root.winfo_id(),2)
                if not hwnd or not u.IsWindowVisible(hwnd) or u.GetForegroundWindow()!=hwnd:
                    return
                before=w.POINT()
                if not u.GetCursorPos(c.byref(before)) or (before.x,before.y)!=(old.x,old.y):
                    result["cursor_restore"]="skipped_cursor_changed"
                    return
                target=(label.winfo_rootx()+label.winfo_width()//2,
                        label.winfo_rooty()+label.winfo_height()//2)
                if not u.SetCursorPos(*target):
                    return
                moved=target
                p=w.POINT()
                if not u.GetCursorPos(c.byref(p)):
                    return
                hit=u.WindowFromPoint(p);pid=w.DWORD()
                if not hit or not u.GetWindowThreadProcessId(hit,c.byref(pid)):
                    return
                verified=target_verified(window=hwnd,foreground=u.GetForegroundWindow(),
                    hit_root=u.GetAncestor(hit,2),expected_pid=os.getpid(),hit_pid=pid.value,
                    target=target,cursor=(p.x,p.y),visible=bool(u.IsWindowVisible(hwnd)))
                result["target_verified"]=verified
                if verified:
                    sent=True
                    u.mouse_event(2,0,0,0,0)
                    try:
                        pass
                    finally:
                        u.mouse_event(4,0,0,0,0)
            except Exception:
                fault=True
        root.protocol("WM_DELETE_WINDOW",root.quit)
        root.after(400,probe);root.after(1200,root.quit)
        root.mainloop()
    finally:
        try:
            root.destroy()
        finally:
            p=w.POINT()
            if moved is not None:
                if not u.GetCursorPos(c.byref(p)):
                    result["cursor_restore"]="failed"
                elif (p.x,p.y)==moved:
                    restored=bool(u.SetCursorPos(old.x,old.y))
                    check=w.POINT()
                    restored=restored and bool(u.GetCursorPos(c.byref(check))) and (check.x,check.y)==(old.x,old.y)
                    result["cursor_restore"]="restored" if restored else "failed"
                else:
                    result["cursor_restore"]="skipped_cursor_changed"
    result["status"]=classify(result["target_verified"],result["click_received"],result["cursor_restore"])
    if fault and result["status"]!="interrupted":
        result["status"]="unavailable"
        result["reason"]="probe_failed"
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--confirm-local-click",action="store_true",help="permit one click in a self-owned test window")
    args=p.parse_args()
    result=run(confirmed=args.confirm_local_click)
    print(json.dumps(result,sort_keys=True))
    return 0 if result["status"] in ("pass","not_requested","unsupported") else 1

if __name__=="__main__":
    raise SystemExit(main())
