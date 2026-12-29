"""Sons + transcription phonétique du vocabulaire (parcours Get The A : Vocabulary).

Source : vocabulaire_data.json d'Evaluator ({niveau: {séquence: {anglais: français}}}).
Sortie : assets/sons/voc/<clé>.mp3 et assets/sons/voc/index.json ({clé: API}).
La clé est calculée comme dans le jeu (_cleVoc) : minuscules, sans accents, tout ce qui n'est
pas lettre/chiffre -> "_".

    C:/Projets/Piper_TTS/.venv/Scripts/python outils/generer_sons_vocab.py [vocabulaire_data.json] [--tout]

L'API vient du phonémiseur de Piper (espeak-ng), remis au style des dictionnaires britanniques
utilisé pour les verbes : r, e, accent placé en début de syllabe, pas d'accent sur un mot d'une
syllabe.
"""
import json, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generer_revision import synthetiser, VOIX, DEPOT  # même voix, même encodage MP3
from piper import PiperVoice

VOC_DEFAUT = r"E:\Ressources Collège\Evaluator\vocabulaire_data.json"
DOSSIER = os.path.join(DEPOT, "assets", "sons", "voc")


def cle_voc(texte):
    t = unicodedata.normalize("NFD", texte.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


VOYELLES = set("aeiouæɑɒɔəɜɪʊʌɛɐ")
ATTAQUES = {"pl", "pr", "bl", "br", "tr", "dr", "kl", "kr", "ɡl", "ɡr", "fl", "fr", "θr", "ʃr",
            "sp", "st", "sk", "sm", "sn", "sl", "sw", "tw", "kw", "dw", "ɡw", "spr", "str", "skr",
            "spl", "skw", "pj", "bj", "tj", "dj", "kj", "fj", "vj", "mj", "nj", "hj", "lj"}


def _style_dictionnaire(mot):
    mot = (mot.replace("ɹ", "r").replace("ɐ", "ə").replace("ᵻ", "ɪ").replace("ɾ", "t")
              .replace("ɚ", "ə").replace("ɛ", "e"))
    mot = re.sub(r"a(?![ɪʊː])", "æ", mot)
    jetons = re.findall(r"tʃ|dʒ|.", mot)
    est_voy = lambda j: j[0] in VOYELLES
    noyaux = sum(1 for i, j in enumerate(jetons) if est_voy(j) and not (i and est_voy(jetons[i - 1])))
    if noyaux <= 1:
        return "".join(j for j in jetons if j not in "ˈˌ")
    i = 0
    while i < len(jetons):
        if jetons[i] in "ˈˌ":
            k = i
            while k > 0 and not est_voy(jetons[k - 1]) and jetons[k - 1] not in "ːˈˌ":
                k -= 1
            cons = jetons[k:i]
            # attaque la plus longue autorisée (une consonne seule l'est toujours)
            n = 0
            for long in range(len(cons), 0, -1):
                if long == 1 or "".join(cons[-long:]) in ATTAQUES:
                    n = long; break
            marque = jetons.pop(i)
            jetons.insert(i - n, marque)
        i += 1
    return "".join(jetons)


def a_dire(texte):
    """Texte envoyé à la synthèse : « His/Her » -> « His or Her », « ... » -> pause."""
    # trait d'union -> espace : sinon espeak soude « world-altering » en /wɜːlˈdɒltərɪŋ/
    # sigle en capitales (ICT, TV, BBC) -> lettres épelées « I C T » (sinon espeak lit « aɪkt »)
    texte = re.sub(r"\b[A-Z]{2,5}\b", lambda m: " ".join(m.group()), texte)
    return re.sub(r"\s*/\s*", " or ", texte.replace("...", ",")).replace("-", " ")


def api(voix, texte):
    brut = " ".join("".join(p) for p in voix.phonemize(a_dire(texte)))
    brut = re.sub(r"[?!.,;:]", " ", brut)
    return " ".join(_style_dictionnaire(m) for m in brut.split())


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    tout = "--tout" in sys.argv
    data = json.load(open(args[0] if args else VOC_DEFAUT, encoding="utf-8"))
    os.makedirs(DOSSIER, exist_ok=True)
    chemin_index = os.path.join(DOSSIER, "index.json")
    index = json.load(open(chemin_index, encoding="utf-8")) if os.path.exists(chemin_index) and not tout else {}
    textes = {}
    for seqs in data.values():
        for mots in seqs.values():
            for en in mots:
                textes.setdefault(cle_voc(en), en.strip())
    voix = PiperVoice.load(VOIX)
    faits = 0
    for cle, texte in sorted(textes.items()):
        mp3 = os.path.join(DOSSIER, cle + ".mp3")
        if tout or not os.path.exists(mp3):
            synthetiser(voix, a_dire(texte), mp3)
            faits += 1
        if tout or cle not in index:
            index[cle] = api(voix, texte)
    index = {k: index[k] for k in sorted(index) if k in textes}
    with open(chemin_index, "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, ensure_ascii=False, indent=0)
    taille = sum(os.path.getsize(os.path.join(DOSSIER, x)) for x in os.listdir(DOSSIER))
    print(f"{len(textes)} expressions, {faits} sons générés, {taille // 1024} Ko")


if __name__ == "__main__":
    main()
