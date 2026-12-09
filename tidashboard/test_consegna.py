# Test della dotazione di consegna (fonts, symbols) e della verifica di
# portabilita' del progetto. Non serve QGIS: _copia_dotazione lavora su
# cartelle e verifica_consegna legge il progetto come testo.
#   python test_consegna.py
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pubblica_progetto as P


def _plugin_con_symbols(cartella):
    plugin = os.path.join(cartella, "plugin")
    os.makedirs(os.path.join(plugin, "symbols"))
    with open(os.path.join(plugin, "symbols", "a.svg"), "w") as f:
        f.write("<svg>del plugin</svg>")
    os.makedirs(os.path.join(plugin, "fonts"))
    return plugin


def _qgs(cartella, datasource, svg_value):
    """Un progetto minimo ma vero: datasource con entita' XML, come QGIS lo
    scrive (un '&' nel nome del file diventa &amp;)."""
    with open(os.path.join(cartella, "progetto.qgs"), "w") as f:
        f.write('<qgis><projectlayers><maplayer>'
                "<datasource>%s</datasource>"
                "<provider encoding=\"System\">ogr</provider>"
                "</maplayer></projectlayers>"
                "<Private><valori/></Private>"
                "<renderer-v2><symbol alpha=\"1\" "
                "path=\"%s\" value=\"%s\"/></renderer-v2>"
                "<capabilities><WMSCapabilities/></capabilities>"
                "</qgis>" % (datasource, svg_value, svg_value))


class TestSymbolsGiaPresenti(unittest.TestCase):
    """Una symbols/ trovata nella cartella di consegna va spostata a fianco
    SOLO se e' diversa da quella del plugin: se e' la copia immutata della
    consegna precedente, spostarla accumula una symbols.precedente-N a ogni
    consegna nella stessa cartella."""

    def test_consegna_ripetuta_non_accumula_copie(self):
        radice = tempfile.mkdtemp()
        plugin = _plugin_con_symbols(radice)
        dest = os.path.join(radice, "consegna")
        os.makedirs(dest)
        P._copia_dotazione(plugin, dest)          # prima consegna
        _n, n_svg, spostata = P._copia_dotazione(plugin, dest)
        self.assertIsNone(spostata)
        self.assertEqual(n_svg, 1)
        self.assertFalse(os.path.exists(dest + "/symbols.precedente"))

    def test_symbols_toccata_a_mano_viene_salvata_non_persa(self):
        radice = tempfile.mkdtemp()
        plugin = _plugin_con_symbols(radice)
        dest = os.path.join(radice, "consegna")
        os.makedirs(dest)
        P._copia_dotazione(plugin, dest)
        with open(os.path.join(dest, "symbols", "manuale.svg"), "w") as f:
            f.write("<svg>aggiunto a mano</svg>")
        _n, _s, spostata = P._copia_dotazione(plugin, dest)
        self.assertIsNotNone(spostata)
        self.assertTrue(os.path.isfile(os.path.join(spostata, "manuale.svg")))
        # la nuova consegna parte dalla symbols/ pulita del plugin
        self.assertTrue(os.path.isfile(os.path.join(dest, "symbols", "a.svg")))
        self.assertFalse(os.path.exists(os.path.join(dest, "symbols", "manuale.svg")))
        # e la volta dopo e' di nuovo identica: niente nuove copie
        _n, _s, spostata2 = P._copia_dotazione(plugin, dest)
        self.assertIsNone(spostata2)


class TestEntitaXmlNeiPercorsi(unittest.TestCase):
    """Nel .qgs i nomi con '&' sono scritti come entita' (&amp;): confrontati
    cosi' come sono col filesystem, ogni file risulta "assente" - rilievi
    spuri su consegne sane, che insegnano a ignorare i rilievi veri."""

    def _consegna(self, nome_reale):
        cartella = tempfile.mkdtemp()
        with open(os.path.join(cartella, nome_reale), "w") as f:
            f.write("dati")
        os.makedirs(os.path.join(cartella, "symbols"))
        with open(os.path.join(cartella, "symbols", "a & b.svg"), "w") as f:
            f.write("<svg/>")
        return cartella

    def test_file_con_e_commerciale_trovato(self):
        cartella = self._consegna("comuni & frazioni.gpkg")
        _qgs(cartella, "comuni &amp; frazioni.gpkg|layername=t",
             "symbols/a &amp; b.svg")
        rilievi, _dati = P.verifica_consegna(cartella)
        # Altri rilievi (capabilities, EPSG, font) dipendono dal progetto
        # minimo di prova: qui conta che nessuno dica "assente" dei file
        # che ci sono davvero.
        self.assertFalse(any("assente" in r for r in rilievi), rilievi)

    def test_il_controllo_morde_quando_il_file_manca_davvero(self):
        cartella = self._consegna("comuni & frazioni.gpkg")
        _qgs(cartella, "altro &amp; file.gpkg", "symbols/assente.svg")
        rilievi, _dati = P.verifica_consegna(cartella)
        self.assertTrue(any("assente" in r for r in rilievi), rilievi)


if __name__ == "__main__":
    unittest.main(verbosity=2)
