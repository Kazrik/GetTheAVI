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


VOIX_SECOURS = r"C:\Projets\Piper_TTS\voix\en_GB-alba-medium.onnx"
_secours = []


def _brut(voix, texte):
    # une seule ponctuation finale : « president.. » laissait espeak lire un « dot » au début
    # de la transcription suivante (31/12) ; « ? » / « ! » gardés pour l'intonation
    texte = texte.strip()
    if not texte.endswith(("?", "!", ".")):
        texte += "."
    audio = np.concatenate([c.audio_int16_array for c in voix.synthesize(texte)])
    # Coupe les silences de début / fin (garde 60 ms de marge).
    actifs = np.nonzero(np.abs(audio) > 400)[0]
    if len(actifs):
        marge = int(voix.config.sample_rate * 0.06)
        audio = audio[max(0, actifs[0] - marge): actifs[-1] + marge]
    return audio, voix.config.sample_rate


_oreille = []


def _ecouter(audio, sr):
    """Transcription Whisper (CPU) d'une prise, normalisée en lettres minuscules ; None si
    faster-whisper n'est pas installé."""
    if not _oreille:
        try:
            from faster_whisper import WhisperModel
            _oreille.append(WhisperModel("small", device="cpu", compute_type="int8"))
        except Exception:
            _oreille.append(None)
    if _oreille[0] is None:
        return None
    x = audio.astype(np.float32) / 32768
    x = np.interp(np.arange(0, len(x), sr / 16000), np.arange(len(x)), x).astype(np.float32)
    sil = np.zeros(8000, np.float32)
    segs, _ = _oreille[0].transcribe(np.concatenate([sil, x, sil]), language="en",
                                     initial_prompt="An English word or phrase:")
    return re.sub(r"[^a-z]", "", "".join(s.text for s in segs).lower())


def _proximite(a, b):
    """0..1 ; une transcription bien plus longue que la cible (« sad oil ») est rejetée."""
    from difflib import SequenceMatcher
    if len(a) > len(b) + 2:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def prise_suspecte(audio, sr, texte):
    """True si Whisper entend autre chose que le texte (ou rien de proche)."""
    entendu = _ecouter(audio, sr)
    return entendu is not None and _proximite(entendu, re.sub(r"[^a-z]", "", texte.lower())) < 0.6


def synthetiser(voix, texte, chemin, journal=None):
    """Sur les mots courts (bread, said, red, fed...), Cori « déraille » souvent : charabia ou
    autre mot (constaté 28/12/2026). Chaque prise est donc réécoutée par Whisper : on garde la
    première prise Cori reconnue ; sinon Alba si elle est reconnue ; sinon la prise la plus
    proche. Sans Whisper : contrôle de durée par rapport à Alba."""
    if len(re.findall(r"[A-Za-z']+", texte)) > 2:
        # phrase : Cori est fiable, une seule prise (la vérification coûterait des minutes)
        audio, sr = _brut(voix, texte)
        enc = lameenc.Encoder()
        enc.set_bit_rate(48); enc.set_in_sample_rate(sr); enc.set_channels(1); enc.set_quality(2)
        with open(chemin, "wb") as f:
            f.write(enc.encode(audio.astype(np.int16).tobytes()) + enc.flush())
        return
    if not _secours:
        _secours.append(PiperVoice.load(VOIX_SECOURS))
    cible = re.sub(r"[^a-z]", "", texte.lower())
    ref, sr_ref = _brut(_secours[0], texte)
    limite = 1.3 * len(ref) / sr_ref + 0.15
    prises = []          # (score, priorité, audio, sr, voix)
    choix = None
    for essai in range(6):
        audio, sr = _brut(voix, texte)
        if len(audio) / sr > limite:
            continue
        entendu = _ecouter(audio, sr)
        if entendu is None:
            choix = (audio, sr, "cori")
            break
        # Whisper n'est pas infaillible sur un mot isolé (said -> « set ») : on accepte une
        # prise proche ; le charabia (bread -> « so read so oy ») reste loin de la cible.
        if _proximite(entendu, cible) >= 0.6:
            choix = (audio, sr, "cori")
            break
        prises.append((_proximite(entendu, cible), 1, audio, sr, "cori"))
    if choix is None:
        entendu = _ecouter(ref, sr_ref)
        if entendu is None or _proximite(entendu, cible) >= 0.6:
            choix = (ref, sr_ref, "alba")
        else:
            prises.append((_proximite(entendu, cible), 0, ref, sr_ref, "alba"))
            _, _, audio, sr, nom = max(prises, key=lambda p: (p[0], p[1]))
            choix = (audio, sr, nom + "?")
    audio, sr, nom = choix
    if journal is not None and nom != "cori":
        journal.append(f"{texte} ({nom})")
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
