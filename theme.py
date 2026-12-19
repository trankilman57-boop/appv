# theme.py - Ma Cave : jetons de design, polices, widgets d'habillage
#
# Journal des versions
# v1 (2026-12-19) : creation. Palette papier + bordeaux, Fraunces (titres/chiffres),
#                   IBM Plex Sans (texte), frise de garde, aides de creation de labels.
#
# Dependances : kivy. Aucune dependance vers main.py.

import os

from kivy.core.text import LabelBase
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

# ---------------------------------------------------------------------------
# Variables : couleurs
# ---------------------------------------------------------------------------
BG = (0.953, 0.941, 0.922, 1)          # #F3F0EB papier
SURFACE = (0.984, 0.980, 0.969, 1)     # #FBFAF7
TEXT = (0.137, 0.122, 0.114, 1)        # #231F1D
TEXT_2 = (0.137, 0.122, 0.114, 0.68)
TEXT_MUTED = (0.137, 0.122, 0.114, 0.50)
LINE = (0.137, 0.122, 0.114, 0.09)     # filet
ACCENT = (0.478, 0.180, 0.227, 1)      # #7A2E3A bordeaux
ON_ACCENT = (1, 1, 1, 1)

STATUS_COLORS = {
    "now": (0.369, 0.498, 0.306, 1),   # #5E7F4E
    "wait": (0.710, 0.541, 0.235, 1),  # #B58A3C
    "late": (0.702, 0.337, 0.247, 1),  # #B3563F
    "unknown": (0.55, 0.55, 0.55, 1),
}
STATUS_SHORT = {"now": "À boire", "wait": "À garder", "late": "Passé", "unknown": "Inconnu"}

TYPE_COLORS = {
    "Rouge": (0.557, 0.227, 0.278, 1),
    "Blanc": (0.824, 0.718, 0.373, 1),
    "Rose": (0.878, 0.639, 0.667, 1),
    "Petillant": (0.722, 0.678, 0.439, 1),
    "Autre": (0.541, 0.541, 0.541, 1),
}

# ---------------------------------------------------------------------------
# Variables : polices
# ---------------------------------------------------------------------------
_FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")
SERIF = "Serif"


def _register_fonts():
    """Plex Sans remplace Roboto (bold = Medium). Fraunces = police 'Serif'.
    Repli : si Fraunces manque, 'Serif' pointe vers Plex puis vers Roboto de Kivy.
    v1 : creation."""
    from kivy.resources import resource_find
    plex_reg = os.path.join(_FONT_DIR, "IBMPlexSans-Regular.ttf")
    plex_med = os.path.join(_FONT_DIR, "IBMPlexSans-Medium.ttf")
    frau = os.path.join(_FONT_DIR, "Fraunces_72pt-Regular.ttf")
    roboto = resource_find("data/fonts/Roboto-Regular.ttf")
    try:
        if os.path.exists(plex_reg) and os.path.exists(plex_med):
            LabelBase.register(name="Roboto", fn_regular=plex_reg, fn_bold=plex_med)
        for candidate in (frau, plex_reg, roboto):
            if candidate and os.path.exists(candidate):
                LabelBase.register(name=SERIF, fn_regular=candidate, fn_bold=candidate)
                break
    except Exception as e:
        print(f"Polices non chargees : {e}")


_register_fonts()


# ---------------------------------------------------------------------------
# Fonctions : aides de creation
# ---------------------------------------------------------------------------
def text_label(text, size=14, color=TEXT, serif=False, bold=False, height=None,
               halign="left", wrap=False, shorten=False):
    """Label aligne a gauche par defaut. height=None : hauteur auto si wrap, sinon libre.
    v1 : creation."""
    kw = {}
    if serif:
        kw["font_name"] = SERIF
    lbl = Label(text=text, font_size=dp(size), color=color, bold=bold and not serif,
                halign=halign, valign="middle" if not wrap else "top", **kw)
    if shorten:
        lbl.shorten = True
        lbl.shorten_from = "right"
    if wrap:
        lbl.size_hint_y = None
        lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        lbl.bind(texture_size=lambda w, v: setattr(w, "height", v[1]))
    else:
        if height is not None:
            lbl.size_hint_y = None
            lbl.height = dp(height)
        lbl.bind(size=lambda w, *_: setattr(w, "text_size", w.size))
    return lbl


def paint_bg(widget, color, radius=0, line=False):
    """Fond (et filet optionnel) derriere un widget, suit pos/size. v1 : creation."""
    from kivy.graphics import Line
    with widget.canvas.before:
        Color(*color)
        if radius:
            rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(radius)])
        else:
            rect = Rectangle(pos=widget.pos, size=widget.size)
        if line:
            Color(*LINE)
            ln = Line(rounded_rectangle=(widget.x, widget.y, widget.width, widget.height,
                                         dp(radius)), width=1)

    def upd(*_):
        rect.pos = widget.pos
        rect.size = widget.size
        if line:
            ln.rounded_rectangle = (widget.x, widget.y, widget.width, widget.height, dp(radius))

    widget.bind(pos=upd, size=upd)
    return rect


def hairline_below(widget, top=False):
    """Filet fin sous (ou sur, top=True) un widget : separateur de liste. v1 : creation."""
    with widget.canvas.after:
        Color(*LINE)
        ln = Rectangle(pos=widget.pos, size=(widget.width, 1))

    def upd(*_):
        ln.pos = (widget.x, widget.top - 1 if top else widget.y)
        ln.size = (widget.width, 1)

    widget.bind(pos=upd, size=upd)


def status_dot(color, diameter=8):
    """Petit point de statut. v1 : creation."""
    from kivy.graphics import Ellipse
    d = dp(diameter)
    w = Widget(size_hint=(None, None), size=(d, d), pos_hint={"center_y": 0.5})
    with w.canvas:
        Color(*color)
        el = Ellipse(pos=w.pos, size=w.size)
    w.bind(pos=lambda _w, v: setattr(el, "pos", v), size=lambda _w, v: setattr(el, "size", v))
    return w


# ---------------------------------------------------------------------------
# Classes : widgets
# ---------------------------------------------------------------------------
class FriseGarde(Widget):
    """Frise de garde : piste, fenetre coloree, trait 'annee en cours' (signature).
    Annees absolues : debut_vin (millesime), w0/w1 (fenetre), now.
    v1 : creation."""

    def __init__(self, debut_vin, w0, w1, now, color, **kw):
        super().__init__(size_hint_y=None, height=dp(12), **kw)
        self._d = (debut_vin, w0, w1, now, color)
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_):
        debut_vin, w0, w1, now, color = self._d
        span_end = max(w1, now) + max(2, int((max(w1, now) - debut_vin) * 0.12))
        span = float(span_end - debut_vin) or 1.0

        def px(year):
            return self.x + self.width * (year - debut_vin) / span

        self.canvas.clear()
        cy = self.center_y
        with self.canvas:
            Color(*LINE)
            RoundedRectangle(pos=(self.x, cy - dp(2)), size=(self.width, dp(4)), radius=[dp(2)])
            Color(*color)
            RoundedRectangle(pos=(px(w0), cy - dp(2)), size=(max(px(w1) - px(w0), dp(4)), dp(4)),
                             radius=[dp(2)])
            Color(*TEXT)
            Rectangle(pos=(px(now) - 1, cy - dp(6)), size=(2, dp(12)))


def frise_block(debut_vin, w0, w1, now, color):
    """Frise + ligne de reperes (millesime a gauche, fenetre a droite). v1 : creation."""
    box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(32), spacing=dp(4))
    box.add_widget(FriseGarde(debut_vin, w0, w1, now, color))
    ticks = BoxLayout(size_hint_y=None, height=dp(16))
    ticks.add_widget(text_label(str(debut_vin), size=11, color=TEXT_MUTED))
    ticks.add_widget(text_label(f"{w0}–{w1}", size=11, color=TEXT_MUTED, halign="right"))
    box.add_widget(ticks)
    return box
