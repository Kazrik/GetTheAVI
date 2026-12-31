"""Prises au choix pour un son qui « coince » (appelé par Evaluator, 31/12/2026).

    C:/Projets/Piper_TTS/.venv/Scripts/python outils/prises_son.py "texte à dire" dossier_sortie

Écrit dans dossier_sortie : cori_1.mp3, cori_2.mp3, cori_3.mp3 (voix habituelle, prises
différentes) et alba.mp3 (voix écossaise de secours). « texte à dire » peut être une graphie
de prononciation (« kook », « eye see tee ») : c'est ce que la voix lit, pas ce qui s'affiche.
Affiche la liste des fichiers produits (JSON).
"""
import json, os, sys
import lameenc
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generer_revision import _brut, VOIX, VOIX_SECOURS
from generer_sons_vocab import a_dire
from piper import PiperVoice


def _mp3(audio, sr, chemin):
    enc = lameenc.Encoder()
    enc.set_bit_rate(48); enc.set_in_sample_rate(sr); enc.set_channels(1); enc.set_quality(2)
    with open(chemin, "wb") as f:
        f.write(enc.encode(audio.astype(np.int16).tobytes()) + enc.flush())


def main():
    texte, dossier = a_dire(sys.argv[1].strip()), sys.argv[2]
    os.makedirs(dossier, exist_ok=True)
    faits = []
    cori = PiperVoice.load(VOIX)
    for i in (1, 2, 3):
        audio, sr = _brut(cori, texte)
        _mp3(audio, sr, os.path.join(dossier, f"cori_{i}.mp3")); faits.append(f"cori_{i}.mp3")
    audio, sr = _brut(PiperVoice.load(VOIX_SECOURS), texte)
    _mp3(audio, sr, os.path.join(dossier, "alba.mp3")); faits.append("alba.mp3")
    print(json.dumps(faits))


if __name__ == "__main__":
    main()
