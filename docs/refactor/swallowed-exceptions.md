# Swallowed exceptions (step 2.3)

Every `except Exception:` handler whose body is only `pass` in `ophion/`, in the tree before step 2.3 (after the
step 2.2 migrations), found with the AST rule of `tools/arch_metrics.py`: **52 sites**. The spec counted
49 and the Phase 0 baseline 55; three were in the legacy Textual UI deleted in step 0.1, and the spec's number came
from the review's own count, not this rule.

Each site is classified:

* **intentional best-effort cleanup** (37): nothing to report — closing, disconnecting or destroying
  something that may already be gone, or the comment says why. Unchanged.
* **should leave a trace** (15): something the user or a developer would want to know about is lost. Only
  `pass` was replaced by `LOGGER.debug("<what>", exc_info=True)`: the exception is still swallowed, the flow is
  the same, nothing new reaches the user, and the message has no data in it (no secret is logged, R8; the
  traceback is only kept at debug level).

`tests/test_swallowed_exceptions.py` is the ratchet: the number of silent handlers (no log call, no explanatory
comment) must equal `SILENT_MAX` and may only go down.

| # | Site | Function | Try body (first statement) | Class | Change | Why |
|---|---|---|---|---|---|---|
| 1 | `ophion/connector.py:472` | `_zeroize` | `buf = bytearray(secret.encode('utf-8'))` | intentional best-effort cleanup | none | explained by its comment |
| 2 | `ophion/connector.py:461` | `_cleanup` | `self._current_client.close()` | intentional best-effort cleanup | none | explained by its comment |
| 3 | `ophion/credentials.py:222` | `delete_password` | `self._secure_store.backend.delete_password(self._secure_stor` | intentional best-effort cleanup | none | explained by its comment |
| 4 | `ophion/gtk_terminal.py:2178` | `_close_duplicate_pane` | `self._secondary_terminal.disconnect_by_func(self._on_seconda` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 5 | `ophion/gtk_terminal.py:2182` | `_close_duplicate_pane` | `self._secondary_terminal.disconnect_by_func(self._on_termina` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 6 | `ophion/gtk_terminal.py:2187` | `_close_duplicate_pane` | `self._secondary_terminal.disconnect_by_func(self._on_termina` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 7 | `ophion/gtk_terminal.py:2191` | `_close_duplicate_pane` | `self._secondary_terminal.destroy()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 8 | `ophion/gtk_terminal.py:2649` | `tab_tooltip` | `hostname, port, user = host_connection_params(tab.host)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | a host whose connection parameters cannot be read shows a shorter tooltip; why is lost |
| 9 | `ophion/gtk_terminal.py:720` | `select_all_terminal` | `term.copy_primary()` | intentional best-effort cleanup | none | explained by its comment |
| 10 | `ophion/gtk_terminal.py:1880` | `_stop_paramiko_bridge` | `self._bridge.stop()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 11 | `ophion/gtk_terminal.py:1886` | `_stop_paramiko_bridge` | `self._session_client.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 12 | `ophion/gtk_terminal.py:1866` | `attach_session` | `self._bridge.stop()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 13 | `ophion/gtk_terminal.py:1872` | `attach_session` | `self._session_client.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 14 | `ophion/gtkui/controllers/session_controller.py:121` | `bind_tab_status` | `tab.connect('status-changed', on_status)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | if the status signals cannot be connected, the tree never learns the session's state |
| 15 | `ophion/gtkui/controllers/session_controller.py:214` | `start_session_tunnels` | `tab.connect('destroy', on_destroy)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | without the destroy hook a session's tunnels are not stopped with it |
| 16 | `ophion/gtkui/controllers/session_controller.py:340` | `on_paramiko_success` | `self.win.tree.set_host_status(tab.host, 'connected')` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | the tree keeps a wrong status |
| 17 | `ophion/gtkui/controllers/session_controller.py:348` | `on_paramiko_aborted` | `self.win.tree.set_host_status(tab.host, 'failed')` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | the tree keeps a wrong status |
| 18 | `ophion/gtkui/controllers/session_controller.py:334` | `on_paramiko_success` | `session.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 19 | `ophion/gtkui/controllers/session_controller.py:399` | `_write_line` | `path = Path(path_text).expanduser()` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | an audit-log line is lost (the audit log exists to leave a trace) |
| 20 | `ophion/gtkui/controllers/ssh_keys_controller.py:110` | `forget_passphrase` | `self._store().backend.delete_password(SERVICE, passphrase_ke` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | a passphrase the user asked to forget may still be in the keyring |
| 21 | `ophion/gtkui/controllers/tree.py:295` | `set_host_status_for_key` | `self.win.tree_store.set_value(tree_iter, TreeColumn.STATUS, ` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | a status change is not shown (icon and tooltip) |
| 22 | `ophion/gtkui/dialogs/transfer_page.py:327` | `work` | `backend.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 23 | `ophion/gtkui/file_browser/tab.py:558` | `_rejected_phrase` | `return self._password_service.describe_password_source(self.` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | the message falls back to a generic source; why is lost |
| 24 | `ophion/gtkui/file_browser/tab.py:1010` | `_on_destroy` | `dismiss() if callable(dismiss) else dialog.destroy()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 25 | `ophion/gtkui/rdp/tab.py:1291` | `_rejected_phrase` | `return self._password_service.describe_password_source(self.` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | the message falls back to a generic source; why is lost |
| 26 | `ophion/gtkui/rdp/tab.py:1375` | `_on_destroy` | `dismiss() if callable(dismiss) else dialog.destroy()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 27 | `ophion/gtkui/theme/loader.py:149` | `system_prefers_dark` | `return self._interface.get_string('color-scheme') == 'prefer` | intentional best-effort cleanup | none | explained by its comment |
| 28 | `ophion/gtkui/theme/loader.py:212` | `shutdown` | `obj.disconnect(handler)` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 29 | `ophion/gtkui/theme/loader.py:223` | `_remove_provider` | `Gtk.StyleContext.remove_provider_for_screen(screen, self._pr` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 30 | `ophion/gtkui/widgets/secret_entry.py:175` | `_on_destroy` | `self._keymap.disconnect(self._keymap_handler)` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 31 | `ophion/multirun/engine.py:225` | `cancel` | `transport.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 32 | `ophion/multirun/engine.py:340` | `_execute` | `transport.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 33 | `ophion/rdp/process.py:230` | `_wait` | `self._on_exit(code)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | an exception in the exit callback (a UI handler) vanishes |
| 34 | `ophion/rdp/process.py:206` | `_read` | `self._on_line(line)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | an exception in the output callback (a UI handler) vanishes |
| 35 | `ophion/rdp/tunnel.py:137` | `close` | `self.transport.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 36 | `ophion/rdp/tunnel.py:116` | `_forward` | `if item is not None:` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 37 | `ophion/secure_store.py:55` | `_system_keyring` | `from keyring.backends import fail` | intentional best-effort cleanup | none (R8: this file is never edited) | keyring probing / removal that may fail on systems without a usable keyring |
| 38 | `ophion/ssh_keys.py:601` | `_one` | `transport.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 39 | `ophion/ssh_keys.py:618` | `_one` | `check.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 40 | `ophion/transfer/copy.py:106` | `_remove` | `backend.delete_file(path)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | a partial file may be left on the server |
| 41 | `ophion/transfer/engine.py:149` | `close` | `if hasattr(backend, 'close'):` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 42 | `ophion/transfer/engine.py:493` | `_emit` | `listener(job)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | an exception in a job listener (UI progress) vanishes |
| 43 | `ophion/transfer/engine.py:136` | `release` | `backend.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 44 | `ophion/transfer/ftp.py:397` | `close` | `client.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 45 | `ophion/transfer/sftp.py:438` | `list` | `client._request(sftp_proto.CMD_CLOSE, handle)` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 46 | `ophion/transfer/sftp.py:363` | `close` | `item.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 47 | `ophion/tunnels/engine.py:356` | `close` | `if self.transport.is_active():` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 48 | `ophion/tunnels/engine.py:135` | `_pump` | `item.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 49 | `ophion/tunnels/engine.py:461` | `_run` | `transport.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |
| 50 | `ophion/tunnels/engine.py:442` | `_run` | `transport.set_keepalive(KEEPALIVE_S)` | should leave a trace | `LOGGER.debug(…, exc_info=True)` instead of `pass` | a reconnected tunnel runs without keepalive |
| 51 | `ophion/unlock.py:177` | `forget_remembered` | `keyring.delete_password(REMEMBER_SERVICE, remember_key(keybo` | intentional best-effort cleanup | none (R8: this file is never edited) | keyring probing / removal that may fail on systems without a usable keyring |
| 52 | `ophion/vte_bridge.py:56` | `stop` | `self.channel.close()` | intentional best-effort cleanup | none | closing / disconnecting / destroying something that may already be gone |

