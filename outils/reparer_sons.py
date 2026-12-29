"""Répare la banque de sons : refait les MP3 où la voix Cori a « déraillé » (28/12/2026).

Un son est suspect s'il dure bien plus longtemps que le même texte dit par la voix Alba
(même règle que synthetiser). Les suspects sont régénérés (Cori réessayée, sinon Alba).

    C:/Projets/Piper_TTS/.venv/Scripts/python outils/reparer_sons.py [--simuler]
"""
import io, json, os, re, sys, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generer_revision as gr
import generer_sons_vocab as gv
from piper import PiperVoice


def duree_mp3(chemin):
    """MP3 en débit constant 48 kbit/s (synthetiser) : durée = octets * 8 / 48000."""
    return os.path.getsize(chemin) * 8 / 48000


def main():
    simuler = "--simuler" in sys.argv
    voix = PiperVoice.load(gr.VOIX)
    alba = PiperVoice.load(gr.VOIX_SECOURS)
    textes = {}
    for f in os.listdir(gr.DOSSIER_SONS):
        if f.endswith(".mp3"):
            textes[os.path.join(gr.DOSSIER_SONS, f)] = f[:-4]
    voc = json.load(open(gv.VOC_DEFAUT, encoding="utf-8"))
    for seqs in voc.values():
        for mots in seqs.values():
            for en in mots:
                chemin = os.path.join(gv.DOSSIER, gv.cle_voc(en) + ".mp3")
                if os.path.exists(chemin):
                    textes[chemin] = gv.a_dire(en.strip())
    valides = set()
    for ligne in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sons_valides.txt"), encoding="utf-8"):
        if not ligne.startswith("#"):
            valides.update(m for m in re.sub(r"\(.*?\)", " ", ligne).split())
    textes = {c: t for c, t in textes.items()
              if os.path.relpath(c, gr.DOSSIER_SONS).replace(os.sep, "/")[:-4] not in valides}
    refaits, alba_gardee = [], []
    for chemin, texte in sorted(textes.items()):
        ref, sr = gr._brut(alba, texte)
        limite = 1.3 * len(ref) / sr + 0.15
        d = duree_mp3(chemin)
        motif = f"{d:.2f}s > {limite:.2f}s" if d > limite else None
        if motif is None:
            from faster_whisper.audio import decode_audio
            audio = (decode_audio(chemin, 16000) * 32767).astype(np.int16)
            if gr.prise_suspecte(audio, 16000, texte):
                motif = "Whisper : " + (gr._ecouter(audio, 16000) or "")
        if motif:
            refaits.append(f"{os.path.relpath(chemin, gr.DEPOT)} ({texte!r}) {motif}")
            if not simuler:
                gr.synthetiser(voix, texte, chemin, alba_gardee)
    print(f"{len(textes)} sons vérifiés, {len(refaits)} refaits :")
    print("\n".join(refaits))
    print(f"Voix Alba gardée pour {len(alba_gardee)} : {', '.join(alba_gardee)}")


if __name__ == "__main__":
    main()
