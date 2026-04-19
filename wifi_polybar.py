#!/usr/bin/env python3
"""Script principal do módulo WiFi para o Polybar.

Modos disponíveis (--mode):
  module      → linha única para o Polybar (ícone + SSID)
  status      → JSON com status atual
  list        → lista redes tab-separated
  conectar    → conecta (--ssid obrigatório, --password opcional)
  desconectar → desconecta da rede atual
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from adaptador_wifi import AdaptadorNmcli, AdaptadorWifiProtocol

# ------------------------------------------------------------------
# Ícones de sinal (blocos crescentes)
# ------------------------------------------------------------------
ICONE_100 = "▂▄▆█"
ICONE_75 = "▂▄▆·"
ICONE_50 = "▂▄··"
ICONE_25 = "▂···"
ICONE_0 = "····"

# Cores Polybar (Catppuccin Mocha)
COR_VERDE = "%{F#a6e3a1}"
COR_AMARELO = "%{F#f9e2af}"
COR_VERMELHO = "%{F#f38ba8}"
COR_CINZA = "%{F#6c7086}"
COR_RESET = "%{F-}"


def icone_sinal(signal: int) -> str:
    """Retorna ícone de sinal baseado na porcentagem."""
    if signal >= 100:
        return ICONE_100
    if signal >= 75:
        return ICONE_75
    if signal >= 50:
        return ICONE_50
    if signal >= 25:
        return ICONE_25
    return ICONE_0


def cor_sinal(signal: int) -> str:
    """Retorna cor Polybar baseada na porcentagem de sinal."""
    if signal > 75:
        return COR_VERDE
    if signal > 50:
        return COR_AMARELO
    return COR_VERMELHO


def saida_modulo(adaptador: AdaptadorWifiProtocol) -> str:
    """Retorna string de uma linha para o Polybar."""
    status = adaptador.get_status()

    if not status.get("connected"):
        return f"{COR_CINZA}· Desconectado{COR_RESET}"

    ssid = status.get("ssid", "")
    signal = status.get("signal", 0)

    icone = icone_sinal(signal)
    cor = cor_sinal(signal)

    return f"{cor}{icone} {ssid}{COR_RESET}"


def saida_status(adaptador: AdaptadorWifiProtocol) -> str:
    """Retorna JSON com status atual."""
    return json.dumps(adaptador.get_status(), ensure_ascii=False)


def saida_list(adaptador: AdaptadorWifiProtocol, rescan: bool = False) -> str:
    """Retorna redes tab-separated."""
    redes = adaptador.listar_redes(rescan=rescan)
    linhas: list[str] = []
    for rede in redes:
        in_use = "*" if rede.get("in_use") else " "
        saved = "S" if rede.get("saved") else " "
        ssid = rede.get("ssid", "")
        signal = rede.get("signal", 0)
        security = rede.get("security", "")
        bssid = rede.get("bssid", "")
        band = rede.get("band", "")
        linhas.append(f"{in_use}\t{saved}\t{ssid}\t{signal}\t{security}\t{bssid}\t{band}")
    return "\n".join(linhas)


# ------------------------------------------------------------------
# main
# ------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Módulo WiFi para Polybar")
    parser.add_argument(
        "--mode",
        choices=["module", "status", "list", "scan", "conectar", "desconectar"],
        default="module",
    )
    parser.add_argument("--ssid", default="", help="SSID da rede alvo")
    parser.add_argument("--password", default="", help="Senha da rede")
    parser.add_argument("--rescan", action="store_true", help="Força rescan antes de listar redes")
    args = parser.parse_args()

    try:
        adaptador: AdaptadorWifiProtocol = AdaptadorNmcli()
    except Exception:
        if args.mode == "module":
            print(f"{COR_CINZA}· Desconectado{COR_RESET}")
            return 0
        print("Erro: nmcli não disponível.", file=sys.stderr)
        return 1

    try:
        if args.mode == "module":
            print(saida_modulo(adaptador))
            return 0

        if args.mode == "status":
            print(saida_status(adaptador))
            return 0

        if args.mode == "list":
            saida = saida_list(adaptador, rescan=args.rescan)
            if saida:
                print(saida)
            return 0

        if args.mode == "scan":
            adaptador.scan()
            return 0

        if args.mode == "conectar":
            if not args.ssid:
                print("--ssid é obrigatório para o modo conectar.", file=sys.stderr)
                return 1
            ok = adaptador.conectar(args.ssid, args.password)
            return 0 if ok else 1

        if args.mode == "desconectar":
            ok = adaptador.desconectar()
            return 0 if ok else 1

    except Exception as erro:
        if args.mode == "module":
            print(f"{COR_CINZA}· Desconectado{COR_RESET}")
            return 0
        print(f"Erro: {erro}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
