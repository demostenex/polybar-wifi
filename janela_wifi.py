#!/usr/bin/env python3
"""
janela_wifi.py
Janela flutuante de gerenciamento WiFi (PyGTK3).
Fecha ao perder foco ou pressionar Escape.
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Gdk  # noqa: E402

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
PYTHON_BIN = str(SCRIPT_DIR / ".venv" / "bin" / "python")
if not pathlib.Path(PYTHON_BIN).exists():
    PYTHON_BIN = sys.executable
WIFI_SCRIPT = str(SCRIPT_DIR / "wifi_polybar.py")

CSS = b"""
window {
    background-color: #1e1e2e;
}
.popup-box {
    background-color: #1e1e2e;
    border: 1px solid #45475a;
    border-radius: 8px;
}
.section {
    background-color: #313244;
    border-radius: 6px;
    margin: 4px 8px;
    padding: 4px 8px;
}
.section-title {
    color: #6c7086;
    font-size: 9pt;
    margin-bottom: 2px;
}
label { color: #cdd6f4; }
entry {
    background-color: #45475a;
    color: #cdd6f4;
    border: 1px solid #585b70;
    border-radius: 4px;
}
button {
    background-color: #45475a;
    color: #cdd6f4;
    border: none;
    border-radius: 4px;
    padding: 3px 10px;
    min-height: 0;
}
button:hover { background-color: #585b70; }
button:disabled { color: #6c7086; }
button.close-btn {
    background-color: transparent;
    color: #6c7086;
    font-size: 9pt;
    margin: 2px 8px 6px 8px;
}
button.connect-btn { color: #a6e3a1; }
button.disconnect-btn { color: #f38ba8; }
button.scan-btn { color: #fab387; }
.network-row {
    background-color: transparent;
    border-radius: 4px;
    padding: 4px 6px;
}
.network-row:hover { background-color: #45475a; }
.network-row label { color: #cdd6f4; font-size: 9pt; }
.status-connected { color: #a6e3a1; }
.status-disconnected { color: #6c7086; }
.status-scanning { color: #fab387; }
.info-value { color: #cdd6f4; font-size: 9pt; }
.info-label { color: #6c7086; font-size: 8pt; }
"""


def _run_wifi(mode: str, extra: list[str] | None = None, timeout: int = 30) -> str:
    cmd = [sys.executable, WIFI_SCRIPT, "--mode", mode]
    if extra:
        cmd.extend(extra)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return result.stdout.strip()
    except Exception:
        return ""


def _icone_sinal(signal: int) -> str:
    if signal >= 100:
        return "▂▄▆█"
    if signal >= 75:
        return "▂▄▆·"
    if signal >= 50:
        return "▂▄··"
    if signal >= 25:
        return "▂···"
    return "····"


class JanelaWifi(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(type=Gtk.WindowType.POPUP)
        self._selected_ssid: str = ""
        self._selected_saved: bool = False
        self._scanning = False

        self._apply_css()
        self._build()
        self._carregar_status()
        self._posicionar()

        # Carrega redes em background para não travar a janela
        self._set_status("Carregando redes…", "scanning")
        threading.Thread(target=self._carregar_redes, daemon=True).start()

        self.connect("key-press-event", self._on_key)
        self.connect("focus-out-event", self._on_focus_out)
        self.set_keep_above(True)
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)

    def _apply_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def _build(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.get_style_context().add_class("popup-box")
        self.add(outer)

        title = Gtk.Label(label="  Gerenciador WiFi")
        title.set_xalign(0)
        title.set_margin_top(8)
        title.set_margin_start(8)
        title.get_style_context().add_class("section-title")
        outer.pack_start(title, False, False, 0)

        # ---- Seção: Rede Atual ----
        current_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        current_section.get_style_context().add_class("section")
        outer.pack_start(current_section, False, False, 0)

        lbl_current_title = Gtk.Label(label="Rede Atual")
        lbl_current_title.set_xalign(0)
        lbl_current_title.get_style_context().add_class("section-title")
        current_section.pack_start(lbl_current_title, False, False, 0)

        self._lbl_ssid = Gtk.Label(label="Desconectado")
        self._lbl_ssid.set_xalign(0)
        self._lbl_ssid.get_style_context().add_class("info-value")
        current_section.pack_start(self._lbl_ssid, False, False, 0)

        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(2)
        current_section.pack_start(grid, False, False, 0)

        for col, (lbl, attr) in enumerate([
            ("Sinal", "_lbl_signal"),
            ("IP", "_lbl_ip"),
            ("Segurança", "_lbl_security"),
        ]):
            lbl_header = Gtk.Label(label=lbl)
            lbl_header.get_style_context().add_class("info-label")
            grid.attach(lbl_header, col, 0, 1, 1)
            lbl_val = Gtk.Label(label="—")
            lbl_val.get_style_context().add_class("info-value")
            grid.attach(lbl_val, col, 1, 1, 1)
            setattr(self, attr, lbl_val)

        # ---- Seção: Redes Disponíveis ----
        list_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        list_section.get_style_context().add_class("section")
        outer.pack_start(list_section, True, True, 0)

        lbl_list_title = Gtk.Label(label="Redes Disponíveis")
        lbl_list_title.set_xalign(0)
        lbl_list_title.get_style_context().add_class("section-title")
        list_section.pack_start(lbl_list_title, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_size_request(420, 200)
        list_section.pack_start(scroll, True, True, 0)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.connect("row-selected", self._on_row_selected)
        scroll.add(self._listbox)

        # ---- Área de senha ----
        self._pwd_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._pwd_box.set_margin_start(8)
        self._pwd_box.set_margin_end(8)
        self._pwd_box.set_margin_top(4)
        outer.pack_start(self._pwd_box, False, False, 0)

        lbl_pwd = Gtk.Label(label="Senha:")
        lbl_pwd.get_style_context().add_class("section-title")
        self._pwd_box.pack_start(lbl_pwd, False, False, 0)

        self._entry_pwd = Gtk.Entry()
        self._entry_pwd.set_visibility(False)
        self._entry_pwd.set_placeholder_text("Senha da rede")
        self._pwd_box.pack_start(self._entry_pwd, True, True, 0)

        self._btn_show_pwd = Gtk.Button(label="👁")
        self._btn_show_pwd.connect("clicked", self._on_toggle_pwd)
        self._pwd_box.pack_start(self._btn_show_pwd, False, False, 0)

        self._pwd_box.set_visible(False)
        self._pwd_box.set_no_show_all(True)

        # ---- Status label ----
        self._status_label = Gtk.Label(label="Selecione uma rede")
        self._status_label.set_xalign(0)
        self._status_label.set_margin_start(8)
        self._status_label.set_margin_top(4)
        self._status_label.get_style_context().add_class("section-title")
        outer.pack_start(self._status_label, False, False, 0)

        # ---- Botões de ação ----
        btn_section = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        btn_section.set_margin_start(8)
        btn_section.set_margin_end(8)
        btn_section.set_margin_bottom(4)
        outer.pack_start(btn_section, False, False, 0)

        self._btn_connect = Gtk.Button(label="⚡ Conectar")
        self._btn_connect.get_style_context().add_class("connect-btn")
        self._btn_connect.connect("clicked", self._on_conectar)
        self._btn_connect.set_sensitive(False)
        btn_section.pack_start(self._btn_connect, True, True, 0)

        self._btn_disconnect = Gtk.Button(label="✕ Desconectar")
        self._btn_disconnect.get_style_context().add_class("disconnect-btn")
        self._btn_disconnect.connect("clicked", self._on_desconectar)
        btn_section.pack_start(self._btn_disconnect, True, True, 0)

        self._btn_scan = Gtk.Button(label="🔍 Escanear")
        self._btn_scan.get_style_context().add_class("scan-btn")
        self._btn_scan.connect("clicked", self._on_scan)
        btn_section.pack_start(self._btn_scan, True, True, 0)

        close_btn = Gtk.Button(label="Fechar")
        close_btn.get_style_context().add_class("close-btn")
        close_btn.connect("clicked", lambda _: self.destroy())
        outer.pack_start(close_btn, False, False, 0)

    def _carregar_status(self) -> None:
        import json
        raw = _run_wifi("status")
        try:
            status = json.loads(raw) if raw else {}
        except Exception:
            status = {}

        if status.get("connected"):
            ssid = status.get("ssid", "")
            signal = status.get("signal", 0)
            ip = status.get("ip", "—")
            security = status.get("security", "—")

            self._lbl_ssid.set_text(f"{_icone_sinal(signal)} {ssid}")
            self._lbl_ssid.get_style_context().add_class("status-connected")
            self._lbl_signal.set_text(f"{signal}%")
            self._lbl_ip.set_text(ip or "—")
            self._lbl_security.set_text(security or "Aberta")
        else:
            self._lbl_ssid.set_text("Desconectado")
            self._lbl_ssid.get_style_context().add_class("status-disconnected")
            self._lbl_signal.set_text("—")
            self._lbl_ip.set_text("—")
            self._lbl_security.set_text("—")

    def _carregar_redes(self, rescan: bool = False) -> None:
        """Carrega lista de redes. Pode ser chamado de thread background."""
        extra = ["--rescan"] if rescan else None
        raw = _run_wifi("list", extra=extra, timeout=35 if rescan else 10)
        GLib.idle_add(self._atualizar_listbox, raw)

    def _atualizar_listbox(self, raw: str) -> bool:
        """Atualiza a listbox com os dados recebidos. Deve rodar na thread GTK."""
        for child in self._listbox.get_children():
            self._listbox.remove(child)

        redes = []
        for line in (raw.splitlines() if raw else []):
            parts = line.split("\t")
            if len(parts) >= 6:
                redes.append({
                    "in_use": parts[0].strip() == "*",
                    "saved": parts[1].strip() == "S",
                    "ssid": parts[2].strip(),
                    "signal": int(parts[3].strip()) if parts[3].strip().isdigit() else 0,
                    "security": parts[4].strip(),
                    "bssid": parts[5].strip(),
                    "band": parts[6].strip() if len(parts) > 6 else "",
                })

        if not redes:
            row = Gtk.ListBoxRow()
            row.get_style_context().add_class("network-row")
            row.add(Gtk.Label(label="  Nenhuma rede encontrada"))
            row._ssid = ""  # type: ignore[attr-defined]
            row._saved = False  # type: ignore[attr-defined]
            self._listbox.add(row)
        else:
            for rede in redes:
                row = Gtk.ListBoxRow()
                row.get_style_context().add_class("network-row")
                row._ssid = rede["ssid"]  # type: ignore[attr-defined]
                row._saved = rede["saved"]  # type: ignore[attr-defined]

                hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

                lbl_icon = Gtk.Label(label=_icone_sinal(rede["signal"]))
                hbox.pack_start(lbl_icon, False, False, 0)

                lbl_ssid = Gtk.Label(label=rede["ssid"])
                lbl_ssid.set_xalign(0)
                hbox.pack_start(lbl_ssid, True, True, 0)

                if rede.get("band"):
                    lbl_band = Gtk.Label(label=rede["band"])
                    lbl_band.get_style_context().add_class("info-label")
                    hbox.pack_start(lbl_band, False, False, 0)

                lbl_signal = Gtk.Label(label=f"{rede['signal']}%")
                lbl_signal.get_style_context().add_class("info-label")
                hbox.pack_start(lbl_signal, False, False, 0)

                if rede["security"] and rede["security"].lower() not in ("", "--"):
                    lbl_lock = Gtk.Label(label="🔒")
                    hbox.pack_start(lbl_lock, False, False, 0)

                if rede["in_use"]:
                    lbl_check = Gtk.Label(label="✔")
                    lbl_check.get_style_context().add_class("status-connected")
                    hbox.pack_start(lbl_check, False, False, 0)

                row.add(hbox)
                self._listbox.add(row)

        self._listbox.show_all()
        self._set_status("Selecione uma rede")
        self._scanning = False
        self._btn_scan.set_label("🔍 Escanear")
        self._btn_scan.set_sensitive(True)
        return False  # GLib.idle_add não repete

    def _on_row_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            self._selected_ssid = ""
            self._selected_saved = False
            self._btn_connect.set_sensitive(False)
            self._pwd_box.hide()
            return

        ssid = getattr(row, "_ssid", "")
        saved = getattr(row, "_saved", False)
        self._selected_ssid = ssid
        self._selected_saved = saved

        has_network = bool(ssid)
        self._btn_connect.set_sensitive(has_network)

        # Mostrar campo de senha apenas para redes não salvas
        if has_network and not saved:
            self._pwd_box.show()
            self._pwd_box.show_all()
        else:
            self._pwd_box.hide()

    def _on_toggle_pwd(self, _btn) -> None:
        visible = self._entry_pwd.get_visibility()
        self._entry_pwd.set_visibility(not visible)
        self._btn_show_pwd.set_label("🙈" if not visible else "👁")

    def _on_conectar(self, _btn) -> None:
        if not self._selected_ssid:
            return
        self._set_status("Conectando…")
        self._btn_connect.set_sensitive(False)

        ssid = self._selected_ssid
        password = self._entry_pwd.get_text() if not self._selected_saved else ""

        def _do():
            extra = ["--ssid", ssid]
            if password:
                extra += ["--password", password]
            _run_wifi("conectar", extra)
            GLib.idle_add(self._after_action, "Conectado!")

        threading.Thread(target=_do, daemon=True).start()

    def _on_desconectar(self, _btn) -> None:
        self._set_status("Desconectando…")

        def _do():
            _run_wifi("desconectar")
            GLib.idle_add(self._after_action, "Desconectado.")

        threading.Thread(target=_do, daemon=True).start()

    def _on_scan(self, _btn) -> None:
        if self._scanning:
            return
        self._scanning = True
        self._btn_scan.set_label("🔍 Escaneando…")
        self._btn_scan.set_sensitive(False)
        self._set_status("Escaneando redes… (pode demorar ~15s)", "scanning")

        def _do():
            # Força rescan via nmcli e recarrega lista com dados frescos
            self._carregar_redes(rescan=True)

        threading.Thread(target=_do, daemon=True).start()

    def _after_scan(self) -> None:
        # Mantido por compatibilidade, mas o fluxo agora vai direto para _atualizar_listbox
        pass

    def _after_action(self, msg: str) -> None:
        self._set_status(msg)
        self._btn_connect.set_sensitive(bool(self._selected_ssid))
        self._carregar_status()
        self._carregar_redes()

    def _set_status(self, msg: str, classe: str = "") -> None:
        self._status_label.set_text(msg)
        ctx = self._status_label.get_style_context()
        for c in ["status-connected", "status-scanning", "section-title"]:
            ctx.remove_class(c)
        if classe == "scanning":
            ctx.add_class("status-scanning")
        else:
            ctx.add_class("section-title")

    def _on_key(self, _win, event: Gdk.EventKey) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        return False

    def _on_focus_out(self, _win, _event) -> bool:
        if not self._scanning:
            self.destroy()
        return False

    def _posicionar(self) -> None:
        self.show_all()
        self._pwd_box.hide()
        self.realize()

        display = Gdk.Display.get_default()
        seat = display.get_default_seat()
        pointer = seat.get_pointer()
        _screen, px, py = pointer.get_position()

        w, h = self.get_size()
        sw = display.get_default_screen().get_width()

        x = max(0, min(px - w // 2, sw - w - 4))
        y = py - h - 8
        if y < 0:
            y = py + 28

        self.move(x, y)


def main() -> None:
    import warnings
    warnings.filterwarnings("ignore")
    os.environ.setdefault("NO_AT_BRIDGE", "1")

    win = JanelaWifi()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
