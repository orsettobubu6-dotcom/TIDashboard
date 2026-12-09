# Prove per lo uri condiviso in dati_comune (F3).

import sqlite3

from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsField,
    QgsFields,
    QgsVectorLayer,
    QgsWkbTypes,
)

from tidashboard.dati_comune import (
    CaricatoreDati,
    comuni_da_layer,
    uri_db_comune,
)
from tidashboard.sqlite_uri import uri_sqlite_da_sorgente


def _tabella_con(trigger=None):
    con = sqlite3.connect(':memory:')
    con.execute('CREATE TABLE t (id INTEGER)')
    for sql in trigger or []:
        con.execute(sql)
    con.close()
    return con


def _layer_con_campi(nomi_e_tipologie):
    layer = QgsVectorLayer('None', 'x', 'memory')
    campi = QgsFields()
    for nome, tipo in nomi_e_tipologie:
        campi.append(QgsField(nome, tipo))
    layer.updateFields = lambda campi=campi: setattr(layer, '_campi', campi)
    layer.updateFields()
    layer.fields = lambda: layer._campi
    return layer


class TestUriDbComune:

    def test_percorso_semplice(self):
        uri = uri_db_comune('gpkg', '/dati/base.gpkg', 'MU_fondi')
        assert uri == '/dati/base.gpkg|layername=MU_fondi'

    def test_sqlite_delega_al_modulo_condiviso(self):
        sorgente = 'dbname=\'/x/y.sqlite\' table="t" (geom)'
        assert uri_db_comune('sqlite', sorgente, 't') == uri_sqlite_da_sorgente(sorgente)

    def test_tipo_sconosciuto_usa_la_sorgente_com(self):
        assert uri_db_comune('ogr', 'sorgente-qualsiasi', 't') == 'sorgente-qualsiasi'


class TestTrigger:

    def test_rileva_i_trigger(self):
        con = _tabella_con(['CREATE TRIGGER trg AFTER INSERT ON t BEGIN SELECT 1; END'])
        assert CaricatoreDati._ci_sono_trigger(con, 't') is True

    def test_senza_trigger(self):
        con = _tabella_con()
        assert CaricatoreDati._ci_sono_trigger(con, 't') is False


class TestCopiaConTrigger:

    def test_tabella_con_trigger_usa_il_percorso_lento(self):
        originale = QgsVectorLayer('None', 'sorgente', 'memory')
        caricatore = CaricatoreDati.__new__(CaricatoreDati)
        chiamate = []
        caricatore._copia_con_i_trigger = lambda orig, dest, tabella: chiamate.append(('lento', tabella))
        # _tabella_ha_trigger vero: si forza monokey col context finto
        import sqlite3 as _s
        con = _s.connect(':memory:')
        con.execute('CREATE TABLE t (id INTEGER)')
        con.execute('CREATE TRIGGER trg AFTER INSERT ON t BEGIN SELECT 1; END')
        con.commit()
        # sostituiamo temporaneamente la connessione usata dal metodo
        import tidashboard.dati_comune as dc
        vecchio_connect = _s.connect
        _s.connect = lambda *a, **k: con
        try:
            caricatore._copia_tabella_sqlite(originale, None, '/finto.sqlite', 't')
        finally:
            _s.connect = vecchio_connect
            con.close()
        assert chiamate == [('lento', 't')]

    def test_tabella_senza_trigger_usa_il_percorso_veloce(self):
        originale = QgsVectorLayer('None', 'sorgente', 'memory')
        caricatore = CaricatoreDati.__new__(CaricatoreDati)
        chiamate = []
        caricatore._copia_con_i_trigger = lambda orig, dest, tabella: chiamate.append(('lento', tabella))
        import sqlite3 as _s
        con = _s.connect(':memory:')
        con.execute('CREATE TABLE t (id INTEGER)')
        con.commit()
        import tidashboard.dati_comune as dc
        vecchio_connect = _s.connect
        _s.connect = lambda *a, **k: con
        try:
            caricatore._copia_tabella_sqlite(originale, None, '/finto.sqlite', 't')
        finally:
            _s.connect = vecchio_connect
            con.close()
        assert chiamate == []


class TestComuniDaLayer:

    def test_layer_non_vettoriale_da_lista_vuota(self):
        class Finto:
            def type(self):
                return 1  # non vettoriale
        assert comuni_da_layer(Finto()) == []

    def test_geometria_non_poligonale_da_lista_vuota(self):
        layer = _layer_con_campi([('NOME_COMUNE', QVariant.String)])
        layer.geometryType = lambda: QgsWkbTypes.LineGeometry
        assert comuni_da_layer(layer) == []

    def test_senza_il_campo_nome_da_lista_vuota(self):
        layer = _layer_con_campi([('ALTRO', QVariant.String)])
        layer.geometryType = lambda: QgsWkbTypes.PolygonGeometry
        assert comuni_da_layer(layer) == []

    def test_layer_valido_legge_i_nomi(self):
        layer = _layer_con_campi([('NOME_COMUNE', QVariant.String)])
        layer.geometryType = lambda: QgsWkbTypes.PolygonGeometry

        class El:
            def __init__(self, nome):
                self._n = nome
            def attribute(self, i):
                return self._n

        layer.getFeatures = lambda: iter([El(' Bellinzona '), El('Lugano'), El('Bellinzona')])
        assert comuni_da_layer(layer) == ['Bellinzona', 'Lugano']
