"""Pure deployment presentation/write-boundary regressions: no GTK, network or key IO."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from ophion import ssh_keys as K
from ophion.config import HostEntry
from ophion.gtkui.deploy_presentation import (
    host_identity, initial_key, inventory_source, key_fields, key_label, recovery, remote_summary,
    same_inventory, same_run_key, target_summary, update_identity,
)


def key():
    return K.KeyInfo(Path('/synthetic/id_demo'), 'ed25519', fingerprint='SHA256:synthetic<&>',
                     public_line='ssh-ed25519 SYNTHETIC_PUBLIC_ONLY')


def host(name='demo'):
    return HostEntry(name, options={'HostName': 'example.invalid', 'User': 'demo', 'IdentityFile': '/old/key'},
                     parent_group='Example', child_group='Synthetic', id=name)


def test_selected_key_fields_are_explicit_full_plain_metadata():
    info = key()
    fields = dict(key_fields(info))
    assert fields['Fingerprint'] == 'SHA256:synthetic<&>'
    assert fields['Key file'] == '/synthetic/id_demo'
    assert info.public_line not in str(fields)
    assert 'SYNTHETIC_PUBLIC_ONLY' not in key_label(info)
    assert info.fingerprint in key_label(info)


@pytest.mark.parametrize('selected', [None, replace(key(), path=Path('/synthetic/other')),
                                     replace(key(), public_line='ssh-ed25519 OTHER')])
def test_apply_rejects_different_run_key(selected):
    assert not same_run_key(selected, key())


def test_apply_accepts_same_key_but_never_missing_run():
    assert same_run_key(deepcopy(key()), key())
    assert not same_run_key(key(), None)


@pytest.mark.parametrize('status', [K.INSTALLED, K.ALREADY_PRESENT])
def test_public_key_present_does_not_imply_verified_login(status):
    result = K.DeployResult(status=status, verified=False)
    assert 'not verified' in recovery(result)
    assert '0 key logins verified' in remote_summary([result], False)
    assert '1/1 public keys present' in remote_summary([result], False)
    result.verified = True
    assert 'Key-only login verified' in recovery(result)


@pytest.mark.parametrize('status', [K.AUTH_FAILED, K.HOST_KEY_CHANGED, K.HOST_KEY_UNKNOWN, K.UNREACHABLE,
                                    K.TIMEOUT, K.FAILED, K.CANCELLED, K.QUEUED, K.RUNNING, 'unknown'])
def test_recovery_is_contextual_and_nonempty(status):
    message = recovery(K.DeployResult(status=status))
    assert message
    assert 'Key-only login verified' not in message
    if status in (K.HOST_KEY_CHANGED, K.HOST_KEY_UNKNOWN):
        assert 'Verify' in message
        assert 'disable' not in message


def test_remote_counts_separate_install_verification_and_failure():
    results = [K.DeployResult(status=K.INSTALLED, verified=True),
               K.DeployResult(status=K.ALREADY_PRESENT), K.DeployResult(status=K.AUTH_FAILED)]
    text = remote_summary(results, True)
    assert text == 'Running · 2/3 public keys present · 1 key logins verified · 1 failed'
    assert remote_summary([], False) == 'No deployment results yet.'


def test_target_summary_bounds_visible_names_and_discloses_missing():
    aliases = [f'synthetic-{n}' for n in range(8)]
    text = target_summary(aliases, 2)
    assert 'and 3 more' in text
    assert aliases[5] not in text
    assert '2 selected hosts are unavailable' in text
    assert 'Choose the hosts' in target_summary([], 0)


def test_inventory_source_rejects_replacement_and_location_changes():
    manager = SimpleNamespace(base_dir=Path('/synthetic/inventory'))
    captured = inventory_source(manager)
    assert same_inventory(manager, captured)
    assert not same_inventory(SimpleNamespace(base_dir=manager.base_dir), captured)
    manager.base_dir = Path('/synthetic/other')
    assert not same_inventory(manager, captured)


def test_store_connection_reopen_and_replacement_rejected():
    store = SimpleNamespace(conn=object(), path=Path('/synthetic/store'))
    manager = SimpleNamespace(store=store)
    captured = inventory_source(manager)
    assert same_inventory(manager, captured)
    store.conn = object()
    assert not same_inventory(manager, captured)
    manager.store = SimpleNamespace(conn=captured[4], path=store.path)
    assert not same_inventory(manager, captured)


def test_closed_store_rejected_without_connection():
    from ophion.inventory.store import InventoryUnavailable

    class Closed:
        path = Path('/synthetic/store')

        @property
        def conn(self):
            raise InventoryUnavailable('closed')

    assert not same_inventory(SimpleNamespace(store=Closed()), (object(), None, None, None, None))


def test_checked_partial_update_never_mutates_input_hosts():
    hosts = {'one': host('one'), 'two': host('two')}
    originals = deepcopy(hosts)
    written = []

    def update(parent, child, alias, value):
        written.append(value)
        return alias == 'one', 'synthetic write failure'

    manager = SimpleNamespace(update_host=update)
    identities = {k: host_identity(v) for k, v in hosts.items()}
    previous, failed = update_identity(manager, hosts, {'one': '/new/key', 'two': '/new/key'}, identities)
    assert previous == {'one': '/old/key'}
    assert failed == {'two': 'synthetic write failure'}
    assert hosts == originals
    assert all(value.options['IdentityFile'] == '/new/key' for value in written)
    assert all(value is not hosts[value.alias] for value in written)


def test_update_rejects_missing_and_retargeted_hosts_before_write():
    original = host()
    moved = deepcopy(original)
    moved.options['HostName'] = 'changed.invalid'
    manager = SimpleNamespace(update_host=lambda *args: pytest.fail('unexpected write'))
    previous, failed = update_identity(manager, {'demo': moved}, {'demo': '/new', 'missing': '/new'},
                                       {'demo': host_identity(original)})
    assert previous == {}
    assert set(failed) == {'demo', 'missing'}


def test_undo_clears_identity_and_retains_metadata_and_alias():
    item = host()
    item.options['identityfile'] = '/mixed'
    item.metadata = {'unknown': {'kept': True}}
    written = []
    manager = SimpleNamespace(update_host=lambda *args: (written.append(args[-1]) is None, 'ok'))
    previous, failed = update_identity(manager, {'demo': item}, {'demo': ''}, {'demo': host_identity(item)})
    assert previous and not failed
    assert written[0].option('identityfile') is None
    assert written[0].metadata == item.metadata
    assert written[0].id == item.id
    assert item.options['IdentityFile'] == '/old/key'


def test_identity_ignores_local_key_but_pins_endpoint_and_inventory_identity():
    item = host()
    identity = host_identity(item)
    item.options['IdentityFile'] = '/new'
    assert host_identity(item) == identity
    item.id = 'replacement'
    assert host_identity(item) != identity


def operation_method(name):
    """Compile the exact operation method without importing its GTK composition module."""
    import ast

    path = Path(__file__).parents[1] / 'ophion/gtkui/dialogs/ssh_keys_deploy.py'
    tree = ast.parse(path.read_text())
    owner = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'DeployKeyDialog')
    method = next(node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == name)
    module = ast.Module(body=[method], type_ignores=[])
    namespace = {'update_identity': update_identity, 'same_inventory': same_inventory,
                 'inventory_source': inventory_source, 'host_identity': host_identity, 'same_run_key': same_run_key,
                 '_': lambda value: value, 'ngettext': lambda one, many, count: one if count == 1 else many,
                 'Level': SimpleNamespace(SUCCESS='success', WARNING='warning')}
    import __future__

    exec(compile(module, str(path), 'exec', flags=__future__.annotations.compiler_flag), namespace)
    return namespace[name]


def apply_method():
    return operation_method('apply_identity')


def fake_dialog(*, enabled=True, matching=True):
    hosts = {'one': host('one'), 'two': host('two'), 'unverified': host('unverified')}
    calls, notices, outcomes = [], [], []

    def update(parent, child, alias, value):
        calls.append(alias)
        if alias == 'two':
            return False, 'synthetic denied'
        hosts[alias] = value
        return True, 'ok'

    manager = SimpleNamespace(base_dir=Path('/synthetic/inventory'), update_host=update)
    presentation = SimpleNamespace(
        can_apply=lambda: matching, source=inventory_source(manager),
        identities={name: host_identity(value) for name, value in hosts.items()},
        run_key=key(), local_status=SimpleNamespace(set_text=lambda value: None),
        applied_identity=lambda keys, failed: outcomes.append((keys, failed)),
        undone=lambda keys, failed: outcomes.append((keys, failed)))
    win = SimpleNamespace(manager=manager, creds=SimpleNamespace(host_is_read_only=lambda host: False), tree=SimpleNamespace(rebuild=lambda **kw: None),
                          multirun=SimpleNamespace(host_by_key=lambda: hosts),
                          _notify=lambda *args, **kw: notices.append((args, kw)))
    results = [K.DeployResult('one', 'one', K.INSTALLED, verified=True),
               K.DeployResult('two', 'two', K.ALREADY_PRESENT, verified=True),
               K.DeployResult('unverified', 'unverified', K.INSTALLED, verified=False)]
    dialog = SimpleNamespace(selected_key=key, job=SimpleNamespace(results=lambda: results), running=False,
                             set_identity=SimpleNamespace(get_active=lambda: enabled), presentation=presentation,
                             _hosts=lambda: hosts, win=win)
    return dialog, calls, notices, outcomes


def test_real_apply_handler_only_writes_verified_hosts_and_reports_actual_partial():
    dialog, calls, notices, outcomes = fake_dialog()
    assert apply_method()(dialog) == 1
    assert calls == ['one', 'two']
    assert outcomes == [(('one',), {'two': 'synthetic denied'})]
    assert notices[-1][0][1] == 'warning'
    assert dialog._hosts()['two'].option('identityfile') == '/old/key'
    dialog.undo()
    assert calls == ['one', 'two', 'one']
    assert dialog._hosts()['one'].option('identityfile') == '/old/key'


@pytest.mark.parametrize('enabled,matching,running', [(False, True, False), (True, False, False), (True, True, True)])
def test_real_apply_handler_requires_opt_in_run_key_and_finished_job(enabled, matching, running):
    dialog, calls, notices, outcomes = fake_dialog(enabled=enabled, matching=matching)
    dialog.running = running
    assert apply_method()(dialog) == 0
    assert not calls and not notices and not outcomes


def test_real_undo_handler_rejects_changed_inventory():
    dialog, calls, notices, _outcomes = fake_dialog()
    assert apply_method()(dialog) == 1
    dialog.win.manager = SimpleNamespace(base_dir=Path('/synthetic/other'))
    dialog.undo()
    assert calls == ['one', 'two']
    assert 'Inventory changed' in notices[-1][0][0]


def test_explicit_unavailable_key_never_falls_back_to_first():
    unavailable = replace(key(), path=Path('/synthetic/unavailable'), public_line='')
    assert initial_key([key()], unavailable) == '/synthetic/unavailable'
    assert initial_key([key()], None) == '/synthetic/id_demo'
    assert initial_key([], None) is None


@pytest.mark.parametrize('closing', [False, True])
def test_real_start_rejects_owner_destroyed_or_closing_during_confirmation(closing):
    dialog, _calls, _notices, _outcomes = fake_dialog()
    dialog.presentation.closed = False
    dialog.win.closing = False
    dialog.host_keys = ['one']

    def confirm(title, count):
        if closing:
            dialog.win.closing = True
        else:
            dialog.presentation.closed = True
        dialog._hosts = lambda: pytest.fail('must not read hosts after owner closes')
        return True

    dialog.confirm_run = confirm
    assert operation_method('start')(dialog) is None


@pytest.mark.parametrize('current', [[], [replace(key(), public_line='ssh-ed25519 CHANGED')]])
def test_real_start_rereads_key_metadata_once_and_rejects_stale_key(current):
    dialog, _calls, notices, _outcomes = fake_dialog()
    dialog.presentation.closed = False
    dialog.host_keys = ['one']
    dialog.confirm_run = lambda title, count: True
    reads = []
    dialog.win.ssh_keys = SimpleNamespace(keys=lambda: reads.append('metadata') or current)
    assert operation_method('start')(dialog) is None
    assert reads == ['metadata']
    assert 'changed or is unavailable' in notices[-1][0][0]


@pytest.mark.parametrize('restriction', ['inventory', 'metadata', 'shared'])
def test_read_only_restrictions_reject_local_apply_without_writes(restriction):
    item = host()
    manager = SimpleNamespace(read_only=restriction == 'inventory',
                              update_host=lambda *args: pytest.fail('read-only host was written'))
    if restriction == 'metadata':
        item.metadata['permissions'] = {'can_edit': False}
    previous, failed = update_identity(manager, {'demo': item}, {'demo': '/new'}, {'demo': host_identity(item)},
                                       read_only=lambda host: restriction == 'shared')
    assert previous == {}
    assert 'read-only' in failed['demo']
    assert item.option('identityfile') == '/old/key'


def test_real_handler_rechecks_permission_before_undo():
    dialog, calls, notices, outcomes = fake_dialog()
    assert apply_method()(dialog) == 1
    dialog.win.creds.host_is_read_only = lambda host: True
    dialog.undo()
    assert calls == ['one', 'two']
    assert 'read-only' in outcomes[-1][1]['one']
    assert notices[-1][0][1] == 'warning'
