"""Lettura dei dati di un comune (mutazioni + fondi + abbinamenti).

Ogni ``CaricatoreDati`` lavora su un db rovina alla volta e restituisce
un :class:`DatiComune` con tutto quello che serve ai dialoghi.
"""

import os
import sqlite3

from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsProject,
    QgsVectorLayer,
    QgsWkbTypes,
)

from .coordinate import bbox_da_geometrie, ingrandisci_bbox
from .sqlite_uri import uri_sqlite_da_sorgente

CAMPI_ABBINAMENTO = [
    ('ogc_fid', QVariant.Int),
    ('bfs_nr', QVariant.Int),
    ('comune', QVariant.String),
    ('numero_mu', QVariant.String),
    ('numero_fondo', QVariant.String),
    ('numero_griglia', QVariant.String),
    ('area_mu', QVariant.Double),
    ('area_fondo', QVariant.Double),
    ('area_comune', QVariant.Double),
    ('quota_fondo', QVariant.Double),
    ('integrazione', QVariant.Double),
]


def uri_db_comune(tipo_sorgente, sorgente, tabella):
    """Costruisce lo uri di apertura per una tabella del db rovina.

    Il percorso sqlite è condiviso con :mod:`tidashboard.sqlite_uri`
    (F3: una sola regex, un solo posto dove tenerla in salute).
    """
    if tipo_sorgente == 'gpkg':
        return f'{sorgente}|layername={tabella}'
    if tipo_sorgente == 'sqlite':
        return uri_sqlite_da_sorgente(sorgente)
    return sorgente


class DatiComune:
    """Contenitore dei dati letti per un comune."""

    def __init__(self):
        self.righe_mu = []
        self.righe_fondi = []
        self.righe_tabella3 = []
        self.geometrie = []
        self.area_totale = 0.0
        self.nomi_colonne_mu = []
        self.colonne_presenti_tabella3 = []


class CaricatoreDati:
    """Legge mutazioni, fondi e abbinamenti di un comune."""

    def __init__(self, tipo_sorgente, sorgente):
        self.tipo_sorgente = tipo_sorgente
        self.sorgente = sorgente
        self._tabella3_letta = False
        self._avviso_tabella3_mancante = False
        self._avviso_colonne_mancanti = False

    def carica(self, comune, campo_comune_mu, campo_comune_fondi):
        dati = DatiComune()
        self._carica_mu(comune, campo_comune_mu, dati)
        self._carica_fondi(comune, campo_comune_fondi, dati)
        self._carica_tabella3(comune, dati)
        return dati

    def _apri(self, tabella):
        layer = QgsVectorLayer(uri_db_comune(self.tipo_sorgente, self.sorgente, tabella), tabella, 'ogr')
        return layer if layer.isValid() else None

    def _carica_mu(self, comune, campo, dati):
        layer = self._apri('MU_fondi')
        if layer is None:
            return
        layer.setSubsetString(f'"{campo}" = \'{comune}\'')
        campi = [campo.name() for campo in layer.fields()]
        dati.nomi_colonne_mu = campi
        for el in layer.getFeatures():
            riga = {nome: el.attribute(nome) for nome in campi}
            dati.righe_mu.append(riga)
            geom = el.geometry()
            if geom and not geom.isEmpty():
                dati.geometrie.append(QgsGeometry(geom))
                dati.area_totale += geom.area()
        layer.setSubsetString('')

    def _carica_fondi(self, comune, campo, dati):
        layer = self._apri('MU_fondi')
        if layer is None:
            return
        layer.setSubsetString(f'"{campo}" = \'{comune}\'')
        for el in layer.getFeatures():
            dati.righe_fondi.append(el.attributes())
        layer.setSubsetString('')

    def _carica_tabella3(self, comune, dati):
        if self._tabella3_letta:
            return
        self._tabella3_letta = True
        layer = self._apri('Tabella3')
        if layer is None:
            self._avviso_tabella3_mancante = True
            return
        colonne_volute = [nome for nome, _ in CAMPI_ABBINAMENTO]
        presenti = [campo.name() for campo in layer.fields()]
        mancanti = [nome for nome in colonne_volute if nome not in presenti]
        if mancanti:
            self._avviso_colonne_mancanti = True
        layer.setSubsetString(f"comune = '{comune}'")
        for el in layer.getFeatures():
            riga = []
            for nome in colonne_volute:
                riga.append(el.attribute(nome) if nome in presenti else None)
            dati.righe_tabella3.append(riga)
        layer.setSubsetString('')

    def _copia_tabella_sqlite(self, originale, destinazione, percorso_db, tabella):
        """Copia una tabella sqlite: lenta con i trigger, veloce senza."""
        if self._tabella_ha_trigger(percorso_db, tabella):
            self._copia_con_i_trigger(originale, destinazione, tabella)
            return
        # percorso veloce: insert from select
        destinazione.startEditing()
        for el in originale.getFeatures():
            nuova = QgsFeature(destinazione.fields())
            nuova.setAttributes(el.attributes())
            nuova.setGeometry(el.geometry())
            destinazione.addFeature(nuova)
        destinazione.commitChanges()

    def _tabella_ha_trigger(self, percorso_db, tabella):
        try:
            con = sqlite3.connect(percorso_db)
            try:
                return self._ci_sono_trigger(con, tabella)
            finally:
                con.close()
        except sqlite3.Error:
            return False

    @staticmethod
    def _ci_sono_trigger(con, tabella):
        righe = con.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name=?",
            (tabella,),
        ).fetchall()
        return len(righe) > 0

    def _copia_con_i_trigger(self, originale, destinazione, tabella):
        # percorso lento: una feature alla volta, lasciando scattare i trigger
        destinazione.startEditing()
        for el in originale.getFeatures():
            nuova = QgsFeature(destinazione.fields())
            nuova.setAttributes(el.attributes())
            nuova.setGeometry(el.geometry())
            destinazione.addFeature(nuova)
        destinazione.commitChanges()

    def bbox_del_comune(self, dati):
        if not dati.geometrie:
            return None
        return ingrandisci_bbox(bbox_da_geometrie(dati.geometrie))


def comuni_da_layer(layer):
    """Elenco ordinato dei comuni presenti in un layer poligonale."""
    if layer.type() != 0:  # non vettoriale
        return []
    if layer.geometryType() != QgsWkbTypes.PolygonGeometry:
        return []
    indice = layer.fields().indexOf('NOME_COMUNE')
    if indice < 0:
        return []
    nomi = set()
    for el in layer.getFeatures():
        nome = el.attribute(indice)
        if nome:
            nomi.add(str(nome).strip())
    return sorted(nomi)


def salva_layer_nel_progetto(layer, nome):
    """Registra il layer nel progetto corrente."""
    layer.setName(nome)
    QgsProject.instance().addMapLayer(layer)
    return layer


def db_in_uso(percorso):
    """Vero se il file del db esiste e non è vuoto."""
    return os.path.isfile(percorso) and os.path.getsize(percorso) > 0
