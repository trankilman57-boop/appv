# CARTE_PROJET - Ma Cave (Kivy, Android)

## Fichiers
- `main.py` : appli entiere. Ordre : journal, imports, variables (chemins, constantes, PROMPT, KV), fonctions, classes, appels.
- `theme.py` : jetons de design, polices, aides UI, widget frise. Aucune dependance vers main.py.
- `buildozer.spec` (racine) : v0.2, `ttf` dans include_exts.
- `.github/workflows/build.yml` : build APK a chaque push sur `main` (artifact macave-apk). Etape "Prepare Android SDK" : installe build-tools 34.0.0 (contourne build-tools 38.0.0rc2 introuvable).
- `assets/fonts/` : Fraunces_72pt-Regular, IBMPlexSans-Regular, IBMPlexSans-Medium.
- `assets/vineyard_bg.jpg`. A la racine : `icon.png`, `presplash.jpg`, `debug.keystore`.
- `CARTE_PROJET.md`, `RESUME_SESSION.md`.

## theme.py
- Variables : BG, SURFACE, TEXT, TEXT_2, TEXT_MUTED, LINE, ACCENT (#7A2E3A), ON_ACCENT, STATUS_COLORS, STATUS_SHORT, TYPE_COLORS, SERIF ("Serif").
- `_register_fonts()` : Plex remplace "Roboto" (bold = Medium) ; "Serif" = Fraunces (repli Plex puis Roboto).
- `text_label(text,size,color,serif,bold,height,halign,wrap,shorten)`, `paint_bg(widget,color,radius,line)`, `hairline_below(widget,top)`, `status_dot(color,diameter)`.
- `FriseGarde(debut_vin,w0,w1,now,color)`, `frise_block(debut_vin,w0,w1,now,color)`.

## main.py - variables
APP_DIR, DATA_FILE, SETTINGS_FILE, PHOTOS_DIR, SSL_CONTEXT, STATUS_ORDER, TYPE_OPTIONS, TYPE_DISPLAY (Rose->Rosé, Petillant->Pétillant), TYPE_KEY (inverse), PROMPT (Gemini), KV.

## main.py - fonctions
Donnees : `_new_temp_photo_path(suffix)`, `load_bottles()`, `save_bottles(bottles)`, `load_settings()`, `save_settings(settings)`.
Calculs : `compute_status(bottle)`, `compute_window(bottle)` (annees absolues de la frise), `fmt_money(value)`, `compute_benefice(bottle)`, `compute_type_breakdown(bottles)`, `compute_top_terms(bottles,field,top_n)`, `matches_search(bottle,query)`, `sort_bottles(bottles,mode)`.
Android : `open_camera(temp_path,on_captured,on_error)`, `pick_image_from_gallery(temp_path,on_picked,on_error)`, `_save_uri_to_file(uri,dest_path)`, `share_bottle(bottle)`, `export_cave_text(bottles)`, `share_text(title,text)`.
IA : `test_api_key(api_key,on_success,on_error)`, `analyze_label(image_paths,api_key,on_success,on_error)`.
UI : `styled_popup(title,content,size_hint)`.

## main.py - classes
- `SplashScreen`, `HomeScreen`, `CaveScreen.open_settings()`, `ScanScreen`, `ProfilScreen` (coquilles ; contenu construit par WineApp).
- `DetailScreen.show_bottle(bottle)` : fiche.
- `WineApp` : `build`, `_on_android_back`, `_request_android_permissions`, `_go_home_safe`, `_show_crash_popup`, `on_screen_change`, `rebuild_tab_bar`, `go_cave`, `open_scan_for_add`, `build_home_content`, `_bottle_row(bottle,deletable)` (ligne commune), `_build_compact_row`, `build_cave_content`, `refresh_list`, `build_bottle_card`, `open_detail`, `remove_bottle`, `build_scan_content`, `_set_photo_side`, `build_analysis_preview`, `_photo_status_text`, `start_edit`, `cancel_form`, `take_photo`, `pick_photo`, `analyze_photo`, `_persist_photo`, `_reset_form_state`, `add_bottle`, `build_profil_content`, `show_settings_popup`.
- KV : RoundCard, StatCard, AccentBar, StyledInput, PrimaryButton, GhostButton, SpinnerOption, CardButton, TabItem, ClipBox, PhotoStrip, ecrans.

## Pieges connus
- Cles de donnees `type` (Rose, Petillant) inchangees : seuls les libelles changent (TYPE_DISPLAY / TYPE_KEY).
- Police variable (`[wght]`) mal geree par Kivy : TTF statiques seulement. `ttf` doit rester dans `source.include_exts`.
- Jetons de couleur dupliques : `#:set C_*` dans KV = theme.py. Les modifier ensemble.
- Build CI : build-tools 34.0.0 installe a part (voir workflow). Sans cela, "Aidl not found".
- Pas de Kivy en dev : tests de donnees seuls (stubs). Rendu a valider sur APK.
