from pathlib import Path

import pytest


@pytest.fixture
def games(tool_loader, tmp_path, monkeypatch):
    m = tool_loader('medcat')
    library = tmp_path / 'library'
    library.mkdir()
    dest = dict(m.DEFAULT_CONFIG['destinations']['games'], path=str(library))
    monkeypatch.setattr(m, 'load_config', lambda: {'destinations': {'games': dest}})
    monkeypatch.setattr(m, '_needs_setup', lambda: False)
    return m


def test_game_catalog(games, tmp_path):
    names = ['Orbit (USA).GBA', 'backup.zip', 'disc.iso', 'setup.EXE', 'game.7z.001', 'game.r00']
    for name in names + ['novel.pdf']:
        (tmp_path / name).touch()
    assert games.detect_media_type(names[0]) == 'games'
    assert games._guess_media_type_from_url('https://example.org/Orbit.GBA?v=1') == 'games'
    for name in names[1:]:
        assert games.detect_media_type(name) == 'unknown'
    assert {Path(p).name for p in games.find_media_files(str(tmp_path), 'games')} == set(names)
    games.cmd_ingest(games.build_parser().parse_args(['ingest', '--yes', str(tmp_path)]))
    assert (tmp_path / 'library' / 'Game Boy Advance' / names[0]).exists()
    assert all((tmp_path / name).exists() for name in names[1:])


@pytest.mark.parametrize('name,platform', [('setup.msi', 'Windows'), ('Orbit.AppImage', 'Linux'),
                                          ('Orbit.dmg', 'macOS'), ('Orbit.apk', 'Android'),
                                          ('Orbit.cue', 'Other'), ('Orbit.nsp', 'Switch'),
                                          ('Orbit.tar.xz', 'Other'), ('Orbit.ipa', 'iOS')])
def test_game_packages(games, name, platform):
    assert games.file_matches_media_type(name, 'games')
    assert games.get_handler('games').extract_metadata(name)['Platform'] == platform


@pytest.mark.parametrize('name,expected', [
    ('PS2/Orbit.iso', 'PlayStation 2'), ('Orbit [PS5].pkg', 'PlayStation 5'),
    ('Orbit (Xbox One).zip', 'Xbox One'), ('Orbit [MAME].7z', 'Arcade'),
    ('Orbit.p8', 'PICO-8'), ('Orbit.a78', 'Atari 7800'), ('Orbit.d64', 'Commodore 64'),
    ('Orbit (USA).zip', 'Other'), ('Windowsill.zip', 'Other'),
    ('Orbit (3DS).zip', 'Nintendo 3DS'), ('Orbit [NDS].zip', 'Nintendo DS'),
    ('Orbit (Mega Drive).zip', 'Genesis'), ('Orbit [SFC].zip', 'SNES'),
    ('Orbit (Sega CD).cue', 'Sega CD'), ('Orbit (TurboGrafx-16).zip', 'PC Engine'),
    ('Orbit (GC).iso', 'GameCube'), ('Nintendo Switch/Orbit.zip', 'Switch'),
    ('Nintendo - Super Nintendo Entertainment System/Orbit.zip', 'SNES'),
    ('Sega - Mega Drive - Genesis/Orbit.zip', 'Genesis'),
    ('Sony - PlayStation 2/Orbit.iso', 'PlayStation 2'),
    ('Sony - PlayStation Portable/Orbit.iso', 'PSP'),
    ('Sony - PlayStation Vita/Orbit.zip', 'PS Vita'),
    ('NEC - PC Engine - TurboGrafx 16/Orbit.zip', 'PC Engine'),
])
def test_game_platform_hints(games, name, expected):
    assert games.game_platform(Path(name)) == expected


def test_custom_platform_from_url_search(games, monkeypatch, tmp_path):
    def download(result, dest):
        (Path(dest) / result.title).write_bytes(b'package')
        return True
    monkeypatch.setattr(games, '_download_direct_url', download)
    monkeypatch.setattr(games, '_probe_direct_url', lambda url: games.SearchResult(
        title='Orbit.new', source='direct', download_url=url))
    games.cmd_search(games.build_parser().parse_args([
        'search', '--platform', 'Custom System', 'https://example.org/Orbit.new']))
    assert (tmp_path / 'library' / 'Custom System' / 'Orbit.new').is_file()


def test_game_bundle_disconnected_mount(games, tmp_path):
    config = games.load_config()
    config['destinations']['games']['mount_marker'] = '.disconnected'
    root = tmp_path / 'Orbit'
    root.mkdir()
    (root / 'setup.exe').touch()
    with pytest.raises(games.sk.CliError, match='Reconnect'):
        games.ingest_game_bundle(root, config, yes=True)
    assert not list((tmp_path / 'library').iterdir())


def test_explicit_arbitrary_package_and_collision(games, tmp_path):
    source = tmp_path / 'Orbit'
    source.write_bytes(b'first')
    args = games.build_parser().parse_args(['ingest', '--dest', 'games', '--platform', 'DOS', '--yes', str(source)])
    games.cmd_ingest(args)
    target = tmp_path / 'library' / 'DOS' / 'Orbit'
    assert target.read_bytes() == b'first'
    source.write_bytes(b'second')
    games.cmd_ingest(args)
    assert source.read_bytes() == b'second' and target.read_bytes() == b'first'


def test_bundle_preserves_layout_and_source(games, tmp_path):
    root = tmp_path / 'Orbit'
    (root / 'data').mkdir(parents=True)
    names = ['setup.exe', 'data/track.bin', 'data/track.cue', 'data/readme.txt', 'manual.pdf', 'unknown']
    for name in names:
        (root / name).write_text(name)
    args = games.build_parser().parse_args(['ingest', '--bundle', '--dry-run', '--yes', str(root)])
    games.cmd_ingest(args)
    dest = tmp_path / 'library' / 'Windows' / 'Orbit'
    assert not dest.exists()
    args.dry_run = False
    games.cmd_ingest(args)
    for name in names:
        assert (root / name).read_text() == (dest / name).read_text() == name
    assert not games.ingest_game_bundle(root, games.load_config(), yes=True)


@pytest.mark.parametrize('release,expected', [
    ('Sony - PlayStation Portable/Orbit', 'PSP'),
    ('Downloads/Orbit [PS2]', 'PlayStation 2'),
])
def test_bundle_uses_release_hints(games, tmp_path, release, expected):
    root = tmp_path / release
    (root / 'Disc 1').mkdir(parents=True)
    (root / 'Disc 1' / 'track.iso').touch()
    assert games.ingest_game_bundle(root, games.load_config(), yes=True)
    assert (tmp_path / 'library' / expected / root.name / 'Disc 1' / 'track.iso').exists()


def test_bundle_retry_and_exit_status(games, tmp_path, monkeypatch):
    root = tmp_path / 'Orbit'
    root.mkdir()
    for name in 'abc':
        (root / name).write_text(name)
    target = tmp_path / 'library' / 'Other' / 'Orbit'
    copy = games.copy_to_destination

    def fail_second(source, dest, *args):
        assert not target.exists()
        if source.name == 'b':
            raise OSError('disk full')
        copy(source, dest, *args)

    monkeypatch.setattr(games.sys, 'argv', ['medcat', 'ingest', '--bundle', '--yes', str(root)])
    monkeypatch.setattr(games, 'copy_to_destination', fail_second)
    assert games.main() == 1
    assert not list(target.parent.iterdir())
    monkeypatch.setattr(games, 'copy_to_destination', copy)
    assert games.main() == 0
    assert sorted(p.name for p in target.iterdir()) == list('abc')
    assert games.main() == 1  # collision


def test_bundle_skip_status(games, tmp_path, monkeypatch):
    root = tmp_path / 'Orbit'
    args = games.build_parser().parse_args(['ingest', '--bundle', str(root)])
    assert games.cmd_ingest(args) == 1
    root.mkdir()
    (root / 'track.bin').touch()
    monkeypatch.setattr(games, '_prompt_yes_no', lambda *a, **kw: False)
    assert games.cmd_ingest(args) == 0
    args.dry_run = True
    assert games.cmd_ingest(args) == 0
    assert not list((tmp_path / 'library').iterdir())


def test_archive_originals_are_one_release(games, tmp_path, monkeypatch):
    def download(result, dest):
        (Path(dest) / result.title).write_text(result.download_url)
        return True
    monkeypatch.setattr(games, '_download_direct_url', download)
    files = [{'name': 'setup.exe'}, {'name': 'Disk 1/data.bin'}, {'source': 'metadata', 'name': 'meta.xml'}]
    result = games.SearchResult(title='Orbit', identifier='orbit', source='archive', raw={'files': files})
    games.download_game(result, games.load_config())
    dest = tmp_path / 'library' / 'Windows' / 'Orbit'
    assert (dest / 'Disk 1/data.bin').read_text().endswith('/Disk%201/data.bin')
    assert (dest / 'setup.exe').exists() and not (dest / 'meta.xml').exists()
    result.raw = {'files': [{'name': '../outside'}]}
    assert not games._archive_download(result, str(tmp_path / 'library'))
    assert not (tmp_path / 'outside').exists()


def test_game_grab_and_client_handoff(games, tmp_path, monkeypatch):
    url = 'https://archive.org/download/orbit/Orbit.zip'
    assert games._classify_url(url) == 'direct'
    result = games.SearchResult(title='Orbit.zip', source='direct', download_url=url)
    monkeypatch.setattr(games, '_probe_direct_url', lambda url: result)
    def download(result, dest):
        (Path(dest) / result.title).write_bytes(b'archive')
        return True
    monkeypatch.setattr(games, '_download_direct_url', download)
    for link in [url, 'https://example.org/orbit.torrent', 'magnet:?xt=urn:btih:abc']:
        monkeypatch.setattr(games, '_send_magnet_to_client', lambda *args: True)
        monkeypatch.setattr(games, '_download_torrent_file', lambda *args: True)
        games.cmd_grab(games.build_parser().parse_args(['grab', '--type', 'games', link]))
    assert (tmp_path / 'library' / 'Other' / 'Orbit.zip').read_bytes() == b'archive'
    assert {1000, 4050, 4060} <= set(games.PROWLARR_CATEGORIES['games'])
