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
