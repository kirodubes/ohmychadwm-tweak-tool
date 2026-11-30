"""Displays canvas: the screens as numbered boxes to drag into the order they have on the desk.

The geometry (drop, snap, aligned) lives toolkit-free in ott_display; this widget only scales, draws and passes
the pointer and the arrow keys on. The number on each box is the one Identify shows on that screen.
"""

import math

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gtk, Pango, PangoCairo  # noqa: E402

import ott_display  # noqa: E402
from ott_i18n import _  # noqa: E402

_HEIGHT = 230
_MARGIN = 14
_SELECTED = (0.21, 0.52, 0.89)


class Arrangement(Gtk.DrawingArea):
    """Numbered boxes for the screens that are on; drag one (or select it and use the arrow keys) to move it."""

    def __init__(self, layout, numbers, labels, primary, on_changed=None, on_selected=None):
        super().__init__()
        self._layout = ott_display.normalize(layout)
        self._numbers, self._labels, self._primary = numbers, labels, primary
        self._on_changed, self._on_selected = on_changed, on_selected
        self._selected = None
        self._drag = None  # (name, start rect, frozen transform) while a drag runs
        self._ghost = None  # (x, y) real-pixel top-left of the box under the pointer
        self.set_content_height(_HEIGHT)
        self.set_hexpand(True)
        self.set_focusable(True)
        self.set_draw_func(self._draw)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", self._drag_end)
        self.add_controller(drag)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)

    # ── Public ───────────────────────────────────────────────────────────────

    def positions(self):
        """Return {name: (x, y)} for every box."""
        return {name: r[:2] for name, r in self._layout.items()}

    def is_aligned(self):
        """Return True when the boxes touch as one block without overlapping."""
        return ott_display.aligned(self._layout)

    def set_size(self, name, w, h):
        """A screen got another mode: resize its box, the ones after it move along."""
        if name in self._layout and self._layout[name][2:] != (w, h):
            self._changed(ott_display.resize(self._layout, name, w, h))

    def set_on(self, name, on, w=None, h=None):
        """A screen was turned on (joins at the right) or off (its box goes, the gap closes)."""
        if on and name not in self._layout and w:
            self._changed(ott_display.add(self._layout, name, w, h))
        elif not on and name in self._layout:
            if self._selected == name:
                self._selected = None
            self._changed(ott_display.remove(self._layout, name))

    def set_primary(self, name):
        """Show the primary tag on name."""
        self._primary = name
        self.queue_draw()

    def select(self, name):
        """Select name (outlined, arrow keys move it)."""
        self._selected = name if name in self._layout else None
        self.queue_draw()
        if self._on_selected:
            self._on_selected(self._selected)

    def move(self, name, direction):
        """Move name one place left, right, up or down (the arrow keys); return True when it moved."""
        if name not in self._layout:
            return False
        x, y, w, h = self._layout[name]
        others = {k: r for k, r in self._layout.items() if k != name}
        same_row = [r for r in others.values() if ott_display.overlap(y, y + h, r[1], r[1] + r[3]) > 0]
        same_col = [r for r in others.values() if ott_display.overlap(x, x + w, r[0], r[0] + r[2]) > 0]
        if direction == "left":
            left = [r for r in same_row if r[0] < x]
            if not left:
                return False
            nb = max(left, key=lambda r: r[0])
            target = (nb[0] - w / 2, y)
        elif direction == "right":
            right = [r for r in same_row if r[0] > x]
            if not right:
                return False
            nb = min(right, key=lambda r: r[0])
            target = (nb[0] + nb[2] - w / 2, y)
        else:
            # over (under) the screen above (below) it, or else over (under) the nearest screen beside it
            up = direction == "up"
            column = [r for r in same_col if (r[1] < y if up else r[1] > y)]
            nb = (min(column, key=lambda r: r[1]) if up else max(column, key=lambda r: r[1])) if column else \
                min(others.values(), key=lambda r: abs(r[0] + r[2] / 2 - (x + w / 2)))
            target = (nb[0], nb[1] - h) if up else (nb[0], nb[1] + nb[3])
        new = ott_display.drop(self._layout, name, *target)
        if new == self._layout:
            return False
        self._changed(new)
        return True

    # ── Drawing ──────────────────────────────────────────────────────────────

    def _transform(self):
        # scale + offset that fit the layout (with room for half a box on every side) into the widget
        if self._drag:
            return self._drag[2]
        width, height = max(self.get_width(), 1), max(self.get_height(), 1)
        xs = [r[0] for r in self._layout.values()] + [r[0] + r[2] for r in self._layout.values()]
        ys = [r[1] for r in self._layout.values()] + [r[1] + r[3] for r in self._layout.values()]
        pad_x = max(r[2] for r in self._layout.values()) / 2
        pad_y = max(r[3] for r in self._layout.values()) / 2
        bw, bh = max(xs) - min(xs) + 2 * pad_x, max(ys) - min(ys) + 2 * pad_y
        scale = min((width - 2 * _MARGIN) / bw, (height - 2 * _MARGIN) / bh)
        ox = (width - (max(xs) - min(xs)) * scale) / 2 - min(xs) * scale
        oy = (height - (max(ys) - min(ys)) * scale) / 2 - min(ys) * scale
        return scale, ox, oy

    def _draw(self, _area, cr, _width, _height):
        if not self._layout:
            return
        scale, ox, oy = self._transform()
        fg = self.get_color()
        boxes = [(name, r) for name, r in self._layout.items() if not (self._drag and name == self._drag[0])]
        for name, (x, y, w, h) in boxes:
            self._box(cr, name, ox + x * scale, oy + y * scale, w * scale, h * scale, fg, ghost=False)
        if self._drag and self._ghost:
            name, (_x, _y, w, h), _t = self._drag
            gx, gy = self._ghost
            self._box(cr, name, ox + gx * scale, oy + gy * scale, w * scale, h * scale, fg, ghost=True)

    def _box(self, cr, name, x, y, w, h, fg, ghost):
        inset = 3
        x, y, w, h = x + inset, y + inset, w - 2 * inset, h - 2 * inset
        _rounded(cr, x, y, w, h, 6)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.22 if ghost else 0.12)
        cr.fill_preserve()
        if name == self._selected or ghost:
            cr.set_source_rgb(*_SELECTED)
            cr.set_line_width(3)
        else:
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.55)
            cr.set_line_width(1.5)
        cr.stroke()
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.95)
        number = str(self._numbers.get(name, ""))
        _text(cr, self, number, x + w / 2, y + h * 0.38, max(h * 0.34, 10), bold=True, width=w)
        model, output = self._labels.get(name, ("", name))
        _text(cr, self, model or output, x + w / 2, y + h * 0.66, max(min(h * 0.1, 13), 7), width=w - 8)
        if model:
            _text(cr, self, output, x + w / 2, y + h * 0.80, max(min(h * 0.09, 11), 7), width=w - 8)
        if name == self._primary:
            _text(cr, self, _("Primary"), x + 8, y + 6, max(min(h * 0.09, 11), 7), anchor="left", width=w - 16)

    # ── Pointer and keys ─────────────────────────────────────────────────────

    def _hit(self, px, py):
        scale, ox, oy = self._transform()
        for name, (x, y, w, h) in self._layout.items():
            if ox + x * scale <= px <= ox + (x + w) * scale and oy + y * scale <= py <= oy + (y + h) * scale:
                return name
        return None

    def _drag_begin(self, _gesture, px, py):
        self.grab_focus()
        name = self._hit(px, py)
        self.select(name)
        if name:
            self._drag = (name, self._layout[name], self._transform())
            self._ghost = self._layout[name][:2]

    def _drag_update(self, _gesture, dx, dy):
        if not self._drag:
            return
        _name, (x, y, _w, _h), (scale, _ox, _oy) = self._drag
        self._ghost = (x + dx / scale, y + dy / scale)
        self.queue_draw()

    def _drag_end(self, _gesture, dx, dy):
        if not self._drag:
            return
        name, (x, y, _w, _h), (scale, _ox, _oy) = self._drag
        self._drag, self._ghost = None, None
        if math.hypot(dx, dy) < 4:  # a click: selection only
            self.queue_draw()
            return
        new = ott_display.drop(self._layout, name, x + dx / scale, y + dy / scale)
        if new != self._layout:
            self._changed(new)
        else:
            self.queue_draw()

    def _key(self, _ctrl, keyval, _code, _state):
        direction = {Gdk.KEY_Left: "left", Gdk.KEY_Right: "right", Gdk.KEY_Up: "up", Gdk.KEY_Down: "down"}.get(keyval)
        if not direction or not self._selected:
            return False
        self.move(self._selected, direction)
        return True

    def _changed(self, layout):
        self._layout = layout
        self.queue_draw()
        if self._on_changed:
            self._on_changed()


def _rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _text(cr, widget, text, x, y, size, bold=False, anchor="centre", width=None):
    # one line of text centred on (x, y), or starting at x when anchor is "left"; ellipsized to width
    layout = widget.create_pango_layout(text)
    desc = Pango.FontDescription()
    desc.set_absolute_size(size * Pango.SCALE)
    if bold:
        desc.set_weight(Pango.Weight.BOLD)
    layout.set_font_description(desc)
    if width:
        layout.set_width(int(max(width, 1) * Pango.SCALE))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_alignment(Pango.Alignment.LEFT if anchor == "left" else Pango.Alignment.CENTER)
    _ink, logical = layout.get_pixel_extents()
    if anchor == "left":
        cr.move_to(x, y)
    else:
        cr.move_to(x - (width or logical.width) / 2 if width else x - logical.width / 2, y - logical.height / 2)
    PangoCairo.show_layout(cr, layout)
