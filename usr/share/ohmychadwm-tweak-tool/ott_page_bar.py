"""Bar & windows page: bar theme and font, border width, gaps, smart gaps, bar position, systray, autohide (rebuilds ohmychadwm)."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Pango  # noqa: E402

import log  # noqa: E402
import ott_chadwm  # noqa: E402
import ott_root  # noqa: E402
import ott_scan  # noqa: E402
from ott_widgets import (  # noqa: E402
    session_note,
    clear,
    dropdown,
    muted,
    page_box,
    row_label,
    run_async,
    section,
    select,
    selected,
    set_status,
    settings_grid,
    status_label,
    warning,
)
from ott_i18n import _  # noqa: E402

# (option, label, kind, minimum, maximum, tooltip)
_FIELDS = [
    ("THEME_BORDER", _("Window border"), "spin", 0, 20, _("Border width around every window, in pixels")),
    ("THEME_GAPS", _("Gaps"), "spin", 0, 60, _("Space between windows and around the screen edge, in pixels")),
    ("THEME_SMARTGAPS", _("Smart gaps"), "switch", 0, 1, _("No outer gap when only one window is open")),
    ("THEME_TOPBAR", _("Bar at the top"), "switch", 0, 1, _("Off puts the bar at the bottom of the screen")),
    ("THEME_SHOWSYSTRAY", _("System tray"), "switch", 0, 1, _("Show the tray icons (network, volume, …) in the bar")),
    ("THEME_AUTOHIDE", _("Hide the bar after"), "spin", 0, 60, _("Seconds without use before the bar hides; 0 = never")),
]


class BarPage:
    """The bar theme, and the bar font + bar & window options of the managed config.def.h block over its values.

    The bar theme and font came from the Look page, which became Premium (Erik, 2026-12-18).
    """

    def __init__(self):
        self.widget = page_box()
        self._busy = False
        self.refresh()

    def refresh(self):
        """Rebuild the page from config.def.h (the Themes page may have changed the bar theme)."""
        if self._busy:
            return
        clear(self.widget)
        self._widgets = {}
        config = ott_chadwm.read_config()
        self.widget.append(section(_("Bar & windows")))
        if (note := session_note()) is not None:
            self.widget.append(note)
        if not config:
            self.widget.append(muted(_("~/.config/ohmychadwm is not set up for this user — log into Ohmychadwm once "
                                     "first.")))
            return
        theme = ott_chadwm.active_theme(config) or ""
        self._theme_values = ott_chadwm.theme_values(theme)
        overrides = ott_chadwm.bar_options(config)
        self.widget.append(muted(
            _("Starts from what the bar theme sets; anything you change here stays when you pick another theme. "
              "Applying recompiles Ohmychadwm (asks your password once).")
        ))
        grid = settings_grid()
        self._dd_theme = dropdown(ott_chadwm.themes(), theme)
        self._dd_theme.connect("notify::selected", self._theme_changed)
        grid.attach(row_label(_("Bar theme")), 0, 0, 1, 1)
        grid.attach(self._dd_theme, 1, 0, 1, 1)
        font = ott_chadwm.bar_font(config)
        self._chk_font = Gtk.CheckButton(label=_("Own bar font"))
        self._chk_font.set_active(font is not None)
        self._chk_font.set_tooltip_text(_("Off: the bar theme's own font"))
        family, size = font or ott_chadwm.theme_font(theme) or ("JetBrainsMono Nerd Font Mono", 13)
        self._font_btn = Gtk.FontDialogButton(dialog=Gtk.FontDialog(title=_("Choose a font")))
        self._font_btn.set_font_desc(Pango.FontDescription.from_string(f"{family} {size}"))
        self._font_btn.set_hexpand(True)
        self._font_btn.set_sensitive(font is not None)
        self._chk_font.connect("toggled", lambda chk: self._font_btn.set_sensitive(chk.get_active())
                               or self._update_font_warning())
        self._font_btn.connect("notify::font-desc", lambda *_args: self._update_font_warning())
        grid.attach(self._chk_font, 0, 1, 1, 1)
        grid.attach(self._font_btn, 1, 1, 1, 1)
        self._font_warning = warning()
        grid.attach(self._font_warning, 1, 2, 1, 1)
        self._update_font_warning()
        for row, (key, label, kind, lo, hi, tip) in enumerate(_FIELDS, start=3):
            value = overrides.get(key, self._theme_values.get(key, lo))
            if kind == "spin":
                w = Gtk.SpinButton.new_with_range(lo, hi, 1)
                w.set_value(value)
            else:
                w = Gtk.Switch()
                w.set_active(bool(value))
                w.set_halign(Gtk.Align.START)
            w.set_tooltip_text(tip)
            self._widgets[key] = w
            grid.attach(row_label(label), 0, row, 1, 1)
            grid.attach(w, 1, row, 1, 1)
        self.widget.append(grid)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        buttons.set_halign(Gtk.Align.END)
        self._btn_restart = Gtk.Button(label=_("Restart Ohmychadwm now"))
        self._btn_restart.set_visible(False)
        self._btn_restart.connect("clicked", self._on_restart)
        default = Gtk.Button(label=_("Kiro default"))
        default.set_tooltip_text(_("The bar theme Kiro ships, with its own font and values"))
        default.connect("clicked", self._on_default)
        reset = Gtk.Button(label=_("Use the theme's values"))
        reset.set_tooltip_text(_("Drop the own font and every change on this page, so the bar theme decides again"))
        reset.connect("clicked", self._on_reset)
        self._btn_apply = Gtk.Button(label=_("Apply"))
        self._btn_apply.add_css_class("suggested-action")
        self._btn_apply.connect("clicked", self._on_apply)
        buttons.append(self._btn_restart)
        buttons.append(default)
        buttons.append(reset)
        buttons.append(self._btn_apply)
        self.widget.append(buttons)
        self._status = status_label()
        self.widget.append(self._status)

    def _bar_font(self):
        """Return (family, size) for the bar, or None for the theme's own font."""
        if not self._chk_font.get_active():
            return None
        desc = self._font_btn.get_font_desc() or Pango.FontDescription.from_string("Sans 11")
        return desc.get_family() or "Sans", max(1, round(desc.get_size() / Pango.SCALE))

    def _update_font_warning(self):
        font = self._bar_font()
        if font and not ott_scan.is_nerd_font(font[0]):
            self._font_warning.set_label(
                _("“{family}” is not a Nerd Font — the bar's tag icons may show as empty boxes.").format(family=font[0]))
            self._font_warning.set_visible(True)
        else:
            self._font_warning.set_visible(False)

    def _theme_changed(self, dd, _pspec):
        # values that still follow the old theme follow the new one; the ones changed here stay
        new = ott_chadwm.theme_values(selected(dd) or "")
        for key, _label, kind, lo, _hi, _tip in _FIELDS:
            if self._value(key) == self._theme_values.get(key, lo):
                value = new.get(key, lo)
                if kind == "spin":
                    self._widgets[key].set_value(value)
                else:
                    self._widgets[key].set_active(bool(value))
        self._theme_values = new

    def _value(self, key):
        w = self._widgets[key]
        return int(w.get_value()) if isinstance(w, Gtk.SpinButton) else int(w.get_active())

    def _on_reset(self, _widget):
        self._chk_font.set_active(False)
        for key, _label, kind, lo, _hi, _tip in _FIELDS:
            value = self._theme_values.get(key, lo)
            if kind == "spin":
                self._widgets[key].set_value(value)
            else:
                self._widgets[key].set_active(bool(value))
        set_status(self._status, _("The theme's values are loaded — press Apply to use them."))

    def _on_default(self, _widget):
        select(self._dd_theme, ott_chadwm.default_theme())
        self._on_reset(None)
        set_status(self._status, _("The Kiro default bar is loaded — press Apply to use it."))

    def _on_apply(self, _widget):
        if self._busy:
            return
        # only what differs from the theme goes in the block, so the theme still decides the rest
        wanted = {key: self._value(key) for key, *_rest in _FIELDS
                  if self._value(key) != self._theme_values.get(key)}
        theme, font = selected(self._dd_theme), self._bar_font()
        self._busy = True
        self._btn_apply.set_sensitive(False)
        self._btn_restart.set_visible(False)
        set_status(self._status, _("Recompiling Ohmychadwm…"))
        run_async(lambda: _rebuild(theme, font, wanted), self._applied)

    def _applied(self, result):
        ok, msg = result
        self._busy = False
        self._btn_apply.set_sensitive(True)
        (log.log_success if ok else log.log_error)(f"Bar & windows: {msg}")
        if not ok:
            set_status(self._status, msg, error=True)
            return
        if msg == "unchanged":
            set_status(self._status, _("Nothing changed."))
        elif ott_chadwm.can_restart():
            set_status(self._status, _("Applied. Restart Ohmychadwm to see it."))
            self._btn_restart.set_visible(True)
        elif ott_chadwm.in_session():
            set_status(self._status, _("Applied. Press Super+Shift+R to see it."))
        else:
            set_status(self._status, _("Applied. It shows at your next Ohmychadwm login."))

    def _on_restart(self, _widget):
        self._btn_restart.set_visible(False)
        ott_chadwm.restart()


def _rebuild(theme, font, wanted):
    """Write theme, font and options into config.def.h, compile, install with one pkexec; return (ok, message)."""
    try:
        text = ott_chadwm.read_config()
        new = ott_chadwm.set_theme(text, theme) if theme else text
        new = ott_chadwm.set_bar_font(new, *font) if font else ott_chadwm.clear_bar_font(new)
        new = ott_chadwm.set_bar_options(new, wanted)
        if new == text:
            return True, "unchanged"
        ott_chadwm.write_config(new)
    except (OSError, ValueError) as e:
        return False, f"config.def.h: {e}"
    compiled, msg = ott_chadwm.compile_wm()
    if not compiled:
        return False, msg
    try:
        ok, err = ott_root.run_root(["--install", ott_chadwm.BUILT_BINARY])
    finally:
        ott_chadwm.clean()
    if not ok:
        return False, (_("Installing the new Ohmychadwm was cancelled or failed: {error}").format(error=err) if err
                       else _("Installing the new Ohmychadwm was cancelled or failed."))
    return True, "Ohmychadwm rebuilt and installed"
