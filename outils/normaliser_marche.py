"""Remet au format du jeu les images de marche retouchées à la main.

Pour chaque personnage ayant assets/<nom>_marche_left/_milieu/_right.png :
- si une image n'est pas au cadre 196 x 227 (ex. retouche exportée en grand), les 3 images
  sont recadrées : même échelle pour les 3 (taille du personnage réglée sur la moyenne des
  autres personnages), pieds posés sur y=211, personnage centré ;
- <nom>_marche.png (image fixe : photos d'identité, arrestation...) est recréée à partir de
  l'image "pieds joints" (_milieu) ; pour heros/heroine c'est <nom>_repos.png.

Usage : python outils/normaliser_marche.py
"""
from pathlib import Path
from PIL import Image

L, H, PIEDS = 196, 227, 211
ASSETS = Path(__file__).resolve().parent.parent / "assets"
VARIANTES = ("left", "milieu", "right")
HEROS = ("heros", "heroine")


def boite(im):
    a = im.getchannel("A").point(lambda v: 255 if v > 40 else 0)
    return a.getbbox()


noms = sorted(p.name[:-len("_marche_milieu.png")] for p in ASSETS.glob("*_marche_milieu.png"))
images = {n: {v: Image.open(ASSETS / f"{n}_marche_{v}.png").convert("RGBA") for v in VARIANTES}
          for n in noms if all((ASSETS / f"{n}_marche_{v}.png").exists() for v in VARIANTES)}

au_format = [n for n, d in images.items() if all(im.size == (L, H) for im in d.values())]
hauteurs = [boite(images[n]["milieu"])[3] - boite(images[n]["milieu"])[1] for n in au_format if n not in HEROS]
cible = round(sum(hauteurs) / len(hauteurs)) if hauteurs else 190

for n, d in images.items():
    if n not in au_format:
        b = boite(d["milieu"])
        ech = cible / (b[3] - b[1])
        for v, im in d.items():
            bb = boite(im)
            perso = im.crop(bb)
            perso = perso.resize((max(1, round(perso.width * ech)), max(1, round(perso.height * ech))), Image.LANCZOS)
            cadre = Image.new("RGBA", (L, H), (0, 0, 0, 0))
            cadre.alpha_composite(perso, (round(L / 2 - perso.width / 2), PIEDS - perso.height))
            cadre.save(ASSETS / f"{n}_marche_{v}.png", optimize=True)
            d[v] = cadre
        print(f"{n} : recadré (échelle {ech:.3f}, hauteur {cible} px)")
    fixe = ASSETS / (f"{n}_repos.png" if n in HEROS else f"{n}_marche.png")
    d["milieu"].save(fixe, optimize=True)
print(f"{len(images)} personnages ; images fixes recréées.")
