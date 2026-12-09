# Prove per modello.py (F2/F4): la convalida spiega i motivi del no.

from tidashboard.modello import (
    BLOCCANTE,
    NON_LEGGIBILE,
    Prerequisiti,
    convalida_prerequisiti,
)


def _prerequisiti(**sovrascritture):
    valori = dict(
        modello_corrente=True,
        db_presente=True,
        layer_comuni=True,
        java_ok=True,
        ili2gpkg_presente=True,
        schema_presente=True,
    )
    valori.update(sovrascritture)
    return Prerequisiti(**valori)


class TestConvalida:

    def test_tutto_a_posto(self):
        esito = convalida_prerequisiti(_prerequisiti())
        assert esito.va_bene
        assert esito.motivi == []

    def test_ogni_mancanza_e_un_motivo(self):
        esito = convalida_prerequisiti(_prerequisiti(
            modello_corrente=False,
            db_presente=False,
            layer_comuni=False,
            java_ok=False,
            ili2gpkg_presente=False,
            schema_presente=False,
        ))
        assert not esito.va_bene
        assert len(esito.motivi) == 6
        assert all(livello == BLOCCANTE for _, livello in esito.motivi)

    def test_una_sola_mancanza(self):
        esito = convalida_prerequisiti(_prerequisiti(java_ok=False))
        assert not esito.va_bene
        assert len(esito.motivi) == 1
        assert 'Java' in esito.motivi[0][0]

    def test_db_non_leggibile_blocca_come_mancante(self):
        # F4: un db che non si apre non è «presente», quindi blocca.
        esito = convalida_prerequisiti(_prerequisiti(db_presente=NON_LEGGIBILE))
        assert not esito.va_bene
        assert len(esito.motivi) == 1
        assert esito.motivi[0][1] == BLOCCANTE
        assert 'leggere' in esito.motivi[0][0]


class TestPrerequisiti:

    def test_i_valori_di_default_sono_falsi(self):
        pre = Prerequisiti()
        assert not any([pre.modello_corrente, pre.db_presente, pre.layer_comuni,
                        pre.java_ok, pre.ili2gpkg_presente, pre.schema_presente])
