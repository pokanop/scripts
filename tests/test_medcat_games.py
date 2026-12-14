def test_game_catalog(tool_loader, tmp_path):
    medcat = tool_loader("medcat")
    rom = tmp_path / "Orbit (USA).GBA"
    rom.touch()
    for other in ("backup.zip", "disc.iso", "novel.pdf"):
        (tmp_path / other).touch()
    assert medcat.detect_media_type(str(rom)) == "games"
    assert medcat.find_media_files(str(tmp_path), "games") == [str(rom)]
    assert medcat._guess_media_type_from_url("https://example.org/Orbit.GBA?v=1") == "games"
    handler = medcat.get_handler("games")
    config = dict(medcat.DEFAULT_CONFIG["destinations"]["games"], path=str(tmp_path))
    assert handler.build_destination(handler.extract_metadata(str(rom)), config) == (
        tmp_path / "Game Boy Advance" / "Orbit (USA).gba"
    )
