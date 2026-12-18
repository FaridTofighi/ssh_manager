"""Pure OpenSSH lexing plus safe local ssh -G differential checks (no network)."""
from dataclasses import FrozenInstanceError
import os
import shutil
import subprocess

import pytest

from ophion.ssh_config_tokens import ConfigSyntaxError, parse_line


@pytest.mark.parametrize('source,tokens', [('User foo # secret', ('foo',)),
 ('User foo#bar', ('foo#bar',)),
 ('User "foo # bar" # comment', ('foo # bar',)),
 ("User 'foo # bar'", ('foo # bar',)),
 ('User pre"mid dle"post', ('premid dlepost',)),
 ('User foo\\ bar', ('foo bar',)),
 ('User foo\\#bar', ('foo\\#bar',)),
 ('User "foo\\ bar"', ('foo\\ bar',)),
 ("User 'a\\'b'", ("a'b",)),
 ('User a\\\\b', ('a\\b',)),
 ('User a\\\tb', ('a\\', 'b')),
 ('User foo\\ #bar', ('foo #bar',)),
 ('User "" #comment', ('',)),
 ('User foo\\ ', ('foo\\',)),
 ('User #"unclosed ignored comment', ()),
 ('User', ())])
def test_native_tokens_and_original_spelling(source, tokens):
    parsed = parse_line(source)
    assert parsed.keyword == 'user'
    assert parsed.tokens == tokens
    assert parsed.raw_arguments == (source[5:] if len(source) > 4 else '')
    with pytest.raises(FrozenInstanceError):
        parsed.keyword = 'changed'


@pytest.mark.parametrize('separator', [' ', '\t', '=', '= ', ' =', ' = ', '\t=\t'])
def test_equals_keyword_separator(separator):
    parsed = parse_line(' \tUsEr' + separator + '"synthetic user"')
    assert parsed.keyword == 'user'
    assert parsed.tokens == ('synthetic user',)
    assert parsed.raw_arguments == '"synthetic user"'


@pytest.mark.parametrize('line', ['', ' \t', '#comment', ' \t#comment "'])
def test_blank_and_full_comment(line):
    assert parse_line(line) is None


@pytest.mark.parametrize('line', ['User "unclosed', "User 'unclosed", 'User x\nHost *',
    'User x\rUser y', 'User x\x00y', 'User x\x1fy', 'User x\x7fy', 'User x\ud800y',
    '"User" x', '=User x', 'Us!er x', 'User ' + 'x' * (1024 * 1024), 'User ' + 'é' * (512 * 1024)])
def test_malformed_and_bounded_input_has_fixed_error(line):
    with pytest.raises(ConfigSyntaxError) as caught:
        parse_line(line)
    assert str(caught.value) == 'Invalid SSH configuration syntax.'
    assert isinstance(caught.value, ValueError)
    if line.startswith(('User "', "User '")):
        assert caught.value.keyword == 'user'


def native(tmp_path, line):
    executable = shutil.which('ssh')
    assert executable is not None, 'OpenSSH required for differential validation'
    config = tmp_path/'config'
    config.write_text('Host *\n ' + line + '\n')
    config.chmod(0o600)
    return subprocess.run([executable, '-G', '-F', str(config), 'synthetic.invalid'],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
                          env={**os.environ, 'LC_ALL': 'C'})


@pytest.mark.parametrize('arguments', [
    'foo #comment', 'foo#bar', '"foo # bar" #comment', "'foo # bar'",
    'pre"mid dle"post', 'foo\\ bar', 'foo\\#bar', '"foo\\ bar"',
    "'a\\'b'", 'a\\\\b', 'foo\\ #bar', 'foo\\ ',
    '"foo\\\"bar"', '"étiquette"', '=literal',
])
@pytest.mark.parametrize('separator', [' ', '= ', '\t=\t'])
def test_safe_user_differential_against_openssh(tmp_path, arguments, separator):
    line = 'User' + separator + arguments
    parsed = parse_line(line)
    result = native(tmp_path, line)
    assert result.returncode == 0, result.stderr
    value = next(item[5:] for item in result.stdout.splitlines() if item.startswith('user '))
    assert parsed.tokens == (value,)


@pytest.mark.parametrize('line', ['User "unterminated', "User 'unterminated"])
def test_native_also_rejects_unclosed_quotes(tmp_path, line):
    assert native(tmp_path, line).returncode != 0
    with pytest.raises(ConfigSyntaxError):
        parse_line(line)


@pytest.mark.parametrize('argument', ['none', 'none #comment', '"none"'])
def test_proxycommand_retains_native_raw_semantics_without_execution(tmp_path, argument):
    line = 'ProxyCommand ' + argument
    parsed = parse_line(line)
    result = native(tmp_path, line)
    assert result.returncode == 0
    values = [item for item in result.stdout.splitlines() if item.startswith('proxycommand ')]
    assert values == ([] if argument == 'none' else ['proxycommand ' + parsed.raw_arguments])


@pytest.mark.parametrize('argument,emitted', [('none', None), ('none #comment', 'none'), ('"none"', '"none"')])
def test_proxyjump_none_is_raw_not_decoded(tmp_path, argument, emitted):
    parsed = parse_line('ProxyJump ' + argument)
    assert parsed.tokens == ('none',)
    result = native(tmp_path, 'ProxyJump ' + argument)
    assert result.returncode == 0
    values = [item for item in result.stdout.splitlines() if item.startswith('proxyjump ')]
    assert values == ([] if emitted is None else ['proxyjump ' + emitted])


def test_existing_file_size_boundary_and_many_tokens():
    assert parse_line('#' + 'x' * (1024 * 1024 - 1)) is None
    result = parse_line('User ' + 'x ' * 4097)
    assert len(result.tokens) == 4097


def test_directive_repr_does_not_echo_private_values():
    parsed = parse_line('IdentityFile "synthetic-private-path" #synthetic-private-comment')
    assert parsed.tokens == ('synthetic-private-path',)
    assert parsed.raw_arguments == '"synthetic-private-path" #synthetic-private-comment'
    for rendered in (repr(parsed), str(parsed), repr([parsed])):
        assert 'synthetic-private-path' not in rendered
        assert 'synthetic-private-comment' not in rendered
