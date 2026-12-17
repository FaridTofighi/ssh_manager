"""Remote statistics of a terminal tab: CPU, memory and disk in its status bar (moved from ``TerminalTab``).

A worker thread asks the server every 10 s (over the session's own connection when it has one, else a separate
``ssh`` command); the result is shown on the main thread.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Optional, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    pass


class StatsHost(Protocol):
    """What ``TabStats`` uses of its owner (``TerminalTab``), read at call time."""

    _apply_stats_result: Any
    _attempt_password: Any
    _authenticated: Any
    _cpu_label: Any
    _disk_label: Any
    _fetch_stats_thread: Any
    _fetch_stats_via_paramiko: Any
    _fetch_stats_via_ssh_command: Any
    _host: Any
    _info_spinner: Any
    _log: Any
    _mem_label: Any
    _reset_stats_labels: Any
    _resolve_password: Any
    _session_active: Any
    _session_client: Any
    _show_stats_once: Any
    _ssh_arguments: Any
    _start_stats_updates: Any
    _stats_enabled: Any
    _stats_host_key_changed: Any
    _stats_host_key_untrusted: Any
    _stats_lock: Any
    _stats_source_id: Any
    _stats_updating: Any
    _statusbar: Any
    _stop_stats_updates: Any
    _stored_stats_password: Any
    _update_stats: Any


class TabStats(Component):
    """The stats part of ``TerminalTab``."""

    def _reset_stats_labels(self) -> None:
        for label, text in ((self._tab._cpu_label, "CPU: —"), (self._tab._mem_label, "Mem: —"), (self._tab._disk_label, "Disk: —")):
            label.set_text(text)
            label.set_tooltip_text(None)
            self._g.apply_stat_level(label, None)
        self._g.set_spinner_busy(self._tab._info_spinner, False)
        if hasattr(self._tab, "_statusbar"):
            self._tab._statusbar.set_stats_visible(False)

    def set_stats_visible(self, visible: bool) -> None:
        self._tab._stats_enabled = bool(visible)
        if visible:
            self._tab._show_stats_once()
        else:
            self._tab._stop_stats_updates()

    def _show_stats_once(self) -> None:
        if not self._tab._session_active:
            self._tab._log(self._g._("Remote stats require an active session."), self._g.Level.INFO)
            return
        self._tab._start_stats_updates()

    def _start_stats_updates(self) -> None:
        if self._tab._stats_source_id or not self._tab._stats_enabled:
            return
        self._tab._statusbar.set_stats_visible(True)
        self._tab._update_stats()
        self._tab._stats_source_id = self._g.GLib.timeout_add_seconds(10, self._tab._update_stats)

    def _stop_stats_updates(self) -> None:
        if self._tab._stats_source_id:
            self._g.GLib.source_remove(self._tab._stats_source_id)
            self._tab._stats_source_id = 0
        self._tab._stats_updating = False
        self._tab._reset_stats_labels()

    def _update_stats(self) -> bool:
        if not self._tab._session_active:
            return True
        with self._tab._stats_lock:
            if self._tab._stats_updating:
                return True
            self._tab._stats_updating = True
        self._g.set_spinner_busy(self._tab._info_spinner, True)
        self._g.threading.Thread(target=self._tab._fetch_stats_thread, daemon=True).start()
        return True

    def _fetch_stats_thread(self) -> None:
        data = None
        # OPHION_REMOTE_STATS=off: no remote statistics at all (no ssh, no live connection); the tests set it.
        if self._g.os.environ.get("OPHION_REMOTE_STATS", "").strip().lower() != "off":
            data = self._tab._fetch_stats_via_paramiko()
            if data is None:
                data = self._tab._fetch_stats_via_ssh_command()
        self._g.GLib.idle_add(self._tab._apply_stats_result, data)

    def _fetch_stats_via_paramiko(self) -> Optional[Dict[str, object]]:
        client = self._tab._session_client
        if client is None:
            return None
        try:
            stdin, stdout, _stderr = client.exec_command("python3 -", timeout=9)
            stdin.write(self._g._REMOTE_STATS_SCRIPT)
            stdin.flush()
            try:
                stdin.channel.shutdown_write()
            except Exception:
                stdin.close()
            raw = stdout.read()
            try:
                status = stdout.channel.recv_exit_status()
            except Exception:
                status = 0
            if status != 0:
                return None
            text = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else str(raw)
            return self._g.parse_remote_stats_output(text)
        except Exception as exc:
            self._g.LOGGER.debug("Paramiko stats fetch failed for %s: %s", self._tab._host.alias, exc)
            return None

    def _stored_stats_password(self) -> Optional[str]:
        """The password of this session's authenticated attempt, else the same resolution as connecting."""

        if self._tab._authenticated and self._tab._attempt_password:
            return self._tab._attempt_password
        return self._tab._resolve_password().password

    def _fetch_stats_via_ssh_command(self) -> Optional[Dict[str, object]]:
        from ...connection_failure import routed
        route = routed(self._tab)
        try:
            password = None if route else self._tab._stored_stats_password()
            command, env = self._g.build_remote_stats_command(
                self._tab._ssh_arguments(),
                password=password,
                sshpass_path=self._g.shutil.which("sshpass") if password else None,
            )
            if not command:
                return None
            proc = self._g.subprocess.run(  # nosec B603
                command,
                input=self._g._REMOTE_STATS_SCRIPT,
                capture_output=True,
                text=True,
                timeout=9,
                env=_batch_env(self._g.os.environ) if route else env,
                start_new_session=route,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return self._g.parse_remote_stats_output(proc.stdout)
            if route:
                return None  # A failed probe does not establish which hop was responsible.
            failure = self._g.stats_failure(proc.returncode, proc.stderr)
            if failure:
                return {"error": failure}
            self._g.LOGGER.debug(
                "Remote stats command failed for %s: rc=%s stderr=%s",
                self._tab._host.alias,
                proc.returncode,
                proc.stderr.strip(),
            )
            return None
        except Exception as exc:
            self._g.LOGGER.debug("Remote stats command failed for %s: %s", self._tab._host.alias, exc)
            return None

    def _stats_host_key_changed(self) -> None:
        """A background probe never opens a dialog: the stats say so, and the log once per host and session."""

        self._tab._cpu_label.set_text(self._g._("Host key changed"))
        self._g._set_stat_tooltip(self._tab._cpu_label, self._g._("The server's host key has changed; remote stats are stopped. See "
                                             "Known Hosts."))
        self._tab._mem_label.set_text("Mem: —")
        self._tab._disk_label.set_text("Disk: —")
        alias = self._tab._host.alias
        if alias not in self._g._HOST_KEY_WARNED:
            self._g._HOST_KEY_WARNED.add(alias)
            self._tab._log(self._g._("{alias}: the server's host key has changed; remote stats could not be read.").format(
                alias=alias), self._g.Level.WARNING)

    def _stats_host_key_untrusted(self) -> None:
        """The stats command never asks about (or accepts) a key: the stats say so, the log once per host."""

        self._tab._cpu_label.set_text(self._g._("Host key not trusted"))
        self._g._set_stat_tooltip(self._tab._cpu_label, self._g.host_key_preflight.untrusted_text())
        self._tab._mem_label.set_text("Mem: —")
        self._tab._disk_label.set_text("Disk: —")
        alias = self._tab._host.alias
        if alias not in self._g._HOST_KEY_UNTRUSTED_WARNED:
            self._g._HOST_KEY_UNTRUSTED_WARNED.add(alias)
            self._tab._log(self._g._("{alias}: remote stats: {reason}").format(
                alias=alias, reason=self._g.host_key_preflight.untrusted_text()), self._g.Level.WARNING)

    def _apply_stats_result(self, data: Optional[Dict[str, float]]) -> bool:
        self._g.set_spinner_busy(self._tab._info_spinner, False)
        with self._tab._stats_lock:
            self._tab._stats_updating = False
        if isinstance(data, dict) and data.get("error") == self._g.STATS_HOST_KEY_CHANGED:
            self._tab._stats_host_key_changed()
            return False
        if isinstance(data, dict) and data.get("error") == self._g.STATS_HOST_KEY_UNKNOWN:
            self._tab._stats_host_key_untrusted()
            return False
        if not isinstance(data, dict):
            self._tab._cpu_label.set_text("CPU: N/A")
            self._tab._mem_label.set_text("Mem: N/A")
            self._tab._disk_label.set_text("Disk: N/A")
            return False

        def numeric(value) -> self._g.Optional[float]:
            if isinstance(value, bool):
                return None
            if isinstance(value, (int, float)):
                return float(value)
            return None

        cpu = numeric(data.get("cpu"))
        if cpu is not None:
            self._tab._cpu_label.set_text(f"CPU: {cpu:.1f}%")
            self._g._set_stat_tooltip(self._tab._cpu_label, self._g._("CPU usage: {pct:.1f}%").format(pct=cpu))
        else:
            self._tab._cpu_label.set_text("CPU: N/A")
        self._g.apply_stat_level(self._tab._cpu_label, cpu)
        mem_used = numeric(data.get("mem_used"))
        mem_total = numeric(data.get("mem_total"))
        mem_pct = None
        if mem_used is not None and mem_total is not None and mem_total > 0:
            mem_pct = mem_used / mem_total * 100.0
            self._tab._mem_label.set_text(
                f"Mem: {mem_used / 1024:.1f}/{mem_total / 1024:.1f} GB"
            )
            self._g._set_stat_tooltip(
                self._tab._mem_label,
                self._g._("Memory: {used:.0f} MiB of {total:.0f} MiB ({pct:.0f}%)").format(used=mem_used, total=mem_total, pct=mem_pct),
            )
        else:
            self._tab._mem_label.set_text("Mem: N/A")
        self._g.apply_stat_level(self._tab._mem_label, mem_pct)
        disk_used = numeric(data.get("disk_used"))
        disk_total = numeric(data.get("disk_total"))
        disk_pct = None
        if disk_used is not None and disk_total is not None and disk_total > 0:
            disk_pct = disk_used / disk_total * 100.0
            self._tab._disk_label.set_text(
                f"Disk: {disk_used:.1f}/{disk_total:.1f} GB"
            )
            self._g._set_stat_tooltip(
                self._tab._disk_label,
                self._g._("Disk (/): {used:.2f} GB of {total:.2f} GB ({pct:.0f}%)").format(used=disk_used, total=disk_total, pct=disk_pct),
            )
        else:
            self._tab._disk_label.set_text("Disk: N/A")
        self._g.apply_stat_level(self._tab._disk_label, disk_pct)
        return False



def _batch_env(environ):
    env = dict(environ)
    env.pop('SSHPASS', None)
    env.pop('SSH_ASKPASS', None)
    env['SSH_ASKPASS_REQUIRE'] = 'never'
    return env
