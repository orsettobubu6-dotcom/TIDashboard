"""Esegue le suite di tests/ che appartengono a un ambiente.

    python esegui_prove.py puro          senza QGIS, con un Python qualunque
    python esegui_prove.py qgis          con l'interprete di QGIS
    python esegui_prove.py interfaccia   con QGIS, costruisce la finestra vera
    python esegui_prove.py --elenca      chi gira dove, senza eseguire niente

Le suite NON sono elencate qui ne' nella CI: ognuna dichiara nelle prime
righe dove puo' girare,

    # AMBIENTE: puro, qgis

e questo file le trova da solo. Una suite senza dichiarazione, o con un
ambiente che non esiste, fa uscire rosso QUALUNQUE ambiente: un file nuovo
non puo' restare fuori dalla CI per dimenticanza, che e' quello che
succedeva con gli elenchi scritti a mano nel workflow.

Ogni suite parte in un processo suo. Non e' prudenza: quelle di QGIS creano
una QgsApplication, che in un processo si puo' creare una volta sola, e un
crollo (uscita 139) deve fermare una suite, non tutte.
"""
import glob
import os
import re
import subprocess
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.join(QUI, "tests")
AMBIENTI = ("puro", "qgis", "interfaccia")
RIGHE_LETTE = 30
_DICHIARAZIONE = re.compile(r"^#\s*AMBIENTE:\s*(.*?)\s*$")


def ambienti_di(percorso):
    """Gli ambienti dichiarati dalla suite, o None se non ne dichiara."""
    with open(percorso, encoding="utf-8") as f:
        for _, riga in zip(range(RIGHE_LETTE), f):
            trovato = _DICHIARAZIONE.match(riga)
            if trovato:
                return [a.strip() for a in trovato.group(1).split(",") if a.strip()]
    return None


def censimento():
    """(suite per ambiente, errori). Gli errori sono frasi gia' pronte."""
    per_ambiente = {a: [] for a in AMBIENTI}
    errori = []
    for percorso in sorted(glob.glob(os.path.join(TESTS, "test_*.py"))):
        nome = os.path.basename(percorso)
        dichiarati = ambienti_di(percorso)
        if not dichiarati:
            errori.append("%s non dichiara '# AMBIENTE: ...' nelle prime %d righe"
                          % (nome, RIGHE_LETTE))
            continue
        for ambiente in dichiarati:
            if ambiente not in per_ambiente:
                errori.append("%s dichiara l'ambiente '%s', che non esiste (%s)"
                              % (nome, ambiente, ", ".join(AMBIENTI)))
            else:
                per_ambiente[ambiente].append(percorso)
    return per_ambiente, errori


def principale(argomenti):
    per_ambiente, errori = censimento()

    if argomenti == ["--elenca"]:
        for ambiente in AMBIENTI:
            print("%s:" % ambiente)
            for percorso in per_ambiente[ambiente]:
                print("  %s" % os.path.basename(percorso))
    elif len(argomenti) != 1 or argomenti[0] not in AMBIENTI:
        print("uso: python esegui_prove.py %s | --elenca" % " | ".join(AMBIENTI))
        return 2
    else:
        ambiente = argomenti[0]
        if not per_ambiente[ambiente]:
            errori.append("nessuna suite per l'ambiente '%s'" % ambiente)
        cadute = 0
        for percorso in per_ambiente[ambiente]:
            nome = os.path.splitext(os.path.basename(percorso))[0]
            print("== %s ==" % nome, flush=True)
            uscita = subprocess.run(
                [sys.executable, "-X", "faulthandler", percorso],
                cwd=QUI, check=False).returncode
            if uscita != 0:
                # La CI cerca proprio questa riga per dire quale suite e' caduta.
                print("USCITA %d nella suite %s" % (uscita, nome), flush=True)
                cadute += 1
        print("\n%d suite, %d cadute" % (len(per_ambiente[ambiente]), cadute))
        if cadute:
            errori.append("%d suite cadute nell'ambiente '%s'" % (cadute, ambiente))

    for errore in errori:
        print("ERRORE: %s" % errore)
    return 1 if errori else 0


if __name__ == "__main__":
    sys.exit(principale(sys.argv[1:]))
