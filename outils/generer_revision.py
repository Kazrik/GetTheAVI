"""Génère la banque de sons des verbes irréguliers + revision_vi.json (page « Révisions » du jeu).

Source : VI.json d'Evaluator (formes, traduction, famille, dans l'ordre de la fiche élèves).
Voix : Piper (synthèse neuronale locale), voix britannique « Cori » (domaine public, LibriVox).

    C:/Projets/Piper_TTS/.venv/Scripts/python outils/generer_revision.py [chemin/VI.json]

À relancer quand VI.json change. Seuls les sons manquants sont synthétisés (--tout pour refaire).
"""
import json, os, re, sys, wave, io
import numpy as np
import lameenc
from piper import PiperVoice

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(ICI)
VI_DEFAUT = r"E:\Ressources Collège\Evaluator\VI.json"
VOIX = r"C:\Projets\Piper_TTS\voix\en_GB-cori-high.onnx"
DOSSIER_SONS = os.path.join(DEPOT, "assets", "sons")

# Mots dont l'orthographe trompe la synthèse : on lui fait dire une graphie qui sonne juste
# (même table que DIRE_PLUTOT dans index.html). Clé = (base, rôle).
DIRE_PLUTOT = {("read", "preterit"): "red", ("read", "participe"): "red",
               ("tear", "base"): "tare", ("lead", "base"): "leed"}


def nom_fichier(texte):
    return re.sub(r"[^a-z]", "", texte.lower()) + ".mp3"


def sans_indication(forme):
    """'Read /i:/' -> 'Read' (indication de prononciation de la fiche, comme _sansIndication du jeu)."""
    return re.sub(r"\s*/[^/\s]*/\s*$", "", forme).strip()


def formes(chaine):
    """'Was / were' -> ['was', 'were'] ; 'Learnt / learned' -> ['learnt', 'learned']."""
    return [f.strip().lower() for f in re.split(r"/", re.sub(r"\(.*?\)", "", chaine)) if f.strip()]


def synthetiser(voix, texte, chemin):
    morceaux = [c.audio_int16_array for c in voix.synthesize(texte + ".")]
    audio = np.concatenate(morceaux)
    # Coupe les silences de début / fin (garde 60 ms de marge).
    seuil = 400
    actifs = np.nonzero(np.abs(audio) > seuil)[0]
    sr = voix.config.sample_rate
    if len(actifs):
        marge = int(sr * 0.06)
        audio = audio[max(0, actifs[0] - marge): actifs[-1] + marge]
    enc = lameenc.Encoder()
    enc.set_bit_rate(48); enc.set_in_sample_rate(sr); enc.set_channels(1); enc.set_quality(2)
    with open(chemin, "wb") as f:
        f.write(enc.encode(audio.astype(np.int16).tobytes()) + enc.flush())


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    tout = "--tout" in sys.argv
    vi = json.load(open(args[0] if args else VI_DEFAUT, encoding="utf-8"))
    os.makedirs(DOSSIER_SONS, exist_ok=True)

    familles, index = [], {}
    a_dire = {}   # fichier -> texte à synthétiser
    for v in vi:
        base = sans_indication(v["Base Verbale"])
        cle = base.lower()
        entree = {"base": base, "preterit": sans_indication(v["Prétérit"]), "participe": sans_indication(v["Participe Passé"]),
                  "traduction": (v.get("Traduction") or "").strip(), "sons": {}}
        for role, champ in (("base", "base"), ("preterit", "preterit"), ("participe", "participe")):
            liste = []
            for mot in formes(entree[champ]):
                texte = DIRE_PLUTOT.get((cle, role), mot)
                fichier = nom_fichier(texte)
                a_dire[fichier] = texte
                liste.append(fichier[:-4])
            entree["sons"][role] = liste
        fam = (v.get("Famille") or "Autres").strip()
        if fam not in index:
            index[fam] = len(familles)
            familles.append({"titre": fam, "verbes": []})
        familles[index[fam]]["verbes"].append(entree)

    voix = PiperVoice.load(VOIX)
    faits = 0
    for fichier, texte in sorted(a_dire.items()):
        chemin = os.path.join(DOSSIER_SONS, fichier)
        if tout or not os.path.exists(chemin):
            synthetiser(voix, texte, chemin)
            faits += 1
    with open(os.path.join(DEPOT, "revision_vi.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"voix": "Piper en_GB cori (domaine public)", "familles": familles},
                  f, ensure_ascii=False, indent=1)
    taille = sum(os.path.getsize(os.path.join(DOSSIER_SONS, x)) for x in os.listdir(DOSSIER_SONS))
    print(f"{len(vi)} verbes, {len(familles)} familles, {len(a_dire)} sons ({faits} générés), "
          f"{taille // 1024} Ko")


if __name__ == "__main__":
    main()
