"""Themes: eighteen whole looks (wallpaper, login wallpaper, bar, border, GTK, icons, cursor) from Kiro ISO packages.

Toolkit-free. Every name below comes from a package on the Kiro ISO (kiro-iso archiso/packages.x86_64):
kiro-atelier-wallpapers and kiro-system-files (pictures), ohmychadwm (bar themes; each sets SchemeSelbr, the focused
window border colour), arc-gtk-theme, kiro-arc-dawn, celestial-dawn, adw-gtk-theme, surfn-kiro-icons-git,
neo-candy-icons-git (its or-/al- sets are hidden layers, not choices), bibata-cursor-theme, capitaine-cursors and
vimix-cursors. Icons, cursor and GTK theme fall back along their list. Only a missing bar theme makes a look
unusable; any other missing part (plain Arch) keeps what the user has now.
"""

import glob
import os
import re
from dataclasses import dataclass, field

import ott_chadwm
import ott_scan
from ott_i18n import _

KA_DIR = "/usr/share/backgrounds/kiro-atelier"
KIRO_WALLPAPER = "/usr/share/backgrounds/kiro/kiro-wallpaper.jpg"
# the app's own copy, for systems without kiro-system-files (pure Arch); under backgrounds so SDDM can read it
KIRO_WALLPAPER_COPY = "/usr/share/backgrounds/ohmychadwm-tweak-tool/kiro-wallpaper.jpg"
WALLPAPER_PACKAGE = "kiro-atelier-wallpapers"
# theme name -> the package a plain Arch user installs it with (extra or nemesis_repo); Bibata has none, see cursors()
PACKAGES = {
    "Arc": "arc-gtk-theme", "Arc-Dark": "arc-gtk-theme", "Arc-Lighter": "arc-gtk-theme",
    "Arc-Dawn-Dark": "kiro-arc-dawn",
    "Celestial-Dawn-Dark": "celestial-dawn", "Celestial-Dawn-Light": "celestial-dawn",
    "adw-gtk3": "adw-gtk-theme", "adw-gtk3-dark": "adw-gtk-theme",
    "Surfn-Kiro": "surfn-kiro-icons-git", "neo-candy-icons": "neo-candy-icons-git",
    "capitaine-cursors": "capitaine-cursors", "capitaine-cursors-light": "capitaine-cursors",
    "Vimix-cursors": "vimix-cursors", "Vimix-white-cursors": "vimix-cursors",
}
_COLOR_RE = re.compile(r'^\s*static\s+const\s+char\s+SchemeSelbr\[\]\s*=\s*"(#[0-9A-Fa-f]{6})"')

# picture: KIRO_WALLPAPER, or the subject of a Kiro Atelier painting (any style or version of it matches). The KA file
# names often don't describe the painting (the "shark" is people in a cave): write desc from looking at the picture.
# bar None = the bar theme Kiro ships; border None = the bar theme's own width; top = the bar at the top (else bottom);
# hide = seconds before the bar hides itself (0 = never), left out = what the bar theme sets.
# Each bar theme differs clearly from the others here: everforest = gruvchad, celestial = dracul and the five planet
# themes are near copies, so only one of each group is used.
BUILTIN = [
    {"key": "kiro", "name": _("Kiro"), "desc": _("The look Kiro ships with."),
     "picture": KIRO_WALLPAPER, "bar": None, "border": None, "top": True, "dark": True,
     "gtk": ["Arc-Dawn-Dark"], "icons": ["Surfn-Kiro"], "cursor": ["Bibata-Modern-Ice"]},
    {"key": "nord-frost", "name": _("Nord Frost"), "desc": _("A frozen lake in art deco, cool blue, thin borders."),
     "picture": "frozen-lake-with-a-mountain-in-the-background", "bar": "nord-frost", "border": 1, "top": False,
     "dark": True, "gtk": ["Arc-Dark", "Arc-Dawn-Dark"], "icons": ["Surfn-Kiro"], "cursor": ["Bibata-Modern-Ice"]},
    {"key": "dracula", "name": _("Dracula Night"),
     "desc": _("A glowing figure under two moons, purple and candy icons."),
     "picture": "circle-with-bats-flying-around-it-in-the-dark", "bar": "dracula", "border": 2, "top": True,
     "dark": True, "gtk": ["Arc-Dawn-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Bibata-Modern-Classic"]},
    {"key": "tokyo", "name": _("Tokyo Night"), "desc": _("A starry city in layered paper, deep blue."),
     "picture": "starry-night-over-a-city-skyline", "bar": "tokyonight", "border": 2, "top": False, "dark": True,
     "gtk": ["Arc-Dawn-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Vimix-cursors", "Bibata-Modern-Classic"]},
    {"key": "paper-day", "name": _("Paper Day"), "desc": _("A sunset in layered paper, light and calm."),
     "picture": "rock-in-the-middle-of-the-ocean-at-sunset", "bar": "nord-snowstorm", "border": 1, "top": True,
     "dark": False, "gtk": ["Arc-Lighter", "Arc"], "icons": ["Surfn-Kiro"], "cursor": ["Bibata-Modern-Classic"]},
    {"key": "everforest", "name": _("Everforest"), "desc": _("An origami forest, soft green and wide borders."),
     "picture": "forest-with-trees-in-the-foreground", "bar": "everforest", "border": 3, "top": False, "dark": True,
     "gtk": ["adw-gtk3-dark", "Arc-Dawn-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Bibata-Original-Amber", "Bibata-Modern-Amber"]},
    {"key": "desert", "name": _("Desert Dusk"), "desc": _("A car in a monsoon desert, deep brown with red borders."),
     "picture": "white-sports-car-parked-in-the-middle-of-a-desert", "bar": "meditation", "border": 2, "top": True,
     "dark": True, "gtk": ["Celestial-Dawn-Dark", "Arc-Dawn-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Bibata-Modern-Amber"]},
    {"key": "rose-pine", "name": _("Rosé Pine"), "desc": _("A pink bird in a dreamscape, light rose tones."),
     "picture": "pink-and-purple-bird-flying-through-the-air", "bar": "rosepine", "border": 2, "top": False,
     "dark": False, "gtk": ["Celestial-Dawn-Light", "Arc-Lighter"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Vimix-cursors", "Bibata-Modern-Classic"]},
    {"key": "rose-quill", "name": _("Rose Quill"),
     "desc": _("Rose and lavender paper swirls with the rose borders."),
     "picture": "space-scene-with-planets-and-stars-in-the-background", "bar": "rosepine", "border": 2, "top": True,
     "hide": 3, "dark": True, "gtk": ["Celestial-Dawn-Dark", "Arc-Dawn-Dark"],
     "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Vimix-white-cursors", "Bibata-Modern-Ice"]},
    {"key": "snow-leopard", "name": _("Snow Leopard"),
     "desc": _("A snow leopard in gold and teal art deco, with blue borders."),
     "picture": "snow-leopard-with-red-eyes-in-the-snow", "bar": "solarized", "border": 2, "top": False,
     "dark": True, "gtk": ["adw-gtk3-dark", "Arc-Dawn-Dark"], "icons": ["Surfn-Kiro"],
     "cursor": ["Bibata-Original-Ice", "Bibata-Modern-Ice"]},
    {"key": "catppuccin", "name": _("Catppuccin Space"), "desc": _("A paper-quilled solar system, pastel on dark."),
     "picture": "solar-system-with-planets-and-stars", "bar": "catppuccin", "border": 2, "top": True, "dark": True,
     "gtk": ["Arc-Dawn-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["capitaine-cursors-light", "Bibata-Modern-Ice"]},
    {"key": "celestial", "name": _("Celestial Ocean"),
     "desc": _("Psychedelic sea swirls, deep sea blue and teal borders."),
     "picture": "humpback-whale-and-a-fish-swimming-in-the-ocean", "bar": "faraway", "border": 4, "top": False,
     "dark": True, "gtk": ["Celestial-Dawn-Dark", "Arc-Dawn-Dark"], "icons": ["Surfn-Kiro"],
     "cursor": ["Bibata-Original-Ice"]},
    {"key": "bright-moon", "name": _("Bright Moon"),
     "desc": _("A pale moon over a dream valley, light, with a warm orange bar."),
     "picture": "snowy-landscape-with-trees-in-the-background", "bar": "bright", "border": 2, "top": True,
     "dark": False, "gtk": ["adw-gtk3", "Arc-Lighter"], "icons": ["Surfn-Kiro"],
     "cursor": ["capitaine-cursors", "Bibata-Modern-Classic"]},
    {"key": "monokai", "name": _("Monokai House"),
     "desc": _("A house in a dream pyramid under the moon, lime green borders."),
     "picture": "tall-tree-in-the-middle-of-a-forest", "bar": "monokai", "border": 2, "top": False, "dark": True,
     "gtk": ["adw-gtk3-dark", "Arc-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Bibata-Original-Classic", "Bibata-Modern-Classic"]},
    {"key": "summit-dawn", "name": _("Summit Dawn"), "desc": _("A paper-cut tree at dawn, purple bar, red borders."),
     "picture": "long-empty-road-with-a-planet-in-the-background", "bar": "summit", "border": 3, "top": False,
     "dark": True, "gtk": ["Arc-Dawn-Dark"], "icons": ["Surfn-Kiro"],
     "cursor": ["Vimix-white-cursors", "Bibata-Modern-Ice"]},
    {"key": "dragon", "name": _("Dragon Fire"),
     "desc": _("A ball of fire on the sea, orange on plum, very wide borders."),
     "picture": "ball-of-fire-in-the-middle-of-the-ocean", "bar": "dragon", "border": 5, "top": True, "dark": True,
     "gtk": ["Celestial-Dawn-Dark", "Arc-Dawn-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Bibata-Original-Amber", "Bibata-Modern-Amber"]},
    {"key": "neptune", "name": _("Neptune Deep"),
     "desc": _("Wanderers in a blue shadow box, navy with yellow borders."),
     "picture": "shark-swimming-in-the-ocean-at-night", "bar": "neptune", "border": 2, "top": False, "dark": True,
     "gtk": ["Arc-Dark", "Arc-Dawn-Dark"], "icons": ["Surfn-Kiro"], "cursor": ["Bibata-Modern-Amber"]},
    {"key": "venom", "name": _("Venom"), "desc": _("Red and black origami shards, blood-red borders."),
     "picture": "demonic-creature-in-a-red-and-black-background", "bar": "venom", "border": 3, "top": True,
     "dark": True, "gtk": ["Arc-Dark", "Arc-Dawn-Dark"], "icons": ["neo-candy-icons", "Surfn-Kiro"],
     "cursor": ["Bibata-Original-Classic", "Bibata-Modern-Classic"]},
]


@dataclass
class Resolved:
    """A look with the names this computer really has."""

    look: dict
    picture: str | None
    bar: str | None
    gtk: str | None
    icons: str | None
    cursor: str | None
    border_color: str | None
    missing: list = field(default_factory=list)

    @property
    def usable(self):
        """Return True when the bar theme is there; any other missing part keeps what the user has now."""
        return self.bar is not None


def hides(look):
    """Return the seconds before the bar of look hides itself (0 = never): the look's own, else the bar theme's."""
    if look.get("hide") is not None:
        return look["hide"]
    return ott_chadwm.theme_values(look["bar"] or ott_chadwm.default_theme()).get("THEME_AUTOHIDE", 0)


def picture(look):
    """Return the installed picture file of look, or None."""
    pic = look["picture"]
    if pic.startswith("/"):
        candidates = (pic, KIRO_WALLPAPER_COPY) if pic == KIRO_WALLPAPER else (pic,)
        return next((p for p in candidates if os.path.isfile(p)), None)
    hits = sorted(glob.glob(os.path.join(KA_DIR, f"kiro-atelier-{pic}-*.jpg")))
    return hits[0] if hits else None


def border_color(bar):
    """Return SchemeSelbr (focused window border) of bar theme bar ('#rrggbb'), or None."""
    try:
        with open(os.path.join(ott_chadwm.CHADWM_DIR, "themes", f"{bar}.h"), encoding="utf-8") as f:
            for line in f:
                m = _COLOR_RE.match(line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None


def _first(names, installed):
    return next((n for n in names if n in installed), None)


def cursors(look):
    """Return the cursors of look in order of preference, ending with a capitaine fallback from Arch's extra repo."""
    # Bibata is in neither extra nor nemesis_repo: on plain Arch a look falls back to capitaine (light for white ones)
    light = any(word in name for name in look["cursor"] for word in ("Ice", "white", "light"))
    fallback = "capitaine-cursors-light" if light else "capitaine-cursors"
    return look["cursor"] + ([fallback] if fallback not in look["cursor"] else [])


def missing_packages(looks):
    """Return {group: sorted packages} that would make every look in looks usable; groups without any are left out."""
    groups = {"wallpapers": set(), "themes": set(), "cursors": set()}
    for r in looks:
        if r.picture is None and not r.look["picture"].startswith("/"):
            groups["wallpapers"].add(WALLPAPER_PACKAGE)
        for value, names, group in ((r.gtk, r.look["gtk"], "themes"), (r.icons, r.look["icons"], "themes"),
                                    (r.cursor, cursors(r.look), "cursors")):
            if value is None:
                package = next((PACKAGES[n] for n in names if n in PACKAGES), None)
                if package:
                    groups[group].add(package)
    return {group: sorted(packages) for group, packages in groups.items() if packages}


def resolve_all():
    """Return a Resolved for every look in BUILTIN (scans the installed themes once)."""
    gtk, icons, cursor_names = set(ott_scan.gtk_themes()), set(ott_scan.icon_themes()), set(ott_scan.cursor_themes())
    bars = set(ott_chadwm.themes())
    out = []
    for look in BUILTIN:
        pic = picture(look)
        bar = look["bar"] or ott_chadwm.default_theme()
        r = Resolved(look, pic, bar if bar in bars else None, _first(look["gtk"], gtk), _first(look["icons"], icons),
                     _first(cursors(look), cursor_names), border_color(bar))
        if pic is None:
            r.missing.append(_("the wallpaper ({package})").format(package=WALLPAPER_PACKAGE))
        if r.bar is None:
            r.missing.append(_("the bar theme {name}").format(name=bar))
        for value, what in ((r.gtk, _("a GTK theme")), (r.icons, _("an icon theme")), (r.cursor, _("a cursor"))):
            if value is None:
                r.missing.append(what)
        out.append(r)
    return out
