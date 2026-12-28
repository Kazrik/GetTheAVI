"""Génère le masque de praticabilité (ROUTE_B64) de la carte à partir de l'image de fond.

28/12/2026 : carte double (fond_double.jpg = bigmap.png agrandie à 1222 px de large, deux rives
reliées par le pont) ; l'ancienne carte (fond_ville.png) reste générable avec --image.

Usage : python outils/generer_masque_route.py [--apercu apercu.png] [--ecrire]

Affiche la ligne `const ROUTE_B64 = "...";` à recopier dans index.html (ou --ecrire pour
la remplacer directement).

Méthode : couleur d'asphalte (gris-bleu) -> grille de cases de 8 px (case = route si assez de
pixels asphalte) -> fermeture morphologique (bouche les encoches dues aux arbres, lampadaires,
passages piétons sur les bords) -> remplissage des trous enclavés (arbres posés sur la
chaussée) -> ouverture (coupe les fuites vers les toits) -> plus grande composante connexe (supprime les îlots isolés).
"""
import argparse, base64, re, sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage

RACINE = Path(__file__).resolve().parent.parent
CELL = 8
IMAGE = "assets/tiles/fond_double.jpg"
# par image : pâtés dont le toit a la couleur de l'asphalte (interdites) et tronçons de chaussée
# masqués par un arbre trop large pour la fermeture (forcées) -- rectangles en pixels
ZONES = {
    "assets/tiles/fond_ville.png": {
        "interdites": [(865, 558, 1095, 722)],  # hôpital (toit gris-bleu, héliport)
        "forcees": [(860, 736, 912, 768)],      # palmier sur la route du bas, sous l'hôpital
    },
    "assets/tiles/fond_double.jpg": {"interdites": [], "forcees": [
        (136, 1496, 212, 1548),   # palmier dans le virage bas-gauche (rive sud)
        (980, 840, 1052, 864),    # toit de l'hôtel rose qui déborde sur la route du haut (sud-est)
        (840, 1528, 925, 1554),   # palmier sur la route du bas (rive sud), sous l'immeuble orange
    ], "lissage": True},
}
# couleur d'asphalte (r, g, b -> booléen) : la carte double est plus bleue que l'ancienne
COULEURS = {
    "assets/tiles/fond_ville.png": lambda r, g, b: (b - r > 25) & (b - r < 52) & (r > 55) & (r < 105) & (abs(g - r) < 16),
    "assets/tiles/fond_double.jpg": lambda r, g, b: (b - r > 55) & (b - r < 90) & (r > 45) & (r < 80) & (g - r > 10) & (g - r < 32),
}

def masque(image=IMAGE):
    ZONES_INTERDITES, ZONES_FORCEES = ZONES[image]["interdites"], ZONES[image]["forcees"]
    a = np.asarray(Image.open(RACINE / image).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    asph = COULEURS[image](r, g, b)
    # passages piétons / marquages blancs au milieu de la chaussée
    blanc = (r > 200) & (g > 200) & (b > 200)
    H, W = asph.shape
    lignes, cols = -(-H // CELL), -(-W // CELL)  # arrondi supérieur : couvre toute l'image
    def grille(m):
        m = np.pad(m, ((0, lignes * CELL - H), (0, cols * CELL - W)), mode="edge")
        return m.reshape(lignes, CELL, cols, CELL).mean((1, 3))
    m = grille(asph) > 0.40
    m |= (grille(blanc) > 0.25) & ndimage.binary_dilation(m, iterations=2)
    # marge recopiée sur les bords, sinon la morphologie ronge la route qui longe le bord de
    # l'image (route du bas, y > 736)
    P = 4
    m = np.pad(m, P, mode="edge")
    m = ndimage.binary_closing(m, structure=np.ones((3, 3)), iterations=2)
    # trous enclavés (arbre, banc posé sur la route) : on les rend praticables s'ils sont petits
    trous, n = ndimage.label(~m)
    tailles = ndimage.sum(np.ones_like(m), trous, range(1, n + 1))
    for i, t in enumerate(tailles, 1):
        if t <= 12:
            m[trous == i] = True
    # ouverture : coupe les fines passerelles vers des toits gris-bleu (hôpital, immeubles)
    m = ndimage.binary_opening(m, structure=np.ones((3, 3)))[P:-P, P:-P]
    # pâtés de maisons dont le toit a la couleur de l'asphalte (pixels, x0, y0, x1, y1)
    for x0, y0, x1, y1 in ZONES_INTERDITES:
        m[y0 // CELL:-(-y1 // CELL), x0 // CELL:-(-x1 // CELL)] = False
    for x0, y0, x1, y1 in ZONES_FORCEES:
        m[y0 // CELL:-(-y1 // CELL), x0 // CELL:-(-x1 // CELL)] = True
    # lissage le long des routes (28/12, carte double) : comble les encoches de moins de 5 cases
    # dans le sens de la route (arbre, lampadaire sur le bord) où un piéton qui longe le trottoir
    # restait accroché. Les pâtés de maisons, bien plus larges, ne sont pas touchés.
    if ZONES[image].get("lissage"):
        P2 = 5
        mp = np.pad(m, P2, mode="edge")
        mp = mp | ndimage.binary_closing(mp, structure=np.ones((1, 5))) | ndimage.binary_closing(mp, structure=np.ones((5, 1)))
        m = mp[P2:-P2, P2:-P2]
    lab, n = ndimage.label(m)
    if n:
        plus_grande = 1 + int(np.argmax(ndimage.sum(m, lab, range(1, n + 1))))
        m = lab == plus_grande
    return m, cols, lignes

def encoder(m):
    return base64.b64encode(np.packbits(m.astype(np.uint8).ravel()).tobytes()).decode()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--apercu")
    ap.add_argument("--ecrire", action="store_true")
    ap.add_argument("--image", default=IMAGE)
    args = ap.parse_args()
    m, cols, lignes = masque(args.image)
    b64 = encoder(m)
    if args.apercu:
        fond = Image.open(RACINE / args.image).convert("RGBA")
        rouge = np.zeros((fond.height, fond.width, 4), np.uint8)
        bloque = np.kron(~m, np.ones((CELL, CELL), bool))[:fond.height, :fond.width]
        rouge[:bloque.shape[0], :bloque.shape[1]][bloque] = (255, 0, 0, 110)
        Image.alpha_composite(fond, Image.fromarray(rouge)).save(args.apercu)
    if args.ecrire:
        f = RACINE / "index.html"
        src = f.read_text(encoding="utf-8")
        src = re.sub(r'const ROUTE_COLS = \d+, ROUTE_LIGNES = \d+',
                     f"const ROUTE_COLS = {cols}, ROUTE_LIGNES = {lignes}", src)
        src = re.sub(r'const ROUTE_B64 = "[^"]*";', f'const ROUTE_B64 = "{b64}";', src)
        f.write_text(src, encoding="utf-8")
        print(f"index.html mis à jour ({cols}x{lignes} cases)")
    else:
        print(f'const ROUTE_B64 = "{b64}";')
