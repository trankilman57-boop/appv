# CARTE_PROJET - Ma Cave (Kivy, Android)

## Fichiers
- `main.py` : appli entiere. Donnees, calculs, Android (camera/galerie/partage), IA Gemini, KV, ecrans, WineApp.
- `theme.py` : jetons de design (couleurs, statuts, polices), aides UI, widget frise. Aucune dependance vers main.py.
- `buildozer.spec` : v0.2, `ttf` dans include_exts (polices embarquees).
- `.github/workflows/build.yml` : build APK a chaque push sur `main` (artifact macave-apk).
- `assets/fonts/` : Fraunces_72pt-Regular, IBMPlexSans-Regular, IBMPlexSans-Medium.
- `assets/vineyard_bg.jpg`, `icon.png`, `presplash.jpg`, `debug.keystore`.

## theme.py
- Variables : BG, SURFACE, TEXT, TEXT_2, TEXT_MUTED, LINE, ACCENT (#7A2E3A), ON_ACCENT, STATUS_COLORS, STATUS_SHORT, TYPE_COLORS, SERIF ("Serif").
- `_register_fonts()` : Plex remplace "Roboto" (bold = Medium) ; "Serif" = Fraunces (repli Plex puis Roboto).
- `text_label(text,size,color,serif,bold,height,halign,wrap,shorten)` : Label aligne, hauteur auto si wrap.
- `paint_bg(widget,color,radius,line)`, `hairline_below(widget,top)`, `status_dot(color,diameter)`.
- `FriseGarde(debut_vin,w0,w1,now,color)`, `frise_block(...)` : frise + reperes (millesime / fenetre).

## main.py
- Donnees : `load/save_bottles`, `load/save_settings`.
- Calculs : `compute_status` (statut, libelle), `compute_window` (annees absolues pour la frise), `compute_benefice`, `compute_type_breakdown`, `compute_top_terms`, `matches_search`, `sort_bottles`, `fmt_money`.
- Constantes : TYPE_OPTIONS, TYPE_DISPLAY (Rose->Rosé, Petillant->Pétillant), STATUS_ORDER. Alias anciens noms : CREAM, CREAM_ALT, ACCENT_DARK, TEXT_DARK.
- Android : `open_camera`, `pick_image_from_gallery`, `share_bottle`, `share_text`.
- IA : `test_api_key`, `analyze_label` (PROMPT Gemini).
- KV : RoundCard, StyledInput, PrimaryButton, GhostButton, SpinnerOption, PhotoStrip (titre dans la photo), ecrans.
- `DetailScreen.show_bottle` : fiche. `WineApp` : `rebuild_tab_bar`, `build_home_content`, `_bottle_row` (ligne commune accueil/liste), `build_cave_content`, `refresh_list`, `build_scan_content`, `build_analysis_preview`, `build_profil_content`, `show_settings_popup`. `styled_popup` (module).

## Pieges connus
- Cles de donnees `type` (Rose, Petillant) et mode de tri inchanges : seuls les libelles affiches sont accentues.
- Police variable (`[wght]`) mal geree par Kivy : toujours des TTF statiques.
- `ttf` doit rester dans `source.include_exts`, sinon polices absentes de l'APK (repli silencieux).
- Pas de Kivy dans l'environnement de dev : seul le test des fonctions de donnees est automatise ; le rendu se valide sur APK.
