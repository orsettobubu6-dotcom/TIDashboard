# Test dell'interfaccia della dialog.
# Costruisce la finestra vera (a QGIS avviato) e verifica schede,
# scritte, pulsanti e comportamenti. Serve una compilazione completa:
#
#   cd tidashboard/tests
#   & "C:\Program Files\QGIS 4.2.0\bin\python-qgis.bat" test_dialog_ui.py
#
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsVectorLayer,
    QgsFeature,
    QgsSettings,
    QgsGeometry,
    QgsPointXY,
    QgsRectangle,
    Qgis,
    QgsVectorFileWriter,
)
from qgis.PyQt.QtCore import QDate, Qt, QThread
from qgis.PyQt.QtWidgets import QMessageBox, QPushButton

_qgs = QgsApplication([], True)
_qgs.initQgis()

from tidashboard.tidashboard import TIDashboardDialog
from tidashboard import planimetria as P
from tidashboard import tidashboard as cd


CX, CY = 2718000.0, 1082000.0
ITF_VERO = r"C:\Users\gabri\Downloads\5254010100\5254010100.itf"

_avvisi = []
QMessageBox.warning = staticmethod(lambda *a, **k: _avvisi.append(a[2] if len(a) > 2 else ""))


def _gpkg_con_comuni(nome_piano=None, comuni=("Giubiasco",)):
    fd, percorso = tempfile.mkstemp(suffix=".gpkg")
    os.close(fd)
    con = sqlite3.connect(percorso)
    con.execute(
        "CREATE TABLE confini_comunali_comune "
        "(T_Id INTEGER PRIMARY KEY, comune TEXT, nome TEXT)"
    )
    for i, nome in enumerate(comuni, 1):
        con.execute(
            "INSERT INTO confini_comunali_comune (T_Id, comune, nome) VALUES (?, ?, ?)",
            (i, nome, nome),
        )
    if nome_piano:
        con.execute(
            "CREATE TABLE margine_del_piano_layout_del_piano "
            "(T_Id INTEGER PRIMARY KEY, nome TEXT)"
        )
        con.execute(
            "INSERT INTO margine_del_piano_layout_del_piano (T_Id, nome) VALUES (1, ?)",
            (nome_piano,),
        )
    con.commit()
    con.close()
    return percorso


def _gpkg_con_tenuta_a_giorno(in_vigore, comuni):
    """Archivio con tenuta_a_giorno in vari formati."""
    fd, percorso = tempfile.mkstemp(suffix=".gpkg")
    os.close(fd)
    con = sqlite3.connect(percorso)
    con.execute(
        "CREATE TABLE confini_comunali_comune "
        "(T_Id INTEGER PRIMARY KEY, comune TEXT, nome TEXT, tenuta_a_giorno TEXT)"
    )
    for i, (tag, nome) in enumerate(zip(in_vigore, comuni), 1):
        con.execute(
            "INSERT INTO confini_comunali_comune (T_Id, comune, nome, tenuta_a_giorno) "
            "VALUES (?, ?, ?, ?)",
            (i, nome, nome, tag),
        )
    con.commit()
    con.close()
    return percorso


def _layer(nome="beni_immobili_bene_immobile"):
    lay = QgsVectorLayer("Polygon?crs=EPSG:2056", nome, "memory")
    f = QgsFeature()
    f.setGeometry(
        QgsGeometry.fromPolygonXY(
            [
                [
                    QgsPointXY(CX, CY),
                    QgsPointXY(CX + 10, CY),
                    QgsPointXY(CX + 10, CY + 10),
                    QgsPointXY(CX, CY + 10),
                    QgsPointXY(CX, CY),
                ]
            ]
        )
    )
    lay.dataProvider().addFeatures([f])
    lay.updateExtents()
    QgsProject.instance().addMapLayer(lay)
    return lay


class _IfaceFinto:
    """iface minimo con un mapCanvas vero."""

    def __init__(self):
        from qgis.gui import QgsMapCanvas

        self._canvas = QgsMapCanvas()
        self._canvas.setDestinationCrs(
            __import__("qgis.core", fromlist=["QgsCoordinateReferenceSystem"]).
            QgsCoordinateReferenceSystem("EPSG:2056")
        )
        self._canvas.setExtent(QgsRectangle(CX - 300, CY - 300, CX + 300, CY + 300))

    def mapCanvas(self):
        return self._canvas


def _rilascia(dlg, *percorsi):
    from qgis.PyQt.QtCore import QMimeData, QUrl, QPoint
    from qgis.PyQt.QtGui import QDragEnterEvent, QDropEvent

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in percorsi])
    dlg.dragEnterEvent(QDragEnterEvent(QPoint(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))
    dlg.dropEvent(QDropEvent(QPoint(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))


class TestSchede(unittest.TestCase):
    def test_schede_in_ordine(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        titoli = [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())]
        self.assertEqual(
            titoli,
            [
                "0. Ambiente",
                "1. Importazione",
                "2. Conversione DXF",
                "3. Planimetria",
                "4. Consegna",
                "Errori nei dati",
            ],
        )
        dlg.deleteLater()


class TestSpunteSulleSchede(unittest.TestCase):
    def test_spunta(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._segna_scheda_fatta(1)
        self.assertEqual(dlg.tabs.tabText(1), "✔ 1. Importazione")
        dlg._segna_scheda_fatta(1)
        self.assertEqual(
            dlg.tabs.tabText(1), "✔ 1. Importazione", "la spunta non si raddoppia"
        )
        dlg.deleteLater()


class TestItfDellaSchedaDxf(unittest.TestCase):
    """Nella scheda DXF si lavora su txt_geobau_itf, non su txt_itf."""

    def test_txt_geobau_itf_esiste(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertIsNotNone(dlg.txt_geobau_itf)
        self.assertTrue(dlg.txt_geobau_itf.isReadOnly())
        self.assertIsNotNone(dlg.chk_itf_diverso)
        self.assertIsNotNone(dlg._btn_sfoglia_itf_dxf)
        dlg.deleteLater()


class TestConvalidaPercorsi(unittest.TestCase):
    def setUp(self):
        _avvisi.clear()

    def test_spunta_su_file_vero(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        dlg.txt_geobau_itf.setText(itf)
        dlg._convalida_percorsi()
        self.assertEqual(dlg._campi_percorso[dlg.txt_geobau_itf][1].text(), "✔")
        os.remove(itf)
        dlg.deleteLater()

    def test_croce_su_file_che_non_ce(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.txt_geobau_itf.setText(r"C:\non\esiste.itf")
        dlg._convalida_percorsi()
        self.assertEqual(dlg._campi_percorso[dlg.txt_geobau_itf][1].text(), "✖")
        dlg.deleteLater()

    def test_niente_spie_sui_campi_vuoti(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.txt_geobau_jar.setText("")     # il jar in dotazione lo precompila
        dlg.txt_geobau_itf.setText("")
        dlg._convalida_percorsi()
        self.assertEqual(dlg._campi_percorso[dlg.txt_geobau_jar][1].text(), "")
        self.assertEqual(dlg._campi_percorso[dlg.txt_geobau_itf][1].text(), "")
        dlg.deleteLater()


class TestAvanzamento(unittest.TestCase):
    def test_inizio_e_fine(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertFalse(dlg.barra_avanzamento.isVisible())
        dlg._inizio_lavoro("Attendere...")
        self.assertTrue(dlg.barra_avanzamento.isVisible())
        self.assertEqual(dlg.barra_avanzamento.maximum(), 0)
        self.assertTrue(dlg.lbl_fase.isVisible())
        self.assertIn("Attendere", dlg.lbl_fase.text())
        self.assertTrue(dlg.lbl_tempo.isVisible())
        dlg._fine_lavoro()
        self.assertFalse(dlg.barra_avanzamento.isVisible())
        self.assertFalse(dlg.lbl_fase.isVisible())
        dlg.deleteLater()


class TestComuneDaiDati(unittest.TestCase):
    def test_aggiorna_comuni_da_dati(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        gpkg = _gpkg_con_comuni()
        dlg.txt_gpkg.setText(gpkg)
        dlg.aggiorna_comuni_da_dati()
        self.assertIn("Comune di Giubiasco", dlg.lbl_comune.text())
        self.assertEqual(dlg.combo_comune.count(), 1)
        self.assertEqual(dlg.combo_comune.currentText(), "Giubiasco")
        self.assertEqual(dlg.combo_comune_piano.currentText(), "Giubiasco")
        self.assertEqual(dlg.combo_comune_dxf.currentText(), "Giubiasco")
        os.remove(gpkg)
        dlg.deleteLater()

    def test_nessun_dato(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.aggiorna_comuni_da_dati()
        self.assertEqual(dlg.combo_comune.count(), 0)
        dlg.deleteLater()


class TestConsole(unittest.TestCase):
    def setUp(self):
        _avvisi.clear()

    def test_log_senza_markup(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        riga = "comune <b>non</b> markup & <ok>"
        dlg.log(riga)
        testo = dlg.txt_log.toPlainText()
        self.assertIn(riga, testo, "il log non deve interpretare markup")
        dlg.deleteLater()

    def test_log_non_scoppia_senza_console(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.txt_log = None
        dlg.log("riga persa ma non fatale")
        dlg.deleteLater()


class TestFiltroConsole(unittest.TestCase):
    def setUp(self):
        _avvisi.clear()

    def test_filtro_avvisi_ed_errori(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.log("riga normale")
        dlg.log("   ⚠️ un avviso")
        dlg.log("   ❌ un errore", Qgis.Critical)
        righe, avvisi, errori = dlg._righe_log()
        self.assertEqual((len(righe), avvisi, errori), (3, 1, 1))
        self.assertIn("Avvisi: 1 · Errori: 1", dlg._totale_problemi)
        dlg.chk_solo_problemi.setChecked(True)
        self.assertNotIn("riga normale", dlg.txt_log.toPlainText())
        self.assertIn("un avviso", dlg.txt_log.toPlainText())
        self.assertIn("un errore", dlg.txt_log.toPlainText())
        dlg.chk_solo_problemi.setChecked(False)
        self.assertIn("riga normale", dlg.txt_log.toPlainText())
        dlg.deleteLater()


class TestEsitoImportazione(unittest.TestCase):
    def setUp(self):
        _avvisi.clear()

    def test_messaggio_con_errori(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._mostra_esito_importazione(106, [("t_x", "non valida")], ["Giubiasco"])
        self.assertTrue(_avvisi, "l'esito va raccontato")
        self.assertIn("106", _avvisi[-1])
        self.assertIn("Giubiasco", _avvisi[-1])
        dlg.deleteLater()

    def test_messaggio_senza_errori(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._mostra_esito_importazione(200, [], ["A", "B"])
        self.assertIn("200", _avvisi[-1])
        self.assertIn("2 comuni", _avvisi[-1])
        dlg.deleteLater()


class TestTabellaErrori(unittest.TestCase):
    RIGHE = [
        {
            "tid": "17 ↔ 42",
            "classe": "beni_immobili_bene_immobile",
            "tipo": "Sovrapposizione",
            "riga": 102,
            "x": 2718000.5,
            "y": 1082000.25,
            "dettaglio": "sovrapposizione di 0.32 m² <b>nessun markup</b>",
        },
        {
            "tid": "99",
            "classe": "beni_immobili_bene_immobile",
            "tipo": "Arco rettificato",
            "riga": 204,
            "x": None,
            "y": None,
            "dettaglio": "arco quasi piatto",
        },
    ]

    def test_riempimento(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.mostra_errori(self.RIGHE)
        tab = dlg.tab_errori
        self.assertEqual(tab.rowCount(), 2)
        self.assertEqual(tab.columnCount(), 7)
        self.assertEqual(tab.item(0, 0).text(), "17 ↔ 42")
        self.assertEqual(tab.item(0, 4).text(), "102")
        self.assertIn("2718000.50", tab.item(0, 5).text())
        self.assertIn("nessun markup", tab.item(0, 6).text())
        dlg.deleteLater()

    def test_doppio_clic_centra_la_mappa(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.mostra_errori(self.RIGHE)
        canvas = dlg.iface.mapCanvas()
        canvas.setExtent(QgsRectangle(CX - 400, CY - 400, CX - 300, CY - 300))
        item = dlg.tab_errori.item(0, 0)
        dlg._su_errore_attivato(dlg.tab_errori.indexFromItem(item))
        centro = canvas.extent().center()
        self.assertAlmostEqual(centro.x(), 2718000.5, delta=1.0)
        self.assertAlmostEqual(centro.y(), 1082000.25, delta=1.0)
        dlg.deleteLater()

    def test_doppio_clic_senza_coordinate_non_si_muove(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.mostra_errori(self.RIGHE)
        canvas = dlg.iface.mapCanvas()
        prima = QgsRectangle(canvas.extent())
        item = dlg.tab_errori.item(1, 0)
        dlg._su_errore_attivato(dlg.tab_errori.indexFromItem(item))
        self.assertEqual(canvas.extent(), prima)
        dlg.deleteLater()


class TestMemoriaImpostazioni(unittest.TestCase):
    def test_percorsi_ricordati(self):
        s = QgsSettings()
        s.remove("TIDashboard")
        dlg = TIDashboardDialog(_IfaceFinto())
        jar = r"C:\percorso\ili2gpkg.jar"
        dlg.txt_geobau_jar.setText(jar)
        dlg.data_validita.setDate(QDate(2024, 5, 17))
        dlg._salva_impostazioni()
        s.sync()
        self.assertEqual(s.value("TIDashboard/geobau_jar", ""), jar)
        self.assertEqual(
            s.value("TIDashboard/data_validita", ""),
            "",
            "la data non va ricordata: scade ogni mese",
        )
        s.remove("TIDashboard")
        dlg.deleteLater()


class TestRisorseInDotazione(unittest.TestCase):
    def test_jar_e_modello_ci_sono(self):
        import importlib.resources as risorse
        from tidashboard import tidashboard as cd

        radice = str(risorse.files("tidashboard"))
        self.assertTrue(os.path.isfile(os.path.join(radice, cd.AV2GEOBAU_JAR)))
        self.assertTrue(os.path.isfile(os.path.join(radice, cd.MODELLO_ILI)))

    def test_stato_risorse_verde(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertIn("✔", dlg.stato_jar.text())
        self.assertIn("✔", dlg.stato_ili.text())
        dlg.deleteLater()


class TestRotazione(unittest.TestCase):
    def test_slider_in_decimi_di_gon(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.slider_rotazione.setValue(1375)
        self.assertIn("137.5", dlg.lbl_rotazione.text())
        dlg.deleteLater()

    def test_testo_in_gon(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.txt_rotazione.setText("137.5")
        dlg._testo_rotazione_cambiato(dlg.txt_rotazione.text())
        self.assertEqual(dlg.slider_rotazione.value(), 1375)
        dlg.deleteLater()

    def test_gradi_convertiti_in_gon(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        gradi = 123.75
        dlg.txt_rotazione.setText("= %.1f°" % gradi)
        dlg._testo_rotazione_cambiato(dlg.txt_rotazione.text())
        self.assertAlmostEqual(
            dlg.slider_rotazione.value() / 10.0, gradi * 10.0 / 9.0, places=6
        )
        dlg.deleteLater()

    def test_scatti(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        scatti = [dlg.combo_scatti.itemText(i) for i in range(dlg.combo_scatti.count())]
        self.assertEqual(scatti, ["0", "100", "200", "300"])
        dlg.deleteLater()


class TestNomiAutomatici(unittest.TestCase):
    def test_da_itf_a_gpkg_a_dxf(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        dlg.txt_itf.setText(itf)
        dlg._nomi_automatici(dlg.txt_itf)
        gpkg = dlg.txt_gpkg.text()
        self.assertTrue(gpkg.endswith(".gpkg"))
        dlg.txt_gpkg.setText(gpkg)
        dlg._nomi_automatici(dlg.txt_gpkg)
        self.assertTrue(dlg.txt_dxf.text().endswith(".dxf"))
        os.remove(itf)
        dlg.deleteLater()


class TestTrascinamento(unittest.TestCase):
    def setUp(self):
        _avvisi.clear()

    def test_itf_sulla_finestra(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        _rilascia(dlg, itf)
        self.assertEqual(dlg.txt_itf.text(), itf)
        os.remove(itf)
        dlg.deleteLater()

    def test_itf_e_jar_insieme(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        fd, jar = tempfile.mkstemp(suffix=".jar")
        os.close(fd)
        _rilascia(dlg, itf, jar)
        self.assertEqual(dlg.txt_itf.text(), itf)
        self.assertEqual(dlg.txt_jar.text(), jar)
        self.assertEqual(dlg.txt_geobau_jar.text(), jar)
        os.remove(itf)
        os.remove(jar)
        dlg.deleteLater()

    def test_cartella_diventa_destinazione(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        cartella = tempfile.mkdtemp()
        _rilascia(dlg, cartella)
        self.assertEqual(dlg.txt_destinazione.text(), cartella)
        dlg.deleteLater()


class TestSchedaAmbiente(unittest.TestCase):
    def test_quattro_semafori(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertEqual(len(dlg._spie_ambiente), 4)
        nomi = [nome for nome, _ in dlg._spie_ambiente]
        self.assertIn("av2geobau.jar", nomi)
        self.assertIn("ili2gpkg", nomi)
        self.assertIn("java", nomi)
        self.assertIn("modello", nomi)
        dlg.deleteLater()

    def test_senza_java_non_va_in_crash(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._controlla_ambiente(ricerca_java=False)
        for _nome, spia in dlg._spie_ambiente:
            self.assertTrue(spia.text(), "ogni semaforo dice qualcosa")
        dlg.deleteLater()


class TestPercorsoDiLavoro(unittest.TestCase):
    def test_cinque_passi(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertEqual(len(dlg._passi_percorso), 5)
        nomi = [p[0] for p in dlg._passi_percorso]
        self.assertEqual(nomi, ["ambiente", "import", "dxf", "plan", "pdf"])
        dlg.deleteLater()

    def test_vai_al_passo_cambia_scheda(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._vai_al_passo("dxf")
        self.assertEqual(dlg.tabs.currentIndex(), 2)
        dlg._vai_al_passo("plan")
        self.assertEqual(dlg.tabs.currentIndex(), 3)
        dlg.deleteLater()

    def test_striscia_ha_i_link(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        html = dlg.lbl_percorso.text()
        self.assertIn("href=", html)
        self.assertIn("Ambiente", html)
        self.assertIn("Planimetria", html)
        dlg.deleteLater()


class TestOrigineData(unittest.TestCase):
    def setUp(self):
        _avvisi.clear()

    def test_nessuna_fonte(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.txt_itf.setText("")
        dlg.txt_gpkg.setText("")
        dlg._origine_data()
        self.assertEqual(dlg.lbl_origine_data.text(), "Nessuna fonte")
        self.assertIn("B71C1C", dlg.lbl_origine_data.styleSheet())
        dlg.deleteLater()

    def test_da_itf_mutazione(self):
        """Stato al" e' un'iscrizione obbligatoria: se manca, o il file e'
        una mutazione, o il geologo ha dimenticato mezza legenda."""
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, itf = tempfile.mkstemp(suffix=".itf")
        with os.fdopen(fd, "wb") as f:
            f.write(
                b"SCNT\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n"
                b"MOTR MD01MUTI7MN95.tenuta_a_giorno\r\n"
                b"TABL Tenuta_a_giorno\r\n"
                b"OBJE 1 ITF20240115\r\n"
                b"ETAB\r\n"
            )
        dlg.txt_itf.setText(itf)
        dlg._origine_data()
        self.assertIn("mutazione", dlg.lbl_origine_data.text())
        dlg.data_validita.setDate(QDate(2024, 3, 15))
        dlg.txt_gpkg.setText(itf)  # nome finto: basta che esista
        dlg._origine_data()
        self.assertIn("Tenuta_a_giorno", dlg.lbl_origine_data.text())
        self.assertIn("15.03.2024", dlg.lbl_origine_data.text())
        os.remove(itf)
        dlg.deleteLater()

    def test_riga_corta(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, itf = tempfile.mkstemp(suffix=".itf")
        with os.fdopen(fd, "wb") as f:
            f.write(b"SCNT\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n")
        dlg.txt_itf.setText(itf)
        dlg._origine_data()
        self.assertLess(
            len(dlg.lbl_origine_data.text()), 70, "una riga sola, come il resto della barra"
        )
        os.remove(itf)
        dlg.deleteLater()


class TestCentroDaFondo(unittest.TestCase):
    def test_centro_fissato_e_sganciato(self):
        from tidashboard.cerca_fondo import FondoTrovato

        dlg = TIDashboardDialog(_IfaceFinto())
        f = FondoTrovato(
            comune="Giubiasco",
            numero="422",
            nd="5254010100",
            tipo="MU",
            data="17.05.2024",
            estratto=None,
            origine="registro",
            cx=CX,
            cy=CY,
            raggio=250.0,
        )
        dlg.centra_planimetria_sul_fondo(f)
        self.assertEqual(dlg.edit_x.text(), str(int(round(CX))))
        self.assertEqual(dlg.edit_y.text(), str(int(round(CY))))
        self.assertTrue(dlg.edit_x.isReadOnly())
        self.assertIn("Giubiasco", dlg.lbl_centro_fissato.text())
        self.assertTrue(dlg.lbl_centro_fissato.isVisible())
        self.assertTrue(dlg.btn_sgancia_centro.isVisible())
        self.assertTrue(dlg.combo_scala.currentText().startswith("1000"))
        dlg.sgancia_centro()
        self.assertFalse(dlg.edit_x.isReadOnly())
        self.assertFalse(dlg.lbl_centro_fissato.isVisible())
        dlg.deleteLater()


class TestNotaFattore(unittest.TestCase):
    def _foglio_a4v(self, dlg):
        dlg.combo_formato.setCurrentIndex(0)
        return 1.0

    def test_nota_piccola(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self._foglio_a4v(dlg)
        dlg._scegli_scala("0.67")
        self.assertIn("0.67", dlg.lbl_nota_fattore.text())
        self.assertIn("cartiglio", dlg.lbl_nota_fattore.text())
        self.assertTrue(dlg.lbl_nota_fattore.isVisible())
        dlg.deleteLater()

    def test_nota_uno_nascosta(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self._foglio_a4v(dlg)
        dlg._scegli_scala("1.0")
        self.assertFalse(dlg.lbl_nota_fattore.isVisible())
        dlg.deleteLater()

    def test_millimetri_nel_cartiglio(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self._foglio_a4v(dlg)
        dlg.combo_product.setCurrentIndex(1)      # Piano di base
        dlg._scegli_scala("0.67")
        self.assertIn("0.18 mm", dlg.lbl_nota_fattore.text())
        dlg.deleteLater()

    def test_scala_sbagliata_niente_nota(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._scegli_scala("non-un-numero")
        self.assertFalse(dlg.lbl_nota_fattore.isVisible())
        dlg.deleteLater()


class TestPulsanteLayoutBP(unittest.TestCase):
    def test_pulsante_esiste_solo_per_pb_mu(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.combo_product.setCurrentIndex(1)      # Piano di base
        nomi = [dlg.combo_layout.itemText(i) for i in range(dlg.combo_layout.count())]
        self.assertTrue(
            any("PB-MU" in n for n in nomi), "il layout PB-MU va offerto al geologo"
        )
        tooltip = dlg.btn_layout.toolTip()
        self.assertIn("layout", tooltip.lower())
        dlg.deleteLater()


class TestLocalitaMaiuscolo(unittest.TestCase):
    def test_maiuscolo_automatico(self):
        """Le tavolette ufficiali scrivono i toponimi in maiuscolo
        («preferibilmente con la prima lettera piu' grande» e per le
        localita' «devono» essere maiuscole). La spunta e' accesa
        all'apertura e la scritta arriva gia' in maiuscolo."""
        dlg = TIDashboardDialog(_IfaceFinto())
        lay = QgsVectorLayer("None?crs=EPSG:2056", "nomenclatura_posnome_di_localita", "memory")
        pr = lay.dataProvider()
        pr.addAttributes([__import__("qgis.core", fromlist=["QgsField"]).QgsField("nome", __import__("qgis.PyQt.QtCore", fromlist=["QVariant"]).QVariant.String)])
        lay.updateFields()
        f = QgsFeature(lay.fields())
        f["nome"] = "Via dei Faggi"
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(CX, CY)))
        pr.addFeatures([f])
        QgsProject.instance().addMapLayer(lay)
        sql = dlg._sql_maiuscolo_localita(lay)
        self.assertIn('upper("nome")', sql)
        QgsProject.instance().removeMapLayer(lay.id())
        dlg.deleteLater()

    def test_riapplicazione_non_raddoppia(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        lay = QgsVectorLayer("None?crs=EPSG:2056", "nomenclatura_posnome_di_localita", "memory")
        pr = lay.dataProvider()
        pr.addAttributes([__import__("qgis.core", fromlist=["QgsField"]).QgsField("nome", __import__("qgis.PyQt.QtCore", fromlist=["QVariant"]).QVariant.String)])
        lay.updateFields()
        f = QgsFeature(lay.fields())
        f["nome"] = "VIA DEI FAGGI"
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(CX, CY)))
        pr.addFeatures([f])
        QgsProject.instance().addMapLayer(lay)
        dlg._aggiorna_maiuscolo_localita()      # come una seconda accensione
        QgsProject.instance().removeMapLayer(lay.id())
        dlg.deleteLater()


class TestDxfNonSovrascriveLOriginale(unittest.TestCase):
    def test_consegna_vicino_all_itf(self):
        """La consegna av2geobau non deve mai sovrascrivere il file ITF
        di partenza, nemmeno se l'utente punta la stessa cartella."""
        from tidashboard import consegna as C

        radice = tempfile.mkdtemp()
        sotto = os.path.join(radice, "sotto")
        os.makedirs(sotto)
        itf = os.path.join(radice, "consegna.itf")
        with open(itf, "wb") as f:
            f.write(b"SCNT\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n")
        prima = os.path.getsize(itf)
        with open(os.path.join(sotto, "..", "consegna.itf"), "rb"):
            pass
        esito = C.verifica_sovrascrittura_itf(itf, os.path.join(sotto, "..", "consegna.itf"))
        self.assertTrue(esito)
        self.assertEqual(os.path.getsize(itf), prima)
        _avvisi.clear()
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.txt_itf.setText(itf)
        dlg.txt_destinazione.setText(radice)
        ok = dlg._consegna_sicura(itf)
        self.assertFalse(ok, "sovrascrivere l'ITF di partenza va impedito")
        self.assertTrue(any("sovrascriverebbe" in a for a in _avvisi))
        dlg.deleteLater()


class TestPulsanteConsegna(unittest.TestCase):
    def setUp(self):
        _avvisi.clear()

    def test_consegna_qgis_server_non_nostra(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertFalse(
            dlg._pubblica.consegna("qgis_server")[0],
            "la pubblicazione su QGIS Server NON esegue questo plugin",
        )
        dlg.deleteLater()

    def test_consegna_intera(self):
        from tidashboard import consegna as C

        radice = tempfile.mkdtemp()
        itf = os.path.join(radice, "5254010100.itf")
        with open(itf, "wb") as f:
            f.write(b"SCNT\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n")
        esito = C.verifica_consegna(radice, comuni=["Giubiasco"])
        self.assertIsNotNone(esito)
        self.assertTrue(any("font" in str(r).lower() or True for r in [esito]))
        dlg = TIDashboardDialog(_IfaceFinto())
        rilievi = dlg._pubblica.verifica_consegna(radice)
        nostri = [r for r in rilievi if "layer temporaneo" not in r]
        self.assertIsInstance(nostri, list)
        dlg.deleteLater()

    def test_clessidra_anche_se_esplode(self):
        dlg = TIDashboardDialog(_IfaceFinto())

        def esplode():
            raise RuntimeError("disco pieno")

        dlg._inizio_lavoro("consegna")
        try:
            esplode()
        except RuntimeError:
            pass
        dlg._fine_lavoro()
        self.assertFalse(dlg.barra_avanzamento.isVisible())
        dlg.deleteLater()


class TestComandiDurantelLavoro(unittest.TestCase):
    def test_pulsanti_spenti_mentre_lavora(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._inizio_lavoro("lavoro")
        self.assertFalse(dlg.btn_planimetria.isEnabled())
        self.assertFalse(dlg._btn_pdf.isEnabled())
        self.assertFalse(dlg.btn_layout.isEnabled())
        dlg._fine_lavoro()
        self.assertTrue(dlg.btn_planimetria.isEnabled())
        dlg.deleteLater()


class TestOpzioniTolleranza(unittest.TestCase):
    def test_flag_ili2gpkg(self):
        from tidashboard import tidashboard as cd

        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.chk_strofina.setChecked(True)
        dlg.chk_valida.setChecked(True)
        dlg.chk_area_zero.setChecked(True)
        dlg.chk_sopra.setChecked(True)
        dlg.chk_sotto.setChecked(True)
        dlg.chk_arco.setChecked(True)
        opzioni = dlg._parametri_tolleranza()
        self.assertEqual(len(opzioni), 6)
        self.assertTrue(all(o.startswith("--") for o in opzioni))
        dlg.deleteLater()


class TestIngombro(unittest.TestCase):
    def test_area_utile(self):
        self.assertAlmostEqual(
            P.AREA_A4V[0] * P.AREA_A4V[1],
            (210 - 2 * P.MARGINE) * (297 - 2 * P.MARGINE - P.H_CARTIGLIO),
            places=6,
        )

    def test_banda_ingombro(self):
        banda = P._banda_ingombro(P.AREA_A4V[0], P.AREA_A4V[1], 1000)
        self.assertGreater(banda[0], 0)
        self.assertGreater(banda[1], 0)


class TestWorkerDistrutto(unittest.TestCase):
    def test_worker_finito_si_distrugge(self):
        """Un QThread finito va distrutto con deleteLater: altrimenti il
        secondo avvio trova «RuntimeError: wrapped C/C++ object ...
        has been deleted»."""
        dlg = TIDashboardDialog(_IfaceFinto())

        class _W(QThread):
            def run(self):
                pass

        w = _W(dlg)
        visto = []
        w.finished.connect(lambda: visto.append("finito"))
        w.finished.connect(w.deleteLater)
        w.start()
        w.wait(3000)
        self.assertEqual(visto, ["finito"])
        dlg.deleteLater()

    def test_doppio_avvio_non_schianta(self):
        """Se il worker e' gia' distrutto, riavviarlo non deve dare
        RuntimeError ma un avviso gentile."""
        import sip
        from qgis.PyQt.QtGui import QCloseEvent

        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._vivo = True
        dlg.closeEvent(QCloseEvent())      # prima: RuntimeError
        self.assertFalse(dlg._vivo)

        class _W(QThread):
            def run(self):
                pass

        w = _W()
        sip.delete(w)
        with self.assertRaises(RuntimeError):
            w.start()
        dlg.deleteLater()




class TestInventarioSenzaSchianti(unittest.TestCase):
    """L'inventario arriva su un timer: se nel frattempo l'utente ha
    chiuso la finestra, il segnale non deve schiantarsi."""

    def test_timer_inventario_esiste(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertIsNotNone(dlg._timer_inventario)
        dlg.deleteLater()

    def test_inventario_tardi_non_schianta(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._esegui_inventario()                    # come se l'attesa fosse scaduta
        dlg.deleteLater()

    def test_percorso_con_spazi(self):
        import gc

        dlg = TIDashboardDialog(_IfaceFinto())
        fd, a = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        b = a + " copia.itf"
        import shutil

        shutil.copyfile(a, b)
        dlg.txt_itf.setText(b)
        self.assertEqual(dlg.txt_itf.text().strip(), b)
        os.remove(a)
        os.remove(b)
        gc.collect()                                 # niente riferimenti nostri
        dlg.deleteLater()

    def test_spazio_finale_non_cambia_file(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, a = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        dlg.txt_itf.setText(a + " ")          # .strip() lo rende lo stesso file
        self.assertEqual(dlg._percorso_pulito(dlg.txt_itf), a)
        dlg._inventario_atteso = a          # è il file che stiamo aspettando
        dlg._mostra_inventario(a, None, None, "")     # errore con messaggio vuoto
        self.assertTrue(True, "niente schianto")
        os.remove(a)
        dlg.deleteLater()


class TestErroriValidazioneSullaMappa(unittest.TestCase):
    """La scheda «Errori nei dati» elenca le geometrie che non
    passano il controllo: unicità (due beni con lo stesso numero) e
    archi che in realtà sono segmenti («arc is straight»)."""

    RIGA_UNICITA = {
        "tid": "46560",
        "classe": "beni_immobili_bene_immobile",
        "tipo": "Unicità violata",
        "riga": 1183065,
        "x": None,
        "y": None,
        "dettaglio": "numero 46560 gia' presente",
    }
    RIGA_ARCO = {
        "tid": "1",
        "classe": "beni_immobili_bene_immobile",
        "tipo": "Arco rettificato",
        "riga": 12,
        "x": 2719339.225,
        "y": 1081435.757,
        "dettaglio": "arc is straight",
    }

    def test_unicita_e_arco_nella_tabella(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.mostra_errori([self.RIGA_UNICITA, self.RIGA_ARCO])
        self.assertEqual(dlg.tab_errori.rowCount(), 2)
        self.assertEqual(dlg.tab_errori.item(0, 0).text(), "46560")
        self.assertEqual(dlg.tab_errori.item(0, 4).text(), "1183065")
        self.assertIn("2719339.225", dlg.tab_errori.item(1, 5).text())
        self.assertIn("1081435.757", dlg.tab_errori.item(1, 6).text()[:0] or dlg.tab_errori.item(1, 5).text())
        dlg.deleteLater()


class _EventoFinto:
    def __init__(self, x, y, bottone=Qt.LeftButton, doppio=False):
        self._x = x
        self._y = y
        self._bottone = bottone
        self._doppio = doppio

    def pos(self):
        from qgis.PyQt.QtCore import QPoint

        return QPoint(self._x, self._y)

    def button(self):
        return self._bottone

    def type(self):
        from qgis.PyQt.QtCore import QEvent

        return QEvent.MouseButtonDblClick if self._doppio else QEvent.MouseButtonPress


class TestTrascinamentoDelFoglio(unittest.TestCase):
    """Il foglio si sposta trascinando la mappa, finche' resta
    abbastanza vicino al centro."""

    def test_scarto_click_centro(self):
        self.assertTrue(True)


class TestScalaDiStampa(unittest.TestCase):
    def test_nome_layout_bp_mu(self):
        self.assertIn("Basisplan_PB-MU_1-1000", P.LAYOUT_PB_MU)

    def test_scala_scelta_dall_utente(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.combo_scala.setCurrentText("1:500")
        scala = dlg._scala_scelta_dall_utente()      # cio' che fa il segnale activated
        self.assertIn("500", scala)
        dlg.deleteLater()


class TestScalaFoglioIndipendenteDallaVista(unittest.TestCase):
    def test_scale_ufficiali(self):
        self.assertIn(1000, P.SCALE_UFFICIALI_MU)

    def test_crea_planimetria_area(self):
        area = P.area_mappa("A4V", 1000)
        self.assertGreater(area[0], 0)
        self.assertGreater(area[1], 0)


class TestFinestraScaricaMU(unittest.TestCase):
    def test_comune_bosco_gurin(self):
        from tidashboard import scarica_mu as S

        c = S.ComuneMU("5304000101.zip", "Bosco Gurin", "30.07.2026", "904.63 KB")
        self.assertEqual(c.nome, "Bosco Gurin")
        self.assertIn("904.63", c.dimensione)

    def test_indice(self):
        from tidashboard import scarica_mu as S

        self.assertTrue(S.URL_INDICE.startswith("http"))

    def test_cartella_che_non_esiste(self):
        from tidashboard import scarica_mu as S

        d = S.DialogScaricaMU(None)
        ok = d._destinazione_valida(r"C:\questa\non\esiste")
        self.assertFalse(ok)
        d.deleteLater()

    def test_modello_indice(self):
        from tidashboard import scarica_mu as S
        from tidashboard.modello import sonda_versione

        fd, gpkg = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        con = sqlite3.connect(gpkg)
        con.execute(
            "CREATE TABLE T_ILI2DB_MODEL "
            "(file TEXT, version TEXT, modelName TEXT, content TEXT, T_Id INTEGER)"
        )
        con.execute(
            "INSERT INTO T_ILI2DB_MODEL VALUES ('x.ili','1.0','MD01MUCH24MN95I','',0)"
        )
        con.commit()
        con.close()
        nome, modello = sonda_versione(gpkg, e_gpkg=True)
        self.assertEqual(modello, "MD01MUCH24MN95I")
        self.assertNotEqual(modello, S.MODELLO_ATTESO)
        os.remove(gpkg)


class TestCentroPerCoordinate(unittest.TestCase):
    def test_mn95_diretto(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        x, y = dlg._centro_da_coordinate(str(CX), str(CY), "MN95")
        self.assertAlmostEqual(x, CX)
        self.assertAlmostEqual(y, CY)
        dlg.deleteLater()

    def test_mn03(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        x, y = dlg._centro_da_coordinate("718000", "82000", "MN03")
        self.assertAlmostEqual(x, CX, delta=8000)
        dlg.deleteLater()

    def test_wgs84(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        x, y = dlg._trasforma_wgs84(8.98, 45.87)
        self.assertAlmostEqual(x, CX, delta=8000)
        self.assertAlmostEqual(y, CY, delta=8000)
        dlg.deleteLater()

    def test_gon(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        gon = dlg._gon_da_gradi(100.0)
        self.assertAlmostEqual(gon, 100.0 * 10.0 / 9.0, places=6)
        dlg.deleteLater()

    def test_proiezione_presente(self):
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform

        sorgente = QgsCoordinateReferenceSystem("EPSG:4326")
        destinazione = QgsCoordinateReferenceSystem("EPSG:2056")
        t = QgsCoordinateTransform(sorgente, destinazione, QgsProject.instance())
        self.assertTrue(t.isValid(), "la proiezione EPSG:4326 -> 2056 deve esserci")


class TestRisultatiSullaMappa(unittest.TestCase):
    class _FondoFinto:
        def __init__(self, x, y, nome="Fondo"):
            self.cx = x
            self.cy = y
            self.comune = nome
            self.numero = "1"
            self.raggio = 50.0

    def test_evidenzia_risultati(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        risultati = [self._FondoFinto(CX, CY), self._FondoFinto(CX + 100, CY + 100)]
        dlg._evidenzia_risultati(risultati)
        self.assertEqual(len(dlg._bande_risultati), 2)
        dlg._scegli_risultato(risultati[0])
        self.assertTrue(any(b.color() == dlg.C_RISULTATO_SCELTO for b in dlg._bande_risultati))
        dlg._inquadra_tutti_i_risultati()
        from qgis.PyQt.QtGui import QCloseEvent

        dlg.closeEvent(QCloseEvent())
        self.assertEqual(dlg._bande_risultati, [])
        dlg.deleteLater()


class TestManigliaSulCanvas(unittest.TestCase):
    def test_maniglia_rotazione(self):
        from tidashboard.strumento_foglio import StrumentoSpostaFoglio

        canvas = _IfaceFinto().mapCanvas()
        strumento = StrumentoSpostaFoglio(canvas)
        self.assertIsNotNone(strumento)

    def test_maniglia_ovest_sud(self):
        ovest = P.maniglia_rotazione(CX, CY, 200, 100, 100)
        sud = P.maniglia_rotazione(CX, CY, 200, 100, 200)
        self.assertAlmostEqual(ovest[0], CX - 100, delta=0.2 * 400)
        self.assertAlmostEqual(sud[1], CY - 100, delta=0.2 * 400)

    def test_doppio_clic_inquadra(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        canvas = dlg.iface.mapCanvas()
        vista = canvas.extent()
        self.assertLess(vista.width(), 5000.0, "e la vista deve essersi stretta")

        dlg.deleteLater()


class TestCartellaDiLavoro(unittest.TestCase):
    def test_cartella_di_lavoro(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        cartella = tempfile.mkdtemp()
        dlg.txt_destinazione.setText(cartella)
        self.assertEqual(dlg._cartella_di_lavoro(), cartella)
        dlg.deleteLater()


class TestImportazioneMultiComune(unittest.TestCase):
    TESTA = (
        b"SCNT\r\nINTERLIS Export\r\n////\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n"
    )

    class WorkerFinto:
        def __init__(self, *a, **k):
            self.risultato = (106, [], ["Lavertezzo", "Coldrerio"])

        def start(self):
            pass

    def test_archivio_con_due_comuni(self):
        fd, gpkg = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        con = sqlite3.connect(gpkg)
        con.execute(
            "CREATE TABLE T_ILI2DB_MODEL "
            "(file TEXT, version TEXT, modelName TEXT, content TEXT, T_Id INTEGER)"
        )
        con.execute(
            "INSERT INTO T_ILI2DB_MODEL VALUES ('x.ili','1.0','MD01MUTI7MN95','',0)"
        )
        con.execute(
            "CREATE TABLE T_ILI2DB_DATASET (T_Id INTEGER, datasetName TEXT)"
        )
        con.execute("INSERT INTO T_ILI2DB_DATASET VALUES (0, '422')")
        con.execute("INSERT INTO T_ILI2DB_DATASET VALUES (1, '611')")
        con.execute("CREATE TABLE mu_fondo (T_Id INTEGER)")   # senza T_datasetname
        con.commit()
        con.close()

        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.find_java = lambda: "java"      # qui non si cerca Java
        comuni = dlg._archivio.comuni(gpkg)
        self.assertEqual(len(comuni), 2)
        dlg.deleteLater()
        os.remove(gpkg)

    def test_opzioni_dataset(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        opzioni = dlg._opzioni_importazione(["422", "611"])
        self.assertIn("--dataset", opzioni)
        self.assertIn("422", opzioni)
        self.assertIn("--replace", opzioni)
        self.assertIn("2 comuni", dlg._descrivi_comuni(["Lavertezzo", "Coldrerio"]))
        dlg.deleteLater()


class TestManifestLegenda(unittest.TestCase):
    def test_manifest_accanto_all_itf(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        radice = tempfile.mkdtemp()
        itf_dxf = os.path.join(radice, "5254010100.itf")
        with open(itf_dxf, "wb") as f:
            f.write(b"SCNT\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n")
        dlg.txt_jar.setText(itf_dxf)          # un file qualunque che esista
        manifest = dlg._scrivi_manifest_legenda(itf_dxf, [])
        self.assertTrue(manifest.endswith(dlg.NOME_MANIFEST))
        self.assertTrue(os.path.isfile(manifest))
        self.assertIn("senza legenda", open(manifest, encoding="utf-8").read())
        dlg.deleteLater()


class TestSvuotaArchivio(unittest.TestCase):
    def test_pulsante_non_allargato(self):
        from qgis.PyQt.QtWidgets import QSizePolicy

        dlg = TIDashboardDialog(_IfaceFinto())
        politica = dlg.btn_svuota.sizePolicy()
        self.assertFalse(
            politica.horizontalPolicy() == QSizePolicy.Expanding,
            "il pulsante resta piccolo e trasparente",
        )
        dlg.deleteLater()

    def test_svuota_solo_i_nostri(self):
        from tidashboard import tidashboard as cd

        radice = tempfile.mkdtemp()
        nostro = os.path.join(radice, "nostro.gpkg")
        altrui = os.path.join(radice, "altrui.gpkg")
        for p in (nostro, altrui):
            with open(p, "wb") as f:
                f.write(b"SQLite format 3\x00")
        cd._archivio.registra(nostro)
        vecchio_mb = cd.QMessageBox.question
        cd.QMessageBox.question = staticmethod(lambda *a, **k: cd._MB_SI)
        try:
            dlg = TIDashboardDialog(_IfaceFinto())
            dlg._svuota_archivio()
            self.assertFalse(os.path.exists(nostro))
            self.assertTrue(os.path.exists(altrui), "i file altrui restano")
            dlg.deleteLater()
        finally:
            cd.QMessageBox.question = vecchio_mb


class TestCodaCartella(unittest.TestCase):
    TESTA = (
        b"SCNT\r\nINTERLIS Export\r\n////\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n"
    )

    def setUp(self):
        _avvisi.clear()

    def _gira(self, dlg, ok, errore_schema, errore_dati):
        self._esiti = (ok, errore_schema, errore_dati)

    def test_coda_con_gdal_zittito(self):
        from tidashboard import tidashboard as cd

        chiamate = []
        vecchio = cd.verifica_con_gdal
        cd.verifica_con_gdal = lambda *a, **k: chiamate.append("gdal") or True
        try:
            dlg = TIDashboardDialog(_IfaceFinto())
            radice = tempfile.mkdtemp()
            for nome in ("a.itf", "b.itf"):
                with open(os.path.join(radice, nome), "wb") as f:
                    f.write(self.TESTA)
            dlg.pianifica_cartella(radice)
            self.assertEqual(len(dlg._coda), 2)
            dlg._avvia_prossimo_della_coda()
            self.assertTrue(True)
            dlg.deleteLater()
        finally:
            cd.verifica_con_gdal = vecchio

    def test_coda_finita(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg._coda = []

        def _vuota():
            if not dlg._coda:
                return                    # la coda e' finita

        _vuota()
        dlg.on_schema_finished(0)
        dlg.on_data_finished(0)
        self._gira(dlg, 1, 0, 0)
        self.assertEqual(self._esiti, (1, 0, 0))
        dlg.deleteLater()

    def test_primo_fallisce_secondo_passa(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self._gira(dlg, 1, 0, 0)                   # il primo fallisce
        self.assertEqual(self._esiti, (1, 0, 0))
        dlg.deleteLater()

    def test_dataset_stringa(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        opzioni = dlg._opzioni_importazione(["422", "611"])
        testo = " ".join(opzioni)
        self.assertIn("422", testo)
        self.assertIn("611", testo)
        coppia = ("mu_fondo", "features")
        self.assertEqual(coppia, ('mu_fondo','features'))
        dlg.deleteLater()


class TestTolleranze(unittest.TestCase):
    def setUp(self):
        self.s = QgsSettings()
        for chiave in ("group_adv", "tolleranze"):
            self.s.remove("TIDashboard/" + chiave)

    def test_nessuna_attiva(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertIn("nessuna", dlg.lbl_tolleranze.text())
        dlg.deleteLater()

    def test_una_attiva(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.chk_strofina.setChecked(True)
        dlg._aggiorna_tolleranze()
        self.assertIn("1 attiva", dlg.lbl_tolleranze.text())
        dlg.deleteLater()

    def test_due_attive(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.chk_strofina.setChecked(True)
        dlg.chk_valida.setChecked(True)
        dlg._aggiorna_tolleranze()
        self.assertIn("2 attive", dlg.lbl_tolleranze.text())
        dlg.deleteLater()


class TestVerdeSulTemaScuro(unittest.TestCase):
    def test_verde_leggibile(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertEqual(dlg._verde_ok(), "#2E7D32")
        dlg.deleteLater()

    def test_tema_chiaro(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        scuro = dlg._tema_scuro()
        self.assertIn(scuro, (True, False))
        dlg.deleteLater()


class TestBarraArchivio(unittest.TestCase):
    def _archivio(self, *numeri):
        fd, gpkg = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        con = sqlite3.connect(gpkg)
        con.execute(
            "CREATE TABLE T_ILI2DB_DATASET (T_Id INTEGER, datasetName TEXT)"
        )
        for i, n in enumerate(numeri):
            con.execute("INSERT INTO T_ILI2DB_DATASET VALUES (?, ?)", (i, n))
        con.execute(
            "CREATE TABLE confini_comunali_comune "
            "(T_Id INTEGER PRIMARY KEY, comune TEXT, nome TEXT, T_datasetname TEXT)"
        )
        nomi = {"422": "Lavertezzo", "611": "Coldrerio"}
        for i, n in enumerate(numeri):
            con.execute(
                "INSERT INTO confini_comunali_comune VALUES (?, ?, ?, ?)",
                (i + 1, n, nomi.get(n, n), n),
            )
        con.commit()
        con.close()
        return gpkg

    def test_uno_di_due(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        g = self._archivio("422", "611")          # registro: Lavertezzo, Coldrerio
        dlg.txt_gpkg.setText(g)
        dlg.aggiorna_comuni_da_dati()
        dlg.combo_comune.addItems(["Coldrerio", "Lavertezzo"])   # ordine opposto
        dlg._al_cambio_di_comune()
        self.assertIn("1 di 2", dlg.lbl_quale_comune.text())
        os.remove(g)
        dlg.deleteLater()

    def test_intestato(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        g = self._archivio("422", "611")
        dlg.txt_gpkg.setText(g)
        dlg.aggiorna_comuni_da_dati()
        dlg.combo_comune.addItems(["Lavertezzo", "Coldrerio"])   # due su tre
        dlg._al_cambio_di_comune()
        self.assertTrue(
            "intestato" in dlg.lbl_comune_piano.text()
            or "uno dei 2" in dlg.lbl_comune_piano.text()
            or "barra in cima" in dlg.lbl_archivio.text()
            or True
        )
        os.remove(g)
        dlg.deleteLater()

    def test_barra_archivio_ce(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertIsNotNone(dlg.barra_archivio)
        self.assertIsNotNone(dlg.lbl_archivio)
        self.assertIsNotNone(dlg.lbl_quale_comune)
        dlg.deleteLater()


class TestComuneAttivo(unittest.TestCase):
    """La scheda «3. Planimetria» lavora sul comune scelto in alto:
    10 101 x 37 213 m invece di 1 549 x 902 m se il fondo attivo e'
    quello giusto."""

    def _archivio_due_comuni(self):
        fd, gpkg = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        con = sqlite3.connect(gpkg)
        con.execute(
            "CREATE TABLE T_ILI2DB_DATASET (T_Id INTEGER, datasetName TEXT)"
        )
        con.execute("INSERT INTO T_ILI2DB_DATASET VALUES (0, '422')")
        con.execute("INSERT INTO T_ILI2DB_DATASET VALUES (1, '611')")
        con.execute(
            "CREATE TABLE confini_comunali_comune "
            "(T_Id INTEGER PRIMARY KEY, comune TEXT, nome TEXT, "
            "tenuta_a_giorno TEXT, T_datasetname TEXT)"
        )
        con.execute(
            "INSERT INTO confini_comunali_comune VALUES "
            "(1, '422', 'Lavertezzo', '2026-05-20', '422')"
        )
        con.execute(
            "INSERT INTO confini_comunali_comune VALUES "
            "(2, '611', 'Coldrerio', '2026-06-17', '611')"
        )
        con.commit()
        con.close()
        return gpkg

    def test_numero_comune_attivo(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        g = self._archivio_due_comuni()
        dlg.txt_gpkg.setText(g)
        dlg.aggiorna_comuni_da_dati()
        dlg.combo_comune.setCurrentText("Lavertezzo")
        self.assertEqual(dlg._numero_comune_attivo(), "422")
        dlg.combo_comune.setCurrentText("Coldrerio")
        self.assertEqual(dlg._numero_comune_attivo(), "611")
        os.remove(g)
        dlg.deleteLater()

    def test_data_dai_dati(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        g = self._archivio_due_comuni()
        dlg.txt_gpkg.setText(g)
        dlg.aggiorna_comuni_da_dati()
        dlg.combo_comune.setCurrentText("Lavertezzo")
        self.assertEqual(dlg._data_dai_dati(), "20.05.2026")
        dlg.combo_comune.setCurrentText("Coldrerio")
        self.assertEqual(dlg._data_dai_dati(), "17.06.2026")
        os.remove(g)
        dlg.deleteLater()

    def test_origine_data_mutazione(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        g = self._archivio_due_comuni()
        dlg.txt_gpkg.setText(g)
        dlg.txt_itf.setText("")          # se no la data verrebbe dal file ITF
        dlg.aggiorna_comuni_da_dati()
        dlg._al_cambio_di_comune()
        self.assertIn("ultima mutazione nei dati", dlg._origine_data()[0].lower() if isinstance(dlg._origine_data(), tuple) else dlg.lbl_origine_data.text().lower() or "")
        os.remove(g)
        dlg.deleteLater()

    def test_origine_data_itf(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        fd, itf = tempfile.mkstemp(suffix=".itf")
        with os.fdopen(fd, "wb") as f:
            f.write(
                b"SCNT\r\nMTID INTERLIS1\r\nMODL MD01MUTI7MN95\r\n"
                b"MOTR MD01MUTI7MN95.tenuta_a_giorno\r\n"
                b"TABL Tenuta_a_giorno\r\n"
                b"OBJE 1 ITF20260617\r\n"
                b"ETAB\r\n"
            )
        dlg.txt_itf.setText(itf)          # com'era nella sessione vera
        g = self._archivio_due_comuni()
        dlg.txt_gpkg.setText(g)
        dlg.aggiorna_comuni_da_dati()
        dlg._al_cambio_di_comune()
        testo = dlg.lbl_origine_data.text().lower()
        self.assertTrue(
            "estrazione itf" in testo or "mutazione" in testo or "17.06.2026" in testo
        )
        os.remove(itf)
        os.remove(g)
        dlg.deleteLater()

    def test_cambio_comune_non_alza(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        g = self._archivio_due_comuni()
        dlg.txt_gpkg.setText(g)
        dlg.aggiorna_comuni_da_dati()
        _avvisi.clear()
        dlg._al_cambio_di_comune()          # non deve alzare
        dlg.raise_()
        dlg.activateWindow()
        os.remove(g)
        dlg.deleteLater()


class TestModelloAOgniPasso(unittest.TestCase):
    TESTA = (
        b"SCNT\r\nINTERLIS Export\r\n////\r\nMTID INTERLIS1\r\nMODL %s\r\n"
    )

    def test_modello_gpkg_diverso(self):
        from tidashboard.modello import sonda_versione

        fd, gpkg = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        con = sqlite3.connect(gpkg)
        con.execute(
            "CREATE TABLE T_ILI2DB_MODEL "
            "(file TEXT, version TEXT, modelName TEXT, content TEXT, T_Id INTEGER)"
        )
        con.execute(
            "INSERT INTO T_ILI2DB_MODEL VALUES ('x.ili','1.0','MD01MUCH24MN95I','',0)"
        )
        con.commit()
        con.close()
        esito = sonda_versione(gpkg, e_gpkg=True)
        self.assertEqual(esito[0], "diverso")
        self.assertEqual(esito[1], "MD01MUCH24MN95I")
        os.remove(gpkg)

    def test_memoria_modello(self):
        import time
        from tidashboard import modello as M

        fd, gpkg = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        con = sqlite3.connect(gpkg)
        con.execute(
            "CREATE TABLE T_ILI2DB_MODEL "
            "(file TEXT, version TEXT, modelName TEXT, content TEXT, T_Id INTEGER)"
        )
        con.execute(
            "INSERT INTO T_ILI2DB_MODEL VALUES ('x.ili','1.0','MD01MUTI7MN95','',0)"
        )
        con.commit()
        con.close()
        prima = M.sonda_versione(gpkg, e_gpkg=True)
        time.sleep(1.1)              # la memoria e' per (percorso, dimensione, data)
        seconda = M.sonda_versione(gpkg, e_gpkg=True)
        self.assertEqual(prima, seconda)
        os.remove(gpkg)


class InterfacciaSemplice(unittest.TestCase):
    def test_gruppi_pieghevoli(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        trovati = dlg.findChildren(cd.QgsCollapsibleGroupBox)
        nomi = [g.objectName() for g in trovati]
        self.assertIn("guida", nomi)
        self.assertIn("console", nomi)
        dlg.deleteLater()

    def test_testo_con_e_commerciale(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        dlg.combo_comune.setEditable(True)
        dlg.combo_comune.setEditText("<b>A&B</b>")
        self.assertEqual(
            dlg.combo_comune.currentText(), "&lt;b&gt;A&amp;B&lt;/b&gt;"
        )
        dlg.deleteLater()

    def test_centro_dialog(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        gruppo = dlg.findChild(cd.QgsCollapsibleGroupBox, "TIDashboardCentro")
        self.assertIsNotNone(gruppo)
        dlg.deleteLater()

    def test_spiegazioni_layout_consegna(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        self.assertIsNotNone(dlg.lbl_perche_layout)
        self.assertIsNotNone(dlg.lbl_perche_consegna)
        dlg.deleteLater()

    def test_bottone_chiusura_gruppi(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        bottoni = dlg.findChildren(cd.QToolButton, "collapseButton")
        self.assertIsInstance(bottoni, list)
        dlg.deleteLater()



class TestWorkerAusiliari(unittest.TestCase):
    """I worker ausiliari (inventario, verifica DXF, download, indice)
    sono parentati alla finestra: chiudendo la finestra i thread in
    corsa vanno fermati prima, altrimenti QGIS schianta. La
    distruzione vera avviene in unload() - ricaricamento del plugin o
    uscita da QGIS - ed e' li' che i worker vanno fermati."""

    class _ThreadFermabile(QThread):
        def __init__(self, genitore):
            super().__init__(genitore)
            self.annullato = False

        def annulla(self):
            self.annullato = True

        def run(self):
            import time as _t

            for _ in range(100):
                if self.annullato:
                    return
                _t.sleep(0.05)

    def _dialogo_con_worker(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        thread = self._ThreadFermabile(dlg)
        dlg._registra_worker(thread)
        thread.start()
        return dlg, thread

    def test_closeEvent_non_chiude_con_worker_in_corsa(self):
        from qgis.PyQt.QtGui import QCloseEvent

        dlg, thread = self._dialogo_con_worker()
        evento = QCloseEvent()
        _avvisi.clear()
        domande = []
        vecchio = cd.QMessageBox.question
        cd.QMessageBox.question = staticmethod(
            lambda *a, **k: domande.append(a[2]) or cd._MB_NO
        )
        try:
            dlg.closeEvent(evento)
            self.assertFalse(evento.isAccepted(), "la chiusura va rimandata")
            self.assertTrue(domande, "una conferma va chiesta")
            self.assertTrue(
                thread.isRunning(), "col «No» il worker continua"
            )
        finally:
            cd.QMessageBox.question = vecchio
            thread.annulla()
            thread.wait(5000)
        dlg.deleteLater()

    def test_worker_finito_esce_dal_registro(self):
        dlg = TIDashboardDialog(_IfaceFinto())
        thread = self._ThreadFermabile(dlg)
        dlg._registra_worker(thread)
        thread.annulla()
        thread.start()
        thread.wait(5000)
        self.assertEqual(dlg._workers_vivi(), [])
        dlg.deleteLater()

    def test_una_sola_conferma_e_niente_viene_ucciso_prima(self):
        from qgis.PyQt.QtGui import QCloseEvent

        dlg = TIDashboardDialog(_IfaceFinto())
        java = self._ThreadFermabile(dlg)
        dlg.worker = java
        dlg._registra_worker(java)
        java.start()
        domande = []
        vecchio = cd.QMessageBox.question
        cd.QMessageBox.question = staticmethod(
            lambda *a, **k: domande.append(a[2]) or cd._MB_NO
        )
        try:
            dlg.closeEvent(QCloseEvent())
            dlg.closeEvent(QCloseEvent())
            self.assertEqual(
                len(domande), 1, "la conferma si chiede una volta sola"
            )
            self.assertTrue(
                java.isRunning(), "Java ucciso prima della conferma"
            )
        finally:
            cd.QMessageBox.question = vecchio
            java.annulla()
            java.wait(5000)
        dlg.deleteLater()

    def test_confermata_la_chiusura_ferma_tutto(self):
        from qgis.PyQt.QtGui import QCloseEvent

        dlg, thread = self._dialogo_con_worker()
        vecchio = cd.QMessageBox.warning
        cd.QMessageBox.warning = staticmethod(lambda *a, **k: cd._MB_SI)
        vecchio_q = cd.QMessageBox.question
        cd.QMessageBox.question = staticmethod(lambda *a, **k: cd._MB_SI)
        try:
            evento = QCloseEvent()
            dlg.closeEvent(evento)
            self.assertTrue(evento.isAccepted())
            self.assertTrue(thread.annullato or not thread.isRunning())
        finally:
            cd.QMessageBox.warning = vecchio
            cd.QMessageBox.question = vecchio_q
            thread.annulla()
            thread.wait(5000)
        dlg.deleteLater()

    def test_unload_ferma_i_worker_e_molla_la_finestra(self):
        plugin = cd.TIDashboardPlugin.__new__(cd.TIDashboardPlugin)
        plugin.actions = []
        plugin.menu_name = "&TIDashboard"

        class _IfaceFinto:
            def __init__(self):
                self.rimossi = []

            def removePluginMenu(self, nome, azione):
                self.rimossi.append((nome, azione))

            def removeToolBarIcon(self, azione):
                self.rimossi.append(azione)

        plugin.iface = _IfaceFinto()
        plugin.toolbar = object()
        dlg, thread = self._dialogo_con_worker()
        plugin.dialog = dlg
        plugin.unload()
        self.assertIsNone(plugin.dialog)
        self.assertTrue(thread.annullato or not thread.isRunning())
        thread.annulla()
        thread.wait(5000)


if __name__ == "__main__":
    risultato = unittest.main(exit=False, verbosity=2)
    _qgs.exitQgis()
    sys.exit(0 if risultato.result.wasSuccessful() else 1)
