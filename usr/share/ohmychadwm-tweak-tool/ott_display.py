"""Displays: read the outputs from xrandr, switch now, and save the layout as ~/.screenlayout/<user>.sh.

ohmychadwm's run.sh runs that file on session start. The script is written in arandr's format, so arandr can
open and edit it later. Works on any machine; inside VirtualBox 1920x1080 is preselected. Toolkit-free.
"""

import getpass
import hashlib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from ott_i18n import _

LAYOUT_DIR = os.path.expanduser("~/.screenlayout")

VIRTUALBOX_MODE = "1920x1080"

# "Virtual-1 connected primary 1920x1080+0+0 left (normal left inverted right x axis y axis) 0mm x 0mm"
_HEADER = re.compile(
    r"^(?P<name>\S+) (?P<state>connected|disconnected)(?P<primary> primary)?"
    r"(?: (?P<w>\d+)x(?P<h>\d+)\+(?P<x>\d+)\+(?P<y>\d+))?(?: (?P<rot>normal|left|inverted|right))?"
)
# "   1920x1080     60.00*+  50.00    59.94  "
_MODE = re.compile(r"^\s+(\d+x\d+)i?\s+(.*)$")
_RATE = re.compile(r"(\d+\.\d+)([*+ ]*)")
# "# ott-monitor HDMI-1-3 3f9a0c1d2e4b5a69": the monitor (EDID hash) an output had when the layout was saved
_ID_LINE = re.compile(r"^# ott-monitor (\S+) ([0-9a-f]+)$")


@dataclass
class Output:
    """One xrandr output as it is now, with the modes and rates it offers."""

    name: str
    connected: bool
    primary: bool = False
    mode: str | None = None  # WxH, None when the output is off
    rate: str | None = None
    x: int = 0
    y: int = 0
    rotate: str = "normal"
    modes: dict = field(default_factory=dict)  # WxH -> [rate, ...], widest first, then tallest
    preferred: str | None = None


def is_virtualbox():
    """Return True when running inside a VirtualBox guest."""
    try:
        out = subprocess.run(["systemd-detect-virt", "--vm"], capture_output=True, text=True).stdout.strip()
        if out:
            return out == "oracle"
    except OSError:
        pass
    try:
        with open("/sys/class/dmi/id/product_name", encoding="utf-8") as f:
            return f.read().strip() == "VirtualBox"
    except OSError:
        return False


def is_vm():
    """Return True when running in a virtual machine (any hypervisor)."""
    try:
        return subprocess.run(["systemd-detect-virt", "--vm", "--quiet"], check=False).returncode == 0
    except OSError:
        return False


def vm_name():
    """Return the hypervisor's name (VirtualBox, KVM, ...), or "" on real hardware."""
    try:
        out = subprocess.run(["systemd-detect-virt", "--vm"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""
    if out in ("", "none"):
        return ""
    return {"oracle": "VirtualBox", "kvm": "KVM", "qemu": "QEMU", "vmware": "VMware", "microsoft": "Hyper-V"}.get(out, out)


def layout_path():
    """Return the layout file run.sh runs on login: ~/.screenlayout/<user>.sh."""
    return os.path.join(LAYOUT_DIR, f"{getpass.getuser()}.sh")


def _mode_key(mode):
    """Width first, then height, both big to small (xrandr lists the current mode first, then by area)."""
    w, h = mode.split("x")
    return (-int(w), -int(h))


def parse(xrandr_query):
    """Return [Output] from `xrandr --query` text, connected and disconnected."""
    outputs, current = [], None
    for line in xrandr_query.splitlines():
        m = _HEADER.match(line)
        if m:
            current = Output(name=m["name"], connected=m["state"] == "connected", primary=bool(m["primary"]))
            if m["w"]:
                current.mode = f"{m['w']}x{m['h']}"
                current.x, current.y = int(m["x"]), int(m["y"])
                current.rotate = m["rot"] or "normal"
            outputs.append(current)
            continue
        mode = _MODE.match(line)
        if current is None or not mode:
            continue
        rates = current.modes.setdefault(mode[1], [])
        for rate, flags in _RATE.findall(mode[2]):
            if rate not in rates:
                rates.append(rate)
            if "*" in flags and current.mode == mode[1]:
                current.rate = rate
            if "+" in flags and current.preferred is None:
                current.preferred = mode[1]
    for out in outputs:
        out.modes = dict(sorted(out.modes.items(), key=lambda kv: _mode_key(kv[0])))
    return outputs


def query():
    """Return [Output] for this X screen; raises OSError / CalledProcessError when xrandr fails."""
    return parse(subprocess.run(["xrandr", "--query"], capture_output=True, text=True, check=True).stdout)


def _edid_name(edid):
    # the four 18-byte descriptors of the EDID base block; tag 0xFC holds the monitor name
    for offset in (54, 72, 90, 108):
        desc = edid[offset:offset + 18]
        if len(desc) == 18 and desc[:3] == b"\0\0\0" and desc[3] == 0xFC:
            return desc[5:].split(b"\n")[0].decode("ascii", "replace").strip() or None
    return None


def _parse_edids(prop_text):
    edids, current, hexbuf, in_edid = {}, None, [], False
    for line in prop_text.splitlines() + [""]:
        if in_edid:
            if re.fullmatch(r"[0-9a-fA-F]+", line.strip()):
                hexbuf.append(line.strip())
                continue
            in_edid = False
            try:
                edids[current] = bytes.fromhex("".join(hexbuf))
            except ValueError:
                pass
        m = _HEADER.match(line)
        if m:
            current = m["name"]
        elif line.strip() == "EDID:" and current:
            in_edid, hexbuf = True, []
    return edids


def parse_models(prop_text):
    """Return {output: monitor model} from `xrandr --prop` text, read from each output's EDID."""
    return {out: name for out, edid in _parse_edids(prop_text).items() if (name := _edid_name(edid))}


def parse_ids(prop_text):
    """Return {output: monitor id} from `xrandr --prop` text: a hash of the EDID, the same on every port."""
    return {out: hashlib.sha1(edid).hexdigest()[:16] for out, edid in _parse_edids(prop_text).items() if edid}


def _prop_text():
    try:
        return subprocess.run(["xrandr", "--prop"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def models():
    """Return {output: monitor model} for the connected outputs; {} when xrandr fails."""
    return parse_models(_prop_text())


def dpms_sleep_to_15():
    """Set the power manager's screen sleep to 15 minutes where it still has Kiro's old default (blank 15, sleep 30).

    Blanking doesn't reach a screen on a second GPU, DPMS sleep does (kiro-xfce 2026.11.27). A user's own values are
    left alone. Return the properties set, or None when xfconf can't be read (try again at the next start).
    """
    if not shutil.which("xfconf-query"):
        return []
    channel = "xfce4-power-manager"
    try:
        proc = subprocess.run(["xfconf-query", "-c", channel, "-l", "-v"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        # no channel yet = the power manager never saved anything: nothing to migrate
        return [] if "does not exist" in proc.stderr else None
    values = dict(line.split(None, 1) for line in proc.stdout.splitlines() if len(line.split(None, 1)) == 2)
    changed = []
    for power in ("ac", "battery"):
        blank, sleep = f"/{channel}/blank-on-{power}", f"/{channel}/dpms-on-{power}-sleep"
        if values.get(blank, "").strip() == "15" and values.get(sleep, "").strip() == "30":
            if subprocess.run(["xfconf-query", "-c", channel, "-p", sleep, "-s", "15"],
                              capture_output=True, timeout=10).returncode == 0:
                changed.append(sleep)
    return changed


# The X screen saver blanks only the screens on the GPU that runs the X screen: on riker (2026-11-28) its default
# 600 s left the two NVIDIA screens black and the BenQ on the Intel port lit. DPMS sleep (the power manager's 15
# minutes) darkens every screen together, so the blank is switched off and the sleep does the job alone.
def screensaver_off():
    """Switch the X screen saver blank off for this session; return True when xset did it."""
    try:
        return subprocess.run(["xset", "s", "off"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def mode_size(mode, rotate="normal"):
    """Return the (width, height) a WxH mode takes on the desktop with this rotation."""
    w, h = (int(n) for n in mode.split("x"))
    return (h, w) if rotate in ("left", "right") else (w, h)


def size(out):
    """Return the (width, height) an enabled output takes on the desktop."""
    return mode_size(out.mode, out.rotate)


def left_to_right(outputs):
    """Return the names of the enabled outputs, left to right."""
    return [o.name for o in sorted((o for o in outputs if o.mode), key=lambda o: (o.x, o.y))]


# ── Layout geometry ──────────────────────────────────────────────────────────
# rects = {name: (x, y, w, h)} in real pixels, screens that are on. A size change moves the screens right of /
# below the changed one along (Plasma's KScreen), so a row or a stack stays a row or a stack.


def rects(outputs):
    """Return {name: (x, y, w, h)} for the enabled outputs."""
    return {o.name: (o.x, o.y, *size(o)) for o in outputs if o.mode}


def normalize(layout):
    """Return layout shifted so the left-most and top-most edges are at 0 (xrandr refuses negative positions)."""
    if not layout:
        return {}
    dx = min(r[0] for r in layout.values())
    dy = min(r[1] for r in layout.values())
    return {name: (x - dx, y - dy, w, h) for name, (x, y, w, h) in layout.items()}


def resize(layout, name, w, h):
    """Return layout with name at size (w, h); screens right of / below its old centre move along (Plasma)."""
    x0, y0, ow, oh = layout[name]
    cx, cy, dw, dh = x0 + ow / 2, y0 + oh / 2, w - ow, h - oh
    out = {}
    for k, (x, y, kw, kh) in layout.items():
        if k == name:
            out[k] = (x0, y0, w, h)
            continue
        out[k] = (x + dw if x >= cx else x, y + dh if y >= cy else y, kw, kh)
    return normalize(out)


def plan(outputs, wanted):
    """Return new [Output] with wanted {name: (mode, rate)} applied to screens that are on.

    The arrangement, the primary screen and the screens that are off stay as they are; a size change moves the
    screens after it along.
    """
    layout = rects(outputs)
    new = []
    for out in outputs:
        out = Output(**{**out.__dict__, "modes": out.modes})
        if out.name in wanted and out.mode:
            mode, rate = wanted[out.name]
            out.mode, out.rate = mode, rate
            if size(out) != layout[out.name][2:]:
                layout = resize(layout, out.name, *size(out))
        new.append(out)
    for out in new:
        if out.mode and out.name in layout:
            out.x, out.y = layout[out.name][:2]
    return new


def build_script(outputs, ids=None):
    """Return an arandr-style layout script (with `# ott-monitor` ids when given), or None when no output is on."""
    args, active, notes = [], False, []
    for out in outputs:
        args += ["--output", out.name]
        if out.connected and out.mode:
            active = True
            if out.primary:
                args.append("--primary")
            args += ["--mode", out.mode, "--pos", f"{out.x}x{out.y}", "--rotate", out.rotate]
            if ids and ids.get(out.name):
                notes.append(f"# ott-monitor {out.name} {ids[out.name]}\n")
            # arandr writes no --rate, so only add one when it isn't the mode's default (first) rate
            if out.rate and out.rate != (out.modes.get(out.mode) or [None])[0]:
                args += ["--rate", out.rate]
        else:
            args.append("--off")
    if not active:
        return None
    return "#!/bin/sh\n" + "".join(notes) + "xrandr " + " ".join(args) + "\n"


def _saved_outputs(xrandr_line):
    # [(name, on)] in the order of the xrandr line
    toks, found = xrandr_line.split(), []
    starts = [i for i, t in enumerate(toks) if t == "--output" and i + 1 < len(toks)]
    for n, i in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(toks)
        found.append((toks[i + 1], "--off" not in toks[i + 2:end]))
    return found


# DRM numbers the connectors of two GPUs in the order their drivers load, which can change at every boot (riker
# 2026-11-28: the BenQ was HDMI-1-3 on one boot, HDMI-1-1 on the next), and xrandr skips a name it doesn't know, so
# that screen stays dark. A saved screen is found again by its `# ott-monitor` id; without ids (a file saved before
# them, or by arandr) only one missing screen and one new screen are paired.
def heal(script, outputs, ids):
    """Return (script, {old: new}) with screens renamed that now have another output name, else (None, {})."""
    lines = script.splitlines()
    xline = next((i for i, line in enumerate(lines) if line.strip().startswith("xrandr ")), None)
    if xline is None:
        return None, {}
    saved_on = [name for name, on in _saved_outputs(lines[xline]) if on]
    connected = {o.name for o in outputs if o.connected}
    missing = [name for name in saved_on if name not in connected]
    if not missing:
        return None, {}
    saved_ids = {m[1]: m[2] for line in lines if (m := _ID_LINE.match(line))}
    by_id = {}
    for name, mid in ids.items():
        if name in connected:
            by_id.setdefault(mid, []).append(name)
    rename, free = {}, sorted(name for name in connected if name not in saved_on)
    for name in missing:
        hits = by_id.get(saved_ids.get(name), [])
        if len(hits) == 1 and hits[0] in free:
            rename[name] = hits[0]
            free.remove(hits[0])
    left = [name for name in missing if name not in rename]
    if len(left) == 1 and len(free) == 1 and left[0] not in saved_ids:
        rename[left[0]] = free[0]
    if not rename:
        return None, {}
    # swap, so a new name that the file listed as --off takes the old name's place there
    swap = {**rename, **{new: old for old, new in rename.items()}}
    toks = lines[xline].split()
    for i in range(1, len(toks)):
        if toks[i - 1] == "--output":
            toks[i] = swap.get(toks[i], toks[i])
    xrandr = " ".join(toks)
    notes = [f"# ott-monitor {name} {ids[name]}" for name, on in _saved_outputs(xrandr) if on and ids.get(name)]
    head = [line for line in lines[:xline] if not _ID_LINE.match(line)]
    tail = [line for line in lines[xline + 1:] if not _ID_LINE.match(line)]
    return "\n".join(head + notes + [xrandr] + tail) + "\n", rename


def heal_layout():
    """Apply and save heal() on the saved layout; return {old: new}, {} when nothing changed, None on failure."""
    path = layout_path()
    try:
        with open(path, encoding="utf-8") as f:
            script = f.read()
        outputs = query()
    except FileNotFoundError:
        return {}
    except (OSError, subprocess.CalledProcessError):
        return None
    new, rename = heal(script, outputs, parse_ids(_prop_text()))
    if not rename:
        return {}
    ok, _err = _run(new)
    if not ok or not save(new)[0]:
        return None
    return rename


def _run(script):
    proc = subprocess.run(["sh", "-c", script], capture_output=True, text=True)
    return proc.returncode == 0, proc.stderr.strip()


def switch(wanted):
    """Apply wanted {name: (mode, rate)} now without saving.

    Return (ok, message, new_script, old_script).
    """
    try:
        outputs = query()
    except (OSError, subprocess.CalledProcessError) as e:
        return False, _("xrandr failed: {error}").format(error=e), None, None
    old = build_script(outputs)
    new = build_script(plan(outputs, wanted), parse_ids(_prop_text()))
    if new is None:
        return False, _("At least one display has to stay on."), None, None
    ok, err = _run(new)
    if not ok:
        _run(old)
        return False, _("xrandr could not use this layout: {error}").format(error=err), None, None
    return True, _("Display layout changed."), new, old


def revert(old_script):
    """Switch back to the layout from before switch(); return (ok, message)."""
    if old_script is None:
        return False, _("There is no previous layout to go back to.")
    ok, err = _run(old_script)
    return (True, _("Display layout reverted, nothing saved.")) if ok else (False, _("Revert failed: {error}").format(
        error=err))


def save(script):
    """Write script to layout_path() (one-time .oma-bak backup); return (ok, message)."""
    path = layout_path()
    try:
        os.makedirs(LAYOUT_DIR, exist_ok=True)
        backup = path + ".oma-bak"
        if os.path.isfile(path) and not os.path.exists(backup):
            shutil.copy2(path, backup)
        with open(path, "w", encoding="utf-8") as f:
            f.write(script)
        os.chmod(path, 0o755)
    except OSError as e:
        return False, f"{path}: {e}"
    short = path.replace(os.path.expanduser("~"), "~", 1)
    return True, _("Layout kept and saved to {path}, so every login uses it.").format(path=short)
