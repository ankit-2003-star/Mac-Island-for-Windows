"""
MacDock — macOS-style top dock for Windows
- Snug pill shape: dark semi-transparent, no glow or colour tint
- Time in 12hr IST format, divider + calendar icon on right
- Shows when cursor enters top-centre hot-zone, hides after leaving
- Rendering: PIL RGBA composited onto BG_OUTER key colour so tkinter's
  -transparentcolor punches out exactly the right pixels
"""

import tkinter as tk
import time
import calendar
import ctypes
import sys
from ctypes import wintypes

from PIL import Image, ImageDraw, ImageFont, ImageTk

# ─────────────────────────────────────────────────────────────
#  Windows API
# ─────────────────────────────────────────────────────────────
user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GWL_EXSTYLE      = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW  = 0x00040000
WS_EX_LAYERED    = 0x00080000
HWND_TOPMOST     = -1
SWP_NOSIZE       = 0x0001
SWP_NOMOVE       = 0x0002
SWP_NOACTIVATE   = 0x0010

def _get_hwnd(widget):
    hwnd = user32.GetParent(widget.winfo_id())
    return hwnd if hwnd else widget.winfo_id()

def setup_window(hwnd):
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    style = (style | WS_EX_TOOLWINDOW | WS_EX_LAYERED) & ~WS_EX_APPWINDOW
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)

# ─────────────────────────────────────────────────────────────
#  Config
# ─────────────────────────────────────────────────────────────
UTC_OFFSET_SEC = 5 * 3600 + 30 * 60

DOCK_W   = 190
DOCK_H   = 44
CORNER_R = DOCK_H // 2
GLOW_PAD = 26
TOP_GAP  = 2
SS       = 4

HOTZONE_W = 400
HOTZONE_H = 6

# The one colour tkinter will key out to transparent.
# Must be an obscure colour nothing in the image ever legitimately uses.
KEY       = (1, 0, 2)          # near-black, unique enough
KEY_HEX   = "#010002"

# Colours — neutral dark glass, no tint/glow
# BORDER must be fully opaque and dark. A semi-transparent white border
# produces grey/white fringe pixels after compositing onto KEY; those pixels
# are NOT keyed out by -transparentcolor and show up as white speckles over
# light backgrounds.
BORDER_CLR  = (58, 58, 60, 255)     # dark opaque border, subtly lighter than fill
DIVIDER_CLR = (255, 255, 255, 60)   # soft white divider
TEXT_CLR    = (255, 255, 255, 255)
ICON_CLR    = (255, 255, 255, 200)
ICON_HOV    = (255, 255, 255, 255)

CAL_BG       = "#1e1e28"
CAL_HDR_BG   = "#28283a"
CAL_TODAY_BG = "#0a84ff"
CAL_SUB      = "#7070a0"
TEXT_CLR_HEX = "#f5f5f7"

HIDE_AFTER = 2000

WIN_W  = DOCK_W + GLOW_PAD * 2
WIN_H  = DOCK_H + GLOW_PAD * 2 + TOP_GAP

PILL_X0 = GLOW_PAD
PILL_Y0 = GLOW_PAD + TOP_GAP
PILL_X1 = GLOW_PAD + DOCK_W
PILL_Y1 = GLOW_PAD + TOP_GAP + DOCK_H

DIV_X            = PILL_X1 - 46
ICON_X0, ICON_Y0 = DIV_X,   PILL_Y0
ICON_X1, ICON_Y1 = PILL_X1, PILL_Y1

# ─────────────────────────────────────────────────────────────
#  Font
# ─────────────────────────────────────────────────────────────
def _load_font(candidates, size):
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()

FONT_TIME = _load_font([
    "C:/Windows/Fonts/seguisb.ttf",
    "C:/Windows/Fonts/segoeuisb.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
], 15 * SS)

# ─────────────────────────────────────────────────────────────
#  IST helpers
# ─────────────────────────────────────────────────────────────
def ist_now():
    ts  = time.time() + UTC_OFFSET_SEC
    t   = time.gmtime(ts)
    h12 = t.tm_hour % 12 or 12
    ap  = "AM" if t.tm_hour < 12 else "PM"
    return f"{h12}:{t.tm_min:02d} {ap}", t

# ─────────────────────────────────────────────────────────────
#  Renderer
# ─────────────────────────────────────────────────────────────
def _clamp_r(x0, y0, x1, y1, r):
    return max(0.0, min(r, (x1-x0)/2, (y1-y0)/2))

def render_pill(time_str, icon_hover=False):
    """
    Simple dark semi-transparent pill — no glow, no colour tint.
    Composited onto KEY colour so -transparentcolor punches the background out.
    """
    W, H   = WIN_W * SS, WIN_H * SS
    px0, py0 = PILL_X0 * SS, PILL_Y0 * SS
    px1, py1 = PILL_X1 * SS, PILL_Y1 * SS
    r      = CORNER_R * SS
    pr     = _clamp_r(px0, py0, px1, py1, r)

    # ── Transparent RGBA canvas ──
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # ── Pill: fully opaque dark fill, dark opaque border ──
    # Full opacity (255) is critical: LANCZOS downsampling blends edge pixels
    # between the pill colour and KEY (near-black). With alpha=255 those blended
    # edge pixels stay very dark and get snapped to KEY below, leaving a clean edge.
    # A semi-transparent fill would instead blend toward KEY then lighten when
    # composited, producing visible fringe over light backgrounds.
    PILL_FILL = (28, 28, 30, 255)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle([px0, py0, px1, py1], radius=pr,
                           fill=PILL_FILL, outline=BORDER_CLR, width=max(2, SS))

    # ── Divider ──
    div_x = DIV_X * SS
    draw.line([div_x, py0 + 10*SS, div_x, py1 - 10*SS],
              fill=DIVIDER_CLR, width=max(1, SS))

    # ── Time text ──
    bbox = draw.textbbox((0, 0), time_str, font=FONT_TIME)
    tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
    tx = px0 + (div_x - px0 - tw) / 2 - bbox[0]
    ty = py0 + (py1 - py0 - th) / 2 - bbox[1]
    draw.text((tx, ty), time_str, font=FONT_TIME, fill=TEXT_CLR)

    # ── Calendar icon ──
    icol = ICON_HOV if icon_hover else ICON_CLR
    icx  = (div_x + px1) / 2
    icy  = (py0 + py1) / 2
    iw, ih = 17*SS, 16*SS
    ix0, iy0 = icx - iw/2, icy - ih/2 + SS
    ix1, iy1 = icx + iw/2, icy + ih/2 + SS
    ir = _clamp_r(ix0, iy0, ix1, iy1, 3*SS)
    draw.rounded_rectangle([ix0, iy0, ix1, iy1], radius=ir,
                           outline=icol, width=max(1, int(1.6*SS)))
    hdr_y = iy0 + 4.5*SS
    draw.line([ix0+SS, hdr_y, ix1-SS, hdr_y],
              fill=icol, width=max(1, int(1.4*SS)))
    for dx in (-4, 4):
        draw.line([icx+dx*SS, iy0-2.5*SS, icx+dx*SS, iy0+2*SS],
                  fill=icol, width=max(1, int(1.6*SS)))
    for ry2 in (hdr_y + 3.2*SS, hdr_y + 7.2*SS):
        for rx2 in (ix0+3.6*SS, icx, ix1-3.6*SS):
            rad = 0.9*SS
            draw.ellipse([rx2-rad, ry2-rad, rx2+rad, ry2+rad], fill=icol)

    # ── Downsample to final size (still RGBA) ──
    canvas = canvas.resize((WIN_W, WIN_H), Image.LANCZOS)

    # ── Flatten RGBA → RGB on key colour ──
    # Composite the RGBA canvas over a solid KEY-coloured background.
    # alpha=0  → becomes exactly KEY  → transparent via -transparentcolor
    # alpha=255 → becomes the pixel colour exactly
    # partial α → blended with KEY  → semi-opaque on screen (correct look)
    bg = Image.new("RGB", (WIN_W, WIN_H), KEY)
    bg.paste(canvas, mask=canvas.split()[3])   # alpha channel as mask

    # Final safety: snap near-KEY pixels to exact KEY so LANCZOS anti-aliasing
    # at the pill edge doesn't leave a visible dark fringe on light backgrounds.
    # Threshold of 18 catches the blended edge pixels (dark pill + KEY = still dark)
    # without accidentally snapping actual pill interior pixels.
    px_data = bg.load()
    kr, kg, kb = KEY
    for y in range(WIN_H):
        for x in range(WIN_W):
            pr2, pg, pb = px_data[x, y]
            if abs(pr2-kr) + abs(pg-kg) + abs(pb-kb) <= 18:
                px_data[x, y] = KEY
    return bg

# ─────────────────────────────────────────────────────────────
#  Calendar popup
# ─────────────────────────────────────────────────────────────
class CalPopup(tk.Toplevel):
    MN = ["January","February","March","April","May","June",
          "July","August","September","October","November","December"]
    DN = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]

    def __init__(self, parent, x, y):
        super().__init__(parent)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=CAL_BG)
        _, t       = ist_now()
        self.yr    = t.tm_year
        self.mo    = t.tm_mon
        self.today = (t.tm_year, t.tm_mon, t.tm_mday)
        self._build()
        self.update_idletasks()
        pw = self.winfo_reqwidth()
        sx = max(4, min(x - pw//2, self.winfo_screenwidth() - pw - 4))
        self.geometry(f"+{sx}+{y}")
        self.focus_force()
        self.bind("<FocusOut>", lambda e: self._close())

    def _close(self):
        try: self.destroy()
        except: pass

    def _build(self):
        wrap = tk.Frame(self, bg=CAL_BG, padx=12, pady=10)
        wrap.pack()
        hdr = tk.Frame(wrap, bg=CAL_HDR_BG)
        hdr.pack(fill="x", pady=(0, 4))
        for sym, side, delta in [("‹","left",-1),("›","right",+1)]:
            b = tk.Label(hdr, text=sym, bg=CAL_HDR_BG, fg=TEXT_CLR_HEX,
                         font=("Segoe UI",15,"bold"), cursor="hand2",
                         padx=10, pady=4)
            b.pack(side=side)
            b.bind("<Button-1>", lambda e, d=delta: self._shift(d))
        self.mlbl = tk.Label(hdr, bg=CAL_HDR_BG, fg=TEXT_CLR_HEX,
                             font=("Segoe UI",12,"bold"), pady=4)
        self.mlbl.pack(side="left", expand=True)
        _, t = ist_now()
        date_str = (f"{self.DN[t.tm_wday]}, {self.MN[t.tm_mon-1]} "
                    f"{t.tm_mday}, {t.tm_year}")
        tk.Label(wrap, text=date_str, bg=CAL_BG, fg=CAL_SUB,
                 font=("Segoe UI",9)).pack(pady=(2, 6))
        self.gf = tk.Frame(wrap, bg=CAL_BG)
        self.gf.pack()
        self._render()

    def _render(self):
        for w in self.gf.winfo_children(): w.destroy()
        self.mlbl.config(text=f"{self.MN[self.mo-1]} {self.yr}")
        for c, d in enumerate(["Mo","Tu","We","Th","Fr","Sa","Su"]):
            col = "#ff5555" if c == 6 else CAL_SUB
            tk.Label(self.gf, text=d, bg=CAL_BG, fg=col,
                     font=("Segoe UI",9), width=3).grid(
                         row=0, column=c, padx=2, pady=(0,3))
        for row, wk in enumerate(calendar.monthcalendar(self.yr, self.mo)):
            for col, day in enumerate(wk):
                if not day:
                    tk.Label(self.gf, text="", bg=CAL_BG, width=3).grid(
                        row=row+1, column=col)
                    continue
                is_today = (self.yr, self.mo, day) == self.today
                bg = CAL_TODAY_BG if is_today else CAL_BG
                fg = ("#ffffff" if is_today
                      else ("#ff5555" if col==6 else TEXT_CLR_HEX))
                fw = "bold" if is_today else "normal"
                tk.Label(self.gf, text=str(day), bg=bg, fg=fg, width=3,
                         font=("Segoe UI",10,fw)).grid(
                             row=row+1, column=col, padx=2, pady=1)

    def _shift(self, d):
        self.mo += d
        if   self.mo > 12: self.mo = 1;  self.yr += 1
        elif self.mo <  1: self.mo = 12; self.yr -= 1
        self._render()

# ─────────────────────────────────────────────────────────────
#  Main Dock
# ─────────────────────────────────────────────────────────────
class MacDock:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("MacDock")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=KEY_HEX)
        self.root.attributes("-transparentcolor", KEY_HEX)
        self.root.attributes("-alpha", 1.0)

        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()

        self.win_w  = WIN_W
        self.win_h  = WIN_H
        self.dock_x = (self.sw - self.win_w) // 2
        self.dock_y = 0

        self.shown      = False
        self.hide_job   = None
        self.cal        = None
        self._hover     = False
        self._last_time = None
        self.photo_normal = None
        self.photo_hover  = None

        self._build_ui()
        self._build_trigger()

        self.root.update_idletasks()
        self.root.withdraw()

        self.root.after(150, self._win32_setup)
        self.root.after(200, self._tick)

    # ──────────────────────────────────────────────────────────
    def _build_ui(self):
        self.root.geometry(
            f"{self.win_w}x{self.win_h}+{self.dock_x}+{self.dock_y}")
        self.cv = tk.Canvas(self.root, width=self.win_w, height=self.win_h,
                            bg=KEY_HEX, highlightthickness=0, bd=0)
        self.cv.place(x=0, y=0)

        tstr, _ = ist_now()
        self._refresh_images(tstr)
        self.img_id = self.cv.create_image(0, 0, anchor="nw",
                                           image=self.photo_normal)

        self.cv.bind("<Motion>",   self._on_motion)
        self.cv.bind("<Leave>",    self._on_leave)
        self.cv.bind("<Button-1>", self._on_click)
        self.root.bind("<Enter>",  lambda e: self._show())
        self.root.bind("<Leave>",  lambda e: self._schedule_hide())

    def _build_trigger(self):
        self.trig = tk.Toplevel(self.root)
        self.trig.overrideredirect(True)
        self.trig.attributes("-topmost", True)
        self.trig.attributes("-alpha", 0.01)
        tx = (self.sw - HOTZONE_W) // 2
        self.trig.geometry(f"{HOTZONE_W}x{HOTZONE_H}+{tx}+0")
        self.trig.bind("<Enter>", lambda e: self._show())

    def _refresh_images(self, tstr):
        self._last_time = tstr
        self.photo_normal = ImageTk.PhotoImage(
            render_pill(tstr, icon_hover=False))
        self.photo_hover  = ImageTk.PhotoImage(
            render_pill(tstr, icon_hover=True))

    def _current_photo(self):
        return self.photo_hover if self._hover else self.photo_normal

    def _set_hover(self, hover):
        if hover != self._hover:
            self._hover = hover
            self.cv.itemconfig(self.img_id, image=self._current_photo())

    def _in_icon_box(self, x, y):
        return ICON_X0 <= x <= ICON_X1 and ICON_Y0 <= y <= ICON_Y1

    def _on_motion(self, event):
        self._set_hover(self._in_icon_box(event.x, event.y))

    def _on_leave(self, event):
        self._set_hover(False)

    def _on_click(self, event):
        if self._in_icon_box(event.x, event.y):
            self._toggle_cal()

    def _win32_setup(self):
        try:
            setup_window(_get_hwnd(self.root))
        except Exception:
            pass

    # ──────────────────────────────────────────────────────────
    def _show(self):
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
            self.hide_job = None
        if not self.shown:
            self.shown = True
            self.root.geometry(
                f"{self.win_w}x{self.win_h}+{self.dock_x}+{self.dock_y}")
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)

    def _schedule_hide(self):
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
        self.hide_job = self.root.after(HIDE_AFTER, self._do_hide)

    def _do_hide(self):
        self.hide_job = None
        if self.cal and self.cal.winfo_exists():
            self.hide_job = self.root.after(HIDE_AFTER, self._do_hide)
            return
        self.shown = False
        self.root.withdraw()

    def _tick(self):
        tstr, _ = ist_now()
        if tstr != self._last_time:
            self._refresh_images(tstr)
            self.cv.itemconfig(self.img_id, image=self._current_photo())
        self.root.after(1000, self._tick)

    def _toggle_cal(self):
        if self.cal and self.cal.winfo_exists():
            self.cal.destroy()
            self.cal = None
            return
        cx = self.dock_x + PILL_X1 - 16
        cy = self.dock_y + PILL_Y1 + 6
        self.cal = CalPopup(self.root, cx, cy)

    def run(self):
        self.root.mainloop()

# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            con = kernel32.GetConsoleWindow()
            if con:
                user32.ShowWindow(con, 0)
        except Exception:
            pass
    MacDock().run()