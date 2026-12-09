# Test dell'URI SQLite condiviso. Non serve QGIS:
#   python test_sqlite_uri.py
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlite_uri import uri_sola_lettura


def _gpkg_con_una_riga(percorso):
    con = sqlite3.connect(percorso)
    con.execute("CREATE TABLE t (x INTEGER)")
    con.execute("INSERT INTO t VALUES (42)")
    con.commit()
    con.close()


class TestCaratteriSpeciali(unittest.TestCase):
    """Nel formato "file:...?mode=ro" tre caratteri del percorso sono
    speciali: '%' (sequenza %XX), '?' (inizio parametri) e '#' (frammento).
    Senza escape si apre un altro file o - peggio, con '#' - un database
    vuoto senza nessun errore."""

    def _leggo_il_file_giusto(self, nome):
        percorso = os.path.join(tempfile.mkdtemp(), nome)
        _gpkg_con_una_riga(percorso)
        con = sqlite3.connect(uri_sola_lettura(percorso), uri=True)
        try:
            self.assertEqual(con.execute("SELECT x FROM t").fetchall(), [(42,)])
        finally:
            con.close()

    def test_cancelletto_nel_nome(self):
        self._leggo_il_file_giusto("a#b.gpkg")

    def test_percentuale_nel_nome(self):
        self._leggo_il_file_giusto("a%20b.gpkg")

    @unittest.skipIf(os.name == "nt", "Windows vieta '?' nei nomi di file")
    def test_punto_interrogativo_nel_nome(self):
        self._leggo_il_file_giusto("a?b.gpkg")

    def test_file_assente_non_diventa_database_vuoto(self):
        percorso = os.path.join(tempfile.mkdtemp(), "non#c'e'.gpkg")
        with self.assertRaises(sqlite3.Error):
            sqlite3.connect(uri_sola_lettura(percorso), uri=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
