"""Fixtures compartilhadas para os testes do módulo wifi-polybar."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Outputs reais do nmcli usados como fixtures
# ---------------------------------------------------------------------------

NMCLI_DEV_STATUS_OUTPUT = (
    "wlan0:connected:DEMOSTENES-5G\n"
    "wlan1:disconnected:\n"
    "lo:loopback:lo"
)

NMCLI_DEV_STATUS_DESCONECTADO = (
    "wlan0:disconnected:\n"
    "lo:loopback:lo"
)

NMCLI_CON_SHOW_OUTPUT = (
    "DEMOSTENES-5G:802-11-wireless\n"
    "lo:loopback"
)

NMCLI_IP_OUTPUT = "IP4.ADDRESS[1]:192.168.1.100/24"

NMCLI_WIFI_LIST_OUTPUT = (
    "*:DEMOSTENES-5G:AA\\:BB\\:CC\\:DD\\:EE\\:FF:74:WPA1 WPA2:5180 MHz\n"
    " :DEMOSTENES-2.4G:11\\:22\\:33\\:44\\:55\\:66:64:WPA1 WPA2:2412 MHz\n"
    " :VIZINHO:AA\\:BB\\:CC\\:DD\\:EE\\:11:45:WPA2:2437 MHz"
)

PROC_WIRELESS_OUTPUT = (
    "Inter-| sta-|   Quality        |   Discarded packets\n"
    " face | tus | link level noise\n"
    " wlan0: 0000   52.  -54.  -256        0      0      0\n"
)


@pytest.fixture
def mock_subprocess(monkeypatch):
    """Mock de subprocess.run que retorna outputs configuráveis."""
    call_map: dict[str, str] = {}

    class FakeResult:
        def __init__(self, stdout: str, returncode: int = 0):
            self.stdout = stdout
            self.returncode = returncode
            self.stderr = ""

    def fake_run(cmd, **kwargs):
        cmd_str = " ".join(str(c) for c in cmd)
        for key, output in call_map.items():
            if key in cmd_str:
                return FakeResult(output)
        return FakeResult("")

    fake_run.call_map = call_map  # type: ignore[attr-defined]

    import subprocess
    monkeypatch.setattr(subprocess, "run", fake_run)
    return fake_run


@pytest.fixture
def mock_proc_wireless(monkeypatch, tmp_path):
    """Mock de /proc/net/wireless com sinal fixo de ~74%."""
    proc_file = tmp_path / "wireless"
    proc_file.write_text(PROC_WIRELESS_OUTPUT)

    import adaptador_wifi
    monkeypatch.setattr(adaptador_wifi.AdaptadorNmcli, "_signal_from_proc",
                        lambda self: 74)
    return 74


@pytest.fixture
def adaptador_com_rede(mock_subprocess, mock_proc_wireless):
    """AdaptadorNmcli configurado com rede conectada."""
    mock_subprocess.call_map.update({
        "device,state,connection": NMCLI_DEV_STATUS_OUTPUT,
        "IP4.ADDRESS": NMCLI_IP_OUTPUT,
        "name,type": NMCLI_CON_SHOW_OUTPUT,
        "in-use,ssid,bssid,signal,security,freq": NMCLI_WIFI_LIST_OUTPUT,
    })
    from adaptador_wifi import AdaptadorNmcli
    return AdaptadorNmcli()


@pytest.fixture
def adaptador_desconectado(mock_subprocess, mock_proc_wireless):
    """AdaptadorNmcli configurado sem rede conectada."""
    mock_subprocess.call_map.update({
        "device,state,connection": NMCLI_DEV_STATUS_DESCONECTADO,
        "IP4.ADDRESS": "",
        "name,type": NMCLI_CON_SHOW_OUTPUT,
        "in-use,ssid,bssid,signal,security,freq": NMCLI_WIFI_LIST_OUTPUT,
    })
    from adaptador_wifi import AdaptadorNmcli
    return AdaptadorNmcli()
