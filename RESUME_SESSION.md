# RESUME_SESSION - Ma Cave (2026-12-19)

## Fait
- Refonte visuelle complete (v2) : papier + bordeaux #7A2E3A, Fraunces (titres, chiffres), IBM Plex Sans (texte, Medium a la place du gras).
- Signature : frise de garde par bouteille avec repere "annee en cours" (accueil, liste, fiche).
- Lignes de liste a filets (plus de cartes blanches), statut = point + libelle, onglets sans pastille, boutons/champs arrondis a filet.
- Textes accentues, symbole €, plus de points finaux sur les libelles courts. Grille 4 px.
- Nouveaux fichiers : `theme.py`, `assets/fonts/*`, `CARTE_PROJET.md`. `buildozer.spec` : v0.2 + ttf.
- Logique de donnees inchangee. Ajout `compute_window`, `fmt_money`. Tests donnees OK (stubs kivy).

## A faire / a valider sur telephone
- Build APK (push sur `main` ou workflow manuel) puis capture des 5 ecrans.
- Verifier : police Fraunces chargee, SpinnerOption (liste deroulante), popup clair, frise (positions), titre sur la photo d'accueil.
- Pas de Kivy dans l'environnement de dev : rendu non verifie hors APK.

## Reprise
Nouvelle session : lire CARTE_PROJET.md + ce fichier, ne charger que les fichiers a modifier.
