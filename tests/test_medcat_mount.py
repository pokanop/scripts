import pytest


def test_binding_survives_reload_and_rejects_empty_mount(tool_loader, tmp_path, monkeypatch):
    tool = tool_loader('medcat')
    monkeypatch.setattr(tool, 'CONFIG_DIR', tmp_path)
    monkeypatch.setattr(tool, 'CONFIG_FILE', tmp_path / 'config.json')
    folder = tmp_path / 'movies'
    folder.mkdir()
    args = tool.build_parser().parse_args(['mount', 'bind', 'movies', str(folder)])
    tool.cmd_mount(args)
    dest = tool.load_config()['destinations']['movies']
    tool.cmd_mount(args)
    assert len(list(folder.iterdir())) == 1
    assert tool.destination_root_is_local(dest)
    folder.rename(tmp_path / 'disconnected')
    folder.mkdir()
    with pytest.raises(tool.sk.CliError, match='Reconnect'):
        tool.destination_root_is_local(dest)
    with pytest.raises(tool.sk.CliError, match='Reconnect'):
        tool.cmd_mount(args)
    assert not list(folder.iterdir())


@pytest.mark.parametrize('confirm', ['y', 'n'])
def test_terminal_setup(tool_loader, tmp_path, monkeypatch, confirm):
    tool = tool_loader('medcat')
    monkeypatch.setattr(tool, 'CONFIG_DIR', tmp_path)
    monkeypatch.setattr(tool, 'CONFIG_FILE', tmp_path / 'config.json')
    monkeypatch.setattr(tool, '_discover_storage', lambda: [('nfs', 'nas.local')])
    monkeypatch.setattr(tool.sk, 'run', lambda cmd, **kw: tool.sk.Result(0, '/media *', ''))
    (tmp_path / 'TV').mkdir()

    def connect(protocol, host, share):
        assert (protocol, host, share) == ('nfs', 'nas.local', '/media')
        return tmp_path

    monkeypatch.setattr(tool, '_connect_share', connect)
    answers = iter(['1', '1', '1', '', confirm])
    monkeypatch.setattr(tool.console, 'input', lambda prompt: next(answers))
    tool.cmd_mount(tool.build_parser().parse_args(['mount', 'setup']))
    if confirm == 'y':
        dest = tool.load_config()['destinations']['shows']
        assert dest['path'] == str(tmp_path / 'TV')
        assert tool.destination_root_is_local(dest)
    else:
        assert not tool.CONFIG_FILE.exists()
        assert not list((tmp_path / 'TV').iterdir())


def test_scan_filters_non_disk_shares(tool_loader, monkeypatch):
    tool = tool_loader('medcat')
    monkeypatch.setattr(tool.sys, 'platform', 'linux')
    listing = 'Disk|My Videos|\nIPC|IPC$|\nDisk|admin$|\nPrinter|Office|'
    monkeypatch.setattr(tool.sk, 'run', lambda cmd, **kw: tool.sk.Result(0, listing, ''))
    if tool.os.name != 'nt':
        assert tool._share_names('smb', 'nas.local') == ['My Videos']
