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
        """Lista redes WiFi disponíveis, deduplicadas por SSID.

        Por padrão usa dados em cache (rápido). Passe rescan=True para forçar
        um novo scan (lento, ~12s), que exibirá todas as bandas disponíveis.
        """
        rescan_flag = "auto" if rescan else "no"
        raw = self._run(
            [
                "nmcli", "-t", "-f", "in-use,ssid,bssid,signal,security",
                "dev", "wifi", "list", "--rescan", rescan_flag,
            ],
            timeout=30,
        )
        saved = set(self.get_saved_connections())
        redes: dict[str, dict] = {}

        for line in raw.splitlines():
            # formato: in-use:ssid:bssid:signal:security
            # bssid pode conter ':' escapados como '\:'
            parts = line.split(":")
            if len(parts) < 5:
                continue

            in_use_raw = parts[0].strip()
            # nmcli usa '*' para indicar rede em uso
            in_use = in_use_raw in ("*", "sim", "yes")

            # ssid é parts[1], mas pode estar vazio
            ssid = parts[1].strip()
            if not ssid:
                continue

            # bssid pode ter ':' então pegar apenas as partes corretas
            # formato: in-use:ssid:XX:XX:XX:XX:XX:XX:signal:security
            # nmcli -t escapa ':' em campos como bssid com '\:'
            # Vamos usar uma abordagem diferente: contar a partir do final
            security = parts[-1].strip()
            try:
                signal = int(parts[-2].strip())
            except (ValueError, IndexError):
                signal = 0

            # bssid são os 6 octetos entre ssid e signal
            # parts[2] até parts[-3] formam o bssid
            bssid_parts = parts[2:-2]
            bssid = ":".join(bssid_parts)

            entrada: dict = {
                "ssid": ssid,
                "signal": signal,
                "security": security,
                "in_use": in_use,
                "saved": ssid in saved,
                "bssid": bssid,
            }

            # Deduplicar por SSID mantendo maior sinal
            if ssid not in redes or signal > redes[ssid]["signal"]:
                redes[ssid] = entrada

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
