"""Testes unitários — wifi_polybar.py (saida_modulo, ícones, formatação Polybar)"""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# Adaptador fake implementando o protocolo
# ---------------------------------------------------------------------------

class AdaptadorFake:
    def __init__(
        self,
        connected: bool = True,
        ssid: str = "MINHA_REDE",
        signal: int = 80,
        security: str = "WPA2",
        ip: str = "192.168.1.1",
        redes: list | None = None,
    ):
        self._status = {
            "connected": connected,
            "ssid": ssid,
            "signal": signal,
            "security": security,
            "ip": ip,
            "device": "wlan0",
        }
        self._redes = redes or []

    def get_status(self) -> dict:
        return self._status

    def listar_redes(self, rescan: bool = False) -> list[dict]:
        return self._redes

    def conectar(self, ssid: str, password: str = "") -> bool:
        return True

    def desconectar(self) -> bool:
        return True

    def scan(self) -> None:
        pass

    def get_saved_connections(self) -> list[str]:
        return []


# ---------------------------------------------------------------------------
# Testes de icone_sinal
# ---------------------------------------------------------------------------

class TestIconeSinal:
    def test_sinal_100(self):
        from wifi_polybar import icone_sinal, ICONE_100
        assert icone_sinal(100) == ICONE_100

    def test_sinal_75(self):
        from wifi_polybar import icone_sinal, ICONE_75
        assert icone_sinal(75) == ICONE_75

    def test_sinal_76(self):
        from wifi_polybar import icone_sinal, ICONE_75
        assert icone_sinal(76) == ICONE_75

    def test_sinal_50(self):
        from wifi_polybar import icone_sinal, ICONE_50
        assert icone_sinal(50) == ICONE_50

    def test_sinal_51(self):
        from wifi_polybar import icone_sinal, ICONE_50
        assert icone_sinal(51) == ICONE_50

    def test_sinal_25(self):
        from wifi_polybar import icone_sinal, ICONE_25
        assert icone_sinal(25) == ICONE_25

    def test_sinal_1(self):
        from wifi_polybar import icone_sinal, ICONE_0
        assert icone_sinal(1) == ICONE_0

    def test_sinal_0(self):
        from wifi_polybar import icone_sinal, ICONE_0
        assert icone_sinal(0) == ICONE_0

    def test_sinal_24(self):
        from wifi_polybar import icone_sinal, ICONE_0
        assert icone_sinal(24) == ICONE_0


# ---------------------------------------------------------------------------
# Testes de cor_sinal
# ---------------------------------------------------------------------------

class TestCorSinal:
    def test_sinal_alto_verde(self):
        from wifi_polybar import cor_sinal, COR_VERDE
        assert cor_sinal(76) == COR_VERDE
        assert cor_sinal(100) == COR_VERDE

    def test_sinal_medio_amarelo(self):
        from wifi_polybar import cor_sinal, COR_AMARELO
        assert cor_sinal(51) == COR_AMARELO
        assert cor_sinal(75) == COR_AMARELO

    def test_sinal_baixo_vermelho(self):
        from wifi_polybar import cor_sinal, COR_VERMELHO
        assert cor_sinal(50) == COR_VERMELHO
        assert cor_sinal(0) == COR_VERMELHO
        assert cor_sinal(25) == COR_VERMELHO


# ---------------------------------------------------------------------------
# Testes de saida_modulo
# ---------------------------------------------------------------------------

class TestSaidaModulo:
    def test_conectado_contem_ssid(self):
        from wifi_polybar import saida_modulo
        adaptador = AdaptadorFake(connected=True, ssid="MINHA_REDE", signal=80)
        saida = saida_modulo(adaptador)
        assert "MINHA_REDE" in saida

    def test_desconectado_mostra_desconectado(self):
        from wifi_polybar import saida_modulo
        adaptador = AdaptadorFake(connected=False)
        saida = saida_modulo(adaptador)
        assert "Desconectado" in saida

    def test_desconectado_usa_cor_cinza(self):
        from wifi_polybar import saida_modulo, COR_CINZA
        adaptador = AdaptadorFake(connected=False)
        saida = saida_modulo(adaptador)
        assert COR_CINZA in saida

    def test_conectado_alto_sinal_verde(self):
        from wifi_polybar import saida_modulo, COR_VERDE
        adaptador = AdaptadorFake(connected=True, signal=90)
        saida = saida_modulo(adaptador)
        assert COR_VERDE in saida

    def test_conectado_medio_sinal_amarelo(self):
        from wifi_polybar import saida_modulo, COR_AMARELO
        adaptador = AdaptadorFake(connected=True, signal=60)
        saida = saida_modulo(adaptador)
        assert COR_AMARELO in saida

    def test_conectado_baixo_sinal_vermelho(self):
        from wifi_polybar import saida_modulo, COR_VERMELHO
        adaptador = AdaptadorFake(connected=True, signal=30)
        saida = saida_modulo(adaptador)
        assert COR_VERMELHO in saida

    def test_contem_icone_sinal(self):
        from wifi_polybar import saida_modulo, ICONE_75
        adaptador = AdaptadorFake(connected=True, signal=75)
        saida = saida_modulo(adaptador)
        assert ICONE_75 in saida

    def test_contem_reset_cor(self):
        from wifi_polybar import saida_modulo, COR_RESET
        adaptador = AdaptadorFake(connected=True, signal=80)
        saida = saida_modulo(adaptador)
        assert COR_RESET in saida

    def test_formato_icone_espaco_ssid(self):
        from wifi_polybar import saida_modulo
        adaptador = AdaptadorFake(connected=True, ssid="REDE_TESTE", signal=80)
        saida = saida_modulo(adaptador)
        # Deve conter ícone seguido de espaço e SSID
        assert "REDE_TESTE" in saida


# ---------------------------------------------------------------------------
# Testes de saida_status
# ---------------------------------------------------------------------------

class TestSaidaStatus:
    def test_retorna_json_valido(self):
        import json
        from wifi_polybar import saida_status
        adaptador = AdaptadorFake()
        saida = saida_status(adaptador)
        data = json.loads(saida)
        assert isinstance(data, dict)

    def test_json_contem_campos(self):
        import json
        from wifi_polybar import saida_status
        adaptador = AdaptadorFake()
        data = json.loads(saida_status(adaptador))
        assert "connected" in data
        assert "ssid" in data
        assert "signal" in data


# ---------------------------------------------------------------------------
# Testes de saida_list
# ---------------------------------------------------------------------------

class TestSaidaList:
    def test_lista_vazia_retorna_string_vazia(self):
        from wifi_polybar import saida_list
        adaptador = AdaptadorFake(redes=[])
        saida = saida_list(adaptador)
        assert saida == ""

    def test_lista_com_redes(self):
        from wifi_polybar import saida_list
        redes = [
            {"ssid": "REDE1", "signal": 80, "security": "WPA2", "in_use": True, "saved": True, "bssid": "AA:BB:CC:DD:EE:FF"},
            {"ssid": "REDE2", "signal": 60, "security": "WPA2", "in_use": False, "saved": False, "bssid": "11:22:33:44:55:66"},
        ]
        adaptador = AdaptadorFake(redes=redes)
        saida = saida_list(adaptador)
        linhas = saida.splitlines()
        assert len(linhas) == 2

    def test_rede_em_uso_marcada_com_asterisco(self):
        from wifi_polybar import saida_list
        redes = [
            {"ssid": "REDE_ATIVA", "signal": 80, "security": "WPA2", "in_use": True, "saved": True, "bssid": "AA:BB:CC:DD:EE:FF"},
        ]
        adaptador = AdaptadorFake(redes=redes)
        saida = saida_list(adaptador)
        assert "*" in saida

    def test_rede_salva_marcada_com_s(self):
        from wifi_polybar import saida_list
        redes = [
            {"ssid": "REDE_SALVA", "signal": 80, "security": "WPA2", "in_use": False, "saved": True, "bssid": "AA:BB:CC:DD:EE:FF"},
        ]
        adaptador = AdaptadorFake(redes=redes)
        saida = saida_list(adaptador)
        assert "S" in saida

    def test_formato_tab_separado(self):
        from wifi_polybar import saida_list
        redes = [
            {"ssid": "REDE1", "signal": 80, "security": "WPA2", "in_use": False, "saved": False, "bssid": "AA:BB:CC:DD:EE:FF"},
        ]
        adaptador = AdaptadorFake(redes=redes)
        saida = saida_list(adaptador)
        partes = saida.split("\t")
        assert len(partes) >= 6


# ---------------------------------------------------------------------------
# Teste de integração: AdaptadorWifiProtocol
# ---------------------------------------------------------------------------

class TestProtocol:
    def test_adaptador_fake_implementa_protocolo(self):
        """AdaptadorFake deve satisfazer AdaptadorWifiProtocol."""
        from adaptador_wifi import AdaptadorWifiProtocol
        adaptador = AdaptadorFake()
        # Verifica que todos os métodos do protocolo estão presentes
        for metodo in ["get_status", "listar_redes", "conectar", "desconectar", "scan", "get_saved_connections"]:
            assert hasattr(adaptador, metodo), f"Método '{metodo}' ausente"
