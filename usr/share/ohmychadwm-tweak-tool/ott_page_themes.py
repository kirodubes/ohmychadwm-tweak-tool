"""Themes page: eighteen pictures, one click sets the whole look (wallpaper, login screen, bar, GTK, icons, cursor)."""

import os
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

import log  # noqa: E402
import ott_apply  # noqa: E402
import ott_chadwm  # noqa: E402
import ott_env  # noqa: E402
import ott_root  # noqa: E402
import ott_system  # noqa: E402
import ott_targets  # noqa: E402
import ott_themes  # noqa: E402
import ott_update  # noqa: E402
import ott_wallpaper  # noqa: E402
from ott_widgets import muted, page_box, run_async, section, session_note, set_status, status_label  # noqa: E402
from ott_i18n import N_, _  # noqa: E402

_THUMB_W, _THUMB_H = 300, 169
_THUMB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thumbs")
_RESTART_CHECK_MS = 3000
_INSTALL_CHECK_S = 2


def _tile_css(looks):
    # the frame around each picture shows the bar theme's window border: its colour, its width (doubled to be seen)
    rules = []
    for r in looks:
        width = r.look["border"] or ott_chadwm.theme_values(r.bar or "").get("THEME_BORDER", 1)
        color = r.border_color or "#888888"
        rules.append(f".look-{r.look['key']} {{ border: {max(2, 2 * width)}px solid {color}; }}")
    return "\n".join(rules)


class _Thumb(Gtk.Picture):
    """A picture that is always exactly _THUMB_W x _THUMB_H, whatever the row height asks for."""

    # Gtk.Picture keeps the painting's aspect: in a taller row (a longer description) it asked for more width,
    # so some tiles came out wider than others
    def do_measure(self, orientation, _for_size):
        size = _THUMB_W if orientation == Gtk.Orientation.HORIZONTAL else _THUMB_H
        return size, size, -1, -1


class _TileText(Gtk.Label):
    """Wrapped tile text that is always exactly _THUMB_W wide; only its height follows the text."""

    # the FlowBox lays rows out height-first, and for a given row height a wrapped label asks for more width (to need
    # fewer lines), which stretched the tiles with a long description
    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            return _THUMB_W, _THUMB_W, -1, -1
        return Gtk.Label.do_measure(self, orientation, _THUMB_W)


def _bar_options(r):
    """Return the THEME_* overrides of look r: None where it matches what the bar theme sets anyway."""
    own = ott_chadwm.theme_values(r.bar)
    wanted = {"THEME_BORDER": r.look["border"], "THEME_TOPBAR": int(r.look["top"]),
              "THEME_AUTOHIDE": r.look.get("hide")}
    return {k: None if v is None or v == own.get(k) else v for k, v in wanted.items()}


def _load_pixbuf(path):
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, _THUMB_W, _THUMB_H, False)
    except GLib.Error as e:
        log.log_warn(f"Themes: no thumbnail for {path}: {e.message}")
        return None


class ThemesPage:
    """Eighteen looks as pictures; a click applies the whole look with at most one password prompt."""

    def __init__(self):
        self.widget = page_box()
        self._busy = False
        self._tiles = {}
        self._spinners = {}
        self._watch_id = 0
        self._waiting = set()
        self._resolve()

        self.widget.append(section(_("Themes")))
        if (note := session_note()) is not None:
            self.widget.append(note)
        self.widget.append(muted(_(
            "Click a picture to use its whole look: wallpaper, bar colours, window border, GTK theme, icons and "
            "cursor. Ohmychadwm is recompiled and restarted, and your password is asked once.")))
        self._chk_login = Gtk.CheckButton(label=_("Also the login screen (SDDM): the same wallpaper and cursor"))
        self._chk_login.set_active(True)
        if ott_system.background_conf() is None:
            self._chk_login.set_label(_("Also the login screen (SDDM) cursor"))
            self._chk_login.set_tooltip_text(_("This login screen theme can't show another wallpaper."))
        self.widget.append(self._chk_login)

        # only while parts of the looks are missing (pure Arch): wallpapers, GTK/icon themes or cursors
        self._install_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._install_row.append(muted(_(
            "Some parts of the looks are not installed. The looks still work: for a missing part they keep what you "
            "have now.")))
        btn_install = Gtk.Button(label=_("Install what's missing…"))
        btn_install.connect("clicked", self._on_install)
        self._install_row.append(btn_install)
        self._install_row.set_visible(bool(ott_themes.missing_packages(self._looks)))
        self.widget.append(self._install_row)

        provider = Gtk.CssProvider()
        provider.load_from_data(_tile_css(self._looks).encode())
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self._flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True)
        self._flow.set_max_children_per_line(5)
        self._flow.set_valign(Gtk.Align.START)
        self._flow.set_min_children_per_line(1)
        self._flow.set_column_spacing(12)
        self._flow.set_row_spacing(12)
        self._fill()
        self.widget.append(self._flow)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._spinner = Gtk.Spinner()
        self._spinner.set_valign(Gtk.Align.START)
        footer.append(self._spinner)
        self._status = status_label()
        footer.append(self._status)
        self.widget.append(footer)
        self.refresh()

    def _resolve(self):
        # Kiro first, the rest alphabetical by the name shown (translated)
        looks = ott_themes.resolve_all()
        self._looks = looks[:1] + sorted(looks[1:], key=lambda r: r.look["name"].casefold())

    def _fill(self):
        self._flow.remove_all()
        self._tiles.clear()
        self._spinners.clear()
        for r in self._looks:
            self._flow.append(self._tile(r))

    def _on_install(self, widget):
        groups = ott_themes.missing_packages(self._looks)
        if not groups:
            return self._parts_arrived()
        titles = {"wallpapers": _("Wallpapers"), "themes": _("GTK and icon themes"), "cursors": _("Cursors")}
        dlg = Gtk.Window(title=_("Install what's missing"), transient_for=widget.get_root(), modal=True)
        dlg.set_resizable(False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("start", "end", "top", "bottom"):
            getattr(box, f"set_margin_{side}")(18)
        box.append(muted(_("Tick what to install. A terminal opens: you see every step and type your password there.")))
        checks = {}
        for group, packages in groups.items():
            chk = Gtk.CheckButton(label=titles[group], active=True)
            checks[group] = chk
            box.append(chk)
            names = muted(" ".join(packages))
            names.set_margin_start(28)
            box.append(names)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.END)
        btn_cancel = Gtk.Button(label=_("Cancel"))
        btn_ok = Gtk.Button(label=_("Install"))
        btn_ok.add_css_class("suggested-action")
        buttons.append(btn_cancel)
        buttons.append(btn_ok)
        box.append(buttons)
        dlg.set_child(box)

        def install(_widget):
            packages = [p for group, chk in checks.items() if chk.get_active() for p in groups[group]]
            dlg.destroy()
            if packages:
                self._install(packages)

        for chk in checks.values():
            chk.connect("toggled", lambda _w: btn_ok.set_sensitive(any(c.get_active() for c in checks.values())))
        btn_cancel.connect("clicked", lambda _w: dlg.destroy())
        btn_ok.connect("clicked", install)
        dlg.present()
        return None

    def _install(self, packages):
        command = "sudo pacman -S --needed " + " ".join(packages)
        log.log_info(f"terminal: {command}")
        ok, msg = ott_update.terminal(command)
        if not ok:
            set_status(self._status, msg, error=True)
            return
        set_status(self._status, _("A terminal window opened. The looks use each part as soon as it is installed."))
        self._waiting = set(packages)
        if not self._watch_id:
            self._watch_id = GLib.timeout_add_seconds(_INSTALL_CHECK_S, self._check_installed)

    def _check_installed(self):
        if self._busy:
            return True
        still = {p for packages in ott_themes.missing_packages(ott_themes.resolve_all()).values() for p in packages}
        if still & self._waiting:
            return True
        self._watch_id = 0
        self._parts_arrived()
        return False

    def _parts_arrived(self):
        self._resolve()
        self._fill()
        self._install_row.set_visible(bool(ott_themes.missing_packages(self._looks)))
        self.refresh()
        set_status(self._status, _("Installed. The looks use the new parts from now on."))
        return None

    def _tile(self, r):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_size_request(_THUMB_W, -1)
        box.set_halign(Gtk.Align.CENTER)
        frame = Gtk.Frame()
        frame.add_css_class(f"look-{r.look['key']}")
        frame.set_size_request(_THUMB_W, _THUMB_H)
        frame.set_halign(Gtk.Align.START)
        pic = _Thumb()
        pic.set_content_fit(Gtk.ContentFit.COVER)
        pic.set_can_shrink(True)
        pic.set_size_request(_THUMB_W, _THUMB_H)
        frame.set_child(pic)
        box.append(frame)
        name = Gtk.Label(label=r.look["name"], xalign=0)
        name.add_css_class("section-title")
        box.append(name)
        # (dark, top, hides): one whole sentence each, so translators can order it
        style = {(True, True, False): _("Dark, bar at the top."), (True, False, False): _("Dark, bar at the bottom."),
                 (False, True, False): _("Light, bar at the top."),
                 (False, False, False): _("Light, bar at the bottom."),
                 (True, True, True): _("Dark, bar at the top, hides itself."),
                 (True, False, True): _("Dark, bar at the bottom, hides itself."),
                 (False, True, True): _("Light, bar at the top, hides itself."),
                 (False, False, True): _("Light, bar at the bottom, hides itself.")}
        where = style[(r.look["dark"], r.look["top"], ott_themes.hides(r.look) > 0)]
        for text in (f"{r.look['desc']} {where}", " · ".join(n for n in (r.bar, r.icons, r.cursor) if n)):
            lbl = _TileText(label=text, xalign=0, yalign=0, wrap=True)
            lbl.add_css_class("muted")
            box.append(lbl)
        # Apply with its spinner right after it, as in the KiroTux premium apps: the busy look is visible on the tile
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn = Gtk.Button(label=_("Apply"))
        row.append(btn)
        spinner = Gtk.Spinner(valign=Gtk.Align.CENTER, visible=False)
        row.append(spinner)
        self._spinners[r.look["key"]] = spinner
        in_use = Gtk.Label(label=_("In use"), xalign=0)
        in_use.add_css_class("status-line")
        in_use.set_visible(False)
        row.append(in_use)
        box.append(row)
        if r.usable:
            tip = _("Use the look “{name}”").format(name=r.look["name"])
            if r.missing:
                tip += "\n" + _("Not installed, so yours stay: {what}").format(what=", ".join(r.missing))
            box.set_tooltip_text(tip)
            btn.connect("clicked", lambda _widget, look=r: self._on_apply(look))
            # the picture is an Apply button too; it follows that button (greyed while a look applies)
            pic.set_cursor_from_name("pointer")
            click = Gtk.GestureClick()
            click.connect("released", lambda *_args: btn.get_sensitive() and btn.emit("clicked"))
            pic.add_controller(click)
        else:
            btn.set_sensitive(False)
            box.set_tooltip_text(_("Not installed: {what}").format(what=", ".join(r.missing)))
        self._tiles[r.look["key"]] = (btn, in_use)
        # the shipped thumbnail shows the look even before kiro-atelier-wallpapers is installed (pure Arch)
        thumb = os.path.join(_THUMB_DIR, f"{r.look['key']}.jpg")
        source = thumb if os.path.isfile(thumb) else r.picture
        if source:
            run_async(lambda: _load_pixbuf(source),
                      lambda pixbuf: pic.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf)) if pixbuf else None)
        return box

    def refresh(self):
        """Mark the look in use (the Look and Bar pages may have changed it)."""
        if self._busy:
            return
        # installed by hand (or in the terminal) while the page was away: tiles that became usable light up
        if self._install_row.get_visible() and not self._watch_id:
            if self._missing_changed():
                self._parts_arrived()
                return
        sel = ott_targets.current()
        bar = ott_chadwm.active_theme(ott_chadwm.read_config())
        for r in self._looks:
            # a part that isn't installed was kept as it was, so it doesn't count against "in use"
            used = r.bar == bar and all(mine is None or mine == now for mine, now in
                                        ((r.gtk, sel.theme), (r.icons, sel.icons), (r.cursor, sel.cursor)))
            self._tiles[r.look["key"]][1].set_visible(used)

    def _missing_changed(self):
        fresh = {r.look["key"]: r.missing for r in ott_themes.resolve_all()}
        return fresh != {r.look["key"]: r.missing for r in self._looks}

    def _on_apply(self, r):
        if self._busy:
            return
        self._busy = True
        for btn, _in_use in self._tiles.values():
            btn.set_sensitive(False)
        self._working(r, True)
        set_status(self._status, _("Applying “{name}”…").format(name=r.look["name"]))
        login = self._chk_login.get_active()
        threading.Thread(target=self._apply_worker, args=(r, login), daemon=True).start()

    def _apply_worker(self, r, login):
        now = ott_targets.current()
        # a part that isn't installed (plain Arch, unticked in the install popup) keeps what the user has now
        sel = ott_targets.Selection(r.gtk or now.theme, r.icons or now.icons, r.cursor or now.cursor, now.cursor_size,
                                    now.font, r.look["dark"])
        wall_ok, wall_msg = ott_wallpaper.apply(r.picture, "fill") if r.picture else (True, "")
        # Kiro forces GTK_THEME in /etc/environment: when that line is active it must name the new theme too
        force = True if ott_env.read()[1] else None
        background = r.picture if login and r.picture and ott_system.background_conf() else None
        results, bar_result, notes = ott_apply.apply_look(
            sel, (r.bar, ott_apply.KEEP, _bar_options(r)), force, login, background,
            status=lambda text: GLib.idle_add(set_status, self._status, text))
        if not wall_ok:
            results.append((N_("Wallpaper"), False, wall_msg))
        GLib.idle_add(self._finished, r, results, bar_result, notes)

    def _working(self, r, on):
        for spinner in (self._spinners[r.look["key"]], self._spinner):
            spinner.set_visible(on)
            (spinner.start if on else spinner.stop)()

    def _done(self, r, text, error=False):
        self._busy = False
        self._working(r, False)
        for look in self._looks:
            self._tiles[look.look["key"]][0].set_sensitive(look.usable)
        set_status(self._status, text, error=error)
        self.refresh()
        return False

    def _finished(self, r, results, bar_result, notes):
        failed = [f"{_(label)}: {msg}" for label, ok, msg in results if not ok]
        if bar_result is not None and not bar_result[0]:
            failed.append(bar_result[1])
        if failed:
            return self._done(r, _("Some settings could not be written:") + "\n" + "\n".join(failed), error=True)
        relogin = " " + _("Log out and back in for the system-wide theme.") if notes else ""
        if bar_result is None:
            if notes:
                return self._done(r, _("Applied. Log out and back in to see the new theme everywhere."))
            return self._done(r, _("Applied. Apps you open from now on use the new look."))
        if not ott_chadwm.can_restart():
            if ott_chadwm.in_session():
                return self._done(r, _("Applied. Press Super+Shift+R to see the new bar.") + relogin)
            return self._done(r, _("Applied. The new bar shows at your next Ohmychadwm login.") + relogin)
        # restart at once, so the new bar and window borders show; the spinner keeps turning until it is checked
        set_status(self._status, _("Restarting Ohmychadwm…"))
        ott_chadwm.restart()
        GLib.timeout_add(_RESTART_CHECK_MS, self._restarted, r, relogin)
        return False

    def _restarted(self, r, relogin):
        if ott_chadwm.running_binary() == ott_root.INSTALL_PATH:
            return self._done(r, _("Applied. Ohmychadwm restarted with the new bar.") + relogin)
        # a run.sh from before 2026.11.20 keeps starting /usr/bin/ohmychadwm until the next login
        return self._done(r, _("Applied. Log out and back in once to see the new bar and window borders.") + relogin)
