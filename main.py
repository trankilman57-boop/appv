# main.py - Ma Cave (Kivy) : suivi de cave a vin, analyse d'etiquette par IA (Gemini)
#
# Journal des versions
# v1 : version d'origine (palette terracotta, cartes blanches)
# v2 (2026-12-19) : refonte visuelle complete. Palette papier + bordeaux (theme.py),
#                   Fraunces + IBM Plex Sans, frise de garde (compute_window / frise_block),
#                   lignes de liste a filets, onglets sans pastille, accents et symbole euro.
#                   Logique de donnees inchangee (compute_status, tri, recherche, IA).
#
# Ordre du fichier : journal, variables, fonctions, classes, appels.

import json
import os
import ssl
import time
import threading
import base64
from collections import Counter
import urllib.request
import urllib.error
from datetime import date

import certifi

from theme import (BG, SURFACE, TEXT, TEXT_2, TEXT_MUTED, LINE, ACCENT, ON_ACCENT,
                   STATUS_COLORS, STATUS_SHORT, TYPE_COLORS,
                   text_label, paint_bg, hairline_below, status_dot, frise_block)

from kivy.app import App
from kivy.lang import Builder
from kivy.clock import mainthread, Clock
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.popup import Popup
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.spinner import Spinner
from kivy.uix.button import Button
from kivy.uix.widget import Widget
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.core.window import Window

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(APP_DIR, "cave.json")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
def _new_temp_photo_path(suffix):
    """Chemin d'un fichier temporaire pour une photo d'etiquette. v1 : origine."""
    return os.path.join(APP_DIR, f"temp_label_{suffix}_{int(time.time()*1000)}.jpg")
PHOTOS_DIR = os.path.join(APP_DIR, "photos")
os.makedirs(PHOTOS_DIR, exist_ok=True)

SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())

# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_bottles():
    """Lit la liste des bouteilles depuis cave.json. v1 : origine."""
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_bottles(bottles):
    """Ecrit la liste des bouteilles dans cave.json. v1 : origine."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(bottles, f, ensure_ascii=False, indent=2)


def load_settings():
    """Lit les reglages (cle API) depuis settings.json. v1 : origine."""
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_settings(settings):
    """Ecrit les reglages dans settings.json. v1 : origine."""
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Drinking window logic
# ---------------------------------------------------------------------------

def compute_status(bottle):
    """Statut de garde (now/wait/late/unknown) et son libelle, selon millesime et garde. v1 : origine."""
    try:
        millesime = int(bottle.get("millesime", ""))
    except (ValueError, TypeError):
        return "unknown", "Millésime inconnu"

    garde_min = bottle.get("garde_min", "")
    garde_max = bottle.get("garde_max", "")
    try:
        garde_min = int(garde_min) if garde_min not in (None, "") else None
    except (ValueError, TypeError):
        garde_min = None
    try:
        garde_max = int(garde_max) if garde_max not in (None, "") else None
    except (ValueError, TypeError):
        garde_max = None

    if garde_min is None and garde_max is None:
        return "unknown", "Fenêtre inconnue"

    age = date.today().year - millesime
    debut = garde_min if garde_min is not None else 0
    fin = garde_max if garde_max is not None else debut + 5

    if age < debut:
        restant = debut - age
        return "wait", ("Presque prêt" if restant <= 1 else f"À garder encore {restant} ans")
    if age > fin:
        depuis = age - fin
        return "late", f"Passé son pic depuis {depuis} an{'s' if depuis > 1 else ''}"
    return "now", "À boire maintenant"


STATUS_ORDER = {"now": 0, "wait": 1, "late": 2, "unknown": 3}


def compute_window(bottle):
    """Fenetre de garde en annees absolues : (millesime, debut, fin, annee_en_cours).
    None si millesime ou garde inconnus. Meme logique que compute_status.
    v2 : creation (frise de garde)."""
    try:
        millesime = int(bottle.get("millesime", ""))
    except (ValueError, TypeError):
        return None
    vals = []
    for key in ("garde_min", "garde_max"):
        try:
            raw = bottle.get(key, "")
            vals.append(int(raw) if raw not in (None, "") else None)
        except (ValueError, TypeError):
            vals.append(None)
    if vals[0] is None and vals[1] is None:
        return None
    debut = vals[0] if vals[0] is not None else 0
    fin = vals[1] if vals[1] is not None else debut + 5
    return (millesime, millesime + debut, millesime + fin, date.today().year)


def fmt_money(value):
    """'32' -> '32 €'. v2 : creation."""
    return f"{value} €"


def compute_benefice(bottle):
    """Plus-value = prix estime - prix paye, ou None si inconnu. v1 : origine."""
    try:
        paye = float(bottle.get("prix_paye") or "")
        estime = float(bottle.get("prix_estime") or "")
    except (ValueError, TypeError):
        return None
    return round(estime - paye, 2)

TYPE_OPTIONS = ["Rouge", "Blanc", "Rose", "Petillant", "Autre"]
# Libelles affiches (les cles de donnees restent inchangees)
TYPE_DISPLAY = {"Rose": "Rosé", "Petillant": "Pétillant"}
TYPE_KEY = {v: k for k, v in TYPE_DISPLAY.items()}  # libelle -> cle de donnees



def compute_type_breakdown(bottles):
    """Repartition des bouteilles par type : (type, nombre, pourcentage). v1 : origine."""
    counts = {}
    for b in bottles:
        t = b.get("type") or "Autre"
        counts[t] = counts.get(t, 0) + 1
    total = sum(counts.values()) or 1
    return [(t, counts[t], round(100 * counts[t] / total)) for t in
            sorted(counts, key=lambda k: -counts[k])]


def compute_top_terms(bottles, field, top_n=3):
    """Termes les plus frequents d'un champ (ex. cepage). v1 : origine."""
    counter = Counter()
    for b in bottles:
        raw = (b.get(field) or "").strip()
        if not raw:
            continue
        if field == "cepage":
            parts = [p.strip() for p in raw.replace("/", ",").split(",") if p.strip()]
        else:
            parts = [raw]
        for p in parts:
            counter[p] += 1
    return counter.most_common(top_n)


def matches_search(bottle, query):
    """Vrai si la bouteille correspond a la recherche (nom, appellation, cepage, region). v1 : origine."""
    if not query:
        return True
    q = query.lower().strip()
    haystack = " ".join([
        bottle.get("nom", ""), bottle.get("appellation", ""),
        bottle.get("cepage", ""), bottle.get("region", ""),
    ]).lower()
    return q in haystack


def sort_bottles(bottles, mode):
    """Trie les bouteilles selon le mode : Statut, Nom, Prix, Millesime. v1 : origine."""
    if mode == "Nom":
        return sorted(bottles, key=lambda b: (b.get("nom") or "").lower())
    if mode == "Prix":
        def price_key(b):
            try:
                return -float(b.get("prix_paye") or b.get("prix_estime") or 0)
            except ValueError:
                return 0
        return sorted(bottles, key=price_key)
    if mode in ("Millesime", "Millésime"):
        def year_key(b):
            try:
                return -int(b.get("millesime"))
            except (ValueError, TypeError):
                return 0
        return sorted(bottles, key=year_key)
    return sorted(bottles, key=lambda b: STATUS_ORDER[compute_status(b)[0]])


# ---------------------------------------------------------------------------
# Android camera / gallery capture (falls back gracefully off-device)
# ---------------------------------------------------------------------------

def open_camera(temp_path, on_captured, on_error):
    """Opens the native camera app and saves the photo to temp_path.
    Uses MediaStore insertion so no FileProvider/manifest changes are needed
    (works on Android 10+)."""
    try:
        from jnius import autoclass
        from android import activity, mActivity  # noqa

        Intent = autoclass('android.content.Intent')
        MediaStore = autoclass('android.provider.MediaStore')
        MediaStoreImagesMedia = autoclass('android.provider.MediaStore$Images$Media')
        ContentValues = autoclass('android.content.ContentValues')
        REQUEST_CODE = 4321

        resolver = mActivity.getContentResolver()
        values = ContentValues()
        values.put("_display_name", f"macave_{int(time.time())}.jpg")
        values.put("mime_type", "image/jpeg")
        uri = resolver.insert(MediaStoreImagesMedia.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            on_error("Impossible de préparer le stockage pour la photo.")
            return

        def on_activity_result(request_code, result_code, intent):
            if request_code != REQUEST_CODE:
                return
            try:
                activity.unbind(on_activity_result=on_activity_result)
                _save_uri_to_file(uri, temp_path)
                on_picked_mainthread(temp_path)
            except Exception as e:
                on_error_mainthread(f"Erreur lecture photo : {e}")

        @mainthread
        def on_picked_mainthread(path):
            on_captured(path)

        @mainthread
        def on_error_mainthread(msg):
            on_error(msg)

        activity.bind(on_activity_result=on_activity_result)
        from jnius import cast
        intent = Intent(MediaStore.ACTION_IMAGE_CAPTURE)
        intent.putExtra(MediaStore.EXTRA_OUTPUT, cast('android.os.Parcelable', uri))
        mActivity.startActivityForResult(intent, REQUEST_CODE)
    except Exception as e:
        on_error(f"Appareil photo indisponible sur cet appareil ({e}).")


def pick_image_from_gallery(temp_path, on_picked, on_error):
    """Ouvre la galerie Android et copie l'image choisie vers temp_path. v1 : origine."""
    try:
        from jnius import autoclass
        from android import activity, mActivity  # noqa

        Intent = autoclass('android.content.Intent')
        REQUEST_CODE = 1234

        def on_activity_result(request_code, result_code, intent):
            if request_code != REQUEST_CODE:
                return
            try:
                if intent is None:
                    on_error_mainthread("Aucune image sélectionnée")
                    return
                uri = intent.getData()
                if uri is None:
                    on_error_mainthread("Aucune image sélectionnée")
                    return
                _save_uri_to_file(uri, temp_path)
                activity.unbind(on_activity_result=on_activity_result)
                on_picked_mainthread(temp_path)
            except Exception as e:
                on_error_mainthread(f"Erreur lecture image : {e}")

        @mainthread
        def on_picked_mainthread(path):
            on_picked(path)

        @mainthread
        def on_error_mainthread(msg):
            on_error(msg)

        activity.bind(on_activity_result=on_activity_result)
        intent = Intent(Intent.ACTION_GET_CONTENT)
        intent.setType("image/*")
        mActivity.startActivityForResult(intent, REQUEST_CODE)
    except Exception as e:
        on_error(f"Sélection d'image indisponible sur cet appareil ({e}).")


def _save_uri_to_file(uri, dest_path):
    """Copie le contenu d'une URI Android vers un fichier local. v1 : origine."""
    from jnius import autoclass
    from android import mActivity

    BitmapFactory = autoclass('android.graphics.BitmapFactory')
    CompressFormat = autoclass('android.graphics.Bitmap$CompressFormat')
    FileOutputStream = autoclass('java.io.FileOutputStream')
    Bitmap = autoclass('android.graphics.Bitmap')
    Matrix = autoclass('android.graphics.Matrix')
    ExifInterface = autoclass('android.media.ExifInterface')

    resolver = mActivity.getContentResolver()

    input_stream = resolver.openInputStream(uri)
    bitmap = BitmapFactory.decodeStream(input_stream)
    input_stream.close()

    orientation = ExifInterface.ORIENTATION_NORMAL
    try:
        exif_stream = resolver.openInputStream(uri)
        exif = ExifInterface(exif_stream)
        orientation = exif.getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
        exif_stream.close()
    except Exception:
        pass

    ROTATE_90 = 6
    ROTATE_180 = 3
    ROTATE_270 = 8
    angle = {ROTATE_90: 90, ROTATE_180: 180, ROTATE_270: 270}.get(orientation)
    if angle:
        matrix = Matrix()
        matrix.postRotate(angle)
        bitmap = Bitmap.createBitmap(bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), matrix, True)

    out = FileOutputStream(dest_path)
    bitmap.compress(CompressFormat.JPEG, 85, out)
    out.close()


def share_bottle(bottle):
    """Partage le texte d'une bouteille via la feuille de partage Android. v1 : origine."""
    try:
        from jnius import autoclass
        from android import mActivity

        Intent = autoclass('android.content.Intent')
        status, status_label = compute_status(bottle)
        lines = [
            f'{bottle.get("nom","?")} {bottle.get("millesime","")}'.strip(),
            bottle.get("appellation", ""),
            bottle.get("cepage", ""),
            status_label,
        ]
        if bottle.get("note_ia"):
            lines.append("")
            lines.append(bottle["note_ia"])
        text = "\n".join(l for l in lines if l)

        intent = Intent(Intent.ACTION_SEND)
        intent.setType("text/plain")
        intent.putExtra(Intent.EXTRA_TEXT, text)
        chooser = Intent.createChooser(intent, "Partager cette bouteille")
        mActivity.startActivity(chooser)
    except Exception as e:
        print(f"Partage indisponible: {e}")


# ---------------------------------------------------------------------------
# Gemini API (free tier) - stdlib only, with proper SSL cert bundle
# ---------------------------------------------------------------------------

PROMPT = """Tu es un sommelier expert. Analyse cette ou ces photos d'étiquette de vin (recto, et verso si fourni) et réponds UNIQUEMENT avec un objet JSON valide, sans texte avant ni après, sans balises markdown, avec exactement ces clés :
{
  "nom": "nom du domaine/château/producteur",
  "appellation": "appellation ou dénomination",
  "millesime": "année en 4 chiffres ou vide si illisible",
  "cepage": "cépage(s) principal(aux), ou meilleure estimation selon l'appellation",
  "region": "région viticole",
  "garde_min": "nombre d'années après le millésime avant que ce vin soit à son meilleur (entier)",
  "garde_max": "nombre d'années après le millésime jusqu'à la fin de la fenêtre optimale (entier)",
  "prix_estime": "estimation du prix de vente moyen en euros (nombre seul)",
  "note_ia": "une ou deux phrases sur le style du vin et la raison de cette fenêtre de garde"
}
Utilise le verso s'il est fourni pour affiner le cépage exact et toute info complémentaire. Fais ta meilleure estimation d'expert plutôt que de laisser un champ vide, sauf pour le nom et le millésime où l'exactitude prime."""


def test_api_key(api_key, on_success, on_error):
    """Teste la cle API Gemini en arriere-plan (callbacks succes/erreur). v1 : origine."""
    def worker():
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=20, context=SSL_CONTEXT) as resp:
                json.loads(resp.read().decode("utf-8"))
            on_success_mainthread()
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")
            on_error_mainthread(f"Clé refusée ({e.code}) : {body[:150]}")
        except Exception as e:
            on_error_mainthread(f"Échec de connexion : {e}")

    @mainthread
    def on_success_mainthread():
        on_success()

    @mainthread
    def on_error_mainthread(msg):
        on_error(msg)

    threading.Thread(target=worker, daemon=True).start()


def analyze_label(image_paths, api_key, on_success, on_error):
    """Envoie les photos d'etiquette a Gemini et renvoie les champs du vin. v1 : origine."""
    def worker():
        try:
            parts = [{"text": PROMPT}]
            for path in image_paths:
                if not path or not os.path.exists(path):
                    continue
                with open(path, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("ascii")
                parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

            if len(parts) == 1:
                on_error_mainthread("Aucune photo valide à analyser.")
                return

            payload = {
                "contents": [{"parts": parts}],
                "generationConfig": {"temperature": 0.2},
            }
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-3.6-flash:generateContent?key={api_key}"
            )
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60, context=SSL_CONTEXT) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            candidates = data.get("candidates", [])
            if not candidates:
                on_error_mainthread("Réponse vide de l'API (photo peu lisible ?).")
                return
            text_block = candidates[0]["content"]["parts"][0]["text"]
            clean = text_block.strip().replace("```json", "").replace("```", "").strip()
            parsed = json.loads(clean)
            on_success_mainthread(parsed)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")
            on_error_mainthread(f"Erreur API ({e.code}) : {body[:200]}")
        except Exception as e:
            on_error_mainthread(f"Échec de l'analyse : {e}")

    @mainthread
    def on_success_mainthread(parsed):
        on_success(parsed)

    @mainthread
    def on_error_mainthread(msg):
        on_error(msg)

    threading.Thread(target=worker, daemon=True).start()


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

KV = """
#:import dp kivy.metrics.dp
#:set C_BG 0.953, 0.941, 0.922, 1
#:set C_SURF 0.984, 0.980, 0.969, 1
#:set C_TEXT 0.137, 0.122, 0.114, 1
#:set C_MUTED 0.137, 0.122, 0.114, 0.5
#:set C_LINE 0.137, 0.122, 0.114, 0.09
#:set C_ACC 0.478, 0.180, 0.227, 1
#:set C_ACC_DOWN 0.36, 0.13, 0.17, 1

<RoundCard@BoxLayout>:
    canvas.before:
        Color:
            rgba: C_SURF
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
        Color:
            rgba: C_LINE
        Line:
            rounded_rectangle: self.x, self.y, self.width, self.height, dp(12)
            width: 1

<StatCard@BoxLayout>:

<AccentBar@Widget>:
    bar_color: 0.6, 0.6, 0.6, 1
    size_hint_x: None
    width: dp(4)
    canvas:
        Color:
            rgba: self.bar_color
        Rectangle:
            pos: self.pos
            size: self.size

<StyledInput@TextInput>:
    background_normal: ''
    background_active: ''
    background_color: 0, 0, 0, 0
    foreground_color: C_TEXT
    hint_text_color: C_MUTED
    cursor_color: C_ACC
    padding: [dp(12), dp(14), dp(12), dp(14)]
    size_hint_y: None
    height: dp(48)
    multiline: False
    canvas.before:
        Color:
            rgba: C_SURF
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]
        Color:
            rgba: C_ACC if self.focus else C_LINE
        Line:
            rounded_rectangle: self.x, self.y, self.width, self.height, dp(10)
            width: 1

<PrimaryButton@Button>:
    background_normal: ''
    background_down: ''
    background_color: 0, 0, 0, 0
    color: 1, 1, 1, 1
    size_hint_y: None
    height: dp(48)
    canvas.before:
        Color:
            rgba: C_ACC_DOWN if self.state == 'down' else C_ACC
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]

<GhostButton@Button>:
    background_normal: ''
    background_down: ''
    background_color: 0, 0, 0, 0
    color: C_ACC
    size_hint_y: None
    height: dp(40)
    canvas.before:
        Color:
            rgba: (0.137, 0.122, 0.114, 0.06) if self.state == 'down' else (0, 0, 0, 0)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]
        Color:
            rgba: C_LINE
        Line:
            rounded_rectangle: self.x, self.y, self.width, self.height, dp(10)
            width: 1

<SpinnerOption>:
    background_normal: ''
    background_down: ''
    background_color: (0.92, 0.90, 0.87, 1) if self.state == 'down' else C_SURF
    color: C_TEXT
    size_hint_y: None
    height: dp(44)

<CardButton@ButtonBehavior+BoxLayout>:

<TabItem@ButtonBehavior+BoxLayout>:
    orientation: 'vertical'

<ClipBox@BoxLayout>:
    canvas.before:
        StencilPush
        Rectangle:
            pos: self.pos
            size: self.size
        StencilUse
    canvas.after:
        StencilUnUse
        Rectangle:
            pos: self.pos
            size: self.size
        StencilPop

<PhotoStrip@FloatLayout>:
    size_hint_y: None
    height: dp(208)
    Image:
        source: 'assets/vineyard_bg.jpg'
        allow_stretch: True
        keep_ratio: False
        size: self.parent.size
        pos: self.parent.pos
    Widget:
        size: self.parent.size
        pos: self.parent.pos
        canvas:
            Color:
                rgba: 0.137, 0.122, 0.114, 0.22
            Rectangle:
                pos: self.pos
                size: self.size
            Color:
                rgba: 0.137, 0.122, 0.114, 0.38
            Rectangle:
                pos: self.x, self.y
                size: self.width, self.height * 0.45
    Label:
        text: 'Ma Cave'
        font_name: 'Serif'
        font_size: dp(32)
        color: 1, 1, 1, 1
        halign: 'left'
        valign: 'middle'
        size_hint: None, None
        size: self.parent.width - dp(40), dp(40)
        text_size: self.size
        pos: self.parent.x + dp(20), self.parent.y + dp(16)

<SplashScreen>:
    FloatLayout:
        size: root.size
        pos: root.pos
        Image:
            source: 'assets/vineyard_bg.jpg'
            allow_stretch: True
            keep_ratio: False
            size: root.size
            pos: root.pos
        Widget:
            size: root.size
            pos: root.pos
            canvas:
                Color:
                    rgba: 0.137, 0.122, 0.114, 0.45
                Rectangle:
                    pos: self.pos
                    size: self.size
        BoxLayout:
            orientation: 'vertical'
            size: root.size
            pos: root.pos
            padding: dp(24)
            Widget:
            Label:
                text: 'Ma Cave'
                font_name: 'Serif'
                font_size: dp(44)
                color: 1, 1, 1, 1
                size_hint_y: None
                height: dp(60)
            Label:
                text: 'Suivi de cave à vin'
                font_size: dp(16)
                color: 1, 1, 1, 0.8
                size_hint_y: None
                height: dp(24)
            Widget:

<HomeScreen>:
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    ScrollView:
        do_scroll_x: False
        BoxLayout:
            id: home_content
            orientation: 'vertical'
            size_hint_y: None
            height: self.minimum_height

<CaveScreen>:
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: 'vertical'
        padding: [dp(20), dp(56), dp(20), 0]
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                id: cave_content
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(12)
                padding: [0, 0, 0, dp(100)]

<ScanScreen>:
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: 'vertical'
        padding: [dp(20), dp(56), dp(20), 0]
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                id: scan_content
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(16)
                padding: [0, 0, 0, dp(100)]

<ProfilScreen>:
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: 'vertical'
        padding: [dp(20), dp(56), dp(20), 0]
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                id: profil_content
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(16)
                padding: [0, 0, 0, dp(100)]
"""


class SplashScreen(Screen):
    """Ecran de demarrage (photo + titre). v1 : origine."""
    pass


class HomeScreen(Screen):
    """Ecran Accueil. v1 : origine."""
    pass


class CaveScreen(Screen):
    """Ecran Ma cave. v1 : origine."""
    def open_settings(self):
        """Ouvre le popup des parametres. v1 : origine."""
        App.get_running_app().show_settings_popup()


class ScanScreen(Screen):
    """Ecran Scanner / modification. v1 : origine."""
    pass


class ProfilScreen(Screen):
    """Ecran Profil. v1 : origine."""
    pass


class DetailScreen(Screen):
    def show_bottle(self, bottle):
        """Fiche d'une bouteille : photo, nom, statut + frise de garde, valeurs, note.
        v2 : refonte visuelle (Fraunces, frise, chiffres en serif, boutons arrondis)."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.floatlayout import FloatLayout
        from kivy.uix.scrollview import ScrollView
        from kivy.uix.image import Image as KivyImage
        from kivy.factory import Factory

        self.current_bottle = bottle
        self.clear_widgets()
        status, status_label = compute_status(bottle)

        root = BoxLayout(orientation="vertical")
        paint_bg(root, BG)

        photo_path = bottle.get("photo_path")
        header = FloatLayout(size_hint_y=None, height=dp(200))
        img_source = photo_path if (photo_path and os.path.exists(photo_path)) else 'assets/vineyard_bg.jpg'
        clip = Factory.ClipBox(size=header.size, pos=header.pos)
        header.bind(size=lambda w, v: setattr(clip, "size", v), pos=lambda w, v: setattr(clip, "pos", v))
        img = KivyImage(source=img_source, allow_stretch=True, keep_ratio=True,
                        size_hint=(None, None))

        def _fit_cover(*_a):
            if not img.texture:
                return
            tw, th = img.texture.size
            cw, ch = header.size
            if not (tw and th and cw and ch):
                return
            scale = max(cw / tw, ch / th)
            img.size = (tw * scale, th * scale)
            img.pos = (header.x + (cw - img.width) / 2, header.y + (ch - img.height) / 2)

        img.bind(texture=_fit_cover)
        header.bind(size=_fit_cover, pos=_fit_cover)
        clip.add_widget(img)
        header.add_widget(clip)

        overlay = Widget(size=header.size, pos=header.pos)
        with overlay.canvas:
            Color(0.137, 0.122, 0.114, 0.22)
            overlay_rect = Rectangle(pos=overlay.pos, size=overlay.size)
        overlay.bind(pos=lambda w, v: setattr(overlay_rect, "pos", v),
                     size=lambda w, v: setattr(overlay_rect, "size", v))
        header.bind(size=lambda w, v: setattr(overlay, "size", v), pos=lambda w, v: setattr(overlay, "pos", v))
        header.add_widget(overlay)

        back_btn = Button(text="Retour", size_hint=(None, None), size=(dp(80), dp(32)),
                          background_normal='', background_down='', background_color=(0, 0, 0, 0),
                          color=ON_ACCENT, font_size=dp(12))
        paint_bg(back_btn, (0.137, 0.122, 0.114, 0.45), radius=10)
        back_btn.bind(on_release=lambda *_: App.get_running_app().go_cave())

        def _position_back_btn(*_):
            back_btn.pos = (header.x + dp(16), header.top - dp(48))

        header.bind(pos=_position_back_btn, size=_position_back_btn)
        _position_back_btn()
        header.add_widget(back_btn)
        root.add_widget(header)

        scroll = ScrollView(do_scroll_x=False)
        content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12),
                            padding=[dp(20), dp(20), dp(20), dp(40)])
        content.bind(minimum_height=content.setter("height"))

        content.add_widget(text_label(bottle.get("nom", "?"), size=28, serif=True, wrap=True))
        sub = " · ".join(x for x in (bottle.get("appellation", ""), bottle.get("region", "")) if x)
        if sub:
            content.add_widget(text_label(sub, size=13, color=TEXT_MUTED, height=20))

        wtype = bottle.get("type") or "Autre"
        meta_parts = [TYPE_DISPLAY.get(wtype, wtype), bottle.get("cepage", ""), str(bottle.get("millesime", "") or "")]
        type_row = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        type_row.add_widget(Widget(size_hint_x=None, width=0))
        type_row.add_widget(status_dot(TYPE_COLORS.get(wtype, TYPE_COLORS["Autre"])))
        type_row.add_widget(text_label(" · ".join(p for p in meta_parts if p), size=13, color=TEXT_2))
        content.add_widget(type_row)

        status_card = Factory.RoundCard(orientation="vertical", size_hint_y=None,
                                        padding=dp(16), spacing=dp(12))
        status_card.bind(minimum_height=status_card.setter("height"))
        s_row = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        s_row.add_widget(status_dot(STATUS_COLORS[status]))
        s_row.add_widget(text_label(status_label, size=14, color=TEXT))
        status_card.add_widget(s_row)
        win = compute_window(bottle)
        if win:
            status_card.add_widget(frise_block(win[0], win[1], win[2], win[3], STATUS_COLORS[status]))
        content.add_widget(status_card)

        price_row = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(16), padding=[0, dp(12), 0, 0])
        hairline_below(price_row)

        def fig(value, caption, color=TEXT):
            box = BoxLayout(orientation="vertical")
            box.add_widget(text_label(value, size=22, serif=True, color=color, height=32))
            box.add_widget(text_label(caption, size=12, color=TEXT_MUTED, height=16))
            price_row.add_widget(box)

        if bottle.get("prix_paye"):
            fig(fmt_money(bottle["prix_paye"]), "Payé")
        if bottle.get("prix_estime"):
            fig(fmt_money(bottle["prix_estime"]), "Estimé")
        benefice = compute_benefice(bottle)
        if benefice is not None:
            sign = "+" if benefice >= 0 else ""
            fig(f'{sign}{benefice:g} €', "Plus-value",
                STATUS_COLORS["now"] if benefice >= 0 else STATUS_COLORS["late"])
        if price_row.children:
            content.add_widget(price_row)

        if bottle.get("note_ia"):
            content.add_widget(text_label("Note du sommelier", size=12, color=TEXT_MUTED, height=20))
            content.add_widget(text_label(bottle["note_ia"], size=13, color=TEXT_2, wrap=True))

        action_row = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(8), padding=[0, dp(16), 0, 0])
        edit_btn = Factory.PrimaryButton(text="Modifier")
        edit_btn.bind(on_release=lambda *_: App.get_running_app().start_edit(bottle))
        action_row.add_widget(edit_btn)
        share_btn = Factory.GhostButton(text="Partager", height=dp(48))
        share_btn.bind(on_release=lambda *_: share_bottle(bottle))
        action_row.add_widget(share_btn)
        content.add_widget(action_row)

        scroll.add_widget(content)
        root.add_widget(scroll)
        self.add_widget(root)


def export_cave_text(bottles):
    """Texte d'export de toute la cave (une bouteille par bloc). v1 : origine."""
    lines = ["Ma Cave - export", ""]
    for b in bottles:
        status, status_label = compute_status(b)
        lines.append(f'{b.get("nom","?")} {b.get("millesime","")} - {b.get("appellation","")}')
        lines.append(f'  {b.get("cepage","")} | {status_label}')
        if b.get("prix_paye") or b.get("prix_estime"):
            lines.append(f'  Payé : {b.get("prix_paye","-")} € | Estimé : {b.get("prix_estime","-")} €')
        lines.append("")
    return "\n".join(lines)


def share_text(title, text):
    """Partage un texte via la feuille de partage Android. v1 : origine."""
    try:
        from jnius import autoclass
        from android import mActivity
        Intent = autoclass('android.content.Intent')
        intent = Intent(Intent.ACTION_SEND)
        intent.setType("text/plain")
        intent.putExtra(Intent.EXTRA_TEXT, text)
        chooser = Intent.createChooser(intent, title)
        mActivity.startActivity(chooser)
    except Exception as e:
        print(f"Partage indisponible: {e}")


class WineApp(App):
    """Application : etat (bouteilles, reglages), navigation et construction des ecrans. v1 : origine."""
    def build(self):
        """Construit l'arbre de widgets, charge KV et donnees, planifie le passage au menu. v1 : origine."""
        self.title = "Ma Cave"
        self.bottles = load_bottles()
        self.settings = load_settings()
        self.pending_photo = None
        self.pending_photo_back = None
        self._pending_note_ia = ""
        self.analysis_result = None
        self.editing_bottle = None
        self.search_query = ""
        self.sort_mode = "Statut"
        self.photo_side = "Recto"

        self._request_android_permissions()

        Builder.load_string(KV)
        self.splash_screen = SplashScreen(name="splash")
        self.home_screen = HomeScreen(name="home")
        self.cave_screen = CaveScreen(name="cave")
        self.scan_screen = ScanScreen(name="scan")
        self.profil_screen = ProfilScreen(name="profil")
        self.detail_screen = DetailScreen(name="detail")

        sm = ScreenManager()
        self.sm = sm

        from kivy.uix.boxlayout import BoxLayout
        root_layout = BoxLayout(orientation="vertical")
        self.tab_bar_container = BoxLayout(size_hint_y=None, height=dp(64))

        for scr in (self.splash_screen, self.home_screen, self.cave_screen,
                    self.scan_screen, self.profil_screen, self.detail_screen):
            sm.add_widget(scr)

        root_layout.add_widget(sm)
        root_layout.add_widget(self.tab_bar_container)

        self.build_home_content()
        self.build_cave_content()
        self.build_scan_content()
        self.build_profil_content()
        self.rebuild_tab_bar()

        sm.bind(current=lambda *_: self.on_screen_change())
        self.on_screen_change()

        Clock.schedule_once(self._go_home_safe, 1.8)
        Window.bind(on_keyboard=self._on_android_back)
        return root_layout

    def _on_android_back(self, window, key, *args):
        """Bouton retour Android : fiche -> liste, scan -> annule, sinon accueil. v1 : origine."""
        if key != 27:
            return False
        if self.sm.current == "detail":
            self.go_cave()
            return True
        if self.sm.current == "scan":
            self.cancel_form()
            return True
        if self.sm.current != "home":
            self.sm.current = "home"
            return True
        return False

    def _request_android_permissions(self):
        """Demande camera et stockage sur Android (ignore hors Android). v1 : origine."""
        try:
            from android.permissions import request_permissions, Permission
            perms = []
            for name in ("CAMERA", "READ_MEDIA_IMAGES", "WRITE_EXTERNAL_STORAGE",
                         "READ_EXTERNAL_STORAGE"):
                p = getattr(Permission, name, None)
                if p:
                    perms.append(p)
            request_permissions(perms)
        except Exception as e:
            print(f"Permissions non demandees (normal hors Android) : {e}")

    def _go_home_safe(self, dt):
        """Passe du splash a l'accueil, popup d'erreur si plantage. v1 : origine."""
        try:
            self.sm.current = "home"
        except Exception:
            import traceback
            self._show_crash_popup(traceback.format_exc())

    def _show_crash_popup(self, text):
        """Popup d'erreur de demarrage. v2 : couleurs de l'app."""
        from kivy.uix.scrollview import ScrollView
        from kivy.uix.boxlayout import BoxLayout

        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(12))
        lbl = text_label(text, size=11, color=TEXT, wrap=True)
        sv = ScrollView()
        sv.add_widget(lbl)
        box.add_widget(sv)
        styled_popup("Erreur de démarrage", box, (0.95, 0.9)).open()

    def on_screen_change(self):
        """Masque la barre d'onglets sur splash/fiche, reconstruit l'accueil si besoin. v1 : origine."""
        if not hasattr(self, "tab_bar_container"):
            return
        try:
            hide = self.sm.current in ("detail", "splash")
            self.tab_bar_container.height = 0 if hide else dp(64)
            self.tab_bar_container.opacity = 0 if hide else 1
            self.tab_bar_container.disabled = hide
            self.rebuild_tab_bar()
            if self.sm.current == "home":
                self.build_home_content()
        except Exception:
            import traceback
            self._show_crash_popup(traceback.format_exc())

    # -- tab bar --------------------------------------------------------
    def rebuild_tab_bar(self):
        """Reconstruit la barre d'onglets (icone + libelle, actif en bordeaux). v1 : origine."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.factory import Factory

        self.tab_bar_container.clear_widgets()
        if self.tab_bar_container.height == 0:
            return

        bar = BoxLayout(orientation="horizontal", padding=[0, dp(8), 0, dp(4)])
        paint_bg(bar, SURFACE)
        with bar.canvas.after:
            Color(*LINE)
            bar_line = Rectangle(pos=(bar.x, bar.top - 1), size=(bar.width, 1))
        bar.bind(pos=lambda w, v: setattr(bar_line, "pos", (w.x, w.top - 1)),
                 size=lambda w, v: setattr(bar_line, "size", (w.width, 1)))

        current = self.sm.current

        def draw_icon(kind, color, size=dp(24)):
            from kivy.graphics import Line
            w = Widget(size_hint=(None, None), size=(size, size))

            def redraw(*_a):
                w.canvas.clear()
                x, y = w.pos
                s = size
                with w.canvas:
                    Color(*color)
                    if kind == "home":
                        Line(points=[x + s * 0.08, y + s * 0.42, x + s * 0.5, y + s * 0.88,
                                     x + s * 0.92, y + s * 0.42],
                             width=dp(1.5), joint="round", cap="round")
                        Line(rectangle=(x + s * 0.24, y + s * 0.08, s * 0.52, s * 0.42), width=dp(1.5))
                    elif kind == "list":
                        for frac, wfrac in ((0.72, 0.7), (0.48, 0.7), (0.24, 0.45)):
                            Rectangle(pos=(x + s * 0.16, y + s * frac - dp(2)),
                                      size=(s * wfrac, dp(4)))
                    elif kind == "camera":
                        Line(rectangle=(x + s * 0.08, y + s * 0.14, s * 0.84, s * 0.58), width=dp(1.5))
                        Rectangle(pos=(x + s * 0.34, y + s * 0.7), size=(s * 0.32, s * 0.14))
                        Line(circle=(x + s * 0.5, y + s * 0.43, s * 0.16), width=dp(1.5))
                    elif kind == "person":
                        Line(circle=(x + s * 0.5, y + s * 0.7, s * 0.16), width=dp(1.5))
                        Line(points=[
                            x + s * 0.18, y + s * 0.06,
                            x + s * 0.82, y + s * 0.06,
                            x + s * 0.66, y + s * 0.42,
                            x + s * 0.34, y + s * 0.42,
                        ], width=dp(1.5), close=True, joint="round")

            w.bind(pos=redraw, size=redraw)
            redraw()
            return w

        def make_item(icon_kind, text, screen_name, is_scan=False):
            """Onglet : icone + libelle, actif = bordeaux + petit trait. v2 : sans pastille."""
            active = current == screen_name
            item = Factory.TabItem(spacing=dp(4))
            tint = ACCENT if active else TEXT_MUTED

            icon_wrap = BoxLayout(size_hint_y=None, height=dp(24))
            icon_wrap.add_widget(Widget())
            icon_wrap.add_widget(draw_icon(icon_kind, tint, size=dp(22)))
            icon_wrap.add_widget(Widget())
            item.add_widget(icon_wrap)

            item.add_widget(text_label(text, size=11, color=tint, height=16, halign="center"))

            tick_row = BoxLayout(size_hint_y=None, height=dp(2))
            tick_row.add_widget(Widget())
            tick = Widget(size_hint=(None, 1), width=dp(16))
            if active:
                with tick.canvas:
                    Color(*ACCENT)
                    tick_rect = Rectangle(pos=tick.pos, size=tick.size)
                tick.bind(pos=lambda w, v: setattr(tick_rect, "pos", v),
                          size=lambda w, v: setattr(tick_rect, "size", v))
            tick_row.add_widget(tick)
            tick_row.add_widget(Widget())
            item.add_widget(tick_row)

            if is_scan:
                item.bind(on_release=lambda *_: self.open_scan_for_add())
            else:
                item.bind(on_release=lambda *_: setattr(self.sm, "current", screen_name))
            return item

        bar.add_widget(make_item("home", "Accueil", "home"))
        bar.add_widget(make_item("list", "Ma cave", "cave"))
        bar.add_widget(make_item("camera", "Scanner", "scan", is_scan=True))
        bar.add_widget(make_item("person", "Profil", "profil"))

        self.tab_bar_container.add_widget(bar)

    def go_cave(self):
        """Va a l'ecran Ma cave. v1 : origine."""
        self.sm.current = "cave"

    def open_scan_for_add(self):
        """Ouvre le formulaire d'ajout vide. v1 : origine."""
        self._reset_form_state()
        self.build_scan_content()
        self.sm.current = "scan"

    # -- HOME -------------------------------------------------------
    def build_home_content(self):
        """Accueil : photo + titre, repartition par type, 3 chiffres, 2 dernieres bouteilles.
        v2 : refonte visuelle."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.factory import Factory

        content = self.home_screen.ids.home_content
        content.clear_widgets()
        content.add_widget(Factory.PhotoStrip())

        body = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(16),
                         padding=[dp(20), dp(24), dp(20), dp(100)])
        body.bind(minimum_height=body.setter("height"))

        profile_card = Factory.RoundCard(orientation="vertical", size_hint_y=None,
                                         height=dp(88), padding=dp(16), spacing=dp(8))
        profile_card.add_widget(text_label("Répartition", size=12, color=TEXT_MUTED, height=16))

        breakdown = compute_type_breakdown(self.bottles) if self.bottles else []
        bar_row = BoxLayout(size_hint_y=None, height=dp(8), spacing=dp(2))
        for t, count, pct in breakdown:
            seg = Widget()
            seg.size_hint_x = max(pct, 4) / 100
            with seg.canvas:
                Color(*TYPE_COLORS.get(t, TYPE_COLORS["Autre"]))
                rect = RoundedRectangle(pos=seg.pos, size=seg.size, radius=[dp(4)])
            seg.bind(pos=lambda w, v, r=rect: setattr(r, "pos", v),
                     size=lambda w, v, r=rect: setattr(r, "size", v))
            bar_row.add_widget(seg)
        if not breakdown:
            paint_bg(bar_row, LINE, radius=4)
        profile_card.add_widget(bar_row)

        legend = BoxLayout(size_hint_y=None, height=dp(16), spacing=dp(12))
        for t, count, pct in breakdown[:4]:
            legend.add_widget(text_label(f"{TYPE_DISPLAY.get(t, t)} {pct} %", size=12, color=TEXT_2))
        profile_card.add_widget(legend)
        body.add_widget(profile_card)

        total = len(self.bottles)
        ready = sum(1 for b in self.bottles if compute_status(b)[0] == "now")
        late = sum(1 for b in self.bottles if compute_status(b)[0] == "late")

        stats_row = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(12))

        def stat(value, label_text):
            box = BoxLayout(orientation="vertical", padding=[0, dp(8), 0, 0])
            hairline_below(box, top=True)
            box.add_widget(text_label(str(value), size=28, serif=True, height=36))
            box.add_widget(text_label(label_text, size=12, color=TEXT_MUTED, height=16))
            return box

        stats_row.add_widget(stat(total, "Bouteilles"))
        stats_row.add_widget(stat(ready, "À boire"))
        stats_row.add_widget(stat(late, "Passées"))
        body.add_widget(stats_row)

        body.add_widget(text_label("Récemment ajoutées", size=12, color=TEXT_MUTED, height=16))

        if not self.bottles:
            body.add_widget(text_label("Aucune bouteille pour l'instant", size=13,
                                       color=TEXT_MUTED, height=40))
        else:
            rows = BoxLayout(orientation="vertical", size_hint_y=None)
            rows.bind(minimum_height=rows.setter("height"))
            for bottle in self.bottles[:2]:
                rows.add_widget(self._build_compact_row(bottle))
            body.add_widget(rows)

        content.add_widget(body)

    def _bottle_row(self, bottle, deletable):
        """Ligne de bouteille : vignette, nom, statut, meta, prix, frise de garde.
        Commune a l'accueil et a la liste. v2 : creation (fusionne les 2 anciennes cartes)."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.image import Image as KivyImage
        from kivy.factory import Factory

        status, status_label = compute_status(bottle)
        win = compute_window(bottle)
        row = Factory.CardButton(orientation="horizontal", size_hint_y=None,
                                 height=dp(100) if win else dp(64),
                                 padding=[0, dp(12), 0, dp(12)], spacing=dp(12))
        row.bind(on_release=lambda *_: self.open_detail(bottle))
        hairline_below(row)

        photo_path = bottle.get("photo_path")
        has_photo = photo_path and os.path.exists(photo_path)
        thumb = Factory.ClipBox(size_hint=(None, None), size=(dp(36), dp(40)))
        paint_bg(thumb, TYPE_COLORS.get(bottle.get("type") or "Autre", TYPE_COLORS["Autre"]), radius=6)
        if has_photo:
            thumb.add_widget(KivyImage(source=photo_path, allow_stretch=True, keep_ratio=False))
        thumb_col = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(36))
        thumb_col.add_widget(thumb)
        thumb_col.add_widget(Widget())
        row.add_widget(thumb_col)

        info = BoxLayout(orientation="vertical", spacing=dp(4))
        top_row = BoxLayout(size_hint_y=None, height=dp(20), spacing=dp(8))
        top_row.add_widget(text_label(bottle.get("nom", "?"), size=15, color=TEXT, shorten=True))
        st_box = BoxLayout(size_hint_x=None, width=dp(88), spacing=dp(6))
        dot_col = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(8))
        dot_col.add_widget(Widget())
        dot_col.add_widget(status_dot(STATUS_COLORS[status]))
        dot_col.add_widget(Widget())
        st_box.add_widget(dot_col)
        st_box.add_widget(text_label(STATUS_SHORT[status], size=12, color=TEXT_2))
        top_row.add_widget(st_box)
        info.add_widget(top_row)

        meta_parts = [bottle.get("appellation", ""), bottle.get("millesime", "")]
        meta = " · ".join(str(p) for p in meta_parts if p)
        benefice = compute_benefice(bottle)
        price_color = TEXT_MUTED
        if benefice is not None:
            price_txt = f'{"+" if benefice >= 0 else ""}{benefice:g} €'
            price_color = STATUS_COLORS["now"] if benefice >= 0 else STATUS_COLORS["late"]
        elif bottle.get("prix_estime"):
            price_txt = fmt_money(bottle["prix_estime"])
        elif bottle.get("prix_paye"):
            price_txt = fmt_money(bottle["prix_paye"])
        else:
            price_txt = ""
        meta_row = BoxLayout(size_hint_y=None, height=dp(16), spacing=dp(8))
        meta_row.add_widget(text_label(meta, size=12, color=TEXT_MUTED, shorten=True))
        if price_txt:
            meta_row.add_widget(text_label(price_txt, size=12, color=price_color, halign="right",
                                           height=None))
            meta_row.children[0].size_hint_x = None
            meta_row.children[0].width = dp(72)
        info.add_widget(meta_row)

        if win:
            info.add_widget(frise_block(win[0], win[1], win[2], win[3], STATUS_COLORS[status]))
        row.add_widget(info)

        if deletable:
            del_btn = Button(text="×", size_hint=(None, None), size=(dp(32), dp(32)),
                             background_normal='', background_down='', background_color=(0, 0, 0, 0),
                             color=TEXT_MUTED, font_size=dp(20))
            del_btn.bind(on_release=lambda *_: self.remove_bottle(bottle))
            del_col = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(32))
            del_col.add_widget(del_btn)
            del_col.add_widget(Widget())
            row.add_widget(del_col)
        return row

    def _build_compact_row(self, bottle):
        """Ligne accueil (sans suppression). v2 : delegue a _bottle_row."""
        return self._bottle_row(bottle, deletable=False)

    # -- CAVE (list, search, sort) ------------------------------------
    def build_cave_content(self):
        """Ecran Ma cave : titre, recherche, tri, liste. v2 : refonte visuelle."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.factory import Factory

        content = self.cave_screen.ids.cave_content
        content.clear_widgets()

        head = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        head.add_widget(text_label("Ma cave", size=28, serif=True))
        head.add_widget(text_label(str(len(self.bottles)), size=14, color=TEXT_MUTED,
                                   halign="right"))
        head.children[0].size_hint_x = None
        head.children[0].width = dp(48)
        content.add_widget(head)

        search_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        search_input = Factory.StyledInput(hint_text="Rechercher", text=self.search_query)
        search_input.bind(text=lambda w, v: self._on_search_change(v))
        search_row.add_widget(search_input)
        sort_spinner = Spinner(text=self.sort_mode, values=["Statut", "Nom", "Prix", "Millésime"],
                               size_hint_x=None, width=dp(112), background_normal='',
                               background_down='', background_color=(0, 0, 0, 0), color=TEXT,
                               font_size=dp(14))
        paint_bg(sort_spinner, SURFACE, radius=10, line=True)
        sort_spinner.bind(text=lambda w, v: self._on_sort_change(v))
        search_row.add_widget(sort_spinner)
        content.add_widget(search_row)

        self.list_container = BoxLayout(orientation="vertical", size_hint_y=None)
        self.list_container.bind(minimum_height=self.list_container.setter("height"))
        content.add_widget(self.list_container)

        self.refresh_list()

    def _on_search_change(self, value):
        """Memorise la recherche et rafraichit la liste. v1 : origine."""
        self.search_query = value
        self.refresh_list()

    def _on_sort_change(self, value):
        """Memorise le mode de tri et rafraichit la liste. v1 : origine."""
        self.sort_mode = value
        self.refresh_list()

    def refresh_list(self):
        """Reconstruit la liste filtree/triee. v2 : textes accentues, sans point final."""
        self.list_container.clear_widgets()
        filtered = [b for b in self.bottles if matches_search(b, self.search_query)]
        ordered = sort_bottles(filtered, self.sort_mode)

        if not self.bottles:
            self.list_container.add_widget(text_label("Aucune bouteille pour l'instant", size=13,
                                                      color=TEXT_MUTED, height=64))
            return
        if not ordered:
            self.list_container.add_widget(text_label("Aucun résultat", size=13,
                                                      color=TEXT_MUTED, height=64))
            return
        for bottle in ordered:
            self.list_container.add_widget(self.build_bottle_card(bottle))

    def build_bottle_card(self, bottle):
        """Ligne de la liste (avec suppression). v2 : delegue a _bottle_row."""
        return self._bottle_row(bottle, deletable=True)

    def open_detail(self, bottle):
        """Ouvre la fiche d'une bouteille. v1 : origine."""
        self.detail_screen.show_bottle(bottle)
        self.sm.current = "detail"

    def remove_bottle(self, bottle):
        """Supprime une bouteille, ses photos, puis rafraichit les ecrans. v1 : origine."""
        for key in ("photo_path", "photo_path_back"):
            p = bottle.get(key)
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass
        self.bottles.remove(bottle)
        save_bottles(self.bottles)
        self.build_cave_content()
        if self.sm.current == "home":
            self.build_home_content()

    # -- SCAN (add / edit) --------------------------------------------
    def build_scan_content(self):
        """Construit le formulaire d'ajout / modification (photos, champs, apercu IA). v1 : origine."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.factory import Factory

        content = self.scan_screen.ids.scan_content
        content.clear_widgets()
        is_edit = self.editing_bottle is not None

        title_text = "Modifier la bouteille" if is_edit else "Scanner une étiquette"
        content.add_widget(text_label(title_text, size=28, serif=True, height=40))

        photo_card = Factory.RoundCard(orientation="vertical", size_hint_y=None,
                                        padding=dp(16), spacing=dp(12))
        photo_card.bind(minimum_height=photo_card.setter("height"))

        side_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))

        def side_btn(label_text, side_value):
            active = self.photo_side == side_value
            btn = Factory.PrimaryButton(text=label_text) if active else Factory.GhostButton(text=label_text)
            btn.height = dp(40)
            btn.bind(on_release=lambda *_: self._set_photo_side(side_value))
            return btn

        side_row.add_widget(side_btn("Recto", "Recto"))
        side_row.add_widget(side_btn("Verso", "Verso"))
        photo_card.add_widget(side_row)

        current_photo = self.pending_photo_back if self.photo_side == "Verso" else self.pending_photo
        drop_zone = Factory.ClipBox(size_hint_y=None, height=dp(192))
        paint_bg(drop_zone, BG, radius=10)
        if current_photo and os.path.exists(current_photo):
            from kivy.uix.image import Image as KivyImage
            img = KivyImage(source=current_photo, allow_stretch=True, keep_ratio=True)
            drop_zone.add_widget(img)
        else:
            placeholder = BoxLayout(orientation="vertical")
            placeholder.add_widget(text_label("Aucune photo pour l'instant", size=13,
                                              color=TEXT_MUTED, halign="center"))
            drop_zone.add_widget(placeholder)
        photo_card.add_widget(drop_zone)

        photo_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        camera_btn = Factory.PrimaryButton(text="Prendre une photo")
        camera_btn.bind(on_release=lambda *_: self.take_photo())
        photo_row.add_widget(camera_btn)
        gallery_btn = Factory.GhostButton(text="Galerie", size_hint_x=None, width=dp(96))
        gallery_btn.height = dp(48)
        gallery_btn.bind(on_release=lambda *_: self.pick_photo())
        photo_row.add_widget(gallery_btn)
        photo_card.add_widget(photo_row)

        self.photo_status_label = text_label(self._photo_status_text(), size=12,
                                             color=TEXT_MUTED, height=16)
        photo_card.add_widget(self.photo_status_label)

        if is_edit:
            analyze_btn = Factory.PrimaryButton(text="Analyser l'étiquette")
            analyze_btn.bind(on_release=lambda *_: self.analyze_photo())
            photo_card.add_widget(analyze_btn)

        content.add_widget(photo_card)

        show_preview = (not is_edit) and self.analysis_result
        self.inputs = {}

        content.add_widget(text_label("Type de vin", size=12, color=TEXT_MUTED, height=16))
        self.type_spinner = Spinner(text="Rouge", values=[TYPE_DISPLAY.get(t, t) for t in TYPE_OPTIONS], size_hint_y=None,
                                     height=dp(48), background_normal='', background_down='',
                                     background_color=(0, 0, 0, 0), color=TEXT, font_size=dp(14))
        paint_bg(self.type_spinner, SURFACE, radius=10, line=True)
        content.add_widget(self.type_spinner)

        if show_preview:
            preview_card = Factory.RoundCard(orientation="vertical", size_hint_y=None,
                                              padding=dp(16), spacing=dp(4))
            preview_card.bind(minimum_height=preview_card.setter("height"))
            preview_card.add_widget(text_label("Aperçu de l'analyse", size=12, color=TEXT_MUTED,
                                               height=20))
            self.build_analysis_preview(preview_card)
            content.add_widget(preview_card)

            prix_paye_input = Factory.StyledInput(hint_text="Prix payé (€)")
            self.inputs["prix_paye"] = prix_paye_input
            content.add_widget(prix_paye_input)
        else:
            form_card = Factory.RoundCard(orientation="vertical", size_hint_y=None,
                                           padding=dp(16), spacing=dp(8))
            form_card.bind(minimum_height=form_card.setter("height"))

            for key, hint in [
                ("nom", "Nom du vin / domaine"),
                ("appellation", "Appellation"),
                ("millesime", "Millésime"),
                ("cepage", "Cépage"),
                ("region", "Région"),
                ("garde_min", "Garde min (ans)"),
                ("garde_max", "Garde max (ans)"),
                ("prix_paye", "Prix payé (€)"),
                ("prix_estime", "Prix estimé (€)"),
            ]:
                ti = Factory.StyledInput(hint_text=hint)
                self.inputs[key] = ti
                form_card.add_widget(ti)
            content.add_widget(form_card)

        save_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        save_text = "Enregistrer les modifications" if is_edit else "Ajouter à la cave"
        add_btn = Factory.PrimaryButton(text=save_text)
        add_btn.bind(on_release=lambda *_: self.add_bottle())
        save_row.add_widget(add_btn)
        cancel_btn = Factory.GhostButton(text="Annuler", size_hint_x=None, width=dp(96))
        cancel_btn.height = dp(48)
        cancel_btn.bind(on_release=lambda *_: self.cancel_form())
        save_row.add_widget(cancel_btn)
        content.add_widget(save_row)

        if is_edit:
            for key, ti in self.inputs.items():
                ti.text = str(self.editing_bottle.get(key, "") or "")
            _t = self.editing_bottle.get("type", "Rouge")
            self.type_spinner.text = TYPE_DISPLAY.get(_t, _t)

    def _set_photo_side(self, side):
        """Bascule Recto/Verso et reconstruit le formulaire. v1 : origine."""
        self.photo_side = side
        self.build_scan_content()

    def build_analysis_preview(self, container):
        """Resume de l'analyse IA dans la carte d'apercu. v2 : refonte visuelle."""
        a = self.analysis_result

        def row(label_text, value):
            if not value:
                return
            container.add_widget(text_label(f"{label_text} : {value}", size=13, color=TEXT_2,
                                            height=20))

        container.add_widget(text_label(str(a.get("nom") or "?"), size=20, serif=True, height=32))
        row("Appellation", a.get("appellation"))
        row("Millésime", a.get("millesime"))
        row("Cépage", a.get("cepage"))
        row("Région", a.get("region"))
        if a.get("garde_min") or a.get("garde_max"):
            row("Garde", f'{a.get("garde_min") or "?"}-{a.get("garde_max") or "?"} ans')
        if a.get("prix_estime"):
            row("Prix estimé", fmt_money(a["prix_estime"]))
        if a.get("note_ia"):
            container.add_widget(text_label(str(a["note_ia"]), size=12, color=TEXT_MUTED, wrap=True))

    def _photo_status_text(self):
        """Texte d'etat des photos recto/verso. v1 : origine."""
        front = "prêt" if self.pending_photo and os.path.exists(self.pending_photo) else "manquant"
        back = "prêt" if self.pending_photo_back and os.path.exists(self.pending_photo_back) else "aucun"
        return f"Recto : {front}  ·  Verso : {back}"

    def start_edit(self, bottle):
        """Ouvre le formulaire en modification pour une bouteille. v1 : origine."""
        self.editing_bottle = bottle
        self.analysis_result = None
        self.photo_side = "Recto"
        self.build_scan_content()
        self.pending_photo = bottle.get("photo_path")
        self.pending_photo_back = bottle.get("photo_path_back")
        self._pending_note_ia = bottle.get("note_ia", "")
        self.photo_status_label.text = self._photo_status_text()
        self.sm.current = "scan"

    def cancel_form(self):
        """Annule le formulaire et revient a la liste. v1 : origine."""
        self._reset_form_state()
        self.sm.current = "cave"

    # -- photo picking / analysis -------------------------------------
    def take_photo(self):
        """Lance l'appareil photo pour la face courante. v1 : origine."""
        self.photo_status_label.text = "Ouverture de l'appareil photo..."
        target = _new_temp_photo_path("back" if self.photo_side == "Verso" else "front")

        def on_captured(path):
            if self.photo_side == "Verso":
                self.pending_photo_back = path
            else:
                self.pending_photo = path
            self.build_scan_content()
            if self.editing_bottle is None and self.pending_photo:
                self.analyze_photo()

        def on_error(msg):
            self.photo_status_label.text = msg

        open_camera(target, on_captured, on_error)

    def pick_photo(self):
        """Lance la galerie pour la face courante. v1 : origine."""
        self.photo_status_label.text = "Ouverture de la galerie..."
        target = _new_temp_photo_path("back" if self.photo_side == "Verso" else "front")

        def on_picked(path):
            if self.photo_side == "Verso":
                self.pending_photo_back = path
            else:
                self.pending_photo = path
            self.build_scan_content()
            if self.editing_bottle is None and self.pending_photo:
                self.analyze_photo()

        def on_error(msg):
            self.photo_status_label.text = msg

        pick_image_from_gallery(target, on_picked, on_error)

    def analyze_photo(self):
        """Lance l'analyse IA des photos et gere les messages d'etat. v1 : origine."""
        if not self.pending_photo:
            self.photo_status_label.text = "Choisissez d'abord une photo recto"
            return
        api_key = self.settings.get("api_key", "").strip()
        if not api_key:
            self.photo_status_label.text = "Ajoutez votre clé API (onglet Profil)"
            return

        self.photo_status_label.text = "Analyse en cours..."

        def on_success(parsed):
            if self.editing_bottle is not None:
                self.photo_status_label.text = "Analyse terminée"
                mapping = ["nom", "appellation", "millesime", "cepage", "region",
                           "garde_min", "garde_max", "prix_estime"]
                for key in mapping:
                    val = parsed.get(key)
                    if val not in (None, ""):
                        self.inputs[key].text = str(val)
                self._pending_note_ia = parsed.get("note_ia", "")
                return

            meaningful = any(str(parsed.get(k) or "").strip()
                              for k in ("nom", "appellation", "millesime", "cepage"))
            if meaningful:
                self.analysis_result = parsed
                self.build_scan_content()
                self.photo_status_label.text = "Analyse terminée"
            else:
                self.analysis_result = None
                self.build_scan_content()
                self.photo_status_label.text = "Analyse peu concluante, complétez manuellement"
                mapping = ["nom", "appellation", "millesime", "cepage", "region",
                           "garde_min", "garde_max", "prix_estime"]
                for key in mapping:
                    val = parsed.get(key)
                    if val not in (None, "") and key in self.inputs:
                        self.inputs[key].text = str(val)
                self._pending_note_ia = parsed.get("note_ia", "")

        def on_error(msg):
            self.photo_status_label.text = msg
            self.build_scan_content()

        analyze_label([self.pending_photo, self.pending_photo_back], api_key, on_success, on_error)

    # -- persistence helpers ---------------------------------------
    def _persist_photo(self, pending_path, suffix):
        """Deplace une photo temporaire vers le dossier photos. v1 : origine."""
        if not pending_path or not os.path.exists(pending_path):
            return None
        if os.path.dirname(pending_path) == PHOTOS_DIR:
            return pending_path
        permanent_path = os.path.join(PHOTOS_DIR, f"bottle_{int(time.time()*1000)}_{suffix}.jpg")
        try:
            with open(pending_path, "rb") as src, open(permanent_path, "wb") as dst:
                dst.write(src.read())
            return permanent_path
        except Exception:
            return None

    def _reset_form_state(self):
        """Remet a zero l'etat du formulaire (photos, analyse, edition). v1 : origine."""
        self.pending_photo = None
        self.pending_photo_back = None
        self._pending_note_ia = ""
        self.analysis_result = None
        self.editing_bottle = None
        self.photo_side = "Recto"

    # -- CRUD -----------------------------------------------------------
    def add_bottle(self):
        """Valide le formulaire : cree ou met a jour la bouteille et l'enregistre. v1 : origine."""
        using_preview = (not self.editing_bottle) and self.analysis_result

        if using_preview:
            a = self.analysis_result
            nom = str(a.get("nom") or "").strip()
            if not nom:
                self.photo_status_label.text = "Analyse incomplète : nom manquant"
                return
            bottle = {
                "nom": nom,
                "appellation": str(a.get("appellation") or ""),
                "millesime": str(a.get("millesime") or ""),
                "cepage": str(a.get("cepage") or ""),
                "region": str(a.get("region") or ""),
                "garde_min": str(a.get("garde_min") or ""),
                "garde_max": str(a.get("garde_max") or ""),
                "prix_estime": str(a.get("prix_estime") or ""),
                "prix_paye": self.inputs["prix_paye"].text.strip(),
            }
            bottle["note_ia"] = a.get("note_ia", "")
        else:
            nom = self.inputs["nom"].text.strip()
            if not nom:
                self.photo_status_label.text = "Indiquez au moins un nom de vin"
                return
            bottle = {k: ti.text.strip() for k, ti in self.inputs.items()}
            bottle["note_ia"] = self._pending_note_ia

        bottle["type"] = TYPE_KEY.get(self.type_spinner.text, self.type_spinner.text)

        front_path = self._persist_photo(self.pending_photo, "front")
        if front_path:
            bottle["photo_path"] = front_path
        elif self.editing_bottle:
            bottle["photo_path"] = self.editing_bottle.get("photo_path")

        back_path = self._persist_photo(self.pending_photo_back, "back")
        if back_path:
            bottle["photo_path_back"] = back_path
        elif self.editing_bottle:
            bottle["photo_path_back"] = self.editing_bottle.get("photo_path_back")

        if self.editing_bottle is not None:
            idx = self.bottles.index(self.editing_bottle)
            self.bottles[idx] = bottle
        else:
            self.bottles.insert(0, bottle)

        save_bottles(self.bottles)
        self._reset_form_state()
        self.build_cave_content()
        self.build_home_content()
        self.sm.current = "cave"

    # -- PROFIL -------------------------------------------------------
    def build_profil_content(self):
        """Profil : carte identité, réglages (clé API, unité, export). v2 : refonte visuelle."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.factory import Factory

        content = self.profil_screen.ids.profil_content
        content.clear_widgets()

        content.add_widget(text_label("Profil", size=28, serif=True, height=40))

        user_card = Factory.RoundCard(orientation="horizontal", size_hint_y=None,
                                      height=dp(80), padding=dp(16), spacing=dp(16))
        avatar = Widget(size_hint=(None, None), size=(dp(48), dp(48)))
        with avatar.canvas:
            Color(*ACCENT)
            av_rect = RoundedRectangle(pos=avatar.pos, size=avatar.size, radius=[dp(24)])
        avatar.bind(pos=lambda w, v: setattr(av_rect, "pos", v),
                    size=lambda w, v: setattr(av_rect, "size", v))
        av_label = text_label("MC", size=16, serif=True, color=ON_ACCENT, halign="center")
        av_label.pos = avatar.pos
        av_label.size = avatar.size
        avatar.bind(pos=lambda w, v: setattr(av_label, "pos", v),
                    size=lambda w, v: setattr(av_label, "size", v))
        avatar.add_widget(av_label)
        user_card.add_widget(avatar)
        user_info = BoxLayout(orientation="vertical")
        user_info.add_widget(text_label("Ma Cave", size=18, serif=True))
        count = len(self.bottles)
        user_info.add_widget(text_label(f"{count} bouteille{'s' if count > 1 else ''} suivie{'s' if count > 1 else ''}",
                                        size=12, color=TEXT_MUTED))
        user_card.add_widget(user_info)
        content.add_widget(user_card)

        content.add_widget(text_label("Réglages", size=12, color=TEXT_MUTED, height=16))

        settings_box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(3 * 56))

        def setting_row(label_text, value_text, value_color, on_press=None):
            row = Factory.CardButton(orientation="horizontal", size_hint_y=None, height=dp(56),
                                     padding=[0, 0])
            hairline_below(row)
            row.add_widget(text_label(label_text, size=14, color=TEXT))
            val_lbl = text_label(value_text, size=13, color=value_color, halign="right")
            val_lbl.size_hint_x = None
            val_lbl.width = dp(120)
            row.add_widget(val_lbl)
            if on_press:
                row.bind(on_release=lambda *_: on_press())
            return row

        has_key = bool(self.settings.get("api_key", "").strip())
        settings_box.add_widget(setting_row(
            "Clé API (analyse IA)", "Connectée" if has_key else "Non configurée",
            STATUS_COLORS["now"] if has_key else STATUS_COLORS["late"],
            on_press=self.show_settings_popup))
        settings_box.add_widget(setting_row("Unité de prix", "€", TEXT_MUTED))
        settings_box.add_widget(setting_row(
            "Exporter la cave", "›", ACCENT,
            on_press=lambda: share_text("Exporter Ma Cave", export_cave_text(self.bottles))))

        content.add_widget(settings_box)

    # -- settings popup ---------------------------------------------
    def show_settings_popup(self):
        """Popup de saisie / test de la clé API Gemini. v2 : refonte visuelle."""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.factory import Factory

        box = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(16))
        box.add_widget(text_label("Clé API Gemini (gratuite)", size=14, color=TEXT, height=24))
        key_input = Factory.StyledInput(text=self.settings.get("api_key", ""), password=True)
        box.add_widget(key_input)
        box.add_widget(text_label(
            "Obtenue gratuitement sur aistudio.google.com/apikey. Stockée sur ce téléphone.",
            size=12, color=TEXT_MUTED, wrap=True))

        test_status = text_label("", size=12, color=TEXT, height=32)
        box.add_widget(test_status)

        btn_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        test_btn = Factory.GhostButton(text="Tester la clé", height=dp(48))
        save_btn = Factory.PrimaryButton(text="Enregistrer")
        btn_row.add_widget(test_btn)
        btn_row.add_widget(save_btn)
        box.add_widget(btn_row)

        popup = styled_popup("Paramètres", box, (0.9, 0.55))

        def do_test(*_):
            key = key_input.text.strip()
            if not key:
                test_status.text = "Entrez d'abord une clé"
                return
            test_status.color = TEXT
            test_status.text = "Test en cours"

            def on_success():
                test_status.text = "Clé valide, connexion OK"
                test_status.color = STATUS_COLORS["now"]

            def on_error(msg):
                test_status.text = msg
                test_status.color = STATUS_COLORS["late"]

            test_api_key(key, on_success, on_error)

        def do_save(*_):
            self.settings["api_key"] = key_input.text.strip()
            save_settings(self.settings)
            popup.dismiss()
            self.build_profil_content()

        test_btn.bind(on_release=do_test)
        save_btn.bind(on_release=do_save)
        popup.open()


def styled_popup(title, content, size_hint):
    """Popup aux couleurs de l'app. v2 : creation."""
    return Popup(title=title, content=content, size_hint=size_hint, title_color=TEXT,
                 title_size=dp(16), separator_color=LINE, background='',
                 background_color=SURFACE)


if __name__ == "__main__":
    Window.clearcolor = BG
    WineApp().run()
