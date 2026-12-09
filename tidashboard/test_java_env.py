# Prove per java_env: dove sta il java giusto (F6, F8, F9) e quanta
# memoria diamo a ili2gpkg (F10).

import os
import stat

from tidashboard import java_env


class TestRigaJavaHome:

    def test_riga_valida(self):
        assert java_env._riga_java_home('JAVA_HOME=/usr/lib/jvm/java-17') == '/usr/lib/jvm/java-17'

    def test_riga_con_apici_e_spazi(self):
        assert java_env._riga_java_home("  JAVA_HOME = ' /opt/jdk 21 '  ") == '/opt/jdk 21'

    def test_riga_senza_valore(self):
        assert java_env._riga_java_home('JAVA_HOME=') is None

    def test_riga_che_non_c_entra(self):
        assert java_env._riga_java_home('JAVAHOME=/tmp') is None
        assert java_env._riga_java_home('MAVEN_HOME=/opt/maven') is None
        assert java_env._riga_java_home('JAVA_HOME_=/x') is None


class TestLeggiJavaHomeDaFile:

    def test_file_con_piu_righe_prende_la_prima_valida(self, tmp_path):
        f = tmp_path / 'env'
        f.write_text('# commento\n\nJAVA_HOME =\nJAVA_HOME=/primo\nJAVA_HOME=/secondo\n')
        assert java_env._leggi_java_home_da_file(str(f)) == '/primo'

    def test_file_assente_o_illeggibile(self, tmp_path):
        assert java_env._leggi_java_home_da_file(str(tmp_path / 'nonciste')) is None


class TestJavaHomeDaShell:

    def test_legge_i_file_che_esistono(self, tmp_path, monkeypatch):
        profilo = tmp_path / '.profilo'
        profilo.write_text('export PATH=/bin\nJAVA_HOME=/opt/java17\n')
        monkeypatch.setattr(java_env, '_FILE_SHELL', [str(tmp_path / 'manca'), str(profilo)])
        assert java_env._java_home_da_shell() == '/opt/java17'

    def test_senza_file_utili_torna_none(self, tmp_path, monkeypatch):
        monkeypatch.setattr(java_env, '_FILE_SHELL', [str(tmp_path / 'manca')])
        assert java_env._java_home_da_shell() is None


class TestJavaDaPath:

    def _fa_eseguibile(self, percorso):
        percorso.write_text('#!/bin/sh\n')
        percorso.chmod(percorso.stat().st_mode | stat.S_IXUSR)

    def test_trova_il_java_del_path(self, tmp_path, monkeypatch):
        cartella = tmp_path / 'bin'
        cartella.mkdir()
        self._fa_eseguibile(cartella / 'java')
        monkeypatch.setenv('PATH', str(cartella))
        assert java_env._java_da_path() == str(cartella)

    def test_ignora_i_java_non_eseguibili(self, tmp_path, monkeypatch):
        cartella = tmp_path / 'bin'
        cartella.mkdir()
        (cartella / 'java').write_text('non eseguibile')
        monkeypatch.setenv('PATH', str(cartella))
        assert java_env._java_da_path() is None


class TestJavaHomeDaRegistry:

    def test_fuori_windows_torna_none(self, monkeypatch):
        monkeypatch.setattr(java_env.os, 'name', 'posix')
        assert java_env._java_home_da_registry() is None

    def test_registry_con_versione_valida(self, monkeypatch):
        class ChiaveFinta:
            def __init__(self, valore):
                self._v = valore
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        class WinregFinto:
            HKEY_LOCAL_MACHINE = 'HKLM'

            @staticmethod
            def OpenKey(radice, percorso):
                return ChiaveFinta(percorso)

            @staticmethod
            def QueryValueEx(chiave, nome):
                return ('C:\\Java\\jdk-21', 1)

        monkeypatch.setattr(java_env.os, 'name', 'nt')
        monkeypatch.setitem(java_env.__dict__, 'winreg', WinregFinto)
        assert java_env._java_home_da_registry() == 'C:\\Java\\jdk-21'


class TestTrovaJavaHome:

    def test_variabile_ambiente_vince_su_tutto(self, monkeypatch):
        monkeypatch.setenv('JAVA_HOME', '/da/ambiente')
        monkeypatch.setattr(java_env, '_java_home_da_shell', lambda: '/da/shell')
        monkeypatch.setattr(java_env, '_java_da_path', lambda: '/da/path')
        assert java_env.trova_java_home() == '/da/ambiente'

    def test_ordine_shell_poi_path(self, monkeypatch):
        monkeypatch.delenv('JAVA_HOME', raising=False)
        monkeypatch.setattr(java_env, '_java_home_da_shell', lambda: None)
        monkeypatch.setattr(java_env, '_java_da_path', lambda: '/da/path')
        assert java_env.trova_java_home() == '/da/path'

    def test_senza_java_torna_none(self, monkeypatch):
        monkeypatch.delenv('JAVA_HOME', raising=False)
        monkeypatch.setattr(java_env, '_java_home_da_shell', lambda: None)
        monkeypatch.setattr(java_env, '_java_da_path', lambda: None)
        monkeypatch.setattr(java_env, '_java_home_da_registry', lambda: None)
        assert java_env.trova_java_home() is None


class TestMemoriaHeap:

    def test_il_default_rimane_due_giga(self, monkeypatch):
        monkeypatch.delenv('TIDASHBOARD_HEAP_GB', raising=False)
        assert java_env.memoria_heap() == 2

    def test_valore_da_ambiente(self, monkeypatch):
        monkeypatch.setenv('TIDASHBOARD_HEAP_GB', '8')
        assert java_env.memoria_heap() == 8

    def test_valori_assurdi_tornano_al_default(self, monkeypatch):
        for scritta in ('0', '-3', 'tanta', '3.5', ''):
            monkeypatch.setenv('TIDASHBOARD_HEAP_GB', scritta)
            assert java_env.memoria_heap() == 2


class TestAggiungiCartellaAPath:

    def test_aggiunge_la_cartella_in_testa(self):
        env = {'PATH': os.pathsep.join(['/usr/bin', '/bin'])}
        java_env._aggiungi_cartella_a_path(env, '/opt/jdk/bin')
        assert env['PATH'] == os.pathsep.join(['/opt/jdk/bin', '/usr/bin', '/bin'])

    def test_cartella_gia_presente_non_duplica(self):
        originale = os.pathsep.join(['/opt/jdk/bin', '/usr/bin'])
        env = {'PATH': originale}
        java_env._aggiungi_cartella_a_path(env, '/opt/jdk/bin')
        assert env['PATH'] == originale

    def test_path_vuoto_o_assente(self):
        env = {}
        java_env._aggiungi_cartella_a_path(env, '/opt/jdk/bin')
        assert env['PATH'] == '/opt/jdk/bin'

    def test_niente_cartella_non_tocca_niente(self):
        env = {'PATH': '/usr/bin'}
        java_env._aggiungi_cartella_a_path(env, '')
        assert env['PATH'] == '/usr/bin'


class TestAmbientePerJava:

    def test_con_java_home_lo_mette_e_sistema_il_path(self, monkeypatch):
        monkeypatch.setenv('PATH', '/usr/bin')
        env = java_env.ambiente_per_java('/opt/jdk')
        assert env['JAVA_HOME'] == '/opt/jdk'
        assert env['PATH'].split(os.pathsep)[0] == os.path.join('/opt/jdk', 'bin')
        assert env['TIDASHBOARD_TEST'] == ''

    def test_senza_java_home_torna_l_ambiente_così_com_e(self, monkeypatch):
        monkeypatch.setenv('PATH', '/usr/bin')
        env = java_env.ambiente_per_java(None)
        assert 'JAVA_HOME' not in env
        assert env['PATH'] == '/usr/bin'


class TestNoteDiSupporto:

    def test_percorsi_java_ragionevoli(self):
        for percorso in java_env._PERCORSI_JAVA_TIPICI:
            assert isinstance(percorso, str) and percorso

    def test_file_shell_ragionevoli(self):
        for percorso in java_env._FILE_SHELL:
            assert isinstance(percorso, str)
