# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository.

## Project Overview

Ohmychadwm Tweak Tool is a GTK4 Python settings app for the **ohmychadwm** X11 desktop: a header row (title,
♥ Support, Quit) and a `Gtk.StackSidebar` with one page per area, the same layout as the KIROTUX premium apps. It is
**free** and ships in `nemesis_repo` (Kiro and Kiro-next get it through `ohmychadwm`'s depends).

It **replaces `ohmychadwm-appearance` (OMA)**. OMA's single page became the Look page (Premium since 2026-12-18). The PKGBUILD carries
`provides/conflicts/replaces=('ohmychadwm-appearance')`, so `pacman -Syu` offers the swap and `ohmychadwm`'s old
dependency stays satisfied. Keep all three.

**Free vs Premium (Erik, 2026-12-18).** Eight things moved to the private Kiro TWM Tweak Tool Premium: Look (app
theme), App placement, Mouse & touchpad, Keyboard, Startup apps, Default apps, Keys and the Displays arranging
(canvas, on/off, primary, Identify). Their code lives **only** in Premium now (as `oc_*` copies); **never put any of
it back here** (no premium code in public repos). This app keeps Themes, Bar & windows (now also the bar theme and
bar font, which came from Look), Wallpaper, Displays (mode and rate), Update & News and Status, and shows the Premium
pages greyed: `PremiumFeaturePage` (words + `previews/premium/<id>.png` + Ko-fi button, copied from the free Kiro TWM
Tweak Tool), working pages first, then Premium's order. A new Premium page for Ohmychadwm gets its greyed page here.
**Handover:** with `kiro-twm-tweak-tool-premium` on PATH the entry point execs it (every argument passed on,
`--first-login` too); `--free` (kept in `OTT_FREE`) opens this app anyway. Premium copies this app's six free pages
(`oc_page_themes` etc.): a change to one of them here is copied into Premium by hand (see Premium's CLAUDE.md).

- **Language**: Python 3, GTK4 + PyGObject.
- **Entry point**: `usr/share/ohmychadwm-tweak-tool/ohmychadwm-tweak-tool.py` (`--debug`, `--page NAME`,
  `--first-login`: ohmychadwm's `run.sh` runs it every login; opens on Displays only while prefs.json lacks
  `first_login_shown`. Every self-restart (`execv`) must drop `--first-login` from argv, or the window closes.)
- **Launchers**: `usr/bin/ohmychadwm-tweak-tool` + relative symlinks `ott` and `oma`. `usr/bin/ott-session` is a shim: run.sh's
  `ott-session --login` line (written by App placement) runs Premium's login helper when Premium is installed, else
  nothing. **`oma` must stay**: existing
  users keep their own sxhkdrc (skel is copied once), and theirs runs `oma` on Ctrl+Alt+X. Today's skel binds
  **Ctrl+Alt+H** to `ohmychadwm-tweak-tool` (the same key as the other Kiro TWMs); say Ctrl+Alt+H in any text.
- **Handover only to a Premium with Ohmychadwm pages** (`PREMIUM_OHMYCHADWM`, Premium's `oc_gui.py`): Premium
  26.12-45 and older ignored `--first-login` and stayed running without a window at every login (riker, 2026-12-18).
- **Runs as the normal user.** All root work goes through ONE helper, `ott_root.py` (`run_root()` calls it via
  `pkexec`): `GTK_THEME` in `/etc/environment`, the system/SDDM cursor, the SDDM wallpaper and installing
  the rebuilt binary. One prompt per Apply/Save. Never add other root escalation.
- **Design study** (offline, in Kiro-HQ): `STUDIES/OHMYCHADWM-APPEARANCE-STUDY.md` (the Look page's reasons).

## Architecture

```
usr/share/ohmychadwm-tweak-tool/
├── ohmychadwm-tweak-tool.py  # Gtk.Application + window, CSS, follows color-scheme, prefs window size
├── ott_gui.py                # header row, support dialog, StackSidebar, Status page, _BrokenPage/_safe, PremiumFeaturePage
├── ott_widgets.py            # section / muted / warning / dropdown / settings_grid / status / run_async / ask_keep
├── ott_page_themes.py        # Themes: 18 tiles (FlowBox, Apply + spinner each), one click = ott_apply.apply_look + feh + restart
├── ott_page_bar.py           # Bar & windows: bar theme, own bar font, THEME_BORDER/GAPS/SMARTGAPS/TOPBAR/SHOWSYSTRAY/AUTOHIDE → rebuild
├── ott_page_wallpaper.py     # Wallpaper (KHP layout): sources, thumbnails, preview, Variety prev/next, feh
├── ott_page_displays.py      # Displays: mode/rate per screen that is on, 15 s keep/revert, save
├── ott_page_update.py        # Update & News: checkupdates, Update now in a terminal, restart after a new kernel, Kiro News
├── ott_themes.py             # the 18 looks (ISO packages only) + resolve_all(): installed names, missing parts
├── ott_apply.py              # apply_look(): user files, bar rebuild, ONE pkexec (used by Themes)
├── ott_targets.py            # GTK targets of a look: read_all / current / apply  (toolkit-free, from OMA)
├── ott_chadwm.py             # config.def.h: theme include, managed block (font + options), rebuild, restart
├── ott_scan.py ott_env.py ott_system.py   # from OMA: theme scan, GTK_THEME line, system/SDDM cursor
├── ott_display.py            # xrandr parse / plan (mode changes) / arandr script / switch / revert / save / heal
├── ott_wallpaper.py          # sources, list_images, ~/.fehbg, feh, variety
├── ott_search.py             # search above the sidebar (Ctrl+F): page texts + English synonyms (from khp_search)
├── ott_update.py             # checkupdates, kernel-restart check, /usr/share/kiro-news/feed.json, open a terminal
├── ott_root.py               # the pkexec helper: --gtk-theme / --release-gtk-theme / --system-cursor / --sddm-background / --install
├── ott_config.py             # prefs (~/.config/ohmychadwm-tweak-tool/prefs.json; falls back to OMA's)
├── log.py
└── ott.css
```

Module prefix `ott_` = **o**hmychadwm **t**weak **t**ool. Pages expose `.widget` and usually `refresh()`; the
sidebar calls `refresh()` on every visit (not Wallpaper or Update & News), because Themes changes what Bar & windows shows.
A page with `own_scroll = True` is not wrapped in a ScrolledWindow.

## Write targets

| Target | Page | Fields |
|---|---|---|
| `/etc/environment` `GTK_THEME` (root) | Themes | theme. **Beats every file below** for GTK 3 and 4; shows after re-login |
| `/usr/share/icons/default/index.theme` + SDDM conf (root, optional) | Themes | `Inherits=` cursor; SDDM `[Theme] CursorTheme`/`CursorSize` in the conf that already sets it. SDDM ignores icons/default once CursorTheme is set, so write BOTH |
| `/usr/share/sddm/themes/edu-simplicity/theme.conf.user` (root, optional) | Themes | `[General] background=` an image under `/usr/share/backgrounds` only (the `sddm` user must read it). Only themes in `ott_system.BACKGROUND_THEMES` read it (kiro-sddm-simplicity 2026.11.20+ reads `config.background`); no package owns the file |
| `~/.config/gtk-3.0/settings.ini`, `gtk-4.0/settings.ini`, `~/.gtkrc-2.0` | Themes | theme, icons, cursor, size, font (+ prefer-dark in gtk-4.0). **Thunar reads gtk-3.0**: xfsettingsd is NOT running |
| gsettings `org.gnome.desktop.interface`, xfconf `xsettings` | Themes | theme, icons, cursor, size, font, color-scheme |
| `~/.icons/default/index.theme`, `~/.Xresources` | Themes | cursor (`xrdb -merge` + `xsetroot -cursor_name left_ptr`) |
| `~/.config/ohmychadwm/chadwm/config.def.h` | Themes, Bar | theme include; one managed block with font and bar & window options |
| `~/.fehbg` | Wallpaper | written by feh itself |
| `~/.screenlayout/<user>.sh` | Displays | arandr format, written only after **Keep** |

`current()` (ott_targets) takes an active `GTK_THEME` first for the theme, then GTK 3 (what Thunar shows), then gsettings,
then the Kiro default from `/etc/skel`. The cursor size is the exception: GTK 3 `0` means "X default", so
`Xcursor.size` wins.

## Gotchas — do not revert

- **Display name is capitalised: "Ohmychadwm".** Every user-visible string says "Ohmychadwm". Paths, the binary,
  the package name, the app id and `--` CLI help stay lowercase `ohmychadwm`.
- **Migration from OMA** (existing users never get skel changes):
  - `ott_chadwm` reads and strips the old `ohmychadwm-appearance managed` markers as well as its own, and writes only
    the new ones. Never drop `_OLD_MARKERS`, or the first Apply leaves a second block behind.
  - The backup suffix stays **`.oma-bak`** in every module: a new suffix would back up an already-edited file as if
    it were the original.
  - `ott_config` reads `~/.config/ohmychadwm-appearance/prefs.json` until it has written its own.
  - `usr/bin/oma` stays (see Launchers).
- **`GTK_THEME` is Kiro's real theme switch.** The ISO ships `GTK_THEME=Arc-Dawn-Dark` in `/etc/environment`, and
  ATT's themes page toggles that exact line. Themes rewrites it only while it is active; releasing it comments it out
  (`#GTK_THEME=…`, kept so it can be re-enabled, and ATT still recognises it; the switch is on Premium's App theme). `ott_env.force` keeps the line's
  quoting style and rejects unsafe names. Never drop the line, and never set the theme only in `settings.ini` while
  the line is active, because nothing would change.
- `/usr/share/icons/default/index.theme` belongs to `default-cursors` but is a pacman **backup** file: edits survive
  upgrades (as `.pacnew`). Don't "protect" it some other way.
- **Reset covers its whole page.** Bar & windows' **Kiro default**: the bar theme from the skel `config.def.h`, the
  own bar font off and every option override removed; **Use the theme's values** keeps the theme and removes the font
  and option overrides. Keep both complete when adding a setting.
- **xfconf: always use `xfconf-query`, never edit `xsettings.xml`.** xfconfd caches the channel and overwrites hand
  edits.
- **One managed block after the last theme include** holds the bar font and the bar & window options. Every
  `themes/*.h` defines its own `THEME_*` values (all 45 define the six options), so the `#ifndef` fallbacks in
  config.def.h never fire. The block `#undef`s first (no redefinition warnings) and is regenerated whole; Bar &
  windows writes font and options together, Themes keeps the font. Bar & windows writes only values that differ from the
  active theme, so the theme still decides the rest.
- **Rebuild must `make clean` first.** The Makefile only copies config.def.h → config.h when config.h is missing.
- **Restart = `xdotool key super+shift+r`.** dwm's `restart()` exits 0 and the `run.sh` loop relaunches it. Don't
  kill the process: a non-zero exit after 5 s counts as a logout.
- Edit the **user** copies under `~/.config/ohmychadwm`, never `/etc/skel`.
- All file writes are line-based (keys, comments and lines the app doesn't own survive) with a one-time
  `<file>.oma-bak` backup. Don't switch to configparser for writing, which drops comments.
- **Backups of files in a `*.d` folder go to `/var/lib/ohmychadwm-tweak-tool/<full path>.oma-bak`** (`ott_root._backup_path`).
  SDDM reads every file in `sddm.conf.d` whatever its extension, so `kde_settings.conf.oma-bak` sorted last and its old
  `[Autologin] Session=` beat ATT's change (riker, 2026-11-28). The package's `readme.install` moves old ones there. Never
  put a backup back inside a `.d` folder.
- **Displays**: changes run now, and only **Keep** (15 s countdown, else revert) writes `~/.screenlayout/<user>.sh`,
  the file `run.sh` runs at login, in arandr's format. `--rate` is only written when it isn't the mode's default,
  because arandr itself never writes one.
  Only mode and refresh rate of the screens that are on (2026-12-18): a size change moves the screens right of /
  below it along (`ott_display.resize`), positions, primary and off screens stay. The canvas, on/off, primary and
  Identify are Premium. Saved layouts carry `# ott-monitor <output> <EDID id>` lines, and every `--first-login` start
  runs `heal_layout()`: two GPUs get their connector names in driver load order, which changes between boots (riker:
  BenQ `HDMI-1-3` ↔ `HDMI-1-1`), so a saved screen is found again by its id. The same start runs `screensaver_off()`
  (`xset s off`): X's blank skips screens on a second GPU, DPMS sleep reaches all (riker 2026-11-28).
  `tests/test_display_layout.py` covers the geometry (run it after any change there).
- **One-time migrations run at the top of `main()`**, before the `--first-login` early return (run.sh starts the app
  at every login), each guarded by its own prefs.json mark set only after a real check. First one: `dpms_sleep_15`
  (`ott_display.dpms_sleep_to_15()`, power-manager sleep 30 → 15 only where blank 15 / sleep 30 is untouched).
- **Search** (`ott_search`) walks the visible labels/buttons of each page, the greyed Premium pages too (their titles
  and points), so "touchpad" still finds Mouse & touchpad. A page with its own scroller (`own_scroll`) gets
  `_scroller_of()`. Synonym targets must be texts a page really shows, or the synonym finds nothing.
- **Update & News** never runs root itself: Update now opens `sudo pacman -Syu` in a terminal. It loads in a thread
  and only reloads on Look again (`on_switch` skips it, like Wallpaper). Recovery (keys, boot problems) is ATT's.
- **Themes** (2026-11-20): written fresh for this free app; **never copy code from the paid KiroTux premium apps'
  Themes** (`knp_themes`/`khp_themes`), only the idea. Every name in `ott_themes.BUILTIN` must come from a package in
  `kiro-iso/archiso/packages.x86_64`. On the ISO the only icon sets are Surfn-Kiro and neo-candy-icons: the `or-`/`al-`
  candy and beautyline dirs are `Hidden=true` layers neo-candy inherits, not choices. Each look uses a different
  painting. A look keeps the user's font, cursor size and bar font; `border` None drops the THEME_BORDER override.
  GTK_THEME is rewritten only when `/etc/environment` already forces it.
  The tile frame colour is `SchemeSelbr` (the focused window border); `col_borderbar` is only the frame around the bar.
  Keep the number of looks even (two per row in the default window). Tiles must stay exactly `_THUMB_W` wide:
  `_Thumb`/`_TileText` override `do_measure`, because a FlowBox row asks pictures and wrapped labels for their width
  at a given height and they grew. Every look sets `top` (bar position) and `border`; `_bar_options()` writes an override only where it differs from the
  bar theme. Each look uses a clearly different bar theme: everforest = gruvchad, celestial ≈ dracul, nord-polarnight ≈
  nord-frost and the five planet themes are near copies (colour check 2026-11-20), so use one of each group at most.
  The tiles show `thumbs/<key>.jpg` (300x169, shipped in the app) before the installed picture, so pure Arch without
  kiro-atelier-wallpapers still shows them (2026-11-25). A new or changed look needs its thumb regenerated:
  `magick <picture> -resize "300x169!" -strip -quality 82 thumbs/<key>.jpg`. Only while
  `ott_themes.missing_packages()` finds something, the page shows **Install what's missing…**: one popup with a ticked
  checkbox per group (wallpapers, GTK and icon themes, cursors) and its package names, then one
  `sudo pacman -S --needed …` in a terminal via `ott_update.terminal`; a 2 s watch rebuilds the tiles. Package names come
  from `ott_themes.PACKAGES` (extra or nemesis_repo only; a new theme name in BUILTIN needs its entry there). Bibata is
  in neither repo and nemesis_repo is being cut down (Erik, 2026-12-03), so `cursors()` appends a capitaine fallback to
  every look (light for Ice/white ones): on the ISO Bibata still wins. **Never hold a look back for a missing part**
  (Erik, 2026-12-03): only a missing bar theme greys it out; a missing painting, GTK theme, icon set or cursor keeps the
  user's current one (`_apply_worker`), and the tooltip names what stays. Never offer kiro-system-files there: the Kiro look falls back to
  the app's own copy `usr/share/backgrounds/ohmychadwm-tweak-tool/kiro-wallpaper.jpg` (`KIRO_WALLPAPER_COPY`);
  `build/sync-assets.sh` (run by `up.sh`) fetches it from kiro-system-files and regenerates `thumbs/kiro.jpg` when
  it changed; never edit the copy by hand.
  After a rebuild the page restarts Ohmychadwm itself and checks `ott_chadwm.running_binary()`: a run.sh without
  `hash -r` (before ohmychadwm 2026.11.20) keeps starting `/usr/bin/ohmychadwm` until the next login, and the status
  says so.
- **GTK theme change = app restart.** An open GTK 4 window can't take a new theme reliably (Arc gresource themes go
  see-through), so the app `execv`s itself on the shown page when gsettings `gtk-theme` changes, after every page's
  `_busy` is clear and no pkexec child runs. A new page with a worker must set `_busy` while it works, or the
  restart can cut it off. Test it with the app started inside the session: started over SSH, pkexec has no agent.
  The `GTK_THEME` line in `/etc/environment` also triggers it (FileMonitor): GTK ignores prefer-dark while that env
  var is set, so an Apply that only rewrites the line (Style Dark) left the window light until the restart was added.
- **Light/dark = `gtk_interface_color_scheme`, not `gtk_application_prefer_dark_theme`.** adw-gtk3(-dark) is one
  stylesheet with `@media (prefers-color-scheme: dark)`; prefer-dark from settings.ini leaves the scheme DEFAULT (light).
  Setting it reloads the theme, and GTK 4.24 unregisters an Arc theme's `gtk.gresource` during that reload, so the
  window goes see-through even on a fresh start. `_pin_gresource()` registers it a second time first: never drop it.
- ohmychadwm's own terminal scripts `scripts/apply-font-globally.sh` / `generate-chadwm-theme.sh` touch rofi/terminal
  fonts and theme generation. They are a different scope, so don't merge them in here.

## Translations (since 2026-10-31)

- `ott_i18n.py` (a copy of the KIROTUX premium apps' `khp_i18n.py`): gettext domain `ohmychadwm-tweak-tool`, catalogs in
  `usr/share/locale`. The saved choice (Status → Language, prefs.json) beats the system language; `OTT_LANGUAGE`
  beats both, and the live tests pin `OTT_LANGUAGE=en` because they read English status texts.
- Every user-visible string goes through `_()`, as a whole sentence with named placeholders
  (`_("Saved to {path}").format(path=…)`), never glued from pieces; counts use `ngettext`. A string that is also a
  dict key or a comparison value (target labels in `ott_targets`, `ott_apps.CATEGORIES`) is marked `N_()` and
  translated where it is shown (`_(label)`).
- Never translated: `ott_root.py` (runs as root via pkexec), log lines, paths, commands, config keys, key and modifier
  names, sentinel values such as `"unchanged"`, and the names Ohmychadwm, chadwm, sxhkd, xrandr, feh.
- After changing any visible text: `po/make-mo.sh` (refreshes the template, merges every `.po`, compiles the `.mo`
  files, writes `usr/share/applications/*.desktop` from `po/*.desktop.in`). New strings stay English until
  translated; the shared rules, registers and tools are in Kiro-HQ `TRANSLATIONS/` (README + ROADMAP §8).
- Edit the menu entry in `po/ohmychadwm-tweak-tool.desktop.in`, never in `usr/share/applications/` (overwritten).
- A system variant without its own catalog borrows its sibling's (`_SIBLING`: pt → pt_BR, zh → zh_CN), and the catalog
  is loaded for the language `_shown()` picked. Keep the same rule in the premium apps' `*_i18n.py`.

## Code style

- ruff (`ruff.toml`, line length 120) must pass. One-line docstrings on public functions; none needed on `_private`
  ones.
- GTK callbacks name unused widget params `_widget`. Never `subprocess.call` from a callback; slow work runs in a
  daemon thread (`run_async`) and reports back via `GLib.idle_add`.
- Test the toolkit-free modules with `HOME=$TMPDIR/fakehome python3 -c …` against copied config files, never against
  the real home. A fake HOME does **not** isolate gsettings, xfconf or `xrdb`: test single `_write_*` functions,
  never `ott_targets.apply()`, which writes the live session.
