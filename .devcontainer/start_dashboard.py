"""Start the existing private GOD dashboard on Codespaces startup."""
import os
from pathlib import Path
import shutil
import socket
import subprocess


def port_in_use():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", 8765)) == 0


def open_private_log():
    directory = Path.home() / ".cache" / "saw-all-god"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Do not follow a symlink or expose logs to other local users.
    fd = os.open(directory / "dashboard.log", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    os.fchmod(fd, 0o600)
    return os.fdopen(fd, "ab")


def main():
    # Existing server enforces this secret independently; do not print its value.
    if len(os.environ.get("SAW_WEB_ACCESS_TOKEN", "")) < 32:
        print("GOD: set SAW_WEB_ACCESS_TOKEN in private Codespaces secrets first.")
        return 0
    if port_in_use():
        print("GOD: port 8765 already occupied; no second instance started.")
        return 0
    command = shutil.which("saw-web")
    if not command:
        print("GOD: installation not available; rebuild the Codespace.")
        return 1
    with open_private_log() as log:
        subprocess.Popen([command, "--remote"], stdin=subprocess.DEVNULL,
                         stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True)
    print("GOD: launch requested. Open the private port 8765 when available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
