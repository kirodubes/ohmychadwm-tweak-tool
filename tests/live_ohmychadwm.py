#!/usr/bin/env python3
"""Live test: drive the installed ohmychadwm-tweak-tool GUI inside a running ohmychadwm session and read every change back.

Run through run-live-ohmychadwm.sh (it backs up and restores the user's and the system's files, and lets pkexec
through without a password for the run). Not shipped in the package.
"""

import importlib.util
import json
import os
import subprocess
import sys
import threading
import time

APP_DIR = os.environ.get("OTT_APP_DIR", "/usr/share/ohmychadwm-tweak-tool")
OUT = os.environ.get("OTT_OUT", "/tmp/ott-live")
sys.path.insert(0, APP_DIR)
# the checks read the app's English texts
os.environ.setdefault("OTT_LANGUAGE", "en")

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

import ott_chadwm  # noqa: E402
import ott_display  # noqa: E402
import ott_env  # noqa: E402
import ott_gui  # noqa: E402
import ott_root  # noqa: E402
import ott_system  # noqa: E402
import ott_targets  # noqa: E402
import ott_themes  # noqa: E402
import ott_wallpaper  # noqa: E402

# the app itself, never Premium: with Premium installed the entry point would hand over at import
os.environ["OTT_FREE"] = "1"
_spec = importlib.util.spec_from_file_location("ott_main", os.path.join(APP_DIR, "ohmychadwm-tweak-tool.py"))
ott_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ott_main)

# ── Recorders ────────────────────────────────────────────────────────────────

CRASHES, STATUS, RESULTS, SHOTS = [], [], [], []
PAGES = {}

_orig_hook = threading.excepthook


def _thread_crash(args):
    # The app's worker threads have no crash reporting of their own: an exception there leaves a dead button
    CRASHES.append(f"{args.exc_type.__name__}: {args.exc_value}")
    _orig_hook(args)


threading.excepthook = _thread_crash

for _name, _mod in list(sys.modules.items()):
    if _name.startswith("ott_page_") and hasattr(_mod, "set_status"):
        def _rec(label, text, error=False, _orig=_mod.set_status, _page=_name):
            STATUS.append((_page, text, error))
            _orig(label, text, error)
        _mod.set_status = _rec

_orig_safe = ott_gui._safe


def _safe(title, make):
    page = _orig_safe(title, make)
    PAGES[title] = page
    return page


ott_gui._safe = _safe


def record(step, verdict, detail=""):
    RESULTS.append((step, verdict, detail))
    print(f"[{verdict}] {step}: {detail}", flush=True)


def check(step, ok, detail=""):
    record(step, "PASS" if ok else "FAIL", detail)
    return ok


# ── Read-backs ───────────────────────────────────────────────────────────────

def sh(*cmd, timeout=20):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, (p.stdout + p.stderr).strip()


def gs(key):
    return sh("gsettings", "get", "org.gnome.desktop.interface", key)[1].strip("'")


def xfq(prop):
    return sh("xfconf-query", "-c", "xsettings", "-p", prop)[1]


def ini(path, key):
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            for line in f:
                k, _sep, v = line.partition("=")
                if k.strip() == key:
                    return v.strip().strip('"')
    except OSError:
        pass
    return None


def read(path):
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


def wm_pid():
    return sh("pgrep", "-u", str(os.getuid()), "-x", "ohmychadwm")[1].split("\n")[0]


def root_pixmap():
    return sh("xprop", "-root", "_XROOTPMAP_ID")[1]


def live_mode(name):
    for out in ott_display.query():
        if out.name == name:
            return out.mode
    return None


def shot(name):
    path = os.path.join(OUT, "shots", f"{len(SHOTS) + 1:02d}-{name}.png")
    sh("import", "-window", "root", path)
    SHOTS.append(path)
    return os.path.basename(path)


_PROBE = {
    3: ('import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk; '
        'w = Gtk.Window(title="ott-probe-gtk3"); w.set_default_size(400, 300); w.add(Gtk.Label(label="probe")); '
        'w.connect("destroy", Gtk.main_quit); w.show_all(); Gtk.main()'),
    4: ('import gi; gi.require_version("Gtk", "4.0"); from gi.repository import GLib, Gtk; '
        'w = Gtk.Window(title="ott-probe-gtk4"); w.set_default_size(400, 300); w.set_child(Gtk.Label(label="probe")); '
        'w.present(); GLib.MainLoop().run()'),
}


def brightness(gtk):
    """Start a fresh GTK 3 or 4 window (it reads the settings files now), return its mean brightness 0..1."""
    proc = subprocess.Popen([sys.executable, "-c", _PROBE[gtk]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wid = ""
        for _i in range(40):
            time.sleep(0.25)
            wid = sh("xdotool", "search", "--name", f"^ott-probe-gtk{gtk}$")[1].split("\n")[0]
            if wid:
                break
        if not wid:
            return None
        time.sleep(1.0)
        path = os.path.join(OUT, "shots", f"probe-gtk{gtk}-{len(SHOTS)}.png")
        sh("import", "-window", wid, path)
        rc, out = sh("magick", path, "-colorspace", "gray", "-format", "%[fx:mean]", "info:")
        return round(float(out), 2) if rc == 0 else None
    finally:
        proc.kill()


def last_status(page_mod):
    for page, text, error in reversed(STATUS):
        if page == page_mod:
            return text, error
    return "", False


# ── Steps ────────────────────────────────────────────────────────────────────

class Step:
    """One action on the GUI, the condition that says it finished, and the read-back."""

    def __init__(self, name, act, check, page=None, until=None, timeout=30, settle=1500):
        self.name, self.act, self.check, self.page = name, act, check, page
        self.until, self.timeout, self.settle = until, timeout, settle


def find_toplevel(title):
    for w in Gtk.Window.list_toplevels():
        if w.get_title() == title and w.get_visible():
            return w
    return None


def find_button(widget, label):
    if isinstance(widget, Gtk.Button) and widget.get_label() == label:
        return widget
    child = widget.get_first_child()
    while child is not None:
        found = find_button(child, label)
        if found:
            return found
        child = child.get_next_sibling()
    return None


def dd_names(dd):
    model = dd.get_model()
    return [model.get_item(i).get_string() for i in range(model.get_n_items())]


def pick(dd, value):
    dd.set_selected(dd_names(dd).index(value))


def build_steps():
    st = {}
    steps = []
    add = steps.append
    always = lambda: True  # noqa: E731

    def chk_baseline():
        st["wm0"] = wm_pid()
        st["sel0"] = ott_targets.current()
        record("Baseline", "INFO", f"wm pid {st['wm0']}; look {st['sel0']}; screenshot {shot('baseline')}")
    add(Step("baseline", lambda: None, chk_baseline, until=always))

    # ── Bar & windows: bar theme + bar font → rebuild, install (pkexec), restart ──
    bp = PAGES["Bar & windows"]

    def act_bar_theme():
        bp.refresh()
        st["bin0"] = mtime(ott_root.INSTALL_PATH)
        names = dd_names(bp._dd_theme)
        st["bar_theme"] = next(n for n in names if n != ott_page_selected(bp._dd_theme) and n != "kiro-premium")
        pick(bp._dd_theme, st["bar_theme"])
        bp._chk_font.set_active(True)
        bp._font_btn.set_font_desc(Pango.FontDescription.from_string("DejaVu Sans 12"))
        bp._on_apply(None)

    def chk_bar_theme():
        text = ott_chadwm.read_config()
        check("Bar: bar theme include switched", ott_chadwm.active_theme(text) == st["bar_theme"],
              ott_chadwm.active_theme(text))
        check("Bar: bar font block written", ott_chadwm.bar_font(text) == ("DejaVu Sans", 12),
              f"{ott_chadwm.bar_font(text)}")
        check("Bar: rebuilt bar installed (pkexec)", mtime(ott_root.INSTALL_PATH) > st["bin0"],
              f"status '{last_status('ott_page_bar')[0]}'")
    add(Step("bar theme", act_bar_theme, chk_bar_theme, page="ott_page_bar", timeout=240))

    def act_restart():
        st["wm_before"] = wm_pid()
        bp._on_restart(None)

    def chk_restart():
        now = wm_pid()
        check("Bar: Restart Ohmychadwm runs the new build", now and now != st["wm_before"],
              f"pid {st['wm_before']} -> {now}; screenshot {shot('bar-theme-' + st['bar_theme'])}")
    add(Step("restart after bar theme", act_restart, chk_restart,
             until=lambda: wm_pid() not in ("", st.get("wm_before")), timeout=20, settle=2500))

    def chk_default():
        got = (ott_page_selected(bp._dd_theme), bp._chk_font.get_active())
        check("Bar: Kiro default loads the shipped bar theme without own font",
              got == (ott_chadwm.default_theme(), False), f"{got}")
    add(Step("bar default", lambda: bp._on_default(None), chk_default, until=always))
    loud = {"THEME_BORDER": 6, "THEME_GAPS": 30, "THEME_TOPBAR": 0}

    def act_bar():
        bp.refresh()
        st["bin1"] = mtime(ott_root.INSTALL_PATH)
        for key, value in loud.items():
            w = bp._widgets[key]
            w.set_value(value) if isinstance(w, Gtk.SpinButton) else w.set_active(bool(value))
        bp._on_apply(None)

    def chk_bar():
        opts = ott_chadwm.bar_options(ott_chadwm.read_config())
        check("Bar: options written to the managed block", all(opts.get(k) == v for k, v in loud.items()), f"{opts}")
        check("Bar: rebuilt and installed (pkexec)", mtime(ott_root.INSTALL_PATH) > st["bin1"],
              f"status '{last_status('ott_page_bar')[0]}'")
        check("Bar: one managed block", ott_chadwm.read_config().count(ott_chadwm.BLOCK_BEGIN) == 1, "")
    add(Step("bar apply", act_bar, chk_bar, page="ott_page_bar", timeout=240))

    def act_bar_restart():
        st["wm_before"] = wm_pid()
        bp._on_restart(None)

    add(Step("bar restart", act_bar_restart,
             lambda: check("Bar: Ohmychadwm restarted with border 6, gaps 30, bar at the bottom",
                           wm_pid() != st["wm_before"], f"screenshot {shot('bar-gaps30-bottom')}"),
             until=lambda: wm_pid() not in ("", st.get("wm_before")), timeout=20, settle=3000))

    def act_bar_reset():
        bp._on_reset(None)
        bp._on_apply(None)
    add(Step("bar reset", act_bar_reset,
             lambda: check("Bar: theme's values → no option overrides left",
                           not ott_chadwm.bar_options(ott_chadwm.read_config()), ""),
             page="ott_page_bar", timeout=240))

    # ── Wallpaper ────────────────────────────────────────────────────────────
    wpp = PAGES["Wallpaper"]

    def act_wall():
        st["pix0"] = root_pixmap()
        current, _mode = ott_wallpaper.current()
        images = ott_wallpaper.list_images(dict(ott_wallpaper.sources())["Ohmychadwm wallpapers"])
        st["wall"] = next(p for p in images if p != current)
        wpp._on_thumb(st["wall"])
        wpp._on_apply(None)

    def chk_wall():
        path, mode = ott_wallpaper.current()
        check("Wallpaper: feh shows it and ~/.fehbg keeps it", path == st["wall"], f"{path} ({mode})")
        check("Wallpaper: the root window has a new picture", root_pixmap() != st["pix0"],
              f"screenshot {shot('wallpaper')}")
    add(Step("wallpaper", act_wall, chk_wall, page="ott_page_wallpaper"))

    # ── Displays ─────────────────────────────────────────────────────────────
    dp = PAGES["Displays"]
    layout = ott_display.layout_path()

    def act_display(keep_mode=None):
        def act():
            dp.refresh()
            name, (dd_mode, _rate) = next(iter(dp._rows.items()))
            st["out"] = name
            st.setdefault("mode0", live_mode(name))
            st["layout_mtime"] = mtime(layout)
            target = keep_mode or next(m for m in dd_names(dd_mode) if m != st["mode0"])
            st["mode_pick"] = target
            pick(dd_mode, target)
            dp._on_apply(None)
        return act

    def chk_trial():
        st["mode_trial"] = live_mode(st["out"])
        dialog = find_toplevel("Keep this change?")
        check("Displays: new mode is live during the countdown", st["mode_trial"] == st["mode_pick"],
              f"{st['out']} {st['mode0']} -> {st['mode_trial']}; screenshot {shot('display-trial')}")
        btn = find_button(dialog, st["answer"]) if dialog else None
        if btn:
            btn.emit("clicked")
        else:
            record("Displays: keep dialog", "FAIL", "dialog or button not found")

    def dialog_up():
        return find_toplevel("Keep this change?") is not None or bool(last_status("ott_page_displays")[1])

    def set_answer(a, act):
        def run():
            st["answer"] = a
            act()
        return run

    add(Step("display trial revert", set_answer("Revert", act_display()), chk_trial, until=dialog_up, settle=2500))
    add(Step("display reverted", lambda: None,
             lambda: check("Displays: Revert brings the old mode back, nothing saved",
                           live_mode(st["out"]) == st["mode0"] and mtime(layout) == st["layout_mtime"],
                           f"now {live_mode(st['out'])}; status '{last_status('ott_page_displays')[0]}'"),
             until=lambda: "reverted" in last_status("ott_page_displays")[0], settle=1500))
    add(Step("display trial keep", set_answer("Keep", act_display()), chk_trial, until=dialog_up, settle=2500))
    add(Step("display kept", lambda: None,
             lambda: check("Displays: Keep saves the layout for login",
                           live_mode(st["out"]) == st["mode_pick"] and f"--mode {st['mode_pick']}" in read(layout),
                           f"now {live_mode(st['out'])}; {read(layout).strip()}"),
             until=lambda: "saved" in last_status("ott_page_displays")[0], settle=1500))
    add(Step("display back", set_answer("Keep", lambda: act_display(st["mode0"])()), chk_trial,
             until=dialog_up, settle=2500))
    add(Step("display back kept", lambda: None,
             lambda: check("Displays: original mode back", live_mode(st["out"]) == st["mode0"], ""),
             until=lambda: "saved" in last_status("ott_page_displays")[0], settle=1500))

    # ── Themes: one click = the whole look (pkexec once) ─────────────────────
    tp = PAGES["Themes"]

    def look(keys):
        usable = {r.look["key"]: r for r in tp._looks if r.usable}
        bar = ott_chadwm.active_theme(ott_chadwm.read_config())
        return next((usable[k] for k in keys if k in usable and usable[k].bar != bar), None)

    def act_theme(keys):
        def act():
            st["look"] = r = look(keys)
            st["mark"] = len(STATUS)
            if r is None:
                return
            st["bin0"] = mtime(ott_root.INSTALL_PATH)
            st["wm_before"] = wm_pid()
            st["env0"] = ott_env.read()
            st["sddm_conf"] = ott_system.background_conf()
            tp._chk_login.set_active(True)
            tp._on_apply(r)
        return act

    def chk_theme(word):
        def chk():
            r = st["look"]
            if r is None:
                record(f"Themes {word}", "INFO", "no usable look with another bar theme installed")
                return
            name, dark = r.look["key"], r.look["dark"]
            got = {"gtk3": ini("~/.config/gtk-3.0/settings.ini", "gtk-theme-name"), "gsettings": gs("gtk-theme"),
                   "xfconf": xfq("/Net/ThemeName")}
            check(f"Themes {name}: GTK theme {r.gtk} everywhere", all(v == r.gtk for v in got.values()), f"{got}")
            check(f"Themes {name}: icons and cursor", (gs("icon-theme"), gs("cursor-theme")) == (r.icons, r.cursor),
                  f"{gs('icon-theme')} {gs('cursor-theme')}")
            scheme = gs("color-scheme")
            check(f"Themes {name}: {word} preference", scheme == ("prefer-dark" if dark else "prefer-light"), scheme)
            text = ott_chadwm.read_config()
            # what the bar really gets: the managed block's override, else the bar theme's own value
            own, over = ott_chadwm.theme_values(r.bar), ott_chadwm.bar_options(text)
            border = over.get("THEME_BORDER", own.get("THEME_BORDER"))
            top = over.get("THEME_TOPBAR", own.get("THEME_TOPBAR"))
            hide = over.get("THEME_AUTOHIDE", own.get("THEME_AUTOHIDE", 0))
            check(f"Themes {name}: bar hides after {ott_themes.hides(r.look)} s (0 = never)",
                  hide == ott_themes.hides(r.look), f"THEME_AUTOHIDE {hide}")
            want_border = r.look["border"] if r.look["border"] is not None else own.get("THEME_BORDER")
            check(f"Themes {name}: bar theme {r.bar}, border {want_border}, bar {'top' if r.look['top'] else 'bottom'}",
                  ott_chadwm.active_theme(text) == r.bar and border == want_border and top == int(r.look["top"]),
                  f"{ott_chadwm.active_theme(text)}, THEME_BORDER {border}, THEME_TOPBAR {top}, block {over}")
            check(f"Themes {name}: rebuilt bar installed (pkexec)", mtime(ott_root.INSTALL_PATH) > st["bin0"],
                  f"status '{last_status('ott_page_themes')[0]}'")
            path, _mode = ott_wallpaper.current()
            check(f"Themes {name}: wallpaper", path == r.picture, f"{path}")
            sysc = ott_system.read()
            check(f"Themes {name}: system and SDDM cursor",
                  sysc["default"] == r.cursor and sysc["sddm"] in (None, r.cursor), f"{sysc}")
            if st["sddm_conf"]:
                bg = ini(st["sddm_conf"], "background")
                check(f"Themes {name}: login screen wallpaper", bg == os.path.realpath(r.picture), f"{bg}")
            else:
                record(f"Themes {name}: login screen wallpaper", "INFO", "the SDDM theme can't show one: cursor only")
            if st["env0"][1]:
                theme, active = ott_env.read()
                check(f"Themes {name}: forced GTK_THEME follows", active and theme == r.gtk, f"{theme} active={active}")
            check(f"Themes {name}: tile marked In use", tp._tiles[name][1].get_visible(), "")
            b3 = brightness(3)
            ok = b3 is not None and (b3 < 0.45 if dark else b3 > 0.55)
            check(f"Themes {name}: a new GTK 3 window really is {word}", ok, f"mean brightness {b3}")
            now = wm_pid()
            check(f"Themes {name}: Ohmychadwm restarted by itself", now and now != st["wm_before"],
                  f"pid {st['wm_before']} -> {now}; screenshot {shot('themes-' + name)}")
            # a run.sh from before 2026.11.20 (no hash -r) starts /usr/bin/ohmychadwm until the next login
            exe = sh("readlink", f"/proc/{now}/exe")[1] if now else ""
            record(f"Themes {name}: binary after the restart", "INFO",
                   f"{exe}; status '{last_status('ott_page_themes')[0]}'")
            check(f"Themes {name}: spinners stopped", not tp._spinner.get_visible()
                  and not any(sp.get_visible() for sp in tp._spinners.values()), "")
        return chk

    def theme_done():
        # only statuses from this step count: the previous look's "Applied." is still in STATUS
        return st.get("look") is None or any(page == "ott_page_themes" and text and not text.endswith("…")
                                             for page, text, _error in STATUS[st["mark"]:])

    for word, keys in (("dark", ("dracula", "tokyo", "nord-frost", "catppuccin")),
                       ("light", ("rose-pine", "paper-day"))):
        add(Step(f"themes {word}", act_theme(keys), chk_theme(word), page="ott_page_themes", timeout=240,
                 until=theme_done, settle=2500))

    def chk_theme_tiles():
        missing = {r.look["key"]: r.missing for r in tp._looks if not r.usable}
        greyed = all(not tp._tiles[k][0].get_sensitive() for k in missing)
        # only a missing bar theme greys a look out; other missing parts keep the user's own
        check("Themes: looks without their bar theme are greyed out", greyed, f"missing {missing or 'none'}")
    add(Step("themes tiles", lambda: None, chk_theme_tiles, until=always))

    # ── Status ───────────────────────────────────────────────────────────────
    def chk_status():
        stp = PAGES["Status"]
        stp.refresh()
        record("Status page builds", "PASS", f"session ohmychadwm={ott_chadwm.in_session()}")
    add(Step("status", lambda: None, chk_status, until=always))

    add(Step("end", lambda: None, lambda: record("End", "INFO", f"screenshot {shot('end')}"), until=always))
    return steps


def ott_page_selected(dd):
    item = dd.get_selected_item()
    return item.get_string() if item else ""


# ── Runner ───────────────────────────────────────────────────────────────────

class Runner:
    """Run the steps one by one on the GTK main loop."""

    def __init__(self, app, steps):
        self.app, self.steps, self.i = app, steps, 0

    def start(self):
        GLib.timeout_add(3000, self._next)

    def _next(self):
        if self.i >= len(self.steps):
            self._finish()
            return False
        self.cur = self.steps[self.i]
        self.i += 1
        self.mark, self.crash_mark, self.t0 = len(STATUS), len(CRASHES), time.monotonic()
        print(f"-- {self.cur.name}", flush=True)
        try:
            self.cur.act()
        except Exception as e:  # report and carry on with the next step
            record(self.cur.name, "FAIL", f"action raised {type(e).__name__}: {e}")
            GLib.timeout_add(300, self._next)
            return False
        GLib.timeout_add(250, self._wait)
        return False

    def _done(self):
        if self.cur.until:
            return self.cur.until()
        for page, text, _error in STATUS[self.mark:]:
            if page == self.cur.page and text and not text.endswith("…"):
                return True
        return False

    def _wait(self):
        if len(CRASHES) > self.crash_mark:
            record(self.cur.name, "FAIL", f"worker crashed: {CRASHES[-1]}")
            GLib.timeout_add(300, self._next)
            return False
        if self._done() or time.monotonic() - self.t0 > self.cur.timeout:
            if not self._done():
                record(self.cur.name, "FAIL", f"no result within {self.cur.timeout}s")
            elif self.cur.page and last_status(self.cur.page)[1]:
                record(self.cur.name, "FAIL", f"page reported an error: {last_status(self.cur.page)[0]}")
            GLib.timeout_add(self.cur.settle, self._check)
            return False
        return True

    def _check(self):
        try:
            self.cur.check()
        except Exception as e:  # report and carry on
            record(self.cur.name, "FAIL", f"check raised {type(e).__name__}: {e}")
        GLib.timeout_add(300, self._next)
        return False

    def _finish(self):
        counts = {v: sum(1 for r in RESULTS if r[1] == v) for v in ("PASS", "FAIL", "INFO")}
        with open(os.path.join(OUT, "report.json"), "w") as f:
            json.dump({"results": RESULTS, "crashes": CRASHES, "status": STATUS, "counts": counts}, f, indent=1)
        print(f"== {counts}", flush=True)
        self.app.quit()


def main():
    """Start the real app window with a separate app id and run the steps."""
    os.makedirs(os.path.join(OUT, "shots"), exist_ok=True)
    app = Gtk.Application(application_id="com.kiro.ott-livetest", flags=Gio.ApplicationFlags.NON_UNIQUE)

    def activate(_app):
        window = ott_main.Main(app)
        window.present()
        Runner(app, build_steps()).start()

    app.connect("activate", activate)
    app.run(None)


if __name__ == "__main__":
    main()
