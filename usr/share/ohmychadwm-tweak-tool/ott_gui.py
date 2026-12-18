"""GTK4 GUI for ohmychadwm-tweak-tool: header row, then a sidebar with one page per setting area."""

import os
import shutil
import subprocess
import sys
import threading
import traceback

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

import log  # noqa: E402
import ott_chadwm  # noqa: E402
import ott_display  # noqa: E402
import ott_i18n  # noqa: E402
import ott_root  # noqa: E402
import ott_search  # noqa: E402
from ott_page_bar import BarPage  # noqa: E402
from ott_page_displays import DisplaysPage  # noqa: E402
from ott_page_themes import ThemesPage  # noqa: E402
from ott_page_update import UpdatePage  # noqa: E402
from ott_page_wallpaper import WallpaperPage  # noqa: E402
from ott_widgets import clear, muted, page_box, section  # noqa: E402
from ott_i18n import _  # noqa: E402

_FUNDING = [
    ("GitHub Sponsors", "https://github.com/sponsors/erikdubois", _("best value — almost all goes to the project")),
    ("Ko-fi", "https://ko-fi.com/erikdubois", _("buy a coffee — one-off tip")),
    ("Patreon", "https://www.patreon.com/kiroproject", _("membership tiers + perks")),
    (_("YouTube membership"), "https://www.youtube.com/@ErikDubois/join", _("join on YouTube")),
    ("PayPal", "https://www.paypal.me/erikdubois", _("direct one-off")),
]

# Tools a page needs: (command, what for)
_TOOLS = [
    ("xdotool", _("restart Ohmychadwm from the app")),
    ("xrandr", _("Displays")),
    ("arandr", _("edit the saved display layout by hand")),
    ("feh", _("Wallpaper")),
    ("make", _("rebuild Ohmychadwm")),
    ("checkupdates", _("Update & News")),
]


# Last resort when neither the default handler nor xdg-open opens a URL (same list as ATT's _KNOWN_BROWSERS).
_BROWSERS = ("firefox", "chromium", "brave", "librewolf", "vivaldi", "opera", "google-chrome-stable", "falkon",
             "qutebrowser", "epiphany", "thorium-browser")


def _open_url(_parent, url):
    # Not Gtk.UriLauncher: it asks the xdg-desktop-portal, which in a bare X11 WM session often has no working
    # OpenURI backend, and then nothing opens and nothing is reported (2026-12-17, Get Premium on Ko-fi on awesome).
    try:
        if Gio.AppInfo.launch_default_for_uri(url, None):
            return
    except GLib.Error as error:
        log.log_warn(f"No default browser opened {url}: {error.message}")
    threading.Thread(target=_open_url_fallback, args=(url,), daemon=True).start()


def _open_url_fallback(url):
    # xdg-open without a desktop waits for the browser it starts: still running after 5 s means it opened.
    for command in (["xdg-open", url], *([browser, url] for browser in _BROWSERS)):
        if not shutil.which(command[0]):
            continue
        try:
            process = subprocess.Popen(command, start_new_session=True, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if process.wait(timeout=5) == 0:
                return
        except subprocess.TimeoutExpired:
            return
        except OSError as error:
            log.log_warn(f"{command[0]} failed for {url}: {error}")
            continue
        log.log_warn(f"{command[0]} could not open {url}")
    log.log_error(f"No browser found to open {url}")


def _show_support_dialog(window):
    dlg = Gtk.Window(title=_("Support Kiro"), transient_for=window, modal=True)
    dlg.set_default_size(440, -1)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    for side in ("start", "end", "top", "bottom"):
        getattr(box, f"set_margin_{side}")(18)

    heading = Gtk.Label(xalign=0)
    heading.set_markup("<b>{}</b>".format(GLib.markup_escape_text(_("Support Kiro"))))
    box.append(heading)

    intro = muted(
        _("Kiro and its tools are built by one person, for the community — and kept free. "
        "If the Ohmychadwm Tweak Tool saves you time, a little support keeps the work going. "
        "Thank you for being here.")
    )
    intro.set_max_width_chars(52)
    box.append(intro)

    for name, url, note in _FUNDING:
        btn = Gtk.Button()
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        label = Gtk.Label(xalign=0)
        label.set_markup(f"<b>{GLib.markup_escape_text(name)}</b>")
        content.append(label)
        content.append(muted(note))
        btn.set_child(content)
        btn.connect("clicked", lambda _w, u=url: _open_url(dlg, u))
        box.append(btn)

    close = Gtk.Button(label=_("Close"))
    close.set_halign(Gtk.Align.END)
    close.connect("clicked", lambda _w: dlg.close())
    box.append(close)

    dlg.set_child(box)
    dlg.present()


def _language_controls():
    """Build the header-row language dropdown, its Restart now button and the saved note."""
    codes = [None, *ott_i18n.available()]
    labels = [_("System ({language})").format(language=ott_i18n.name(ott_i18n.SYSTEM))]
    labels.extend(ott_i18n.name(code) for code in codes[1:])
    dropdown = Gtk.DropDown.new_from_strings(labels)
    dropdown.set_tooltip_text(_("Language"))
    dropdown.set_valign(Gtk.Align.CENTER)
    dropdown.set_selected(codes.index(ott_i18n.chosen()))
    note = Gtk.Label(xalign=1, wrap=True, visible=False)
    note.add_css_class("muted")
    restart = Gtk.Button(label=_("Restart now"), visible=False)
    restart.set_valign(Gtk.Align.CENTER)

    def on_language_changed(_dropdown, _pspec):
        code = codes[dropdown.get_selected()]
        ott_i18n.save_choice(code)
        changed = (code or ott_i18n.SYSTEM) != (ott_i18n.ACTIVE or ott_i18n.SYSTEM)
        note.set_text(_("Saved. The app shows the new language when it starts again.") if changed else "")
        note.set_visible(changed)
        restart.set_visible(changed)

    def on_restart(_widget):
        argv = [sys.executable, os.path.abspath(sys.argv[0]), *(a for a in sys.argv[1:] if a != "--first-login")]
        ott_i18n.restore_environment()
        os.execv(sys.executable, argv)

    dropdown.connect("notify::selected", on_language_changed)
    restart.connect("clicked", on_restart)
    return dropdown, note, restart


def _header_row(window):
    header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    header.set_margin_start(12)
    header.set_margin_end(12)
    header.set_margin_top(10)
    header.set_margin_bottom(8)
    title = Gtk.Label(label=_("Ohmychadwm Tweak Tool"), xalign=0)
    title.set_name("title")
    title.set_hexpand(True)
    btn_support = Gtk.Button(label=_("♥ Support"))
    btn_support.set_tooltip_text(_("Support Kiro's development"))
    btn_support.add_css_class("support-button")
    btn_support.connect("clicked", lambda _w: _show_support_dialog(window))
    btn_quit = Gtk.Button(label=_("Quit"))
    btn_quit.connect("clicked", lambda _w: window.close())
    language_dropdown, language_note, btn_restart = _language_controls()
    header.append(title)
    header.append(language_note)
    header.append(language_dropdown)
    header.append(btn_restart)
    header.append(btn_support)
    header.append(btn_quit)
    return header


# ── Premium pages ────────────────────────────────────────────────────────────
# Eight things moved to Kiro TWM Tweak Tool Premium (Erik, 2026-12-18). This free tool shows each as a page in words
# with a real screenshot and the Ko-fi button, the way the free Kiro TWM Tweak Tool does. Pictures and words only:
# no Premium code here. With Premium installed, the launcher opens Premium instead of this app.
# The KiroTux Ohmychadwm product page (Erik, 2026-12-18): Premium on Ohmychadwm ships through that edition.
PREMIUM_URL = "https://ko-fi.com/s/cdd60dc23c"
PREMIUM_PICTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "previews", "premium")


def _premium_picture(window, name):
    """Return the screenshot of Premium's page name (a click opens the Ko-fi page), or None when there is none."""
    path = os.path.join(PREMIUM_PICTURES, f"{name}.png")
    if not os.path.isfile(path):
        return None
    texture = Gdk.Texture.new_from_filename(path)
    picture = Gtk.Picture.new_for_paintable(texture)
    # 1:1, never stretched: GTK scales a picture up to the room it gets, which blurs the text in it
    picture.set_content_fit(Gtk.ContentFit.SCALE_DOWN)
    picture.set_can_shrink(False)
    picture.set_size_request(texture.get_width(), texture.get_height())
    # people click the buttons in the picture: the whole picture is a link to Ko-fi, and says so
    badge = Gtk.Label(label=_("Premium"), halign=Gtk.Align.END, valign=Gtk.Align.START, margin_top=8, margin_end=8)
    badge.add_css_class("premium-badge")
    overlay = Gtk.Overlay(child=picture)
    overlay.add_overlay(badge)
    overlay.set_cursor_from_name("pointer")
    overlay.set_tooltip_text(_("A picture of Kiro TWM Tweak Tool Premium. Click to get it on Ko-fi."))
    click = Gtk.GestureClick()
    click.connect("released", lambda *_args: _open_url(window, PREMIUM_URL))
    overlay.add_controller(click)
    frame = Gtk.Frame(child=overlay, halign=Gtk.Align.START, valign=Gtk.Align.START, hexpand=False, vexpand=False)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    caption = Gtk.Label(label=_("This page in Kiro TWM Tweak Tool Premium:"), xalign=0)
    caption.add_css_class("dim-label")
    box.append(caption)
    box.append(frame)
    return box


class PremiumFeaturePage:
    """A Premium page described in words, greyed out, with the Ko-fi button. Nothing here reads or writes settings."""

    def __init__(self, window, title, subtitle, points, picture=None):
        self.widget = page_box()
        self.widget.append(section(title))
        self.widget.append(muted(subtitle))
        items = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, sensitive=False)
        for point in points:
            items.append(Gtk.Label(label="•  " + point, xalign=0, wrap=True, max_width_chars=90))
        self.widget.append(items)
        shot = _premium_picture(window, picture) if picture else None
        if shot:
            self.widget.append(shot)
        note = Gtk.Label(xalign=0, wrap=True, max_width_chars=90)
        note.set_markup("<b>" + GLib.markup_escape_text(_("This page works in Kiro TWM Tweak Tool Premium.")) + "</b> "
                        + GLib.markup_escape_text(_("This free tool only shows what it adds.")))
        self.widget.append(note)
        get = Gtk.Button(label=_("Get Premium on Ko-fi"), halign=Gtk.Align.START)
        get.add_css_class("support-button")
        get.connect("clicked", lambda _widget: _open_url(window, PREMIUM_URL))
        self.widget.append(get)


def _premium_feature_pages(window):
    """Return [(name, title, page)] of the Premium pages this free tool only describes, in Premium's order."""
    return [
        ("looks", _("Desktop looks"), PremiumFeaturePage(window, _("Desktop looks"),
                                                         _("A whole desktop look in one click."), [
            _("More than 200 ready-made looks: the theme of your apps, window colours, icons, cursor, wallpaper, "
              "terminal colours, all at once; on Ohmychadwm the bar and the window borders too."),
            _("Looks for every season and holiday."),
            _("Save your own look, export it to a file and import it on another computer; back to your previous "
              "look with one click."),
        ], picture="themes")),
        ("seasons", _("Seasons"), PremiumFeaturePage(window, _("Seasons"), _("A look for every season and holiday."), [
            _("Winter, Valentine, Carnival, Easter, spring, summer, autumn, Halloween and Christmas each bring new "
              "ready-made looks, each with its own painting."),
            _("One click sets the whole look, the login screen too; save a look you like to keep it after the "
              "season."),
        ], picture="seasons")),
        ("look", _("App theme"), PremiumFeaturePage(window, _("App theme"),
                                                    _("Theme, icons, cursor and font for every app."), [
            _("Pick the theme, icons, cursor and font of every app, light or dark, with previews."),
            _("The same theme for the whole computer and the cursor on the login screen too."),
        ], picture="look")),
        ("displays-more", _("More display settings"), PremiumFeaturePage(
            window, _("More display settings"), _("Several screens, arranged the way they stand on your desk."), [
                _("Turn a screen on or off and pick the primary one."),
                _("Drag the screens into their places; Identify shows each screen's number on it."),
            ], picture="display")),
        ("mouse", _("Mouse & touchpad"), PremiumFeaturePage(window, _("Mouse & touchpad"),
                                                            _("Pointer speed, tap to click and scrolling."), [
            _("Pointer speed, natural scrolling and left-handed buttons for the mouse."),
            _("Tap to click, natural scrolling and off while typing for the touchpad."),
            _("Used at once and kept for every login."),
        ], picture="input")),
        ("keyboard", _("Keyboard"), PremiumFeaturePage(window, _("Keyboard"), _("One or two keyboard layouts."), [
            _("Pick the layout you type with, and a second one to switch to with Alt+Shift."),
            _("Saved for the whole computer, the login screen too."),
        ], picture="keyboard")),
        ("startup", _("Startup apps"), PremiumFeaturePage(window, _("Startup apps"),
                                                          _("The programs that start when you log in."), [
            _("Switch each program your window manager starts at login on or off, by its plain name."),
            _("Add your own program, and remove it again."),
        ], picture="startup")),
        ("apps", _("Default apps"), PremiumFeaturePage(window, _("Default apps"),
                                                       _("Your terminal, file manager and browser."), [
            _("Pick the terminal and file manager that Super+Enter and Super+Shift+Enter open."),
            _("Pick the app for links, folders, text, pictures, video, music, PDF and mail."),
        ], picture="apps")),
        ("placement", _("App placement"), PremiumFeaturePage(window, _("App placement"),
                                                             _("Every app on its own workspace."), [
            _("Pick an app and the workspace and screen it opens on, tiled, floating or centred."),
            _("Go to it when it opens, and start it at login too."),
        ], picture="placement")),
        ("keys", _("Keys"), PremiumFeaturePage(window, _("Keys"), _("Every key of your window manager."), [
            _("All keys of your window manager in one list, grouped and searchable."),
        ], picture="keys")),
    ]


def _status_grid(rows):
    grid = Gtk.Grid(column_spacing=18, row_spacing=8)
    for i, (key, value, ok) in enumerate(rows):
        k = Gtk.Label(label=key, xalign=0)
        k.add_css_class("muted")
        v = Gtk.Label(label=value, xalign=0, selectable=True)
        # Not focusable: GTK would focus the first selectable label and open with its text highlighted.
        v.set_focusable(False)
        v.set_wrap(True)
        if ok is False:
            v.add_css_class("warn")
        grid.attach(k, 0, i, 1, 1)
        grid.attach(v, 1, i, 1, 1)
    return grid


class StatusPage:
    """What the app found: the ohmychadwm setup, the built bar, and the tools each page needs."""

    def __init__(self):
        self.widget = page_box()
        self.refresh()

    def refresh(self):
        """Re-check everything."""
        clear(self.widget)
        config = ott_chadwm.read_config()
        installed = os.path.isfile(ott_root.INSTALL_PATH)
        self.widget.append(section(_("Your desktop")))
        self.widget.append(_status_grid([
            (_("Session"), "Ohmychadwm" if ott_chadwm.in_session()
             else _("not an Ohmychadwm session — changes show there"), ott_chadwm.in_session()),
            (_("Config"), ott_chadwm.CONFIG if config else _("missing — log into Ohmychadwm once first"), bool(config)),
            (_("Bar theme"), ott_chadwm.active_theme(config) or _("none"), True),
            (_("Your own bar build"), ott_root.INSTALL_PATH if installed
             else _("none yet — the packaged Ohmychadwm runs"), True),
            (_("Display layout"), ott_display.layout_path(), True),
            (_("Virtual machine"), "VirtualBox" if ott_display.is_virtualbox() else _("no"), True),
        ]))
        self.widget.append(section(_("Tools")))
        self.widget.append(_status_grid([
            (cmd, (_("found — {why}") if shutil.which(cmd) else _("missing — {why}")).format(why=why),
             shutil.which(cmd) is not None)
            for cmd, why in _TOOLS
        ]))

class _BrokenPage:
    """Stand-in for a section that failed to build, so the rest of the app still opens."""

    def __init__(self, title, error):
        self.widget = page_box()
        self.widget.append(section(title))
        self.widget.append(muted(_("This section could not load: {error}").format(error=error)))

    def refresh(self):
        """Nothing to refresh."""


def _safe(title, make):
    try:
        return make()
    except Exception as e:  # one broken section must never stop the whole window
        log.log_error(f"{title}: {e}\n{traceback.format_exc()}")
        return _BrokenPage(title, e)


# Page to open first (--page NAME on the command line), e.g. "wallpaper".
START_PAGE = None


def build(window):
    """Fill the main window."""
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    root.append(_header_row(window))
    root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

    # the working pages first, then every Premium page greyed out in Premium's order (Erik, 2026-12-17)
    sections = [
        ("themes", _("Themes"), _safe("Themes", ThemesPage)),
        ("bar", _("Bar & windows"), _safe("Bar & windows", BarPage)),
        ("wallpaper", _("Wallpaper"), _safe("Wallpaper", lambda: WallpaperPage(window))),
        ("displays", _("Displays"), _safe("Displays", lambda: DisplaysPage(window))),
        ("update", _("Update & News"), _safe("Update & News", UpdatePage)),
        ("status", _("Status"), _safe("Status", StatusPage)),
        *_premium_feature_pages(window),
    ]
    pages = {}
    stack = Gtk.Stack()
    stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
    stack.set_hexpand(True)
    for name, title, page in sections:
        pages[name] = page
        if getattr(page, "own_scroll", False):
            child = page.widget  # a page that keeps its footer outside its own scroller
        else:
            child = Gtk.ScrolledWindow()
            child.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            child.set_child(page.widget)
        stack.add_titled(child, name, title)
    if START_PAGE and stack.get_child_by_name(START_PAGE.lower()):
        stack.set_visible_child_name(START_PAGE.lower())

    def on_switch(st, _pspec):
        # the other pages read files the Themes page changes (bar theme), so re-read on every visit; Wallpaper and
        # Update & News are slow (pictures, the mirrors) and reload by their own buttons
        page = pages.get(st.get_visible_child_name())
        if page is not None and hasattr(page, "refresh") and st.get_visible_child_name() not in ("wallpaper", "update"):
            page.refresh()

    stack.connect("notify::visible-child-name", on_switch)
    sidebar = Gtk.StackSidebar(stack=stack)
    sidebar.set_vexpand(True)
    search = ott_search.SearchBox(stack, [(name, title, page.widget) for name, title, page in sections])
    window.ott_search = search  # the tests type into it
    # the app restarts itself on the page shown when the GTK theme changes, once no page is busy
    window.ott_pages, window.ott_stack = pages, stack
    # Ctrl+F jumps to the search
    keys = Gtk.ShortcutController(scope=Gtk.ShortcutScope.GLOBAL)
    keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("<Control>f"),
                                   action=Gtk.CallbackAction.new(lambda *_args: search.entry.grab_focus() or True)))
    window.add_controller(keys)
    left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    left.set_size_request(190, -1)
    left.append(search.widget)
    left.append(sidebar)
    body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    body.set_vexpand(True)
    body.append(left)
    body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
    body.append(stack)
    root.append(body)
    window.set_child(root)
