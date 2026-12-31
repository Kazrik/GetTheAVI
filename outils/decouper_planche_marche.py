"""Découpe la planche de marche (31/12/2026) : 7 lignes x 2 personnages x 3 images
(pied gauche devant, pieds collés, pied droit devant) -> assets/<nom>_marche_*.png.

Cadre commun 196 x 227 (mêmes proportions que l'ancien 107 x 124) : pieds à 93 % de la
hauteur et personnage centré à 48 % de la largeur, comme les anciens sprites (le jeu pose les
personnages par les pieds en supposant ce cadre). Pas de redimensionnement : pixels d'origine.

    python outils/decouper_planche_marche.py "assets/Planche de sprites rétro en mouvement.png"
"""
import os, sys
import numpy as np
from PIL import Image

DEPOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRILLE = [("thug2", "mobster1"), ("thug1", "heros"), ("rival2", "heroine"), ("rival1", "gangs_chief1"),
          ("policier1", "gangster1"), ("policier2", "gangster2"), ("mobster2", "gangs_chief2")]
L, H, PIEDS, CENTRE = 196, 227, 211, 94
HEROS = {"heros", "heroine"}


def bandes(v, seuil, ecart):
    on, res, i = v > seuil, [], 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and (on[j] or on[j:j + ecart].any()):
                j += 1
            res.append((i, j)); i = j
        else:
            i += 1
    return res


def main():
    planche = Image.open(sys.argv[1]).convert("RGBA")
    a = np.array(planche)[:, :, 3] > 60
    lignes = bandes(a.sum(1), 2, 6)
    assert len(lignes) == len(GRILLE), f"{len(lignes)} lignes trouvées"
    for (y0, y1), noms in zip(lignes, GRILLE):
        cols = bandes(a[y0:y1].sum(0), 1, 3)
        assert len(cols) == 6, f"{len(cols)} images sur la ligne {y0}"
        for k, nom in enumerate(noms):
            images = []
            for x0, x1 in cols[3 * k: 3 * k + 3]:
                sp = planche.crop((x0, y0, x1, y1))
                sp = sp.crop(sp.getbbox())
                cadre = Image.new("RGBA", (L, H), (0, 0, 0, 0))
                cadre.alpha_composite(sp, (int(CENTRE - sp.width / 2), PIEDS - sp.height))
                images.append(cadre)
            pref = os.path.join(DEPOT, "assets", nom + "_marche")
            for suffixe, im in zip(("_left", "_milieu", "_right"), images):
                im.save(pref + suffixe + ".png", optimize=True)
            # image unique (ancien nom) et repos des héros = pieds collés
            images[1].save(pref + ".png" if nom not in HEROS else os.path.join(DEPOT, "assets", nom + "_repos.png"), optimize=True)
            print(nom, [im.getbbox() for im in images])


if __name__ == "__main__":
    main()
