# TIDashboard - dati della misurazione ufficiale svizzera in QGIS
# Copyright (C) 2026 Gabriele Peverelli
#
# Questo programma e' software libero: lo si puo' ridistribuire e modificare
# secondo i termini della GNU General Public License pubblicata dalla Free
# Software Foundation, versione 2 o (a scelta) una successiva. Il testo si
# trova nel file LICENSE distribuito insieme al programma.

# Lo strumento del canvas che sposta e ruota il foglio della planimetria.
#
# Della finestra principale usa tre cose soltanto - i parametri della
# planimetria, sposta_foglio_a e ruota_foglio_verso - e la riceve come
# "dialogo" nel costruttore. tidashboard.py lo ri-esporta.
from qgis.core import QgsGeometry, QgsPointXY
from qgis.gui import QgsMapTool
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QCursor

try:
    from . import planimetria as _planimetria
except ImportError:
    import planimetria as _planimetria


class StrumentoSpostaFoglio(QgsMapTool):
    """Prende il rettangolo del foglio e lo porta dove serve, o lo gira.

    Prima il foglio si inquadrava indirettamente: si spostava la MAPPA finche'
    il centro della vista non capitava dove serviva, e il rettangolo seguiva.
    Funziona, ma e' un movimento al contrario - si muove tutto per posizionare
    una cosa - e alle scale piccole basta un pixel di troppo per perdere
    l'inquadratura. Qui si afferra direttamente il rettangolo.

    TRE GESTI, e ciascuno risponde solo dove ha senso:
      - dentro il rettangolo, trascina: sposta il centro;
      - sulla MANIGLIA (meta' del lato superiore), trascina: ruota;
      - doppio clic dentro: la vista si porta sul foglio.

    Fuori dal rettangolo il tasto sinistro resta libero per la navigazione
    normale, cosi' lo strumento acceso non sequestra il canvas.
    """

    # Raggio di presa della maniglia, in PIXEL: la tolleranza deve essere
    # quella del dito sullo schermo, non una distanza sul terreno - a 1:10000
    # dieci metri sono un pixel, a 1:200 mezzo schermo.
    PRESA_PX = 14

    def __init__(self, canvas, dialogo):
        super().__init__(canvas)
        self._dialogo = dialogo
        self._scarto = None                  # click meno centro, per non far saltare il foglio
        self._ruotando = False
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))

    def _centro_corrente(self):
        canvas = self.canvas()
        return (getattr(self._dialogo, "_centro_da_fondo", None)
                or canvas.extent().center())

    def _parametri(self):
        return self._dialogo._parametri_planimetria()

    def _impronta(self, centro):
        formato, scala, rotazione, _c, _d = self._parametri()
        return QgsGeometry.fromPolygonXY(
            [_planimetria.impronta_foglio(centro, scala, formato, rotazione)])

    def _maniglia(self, centro):
        formato, scala, rotazione, _c, _d = self._parametri()
        return _planimetria.maniglia_rotazione(centro, scala, formato, rotazione)

    def _sulla_maniglia(self, punto, centro):
        """La presa si misura in pixel e si converte in unita' di mappa: e'
        la tolleranza del dito, non una distanza sul terreno."""
        try:
            per_pixel = self.canvas().mapUnitsPerPixel()
        except Exception:
            return False
        maniglia = self._maniglia(centro)
        return (punto.distance(maniglia) <= self.PRESA_PX * per_pixel)

    def canvasPressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        punto = e.mapPoint()
        centro = self._centro_corrente()
        # La maniglia si prova PRIMA del rettangolo: sta sul bordo, e con un
        # foglio grande cade dentro l'impronta - controllando il rettangolo
        # per primo non si riuscirebbe mai ad afferrarla.
        if self._sulla_maniglia(punto, centro):
            self._ruotando = True
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
            return
        if not self._impronta(centro).contains(QgsGeometry.fromPointXY(punto)):
            return                            # fuori dal foglio: non e' roba nostra
        # Si tiene lo scarto fra dove hai cliccato e il centro: senza, al primo
        # movimento il foglio salterebbe centrandosi sotto il puntatore.
        self._scarto = (punto.x() - centro.x(), punto.y() - centro.y())
        self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))

    def canvasMoveEvent(self, e):
        punto = e.mapPoint()
        if self._ruotando:
            self._dialogo.ruota_foglio_verso(punto, self._centro_corrente())
            return
        if self._scarto is None:
            return
        self._dialogo.sposta_foglio_a(
            QgsPointXY(punto.x() - self._scarto[0], punto.y() - self._scarto[1]))

    def canvasReleaseEvent(self, e):
        punto = e.mapPoint()
        if self._ruotando:
            self._ruotando = False
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            self._dialogo.ruota_foglio_verso(punto, self._centro_corrente(),
                                             definitivo=True)
            return
        if self._scarto is None:
            return
        nuovo = QgsPointXY(punto.x() - self._scarto[0], punto.y() - self._scarto[1])
        self._scarto = None
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        self._dialogo.sposta_foglio_a(nuovo, definitivo=True)

    def canvasDoubleClickEvent(self, e):
        """Doppio clic dentro il foglio: la vista si porta sull'impronta.

        Serve a controllare cosa verra' stampato senza cercare a mano lo zoom
        giusto. Non tocca il CENTRO del foglio: sposta la vista, non il
        foglio."""
        if e.button() != Qt.MouseButton.LeftButton:
            return
        centro = self._centro_corrente()
        impronta = self._impronta(centro)
        if not impronta.contains(QgsGeometry.fromPointXY(e.mapPoint())):
            return
        riquadro = impronta.boundingBox()
        riquadro.grow(max(riquadro.width(), riquadro.height()) * 0.05)
        self.canvas().setExtent(riquadro)
        self.canvas().refresh()

    def deactivate(self):
        self._scarto = None
        self._ruotando = False
        super().deactivate()
