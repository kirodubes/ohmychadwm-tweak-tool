# Ohmychadwm Tweak Tool

One window for the free settings of an **ohmychadwm** desktop: eighteen ready-made themes, the bar (theme, font,
gaps, border, position), the wallpaper and the resolution of your displays, plus updates and news.

**Kiro TWM Tweak Tool Premium** adds the rest: more than 200 desktop looks and seasonal looks, the theme of your
apps (GTK theme, icons, cursor, font), arranging several displays, mouse and touchpad, keyboard layouts, startup
apps, default apps, app placement and a list of every key. This app shows each of those pages with a picture and a
Ko-fi button. With Premium installed, Ctrl+Alt+H and the menu entry open Premium, which has every page in one
window; `ohmychadwm-tweak-tool --free` still opens this app.

It replaced **Ohmychadwm Appearance**. When you upgrade, pacman asks to replace `ohmychadwm-appearance` with
`ohmychadwm-tweak-tool`. Answer **Y**. Ctrl+Alt+H opens it; the `oma` command keeps working, so Ctrl+Alt+X in
older configs still opens it too.

## Pages

| Page | What it does | Where it is saved |
|---|---|---|
| **Themes** | Eighteen looks as pictures, Kiro first and the rest alphabetical. One click sets the wallpaper, the bar theme (its colours and window border), the border width, the bar at the top or bottom, GTK theme + light/dark, icons and cursor, and optionally the login screen (SDDM) wallpaper and cursor. Everything comes from packages on the Kiro ISO; a look whose parts are missing is greyed out. Ohmychadwm restarts by itself afterwards, with a spinner while it works | `~/.fehbg`, `config.def.h`, GTK 2/3/4 files, gsettings, the XFCE `xsettings` channel; optionally the SDDM cursor and `theme.conf.user` of the SDDM theme |
| **Bar & windows** | Bar theme, an own bar font, window border, gaps, smart gaps, bar at the top or bottom, system tray, bar autohide; **Kiro default** loads the bar Kiro ships | the theme include and a managed block in `~/.config/ohmychadwm/chadwm/config.def.h`, then a rebuild |
| **Wallpaper** | Ohmychadwm wallpapers, Variety downloads/favourites or any folder, with a preview, fill mode and Previous/Next through Variety | `~/.fehbg` (feh), which ohmychadwm loads at login |
| **Displays** | Resolution and refresh rate of each display that is on. Used right away; keep it within 15 seconds or the old layout comes back | `~/.screenlayout/<user>.sh` (arandr format), which ohmychadwm runs at login |
| **Update & News** | The updates waiting, **Update now** (opens `sudo pacman -Syu` in a terminal), **Restart now** after a new kernel, and the latest Kiro News | nothing: updating runs in the terminal you see |
| **Status** | Session, config, the bar build, the tools each page needs, and the app's language | the language choice in the app's own prefs |

Below them, greyed out: the pages of Kiro TWM Tweak Tool Premium (Desktop looks, Seasons, App theme, More display
settings, Mouse & touchpad, Keyboard, Startup apps, Default apps, App placement, Keys).

**Search settings** above the sidebar (Ctrl+F) finds a setting on any page by its text, in your language, and a few
English words from other tools (sddm, gtk, xrandr, …); choosing a match opens the page and lights up the row.

## Languages

The app follows your system language: English, Dutch, German, Spanish, French, Portuguese (Brazil), Russian,
Hungarian, Italian, Turkish, Polish, Japanese, Chinese (simplified) and Romanian. To use another one, open **Status**,
pick it under **Language** and press **Restart now**.

Before it changes a file for the first time, the app keeps a copy of the original next to it as `<file>.oma-bak`.
A file in a `*.d` folder (the SDDM conf in `/etc/sddm.conf.d/`) is copied to `/var/lib/ohmychadwm-tweak-tool/` under its full path
instead, because SDDM reads every file in that folder and the old copy would win.
Root is only needed for `/etc/environment`, the system and login-screen cursor and wallpaper, and installing the
rebuilt bar. Each Apply asks for your password **once** (pkexec).

## The system-wide theme (GTK_THEME)

Kiro sets `GTK_THEME` in `/etc/environment`, and that beats every settings file: GTK 3 and GTK 4 apps use it
whatever the files say. A look on the Themes page rewrites that line only when it is already active, so the new
theme shows after you log out and back in.

## The ohmychadwm bar

ohmychadwm's bar is compiled into the window manager. When you change anything on Bar & windows or pick a look on
Themes, the app recompiles ohmychadwm as your user and installs it. With `xdotool` installed it can then restart
ohmychadwm for you; otherwise press **Super+Shift+R**.

## Install

On Kiro, from the Kiro repositories:

```bash
sudo pacman -S ohmychadwm-tweak-tool
```

Launch it from the menu (**Ohmychadwm Tweak Tool**), or run `ohmychadwm-tweak-tool` (short: `ott`, or the old
`oma`). `--page NAME` opens a page directly (`themes`, `bar`, `wallpaper`, `displays`, `update`, `status`); `--free`
opens this app even when Premium is installed; `--debug` prints more to the console.

## Requirements

`ohmychadwm`, `python-gobject`, `gtk4`, `xfconf`, `polkit` (plus a running polkit agent), `arandr` (pulls in
`xorg-xrandr`), `feh`, `xdg-utils`. Optional: `xdotool` for the restart button,
`xorg-xrdb` to apply the cursor live, `variety` for the Variety wallpaper sources, `pacman-contrib` (checkupdates) and
`kiro-news` for the Update & News page.

<!-- KIRO-FUNDING-FOOTER:START — managed by Kiro-HQ/cascade-readme-footer.sh -->
## Help fund Kiro

Everything I build here stays free and open — always. If Kiro or any of these
tools have ever saved you time or taught you something, a small monthly
contribution helps keep the work going. Donations target break-even, nothing
more — the core always stays free for everyone.

- GitHub Sponsors: https://github.com/sponsors/erikdubois
- Patreon: https://www.patreon.com/c/kiroproject
- YouTube memberships: https://www.youtube.com/@ErikDubois/join
- Ko-fi: https://ko-fi.com/erikdubois
- PayPal: https://www.paypal.me/erikdubois
<!-- KIRO-FUNDING-FOOTER:END -->

## License

GPL-3.0. See [LICENSE](LICENSE).
