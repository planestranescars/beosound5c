#!/usr/bin/python3 -I
"""Gets the PC ready for suspend; setup-suspend-memory.sh installs it.

When the PC suspends, the GT 710's driver copies the card's memory into RAM. It
can't swap by then, so with too little RAM free the suspend fails and leaves
the card broken. bs5-suspend-prepare.service runs this as root:

  before   pause VacuumTube, free memory; if that isn't enough close VacuumTube
           too; exit 1 (no suspend) if still short
  after    say so on the desktop if "before" closed it

VacuumTube isn't started again after waking: a new one opens over the BS5's
screen and plays by itself, which takes over the BS5 and wakes the speakers.
  status   show the figures and change nothing (needs no root)
"""
import fcntl
import os
import pwd
import re
import signal
import struct
import subprocess
import sys
import time

CARD = "/dev/dri/by-path/pci-0000:01:00.0-render"
CLOSED = "/run/bs5-suspend-vacuumtube"   # exists: "before" closed it
MARGIN = 512 << 20        # to spare on top of what the card holds
FREE_SECONDS = 15         # how long to go on freeing memory
# As in start-vacuumtube.sh
PLAYER = re.compile(r"^(/app/bin/vacuumtube|/[^ ]*/VacuumTube-x64)/vacuumtube( |$)")
STARTER = re.compile(r"start-vacuumtube\.sh$")

MB = 1 << 20


def log(text):
    print(text, flush=True)


def card_used():
    """Bytes in use on the card, or None without a nouveau card."""
    try:
        fd = os.open(CARD, os.O_RDWR)
    except OSError:
        return None
    try:
        arg = bytearray(struct.pack("QQ", 19, 0))   # NOUVEAU_GETPARAM_VRAM_USED
        fcntl.ioctl(fd, 0xC0106440, arg)            # DRM_IOCTL_NOUVEAU_GETPARAM
        return struct.unpack("QQ", arg)[1]
    except OSError:
        return None
    finally:
        os.close(fd)


def ram_usable():
    """Free bytes the driver can really have: not the kernel's own reserve,
    nor the part set aside for CMA."""
    with open("/proc/meminfo") as f:
        info = {k: int(v.split()[0]) * 1024
                for k, v in (line.split(":", 1) for line in f)}
    with open("/proc/zoneinfo") as f:
        reserve = sum(int(n) for n in re.findall(r"^\s+min\s+(\d+)", f.read(), re.M))
    return (info["MemFree"] - info.get("CmaFree", 0)
            - reserve * os.sysconf("SC_PAGE_SIZE"))


def shortfall():
    """Bytes still to be freed; 0 or less is enough."""
    used = card_used()
    if used is None:
        return 0
    return used + MARGIN - ram_usable()


def figures():
    used = card_used()
    if used is None:
        return "no nouveau card found, so nothing to check"
    return (f"card holds {used // MB} MB, {ram_usable() // MB} MB of RAM usable, "
            f"{(used + MARGIN) // MB} MB wanted")


def pids(uid, *patterns):
    found = []
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            if os.stat(f"/proc/{name}").st_uid != uid:
                continue
            with open(f"/proc/{name}/cmdline", "rb") as f:
                line = f.read().replace(b"\0", b" ").decode(errors="replace").strip()
        except OSError:
            continue
        if any(p.search(line) for p in patterns):
            found.append(int(name))
    return found


def kill(which, sig):
    for pid in which:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass


def close_vacuumtube(uid):
    """True if it was running (or about to start)."""
    # The starter first: it would take a quick end for a failed start.
    starters = pids(uid, STARTER)
    kill(starters, signal.SIGTERM)
    players = pids(uid, PLAYER)
    kill(players, signal.SIGTERM)
    deadline = time.monotonic() + 5
    while pids(uid, PLAYER) and time.monotonic() < deadline:
        time.sleep(0.1)
    kill(pids(uid, PLAYER), signal.SIGKILL)
    return bool(starters or players)


def free_memory():
    deadline = time.monotonic() + FREE_SECONDS
    if shortfall() > 0:
        os.sync()
        with open("/proc/sys/vm/drop_caches", "w") as f:
            f.write("1")
    while (short := shortfall()) > 0 and time.monotonic() < deadline:
        # Moves what programs haven't used lately to swap
        try:
            with open("/sys/fs/cgroup/memory.reclaim", "w") as f:
                f.write(str(max(short, 64 * MB)))
        except OSError:      # it freed less than asked
            time.sleep(0.2)


def as_user(user, *command):
    run = f"/run/user/{user.pw_uid}"
    return subprocess.run(
        ["runuser", "-u", user.pw_name, "--", "env", f"XDG_RUNTIME_DIR={run}",
         f"DBUS_SESSION_BUS_ADDRESS=unix:path={run}/bus", *command],
        timeout=10, check=False).returncode


def pause_vacuumtube(user):
    """Or a video that plays would go on by itself after waking."""
    main = re.compile(PLAYER.pattern + r"(?!.*--type=)")   # not its helpers
    for pid in pids(user.pw_uid, main):
        as_user(user, "gdbus", "call", "--session", "--timeout", "2",
                "--dest", f"org.mpris.MediaPlayer2.chromium.instance{pid}",
                "--object-path", "/org/mpris/MediaPlayer2",
                "--method", "org.mpris.MediaPlayer2.Player.Pause")


def before(user):
    log("before: " + figures())
    pause_vacuumtube(user)
    free_memory()
    if shortfall() > 0 and close_vacuumtube(user.pw_uid):
        open(CLOSED, "w").close()
        log("still short, closed VacuumTube: " + figures())
        free_memory()
    log("ready:  " + figures())
    if shortfall() <= 0:
        return 0
    log("not enough memory: suspend cancelled")
    as_user(user, "notify-send", "-u", "critical", "-a", "BeoSound 5c",
            "The PC did not suspend",
            "Too little memory is free for the graphics card. "
            "Close some programs and try again.")
    return 1


def after(user):
    if os.path.exists(CLOSED):
        os.unlink(CLOSED)
        as_user(user, "notify-send", "-a", "BeoSound 5c", "YouTube was closed",
                "The PC needed the memory to suspend. "
                "Restart the BeoSound 5c software to use YouTube again.")
    return 0


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "status"
    if what == "status":
        print(figures())
        return 0
    user = pwd.getpwnam(sys.argv[2])
    try:
        return before(user) if what == "before" else after(user)
    except Exception as e:     # a fault in here must not stop the PC sleeping
        log(f"! {what}: {e!r}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
