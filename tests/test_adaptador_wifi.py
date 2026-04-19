"""Testes unitários — adaptador_wifi.py"""

from __future__ import annotations

import subprocess
from unittest.mock import MagicMock, patch, call

import pytest

# ---------------------------------------------------------------------------
# Testes de get_status
# ---------------------------------------------------------------------------

class TestGetStatus:
    def test_conectado_retorna_dados(self, adaptador_com_rede):
        status = adaptador_com_rede.get_status()

        assert status["connected"] is True
        assert status["ssid"] == "DEMOSTENES-5G"
        assert status["signal"] == 74
        # security não mais retornada por get_status (usa dev status rápido)
        assert status["ip"] == "192.168.1.100"

    def test_desconectado_retorna_false(self, adaptador_desconectado):
        status = adaptador_desconectado.get_status()

        assert status["connected"] is False
        assert status["ssid"] == ""
        assert status["ip"] == ""

    def test_status_tem_todos_campos(self, adaptador_com_rede):
        status = adaptador_com_rede.get_status()

        campos = ["ssid", "signal", "ip", "device", "connected"]
        for campo in campos:
            assert campo in status, f"Campo '{campo}' ausente"

    def test_signal_e_inteiro(self, adaptador_com_rede):
        status = adaptador_com_rede.get_status()
        assert isinstance(status["signal"], int)

    def test_sem_conexao_signal_zero(self, adaptador_desconectado):
        status = adaptador_desconectado.get_status()
        assert status["signal"] == 0


# ---------------------------------------------------------------------------
# Testes de get_saved_connections
# ---------------------------------------------------------------------------

class TestGetSavedConnections:
    def test_retorna_redes_wifi(self, adaptador_com_rede):
        saved = adaptador_com_rede.get_saved_connections()

        assert "DEMOSTENES-5G" in saved

    def test_nao_retorna_loopback(self, adaptador_com_rede):
        saved = adaptador_com_rede.get_saved_connections()

        assert "lo" not in saved

    def test_retorna_lista(self, adaptador_com_rede):
        saved = adaptador_com_rede.get_saved_connections()
        assert isinstance(saved, list)

    def test_sem_conexoes_retorna_lista_vazia(self, mock_subprocess):
        mock_subprocess.call_map["name,type"] = "lo:loopback\nvpn0:vpn"
        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        saved = adaptador.get_saved_connections()
        assert saved == []


# ---------------------------------------------------------------------------
# Testes de listar_redes
# ---------------------------------------------------------------------------

class TestListarRedes:
    def test_retorna_lista_de_dicts(self, adaptador_com_rede):
        redes = adaptador_com_rede.listar_redes()
        assert isinstance(redes, list)
        assert len(redes) > 0

    def test_cada_rede_tem_campos_obrigatorios(self, adaptador_com_rede):
        redes = adaptador_com_rede.listar_redes()
        campos = ["ssid", "signal", "security", "in_use", "saved", "bssid"]
        for rede in redes:
            for campo in campos:
                assert campo in rede, f"Campo '{campo}' ausente em {rede}"

    def test_ssids_vazios_sao_filtrados(self, mock_subprocess):
        mock_subprocess.call_map.update({
            "in-use,ssid,bssid,signal,security": (
                " ::AA:BB:CC:DD:EE:FF:90:WPA2\n"
                " :REDE_VALIDA:11:22:33:44:55:66:70:WPA2"
            ),
            "name,type": "REDE_VALIDA:802-11-wireless",
        })
        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        redes = adaptador.listar_redes()
        ssids = [r["ssid"] for r in redes]
        assert "" not in ssids

    def test_deduplicar_por_bssid_bssids_iguais(self, mock_subprocess):
        """Mesmo BSSID aparecendo duas vezes → deduplica para 1 (maior sinal)."""
        mock_subprocess.call_map.update({
            "in-use,ssid,bssid,signal,security,freq": (
                " :MESMA_REDE:AA:BB:CC:DD:EE:01:60:WPA2:2412 MHz\n"
                " :MESMA_REDE:AA:BB:CC:DD:EE:01:80:WPA2:2412 MHz"
            ),
            "name,type": "",
        })
        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        redes = adaptador.listar_redes()
        mesmo_bssid = [r for r in redes if r["ssid"] == "MESMA_REDE"]
        assert len(mesmo_bssid) == 1
        assert mesmo_bssid[0]["signal"] == 80

    def test_bssids_diferentes_mesmo_ssid_exibe_ambos(self, mock_subprocess):
        """SSID igual em bandas diferentes (BSSIDs diferentes) → exibe ambas as entradas."""
        mock_subprocess.call_map.update({
            "in-use,ssid,bssid,signal,security,freq": (
                " :MESMA_REDE:AA:BB:CC:DD:EE:01:60:WPA2:2412 MHz\n"
                " :MESMA_REDE:AA:BB:CC:DD:EE:02:80:WPA2:5180 MHz"
            ),
            "name,type": "",
        })
        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        redes = adaptador.listar_redes()
        mesmo_ssid = [r for r in redes if r["ssid"] == "MESMA_REDE"]
        assert len(mesmo_ssid) == 2

    def test_rede_salva_marcada(self, adaptador_com_rede):
        redes = adaptador_com_rede.listar_redes()
        demostenes = next((r for r in redes if r["ssid"] == "DEMOSTENES-5G"), None)
        assert demostenes is not None
        assert demostenes["saved"] is True

    def test_rede_nao_salva_nao_marcada(self, adaptador_com_rede):
        redes = adaptador_com_rede.listar_redes()
        vizinho = next((r for r in redes if r["ssid"] == "VIZINHO"), None)
        assert vizinho is not None
        assert vizinho["saved"] is False

    def test_ordenado_por_sinal_decrescente(self, adaptador_com_rede):
        redes = adaptador_com_rede.listar_redes()
        sinais = [r["signal"] for r in redes]
        assert sinais == sorted(sinais, reverse=True)


# ---------------------------------------------------------------------------
# Testes de conectar
# ---------------------------------------------------------------------------

class TestConectar:
    def test_conectar_com_senha(self, monkeypatch):
        chamadas = []

        class FakeResult:
            returncode = 0
            stdout = ""
            stderr = ""

        def fake_run(cmd, **kwargs):
            chamadas.append(cmd)
            return FakeResult()

        import subprocess
        monkeypatch.setattr(subprocess, "run", fake_run)

        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        resultado = adaptador.conectar("MINHA_REDE", "minha_senha")

        assert resultado is True
        assert any("password" in str(c) for c in chamadas)
        assert any("minha_senha" in str(c) for c in chamadas)

    def test_conectar_rede_salva_sem_senha(self, monkeypatch):
        chamadas = []

        class FakeResult:
            returncode = 0
            stdout = ""
            stderr = ""

        def fake_run(cmd, **kwargs):
            chamadas.append(cmd)
            return FakeResult()

        import subprocess
        monkeypatch.setattr(subprocess, "run", fake_run)

        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        resultado = adaptador.conectar("REDE_SALVA")

        assert resultado is True
        # Deve usar "con up id" para redes salvas
        cmd_str = " ".join(str(c) for c in chamadas[0])
        assert "con" in cmd_str and "up" in cmd_str

    def test_conectar_retorna_false_em_falha(self, monkeypatch):
        class FakeResult:
            returncode = 1
            stdout = ""
            stderr = "Error"

        import subprocess
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: FakeResult())

        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        assert adaptador.conectar("REDE", "senha") is False


# ---------------------------------------------------------------------------
# Testes de desconectar
# ---------------------------------------------------------------------------

class TestDesconectar:
    def test_desconectar_sucesso(self, monkeypatch):
        class FakeResult:
            returncode = 0
            stdout = ""
            stderr = ""

        import subprocess
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: FakeResult())

        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        assert adaptador.desconectar() is True

    def test_desconectar_falha(self, monkeypatch):
        class FakeResult:
            returncode = 1
            stdout = ""
            stderr = "Error"

        import subprocess
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: FakeResult())

        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        assert adaptador.desconectar() is False

    def test_desconectar_chama_nmcli(self, monkeypatch):
        chamadas = []

        class FakeResult:
            returncode = 0
            stdout = ""
            stderr = ""

        def fake_run(cmd, **kwargs):
            chamadas.append(cmd)
            return FakeResult()

        import subprocess
        monkeypatch.setattr(subprocess, "run", fake_run)

        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        adaptador.desconectar()

        assert len(chamadas) == 1
        cmd_str = " ".join(str(c) for c in chamadas[0])
        assert "disconnect" in cmd_str


# ---------------------------------------------------------------------------
# Testes de scan
# ---------------------------------------------------------------------------

class TestScan:
    def test_scan_chama_rescan(self, monkeypatch):
        chamadas = []

        class FakeResult:
            returncode = 0
            stdout = ""
            stderr = ""

        def fake_run(cmd, **kwargs):
            chamadas.append(cmd)
            return FakeResult()

        import subprocess
        monkeypatch.setattr(subprocess, "run", fake_run)

        from adaptador_wifi import AdaptadorNmcli
        adaptador = AdaptadorNmcli()
        adaptador.scan()

        cmd_str = " ".join(str(c) for c in chamadas[0])
        assert "rescan" in cmd_str
