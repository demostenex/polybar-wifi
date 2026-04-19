"""Adaptador WiFi via nmcli (NetworkManager CLI).

Responsabilidade única: comunicação com o NetworkManager via nmcli.
Nenhum outro módulo chama nmcli diretamente.
"""

from __future__ import annotations

import subprocess
from typing import Protocol


class AdaptadorWifiProtocol(Protocol):
    """Abstração do adaptador WiFi (permite mock nos testes)."""

    def get_status(self) -> dict: ...
    def listar_redes(self) -> list[dict]: ...
    def conectar(self, ssid: str, password: str = "") -> bool: ...
    def desconectar(self) -> bool: ...
    def scan(self) -> None: ...
    def get_saved_connections(self) -> list[str]: ...


class AdaptadorNmcli:
    """Implementação real usando nmcli."""

    _DEVICE = "wlan0"

    def __init__(self, device: str = "wlan0") -> None:
        self._device = device

    # ------------------------------------------------------------------
    # Helpers internos
    # ------------------------------------------------------------------

    def _run(self, cmd: list[str], timeout: int = 10) -> str:
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return result.stdout.strip()
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return ""

    def _signal_from_proc(self) -> int:
        """Lê sinal de /proc/net/wireless (instantâneo, sem scan)."""
        try:
            with open("/proc/net/wireless") as f:
                for line in f:
                    if self._device in line:
                        parts = line.split()
                        # coluna 3 = link quality (0-70 típico)
                        raw = parts[2].rstrip(".")
                        return min(100, int(int(raw) * 100 / 70))
        except Exception:
            pass
        return 0

    # ------------------------------------------------------------------
    # Interface pública
    # ------------------------------------------------------------------

    def get_status(self) -> dict:
        """Retorna informações da rede atual (usando comandos rápidos, sem scan)."""
        base: dict = {
            "ssid": "",
            "signal": 0,
            "security": "",
            "ip": "",
            "device": self._device,
            "connected": False,
        }

        # nmcli dev status é rápido (não faz scan)
        raw_dev = self._run(
            ["nmcli", "-t", "-f", "device,state,connection", "dev", "status"]
        )
        for line in raw_dev.splitlines():
            parts = line.split(":")
            if len(parts) >= 3 and parts[0] == self._device:
                if parts[1].lower() in ("connected", "conectado"):
                    base["connected"] = True
                    base["ssid"] = parts[2]
                break

        if base["connected"]:
            base["signal"] = self._signal_from_proc()
            raw_ip = self._run(
                ["nmcli", "-t", "-f", "IP4.ADDRESS", "dev", "show", self._device]
            )
            for line in raw_ip.splitlines():
                if line.startswith("IP4.ADDRESS"):
                    _, _, addr = line.partition(":")
                    base["ip"] = addr.split("/")[0].strip()
                    break

        return base

    def listar_redes(self, rescan: bool = False) -> list[dict]:
        """Lista redes WiFi disponíveis por BSSID (mostra 2.4GHz e 5GHz separadamente).

        Por padrão usa dados em cache (rápido). Passe rescan=True para forçar
        um novo scan (~15s) que garante todas as bandas visíveis.
        """
        rescan_flag = "auto" if rescan else "no"
        raw = self._run(
            [
                "nmcli", "-t", "-f", "in-use,ssid,bssid,signal,security,freq",
                "dev", "wifi", "list", "--rescan", rescan_flag,
            ],
            timeout=30,
        )
        saved = set(self.get_saved_connections())
        redes: dict[str, dict] = {}  # chave = bssid

        for line in raw.splitlines():
            # formato: in-use:ssid:XX\:XX\:XX\:XX\:XX\:XX:signal:security:freq
            # nmcli -t escapa ':' dentro de campos com '\:'
            parts = line.split(":")
            if len(parts) < 6:
                continue

            in_use = parts[0].strip() in ("*", "sim", "yes")
            ssid = parts[1].strip()
            if not ssid:
                continue

            # freq é o último campo (ex: "2412 MHz" ou "5180 MHz")
            freq_raw = parts[-1].strip()
            # security é o penúltimo campo
            security = parts[-2].strip()
            try:
                signal = int(parts[-3].strip())
            except (ValueError, IndexError):
                signal = 0

            # bssid fica entre ssid e signal (pode ter ':' escapados)
            bssid_parts = parts[2:-3]
            bssid = ":".join(bssid_parts)

            # Determina banda a partir da frequência
            try:
                freq_mhz = int(freq_raw.split()[0])
                band = "5GHz" if freq_mhz >= 4900 else "2.4GHz"
            except (ValueError, IndexError):
                band = ""

            entrada: dict = {
                "ssid": ssid,
                "signal": signal,
                "security": security,
                "in_use": in_use,
                "saved": ssid in saved,
                "bssid": bssid,
                "band": band,
            }

            # Deduplica por BSSID — preserva entradas de bandas diferentes
            if bssid not in redes or signal > redes[bssid]["signal"]:
                redes[bssid] = entrada

        return sorted(redes.values(), key=lambda x: x["signal"], reverse=True)

    def conectar(self, ssid: str, password: str = "") -> bool:
        """Conecta a uma rede WiFi."""
        if password:
            cmd = ["nmcli", "dev", "wifi", "connect", ssid, "password", password]
        else:
            cmd = ["nmcli", "con", "up", "id", ssid]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return result.returncode == 0

    def desconectar(self) -> bool:
        """Desconecta da rede WiFi atual."""
        result = subprocess.run(
            ["nmcli", "dev", "disconnect", self._device],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0

    def scan(self) -> None:
        """Força um rescan de redes WiFi."""
        subprocess.run(
            ["nmcli", "dev", "wifi", "rescan"],
            capture_output=True,
            text=True,
            timeout=20,
        )

    def get_saved_connections(self) -> list[str]:
        """Retorna lista de SSIDs salvos no NetworkManager."""
        raw = self._run(["nmcli", "-t", "-f", "name,type", "con", "show"])
        ssids: list[str] = []
        for line in raw.splitlines():
            if "wireless" in line.lower() or "wifi" in line.lower():
                parts = line.split(":")
                if parts:
                    ssid = parts[0].strip()
                    if ssid:
                        ssids.append(ssid)
        return ssids
