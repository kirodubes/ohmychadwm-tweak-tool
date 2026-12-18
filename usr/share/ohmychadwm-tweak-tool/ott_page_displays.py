"""Displays page: resolution and refresh rate per screen; 15 s keep/revert, then saved for login."""

import os
import subprocess

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

import log  # noqa: E402
import ott_chadwm  # noqa: E402
import ott_display  # noqa: E402
from ott_widgets import (  # noqa: E402
    warning,
    KEEP_SECONDS,
    ask_keep,
    clear,
    dropdown,
    muted,
    page_box,
    row_label,
    run_async,
    section,
    selected,
    set_status,
    settings_grid,
    status_label,
)
from ott_i18n import _  # noqa: E402


def _rates(out, mode):
    return [f"{r} Hz" for r in out.modes.get(mode, [])]


class DisplaysPage:
    """One row per screen that is on; Apply switches now, Keep saves ~/.screenlayout/<user>.sh.

    Turning screens on or off, the primary screen, arranging them and Identify are Premium (Erik, 2026-12-18).
    """

    def __init__(self, window):
        self._window = window
        self.widget = page_box()
        self._busy = False
        self.refresh()

    def refresh(self):
        """Re-read the outputs from xrandr and rebuild the page."""
        if self._busy:
            return
        clear(self.widget)
        self._rows = {}
        self.widget.append(section(_("Displays")))
        if not ott_chadwm.in_session():
            self.widget.append(warning(_("You are not in an Ohmychadwm session: a change shows right away, but the "
                                       "saved layout is only used at your Ohmychadwm logins. This desktop keeps "
                                       "its own display settings.")))
        short = ott_display.layout_path().replace(os.path.expanduser("~"), "~", 1)
        self.widget.append(muted(
            _("Changes are used right away. Keep them within {seconds} seconds and they are saved to {path} "
              "(arandr format, so arandr can edit it too) for every login, otherwise the old layout comes back.").format(
                seconds=KEEP_SECONDS, path=short)
        ))
        try:
            outputs = ott_display.query()
        except (OSError, subprocess.CalledProcessError) as e:
            self.widget.append(muted(_("xrandr could not read the displays: {error}").format(error=e)))
            return
        connected = [o for o in outputs if o.connected]
        if not connected:
            self.widget.append(muted(_("xrandr reports no connected display.")))
            return
        vbox = ott_display.is_virtualbox()
        grid = settings_grid()
        on = [o for o in connected if o.mode]
        order = ott_display.left_to_right(connected)
        self._models = ott_display.models()
        for row, out in enumerate(sorted(on, key=lambda o: order.index(o.name))):
            names = list(out.modes)
            mode = out.mode
            # VirtualBox guests start small (1024x768): offer 1920x1080 as Ohmychadwm Appearance did
            if vbox and ott_display.VIRTUALBOX_MODE in names:
                mode = ott_display.VIRTUALBOX_MODE
            dd_mode = dropdown(names, mode)
            dd_rate = dropdown(_rates(out, mode), f"{out.rate} Hz" if out.rate else None)
            dd_rate.set_hexpand(False)
            dd_mode.connect("notify::selected", lambda dd, _p, o=out, r=dd_rate: self._mode_changed(dd, o, r))
            model = self._models.get(out.name)
            name = f"{model} ({out.name})" if model else out.name
            if len(on) > 1:
                name = f"{row + 1}   {name}"
            grid.attach(row_label(name), 0, row, 1, 1)
            grid.attach(dd_mode, 1, row, 1, 1)
            grid.attach(dd_rate, 2, row, 1, 1)
            self._rows[out.name] = (dd_mode, dd_rate)
        self.widget.append(grid)
        off = [o.name for o in connected if not o.mode]
        if off:
            self.widget.append(muted(_("Switched off: {names}. Turning a display on or off, the primary display and "
                                       "arranging several displays are in Kiro TWM Tweak Tool Premium.").format(
                names=", ".join(off))))

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        self._btn_apply = Gtk.Button(label=_("Apply"))
        self._btn_apply.add_css_class("suggested-action")
        self._btn_apply.connect("clicked", self._on_apply)
        buttons.append(self._btn_apply)
        self.widget.append(buttons)
        self._status = status_label()
        self.widget.append(self._status)

    def _mode_changed(self, dd_mode, out, dd_rate):
        rates = _rates(out, selected(dd_mode))
        dd_rate.set_model(Gtk.StringList.new(rates))
        dd_rate.set_selected(0)

    def _on_apply(self, _widget):
        if self._busy:
            return
        wanted = {name: (selected(dd_mode), selected(dd_rate).removesuffix(" Hz") or None)
                  for name, (dd_mode, dd_rate) in self._rows.items()}
        self._busy = True
        self._btn_apply.set_sensitive(False)
        set_status(self._status, _("Switching…"))
        run_async(lambda: ott_display.switch(wanted), self._switched)

    def _switched(self, result):
        ok, msg, new, old = result
        (log.log_success if ok else log.log_error)(f"Displays: {msg}")
        if not ok:
            self._done(False, msg)
            return

        def answer(keep):
            if keep:
                self._done(*ott_display.save(new))
            else:
                run_async(lambda: ott_display.revert(old), lambda r: self._done(*r))

        ask_keep(self._window, _("Keep this display layout?"), answer)

    def _done(self, ok, msg):
        (log.log_success if ok else log.log_error)(f"Displays: {msg}")
        self._busy = False
        self.refresh()
        set_status(self._status, msg, error=not ok)
