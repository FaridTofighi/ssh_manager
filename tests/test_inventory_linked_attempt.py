"""Nonvisual session ownership over real Store-linked route identities."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.inventory.linked_routes import FIELD, GUARD
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore, NewHost


@pytest.fixture
def attempt(tmp_path, monkeypatch):
    from ophion.gtkui.controllers import linked_session

    store = InventoryStore(tmp_path / 'inventory.db')
    group = store.create_group(None, 'Synthetic')
    jump = store.add_host(NewHost(group.id, 'jump', hostname='jump.invalid', user='hop-user'))
    destination = store.add_host(NewHost(
        group.id, 'destination', hostname='destination.invalid', user='target-user',
        options={'proxycommand': GUARD}, metadata={FIELD: [jump.id]}))
    manager = StoreConfigManager(store)
    identities = {}
    bindings = {}

    def resolved(host):
        current = deepcopy(host)
        if current.id in identities:
            current.options['user'] = identities[current.id]
        return current

    provider = Mock(side_effect=AssertionError('Secret provider must not be called'))
    credentials = SimpleNamespace(host_with_resolved_identity=Mock(side_effect=resolved),
                                  resolve_password=provider, credential_store=SimpleNamespace(binding_for_host=Mock(
                                      side_effect=lambda host_id: getattr(bindings.get(host_id), "id", None))),
                                  permissions_for_host=Mock(return_value={}),
                                  credential_for_host=Mock(side_effect=lambda host: bindings.get(host.id)))
    controller = SimpleNamespace(win=SimpleNamespace(manager=manager, creds=credentials, closing=False))
    host = next(host for groups in manager.tree.values() for group in groups.values()
                for host in group.hosts if host.id == destination.id)
    tasks = []

    def submit(fn, *args, **kwargs):
        task = SimpleNamespace(fn=fn, args=args, callbacks=kwargs, cancel=Mock())
        tasks.append(task)
        return task

    lease = SimpleNamespace(argv=['ssh', '-F', 'synthetic-private-config', 'destination'], sentinel_allowed=True, close=Mock())
    prepare = Mock(return_value=lease)
    launch = Mock()
    monkeypatch.setattr(linked_session, 'run_task', submit)
    monkeypatch.setattr(linked_session, 'prepare', prepare)
    monkeypatch.setattr(linked_session, 'launch', launch)
    bound = linked_session.bind(controller, host, provider)
    tab = SimpleNamespace(host=host, _host=host, _password_provider=bound, _connection_generation=object(),
                          _terminal=object(), _destroyed=False, _set_status=Mock(),
                          _stop_auth_sources=Mock(), _preflight_generation=0,
                          _connection_failure_presenter=Mock())
    idles = []
    monkeypatch.setattr(linked_session.connection_lifecycle.GLib, 'idle_add',
                        lambda callback: idles.append(callback) or len(idles))
    tab.emit = Mock()
    state = SimpleNamespace(idles=idles, module=linked_session, store=store, manager=manager, controller=controller,
                            jump=jump, destination=destination, host=host, provider=provider,
                            credentials=credentials, identities=identities, bindings=bindings, tab=tab,
                            tasks=tasks, prepare=prepare, launch=launch, lease=lease)
    try:
        yield state
    finally:
        linked_session.release(tab)
        store.close()


def complete(state):
    task = state.tasks[-1]
    result = task.fn(*task.args)
    task.callbacks['on_result'](result)
    return result


@pytest.mark.parametrize('bound_hosts', [(), ('jump',), ('destination',), ('jump', 'destination')])
def test_bound_password_guidance_only_on_current_connecting_attempt(attempt, bound_hosts):
    from ophion.gtkui.terminal.connection_lifecycle import statusbar_message
    from ophion.gtkui.theme.tokens import ConnectionStatus

    for host in bound_hosts:
        attempt.bindings[getattr(attempt, host).id] = SimpleNamespace(id='same-synthetic-binding')
    tab = attempt.tab
    assert attempt.module.start(tab)
    connecting = ConnectionStatus.CONNECTING
    assert statusbar_message(tab, connecting, 'Connecting…') == 'Connecting…'
    complete(attempt)
    detail = statusbar_message(tab, connecting, 'Connecting…')
    assert ('passwords manually' in detail) == bool(bound_hosts)
    assert 'synthetic' not in detail
    for state in (ConnectionStatus.CONNECTED, ConnectionStatus.FAILED):
        assert statusbar_message(tab, state, state.value) == state.value
    attempt.module.release(tab)
    assert statusbar_message(tab, connecting, 'Connecting…') == 'Connecting…'
    attempt.provider.assert_not_called()


def test_current_uuid_rows_and_nonsecret_identities_prepare_before_native_launch(attempt):
    state = attempt
    state.store.update_host(state.jump.id, alias='renamed', hostname='fresh.invalid')
    state.identities[state.jump.id] = 'credential-hop-user'
    assert state.module.start(state.tab) is True
    state.provider.assert_not_called()
    state.prepare.assert_not_called()
    state.launch.assert_not_called()
    complete(state)
    destination, hops = state.prepare.call_args.args[:2]
    assert destination.id == state.destination.id
    assert destination.option('user') == 'target-user'
    assert [host.id for host in hops] == [state.jump.id]
    assert hops[0].alias == 'renamed'
    assert hops[0].option('hostname') == 'fresh.invalid'
    assert hops[0].option('user') == 'credential-hop-user'
    state.launch.assert_called_once_with(state.tab, state.lease.argv)
    state.lease.close.assert_not_called()
    state.provider.assert_not_called()
    state.module.release(state.tab)
    state.module.release(state.tab)
    state.lease.close.assert_called_once_with()


@pytest.mark.parametrize('stale', ['generation', 'terminal', 'destroyed', 'released'])
def test_late_preparation_cannot_launch_into_replaced_or_closed_attempt(attempt, stale):
    state = attempt
    assert state.module.start(state.tab)
    task = state.tasks[-1]
    lease = task.fn(*task.args)
    if stale == 'generation':
        state.tab._connection_generation = object()
    elif stale == 'terminal':
        state.tab._terminal = object()
    elif stale == 'destroyed':
        state.tab._destroyed = True
    else:
        state.module.release(state.tab)
    task.callbacks['on_result'](lease)
    state.launch.assert_not_called()
    state.lease.close.assert_called_once_with()
    state.provider.assert_not_called()


@pytest.mark.parametrize('change', ['hop', 'destination', 'credential', 'binding', 'manager', 'registry'])
def test_changed_authority_between_prepare_and_delivery_closes_private_lease(attempt, change):
    state = attempt
    assert state.module.start(state.tab)
    task = state.tasks[-1]
    lease = task.fn(*task.args)
    if change == 'hop':
        state.store.update_host(state.jump.id, hostname='replacement.invalid')
    elif change == 'destination':
        state.store.update_host(state.destination.id, user='replacement-user')
    elif change == 'credential':
        state.identities[state.jump.id] = 'replacement-credential-user'
    elif change == 'binding':
        state.bindings[state.jump.id] = SimpleNamespace(id='replacement-credential')
    elif change == 'manager':
        state.controller.win.manager = StoreConfigManager(state.store)
    else:
        state.credentials.credential_store = object()
    task.callbacks['on_result'](lease)
    state.launch.assert_not_called()
    state.lease.close.assert_called_once_with()
    state.provider.assert_not_called()


@pytest.mark.parametrize('removed', ['jump', 'destination'])
def test_deleted_uuid_is_not_replaced_by_same_alias(attempt, removed):
    state = attempt
    row = getattr(state, removed)
    state.store.delete_hosts([row.id])
    replacement = state.store.add_host(NewHost(row.group_id, row.alias, hostname=row.hostname, user=row.user))
    assert replacement.id != row.id
    assert state.module.start(state.tab)
    state.launch.assert_not_called()
    state.prepare.assert_not_called()
    state.provider.assert_not_called()
    assert state.tab._connection_failure_presenter.call_count == 1


def test_worker_failure_does_not_expose_exception_or_resolve_password(attempt):
    state = attempt
    assert state.module.start(state.tab)
    state.tasks[-1].callbacks['on_error'](RuntimeError('synthetic-secret-must-not-appear'))
    state.launch.assert_not_called()
    state.provider.assert_not_called()
    assert state.tab._connection_failure_presenter.call_count == 1
    failure = state.tab._connection_failure_presenter.call_args.args[-1]
    assert 'synthetic-secret-must-not-appear' not in repr(failure)


def test_ordinary_host_keeps_existing_provider_and_native_path(attempt):
    state = attempt
    direct = next(host for groups in state.manager.tree.values() for group in groups.values()
                  for host in group.hosts if host.id == state.jump.id)
    state.tab.host = state.tab._host = direct
    provider = state.module.bind(state.controller, direct, state.provider)
    state.tab._password_provider = provider
    assert state.module.start(state.tab) is False
    state.prepare.assert_not_called()
    state.launch.assert_not_called()
    state.provider.assert_not_called()


def test_release_before_worker_runs_closes_its_future_lease(attempt):
    state = attempt
    assert state.module.start(state.tab)
    state.module.release(state.tab)
    complete(state)
    state.launch.assert_not_called()
    state.lease.close.assert_called_once_with()


def test_old_error_does_not_fail_or_release_a_new_attempt(attempt):
    state = attempt
    assert state.module.start(state.tab)
    old = state.tasks[-1]
    state.module.connection_lifecycle.begin(state.tab)
    assert state.module.start(state.tab)
    replacement = state.tab._linked_attempt
    complete(state)
    old.callbacks['on_error'](RuntimeError('synthetic-private-error'))
    assert state.tab._linked_attempt is replacement
    state.lease.close.assert_not_called()
    state.tab._connection_failure_presenter.assert_not_called()
    state.launch.assert_called_once_with(state.tab, state.lease.argv)


@pytest.mark.parametrize('reason', ['permissions', 'profile', 'missing-authority', 'source'])
def test_disallowed_start_never_prepares_or_resolves_secrets(attempt, reason):
    state = attempt
    if reason == 'permissions':
        state.credentials.permissions_for_host.return_value = {'can_connect': False}
    elif reason == 'profile':
        state.tab._profile = SimpleNamespace(env_vars={'SYNTHETIC': 'synthetic-secret'})
    elif reason == 'missing-authority':
        state.tab._password_provider = lambda: pytest.fail('No secret resolution')
    else:
        state.controller.win.manager = StoreConfigManager(state.store)
    assert state.module.start(state.tab)
    assert not state.tasks
    state.prepare.assert_not_called()
    state.launch.assert_not_called()
    state.provider.assert_not_called()
    state.tab._connection_failure_presenter.assert_called_once()
    assert 'synthetic-secret' not in repr(state.tab._connection_failure)


def test_permission_revoked_after_preparation_blocks_native_launch(attempt):
    state = attempt
    assert state.module.start(state.tab)
    task = state.tasks[-1]
    result = task.fn(*task.args)
    state.credentials.permissions_for_host.return_value = {'can_view': False}
    task.callbacks['on_result'](result)
    state.launch.assert_not_called()
    state.lease.close.assert_called_once_with()
    state.provider.assert_not_called()


def test_store_reads_and_identity_resolution_finish_before_worker(attempt):
    state = attempt
    assert state.module.start(state.tab)
    state.credentials.host_with_resolved_identity.reset_mock()
    state.store.get_host = Mock(side_effect=AssertionError('Store read on worker'))
    state.tasks[-1].fn()
    state.prepare.assert_called_once()
    state.credentials.host_with_resolved_identity.assert_not_called()
    state.provider.assert_not_called()


def test_old_success_cannot_close_new_lease_after_actual_attempt_begin(attempt):
    state = attempt
    newer = SimpleNamespace(argv=['ssh', 'new-synthetic-route'], sentinel_allowed=True, close=Mock())
    state.prepare.side_effect = [state.lease, newer]
    assert state.module.start(state.tab)
    old = state.tasks[-1]
    old_result = old.fn()
    state.module.connection_lifecycle.begin(state.tab)
    state.lease.close.assert_called_once_with()
    assert state.module.start(state.tab)
    complete(state)
    old.callbacks['on_result'](old_result)
    state.launch.assert_called_once_with(state.tab, newer.argv)
    newer.close.assert_not_called()
    state.lease.close.assert_called_once_with()
    state.module.release(state.tab)
    newer.close.assert_called_once_with()


def test_native_launch_failure_closes_lease_and_sanitizes_error(attempt):
    state = attempt
    state.launch.side_effect = OSError('synthetic-private-launch-error')
    assert state.module.start(state.tab)
    complete(state)
    state.lease.close.assert_called_once_with()
    state.provider.assert_not_called()
    state.tab._connection_failure_presenter.assert_called_once()
    assert 'synthetic-private-launch-error' not in repr(state.tab._connection_failure)


def test_released_worker_error_has_no_failure_presentation(attempt):
    state = attempt
    assert state.module.start(state.tab)
    state.module.release(state.tab)
    state.tasks[-1].callbacks['on_error'](RuntimeError('synthetic-private-error'))
    state.tab._connection_failure_presenter.assert_not_called()
    state.launch.assert_not_called()
    assert not state.idles


def test_configuration_disallowing_login_marker_fails_without_native_start(attempt):
    state = attempt
    state.lease.sentinel_allowed = False
    assert state.module.start(state.tab)
    complete(state)
    state.launch.assert_not_called()
    state.lease.close.assert_called_once_with()
    state.provider.assert_not_called()
    state.tab._connection_failure_presenter.assert_called_once()


@pytest.mark.parametrize('failure', ['missing', 'permission'])
def test_deferred_open_installs_page_status_and_presenter_before_immediate_failure(attempt, monkeypatch, failure):
    from ophion.gtkui.controllers import connection_errors, session_initialization

    state = attempt
    if failure == 'missing':
        state.store.delete_hosts([state.destination.id])
    else:
        state.credentials.permissions_for_host.return_value = {'can_connect': False}
    events, pages = [], []
    tab = state.tab
    del tab._connection_failure_presenter

    def present(controller, source, outcome):
        assert controller is state.controller and source is tab
        assert source in pages
        assert events == ['page-added', 'status-bound', 'begin']
        assert source._paramiko_mode is False
        assert outcome.kind == 'route'
        events.append('failure-presented')

    def begin():
        assert callable(getattr(tab, '_connection_failure_presenter', None))
        events.append('begin')
        assert state.module.start(tab)

    def new_terminal(host, **kwargs):
        assert host.id == state.destination.id
        assert kwargs['autostart'] is False
        assert kwargs['password_service'] is state.credentials
        tab._password_provider = kwargs['password_provider']
        pages.append(tab)
        events.append('page-added')
        return tab

    tab._begin_connect = begin
    state.controller.win.terminal_tabs = SimpleNamespace(new_terminal=Mock(side_effect=new_terminal))
    state.controller.bind_tab_status = Mock(side_effect=lambda *args: events.append('status-bound'))
    monkeypatch.setattr(connection_errors, 'present', present)
    resolved, provider = session_initialization.prepare(state.controller, state.host)
    assert provider.deferred_linked_start is True
    assert session_initialization.open_native(state.controller, resolved, None, provider) is tab
    assert events == ['page-added', 'status-bound', 'begin', 'failure-presented']
    state.prepare.assert_not_called()
    state.launch.assert_not_called()
    state.provider.assert_not_called()


def test_ordinary_native_open_keeps_constructor_autostart_and_never_restarts(attempt):
    from ophion.gtkui.controllers import session_initialization

    state = attempt
    tab = state.tab
    tab._begin_connect = Mock()
    provider = lambda: None
    profile = object()
    starts = []

    def new_terminal(host, **kwargs):
        assert host is state.host
        assert kwargs == {'autostart': True, 'profile': profile,
                          'password_provider': provider, 'password_service': state.credentials}
        starts.append('constructor-start')
        return tab

    state.controller.win.terminal_tabs = SimpleNamespace(new_terminal=Mock(side_effect=new_terminal))
    state.controller.bind_tab_status = Mock()
    assert session_initialization.open_native(state.controller, state.host, profile, provider) is tab
    assert starts == ['constructor-start']
    tab._begin_connect.assert_not_called()
    state.controller.bind_tab_status.assert_called_once_with(tab, state.host)
    assert callable(tab._connection_failure_presenter)


@pytest.mark.parametrize('target', ['jump', 'destination'])
def test_dangling_registry_binding_blocks_route_before_worker(attempt, target):
    state = attempt
    identity = getattr(state, target).id
    registry = SimpleNamespace(binding_for_host=Mock(
        side_effect=lambda host_id: 'missing-credential-id' if host_id == identity else None))
    state.credentials.credential_store = registry
    state.tab._password_provider = state.module.bind(state.controller, state.host, state.provider)
    assert state.module.start(state.tab)
    assert not state.tasks
    state.prepare.assert_not_called()
    state.launch.assert_not_called()
    state.provider.assert_not_called()
    state.tab._connection_failure_presenter.assert_called_once()
    assert 'missing-credential-id' not in repr(state.tab._connection_failure)


@pytest.mark.parametrize('target', ['jump', 'destination'])
@pytest.mark.parametrize('profile', [None, SimpleNamespace(env_vars={'SYNTHETIC': 'private-profile-value'})])
def test_missing_or_environment_default_profile_fails_before_worker(attempt, target, profile):
    state = attempt
    row = getattr(state, target)
    state.store.update_host(row.id, metadata={**row.metadata, 'default_session_profile_id': 'profile-id'})
    state.credentials.profile_for_host = Mock(return_value=profile)
    assert state.module.start(state.tab)
    assert not state.tasks
    state.launch.assert_not_called()
    state.provider.assert_not_called()
    state.credentials.profile_for_host.assert_called_once()
    assert state.credentials.profile_for_host.call_args.args[0].id == row.id
    assert 'private-profile-value' not in repr(state.tab._connection_failure)


def test_safe_default_profile_keeps_linked_launch_without_password_resolution(attempt):
    state = attempt
    row = state.jump
    state.store.update_host(row.id, metadata={'default_session_profile_id': 'profile-id'})
    state.credentials.profile_for_host = Mock(return_value=SimpleNamespace(env_vars={}))
    assert state.module.start(state.tab)
    complete(state)
    state.launch.assert_called_once_with(state.tab, state.lease.argv)
    state.provider.assert_not_called()


def test_preparation_receives_cancellation_bound_to_its_original_attempt(attempt):
    state = attempt
    assert state.module.start(state.tab)
    state.tasks[-1].fn()
    cancelled = state.prepare.call_args.kwargs['cancelled']
    assert callable(cancelled) and cancelled() is False
    state.module.connection_lifecycle.begin(state.tab)
    assert cancelled() is True
    assert state.module.start(state.tab)
    state.tasks[-1].fn()
    newer_cancelled = state.prepare.call_args.kwargs['cancelled']
    assert newer_cancelled() is False
    assert cancelled() is True
    state.module.release(state.tab)
    assert newer_cancelled() is True


def test_cancelled_preparation_error_never_presents_on_replacement(attempt):
    state = attempt
    assert state.module.start(state.tab)
    old = state.tasks[-1]
    state.module.connection_lifecycle.begin(state.tab)

    def prepare(_destination, _hops, *, cancelled):
        assert cancelled() is True
        raise state.module.LinkedSSHError('Linked-route preparation was cancelled.')

    state.prepare.side_effect = prepare
    with pytest.raises(state.module.LinkedSSHError, match='cancelled') as caught:
        old.fn()
    old.callbacks['on_error'](caught.value)
    state.tab._connection_failure_presenter.assert_not_called()
    state.launch.assert_not_called()
    state.provider.assert_not_called()


@pytest.mark.parametrize('error_type', [OSError, TimeoutError, RuntimeError])
def test_transient_preparation_failure_preserves_retry_and_sanitized_details(attempt, error_type):
    state = attempt
    assert state.module.start(state.tab)
    state.tasks[-1].fn()
    state.tasks[-1].callbacks['on_error'](error_type('synthetic-private-error'))
    failure = state.tab._connection_failure
    assert failure.retry_allowed is True
    assert failure.kind == 'route'
    assert failure.description == failure.details == 'Could not prepare the Inventory route.'
    assert 'synthetic-private-error' not in repr(failure)
    state.lease.close.assert_called_once_with()
    state.provider.assert_not_called()
    state.launch.assert_not_called()
    state.tab._connection_failure_presenter.assert_called_once_with(state.tab, failure)
    assert len(state.idles) == 1
    state.idles[0]()
    state.tab.emit.assert_called_once_with('session-closed', state.host.alias, False)


def test_inventory_change_failure_retains_existing_retry_policy(attempt):
    state = attempt
    assert state.module.start(state.tab)
    state.tasks[-1].callbacks['on_error'](state.module.RouteError('Inventory route changed.'))
    failure = state.tab._connection_failure
    assert failure.retry_allowed is True
    assert failure.description == failure.details == 'Inventory route changed.'
    state.provider.assert_not_called()
    state.launch.assert_not_called()


def test_deterministic_configuration_failure_keeps_attribution_without_retry(attempt):
    state = attempt
    reason = 'User SSH configuration, line 7: unsupported directive Match.'
    assert state.module.start(state.tab)
    state.tasks[-1].fn()
    state.tasks[-1].callbacks['on_error'](state.module.LinkedConfigError(reason))
    failure = state.tab._connection_failure
    assert failure.retry_allowed is False
    assert failure.description == failure.details == reason
    assert failure.guidance == 'Correct the reported SSH configuration, then reopen the Inventory host.'
    state.lease.close.assert_called_once_with()
    state.launch.assert_not_called()
    state.provider.assert_not_called()
    state.tab._connection_failure_presenter.assert_called_once_with(state.tab, failure)
    assert len(state.idles) == 1
    state.idles[0]()
    state.tab.emit.assert_called_once_with('session-closed', state.host.alias, False)


@pytest.mark.parametrize('reason', ['Could not validate linked-route SSH configuration.',
                                  'Linked-route preparation was cancelled.'])
def test_other_linked_ssh_failures_remain_retryable(attempt, reason):
    state = attempt
    assert state.module.start(state.tab)
    state.tasks[-1].callbacks['on_error'](state.module.LinkedSSHError(reason))
    failure = state.tab._connection_failure
    assert failure.retry_allowed is True
    assert failure.description == failure.details == reason
    assert failure.guidance == 'Review the destination and its linked jump hosts before retrying.'
    state.provider.assert_not_called()
    state.launch.assert_not_called()


def test_uncommitted_hop_edit_cannot_start_native_preparation(attempt):
    state = attempt
    with state.store.transaction():
        state.store.update_host(state.jump.id, hostname="pending.synthetic.invalid")
        assert state.module.start(state.tab)
        state.prepare.assert_not_called()
        assert state.tasks == []
        assert state.tab._connection_failure.kind == "route"


def test_external_commit_during_snapshot_cannot_mix_route_revisions(attempt, monkeypatch):
    from ophion.inventory.store import InventoryStore

    state = attempt
    writer = InventoryStore(state.store.path)
    original_get = state.store.get_host

    def read(host_id):
        row = original_get(host_id)
        if host_id == state.destination.id:
            writer.update_host(state.jump.id, hostname="changed.synthetic.invalid")
        return row

    try:
        monkeypatch.setattr(state.store, "get_host", read)
        assert state.module.start(state.tab)
        assert state.tasks == []
        assert state.tab._connection_failure.kind == "route"
    finally:
        writer.close()


def test_connect_with_stale_direct_row_reports_the_missing_link_before_network(attempt, monkeypatch):
    from dataclasses import replace

    from ophion.gtkui.controllers import connection_errors
    from ophion.gtkui.controllers.session_controller import SessionController

    state = attempt
    # The selected tree row predates adding the route. The Store then lost its
    # jump host. Dispatch must use the same current-row decision as preparation.
    selected = replace(state.host, options={'hostname': 'destination.invalid'}, metadata={})
    state.store.delete_hosts([state.jump.id])
    win = state.controller.win
    win._settings = SimpleNamespace(use_paramiko_vte=True)
    win._notify = Mock()
    state.credentials.profile_for_host = Mock(return_value=None)
    controller = SessionController(win)
    controller.bind_tab_status = Mock()
    presented = Mock()
    monkeypatch.setattr(connection_errors, 'present', presented)

    class Page:
        def connect(self, *_args):
            pass

        def _begin_connect(self):
            state.module.connection_lifecycle.begin(self)
            assert state.module.start(self)

    page = Page()
    vars(page).update(vars(state.tab))

    def new_terminal(host, **kwargs):
        page.host = page._host = host
        page._password_provider = kwargs['password_provider']
        return page

    win.terminal_tabs = SimpleNamespace(new_terminal=new_terminal)
    assert controller.open_ssh_host(selected) == selected.alias
    presented.assert_called_once_with(controller, page, page._connection_failure)
    assert page._connection_failure.kind == 'route'
    assert 'no longer available' in page._connection_failure.description
    assert controller.paramiko_connectors == {} and state.tasks == []
    state.provider.assert_not_called()
    state.launch.assert_not_called()


@pytest.mark.parametrize('options,native_jump', [
    ({}, False),
    ({'proxyjump': 'gateway.invalid'}, True),
    ({'proxycommand': '/synthetic/manual-proxy %h %p'}, False),
    ({'proxyjump': 'gateway.invalid', 'proxycommand': 'none'}, False),
])
@pytest.mark.parametrize('paramiko', [False, True])
def test_unlinked_interactive_host_retains_backend_preference(attempt, monkeypatch, options, native_jump, paramiko):
    from ophion.gtkui.controllers import session_initialization
    from ophion.gtkui.controllers.session_controller import SessionController

    state = attempt
    row = state.store.add_host(NewHost(state.jump.group_id, 'ordinary', hostname='ordinary.invalid', options=options))
    state.manager.refresh()
    host = next(host for group in state.manager.tree.values() for child in group.values()
                for host in child.hosts if host.id == row.id)
    state.credentials.resolve_host_credentials = Mock(return_value=(host, None))
    state.credentials.profile_for_host = Mock(return_value=None)
    win = state.controller.win
    win._settings = SimpleNamespace(use_paramiko_vte=paramiko)
    win._notify = Mock()
    controller = SessionController(win)
    connector = Mock(return_value=None)
    native = Mock(return_value=None)
    monkeypatch.setattr(controller, 'open_host_paramiko', connector)
    monkeypatch.setattr(session_initialization, 'open_native', native)
    assert controller.open_ssh_host(host) == host.alias
    assert connector.call_count == int(paramiko and not native_jump)
    assert native.call_count == int(not paramiko or native_jump)
    if native_jump:
        state.credentials.host_with_resolved_identity.assert_called_once_with(host)
        state.credentials.resolve_host_credentials.assert_not_called()
        state.provider.assert_not_called()
    else:
        state.credentials.resolve_host_credentials.assert_called_once_with(host)


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("prompts", [("target",), ("jump", "middle", "target")])
def test_inconsistent_prompt_count_cannot_install_a_saved_password_channel(attempt, monkeypatch, manual, prompts):
    state = attempt
    if manual:
        from ophion.inventory.route_validation import host_entry
        row = state.store.add_host(NewHost(state.jump.group_id, "manual", hostname="target.invalid",
                                           options={"proxyjump": "hop.invalid"}))
        state.tab.host = state.tab._host = host_entry(row)
        state.module.bind(state.controller, state.tab.host, state.provider)
        monkeypatch.setattr(state.module, "prepare_manual", state.prepare)
    state.bindings[state.tab.host.id] = SimpleNamespace(id="saved-target")
    state.bindings[state.jump.id] = SimpleNamespace(id="saved-hop")
    state.lease.proxy_commands = (("ssh",),)
    state.lease.password_prompts = prompts
    channel = Mock()
    monkeypatch.setattr(state.module, "PasswordRequests", channel)
    assert state.module.start(state.tab)
    complete(state)
    channel.assert_not_called()
    state.launch.assert_called_once_with(state.tab, state.lease.argv)
    state.provider.assert_not_called()
