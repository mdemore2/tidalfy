"""Offline regression tests for Spotify-to-Tidal track selection."""
from types import SimpleNamespace

import pytest

from src.tidalfy_common import Track
from src.tidal_wrapper import TidalWrapper


def candidate(id, title, artist, album, *, artists=None, version=None):
    return SimpleNamespace(
        id=id,
        name=title,
        artist=SimpleNamespace(name=artist),
        artists=[SimpleNamespace(name=name) for name in (artists or [artist])],
        album=SimpleNamespace(name=album),
        version=version,
    )


def test_search_rejects_wrong_artist_even_with_matching_title_and_album():
    requested = Track("Shared Album", "Right Artist", "Shared Song")
    results = [
        candidate(11, "Shared Song", "Wrong Artist", "Shared Album"),
        candidate(22, "Shared Song", "Right Artist", "Other Edition"),
    ]
    queries = []
    wrapper = TidalWrapper.__new__(TidalWrapper)  # No OAuth or network.
    wrapper._session = SimpleNamespace(search=lambda **kwargs: (
        queries.append(kwargs) or SimpleNamespace(tracks=results)
    ))

    found = wrapper._search_for_track(requested)

    assert found is requested
    assert found.tidal_id == 22
    assert queries == [{"field": "track", "value": "Shared Song"}]


@pytest.mark.parametrize("reverse", [False, True])
def test_album_breaks_ties_only_after_title_and_artist_match(reverse):
    requested = Track("Studio Album", "Right Artist", "Shared Song")
    alternate = candidate(21, "Shared Song", "Right Artist", "Live Edition")
    studio = candidate(22, "Shared Song", "Right Artist", "Studio Album")
    wrong_artist = candidate(11, "Shared Song", "Wrong Artist", "Studio Album")
    results = [studio, alternate] if reverse else [alternate, studio]
    results.insert(0, wrong_artist)

    found, matched = TidalWrapper.__new__(TidalWrapper)._check_results(results, requested)

    assert matched is True
    assert found.tidal_id == 22


def test_normalized_title_artist_and_album_match():
    requested = Track("  CAFÉ   STUDIO ", "  THE   ARTIST ", "  MY   SONG  ")
    results = [candidate(31, "my song", "The Artist", "Café Studio")]

    found, matched = TidalWrapper.__new__(TidalWrapper)._check_results(results, requested)

    assert matched is True
    assert found.tidal_id == 31


@pytest.mark.parametrize("results", [
    [],
    [candidate(41, "Other Song", "Right Artist", "Studio Album")],
    [candidate(42, "Shared Song", "Wrong Artist", "Studio Album")],
    [candidate(43, "Other Song", "Wrong Artist", "Studio Album")],
])
def test_no_match_leaves_tidal_id_unset(results):
    requested = Track("Studio Album", "Right Artist", "Shared Song")

    found, matched = TidalWrapper.__new__(TidalWrapper)._check_results(results, requested)

    assert found is requested
    assert matched is False
    assert found.tidal_id is None


def test_matching_title_and_artist_accepts_different_album():
    requested = Track("Studio Album", "Right Artist", "Shared Song")

    found, matched = TidalWrapper.__new__(TidalWrapper)._check_results(
        [candidate(51, "Shared Song", "Right Artist", "Compilation")], requested
    )

    assert matched is True
    assert found.tidal_id == 51


def test_credited_artist_can_match_when_primary_artist_differs():
    requested = Track("Studio Album", "Featured Artist", "Shared Song")
    results = [candidate(61, "Shared Song", "Lead Artist", "Studio Album",
                         artists=["Lead Artist", "Featured Artist"])]

    found, matched = TidalWrapper.__new__(TidalWrapper)._check_results(results, requested)

    assert matched is True
    assert found.tidal_id == 61


@pytest.mark.parametrize("title,version", [
    ("Shared Song (Live)", "Live"),
    ("Shared Song - Live", "Live"),
])
def test_versioned_spotify_title_matches_tidal_name_and_version(title, version):
    requested = Track("Live Album", "Right Artist", title)
    results = [candidate(71, "Shared Song", "Right Artist", "Live Album", version=version)]

    found, matched = TidalWrapper.__new__(TidalWrapper)._check_results(results, requested)

    assert matched is True
    assert found.tidal_id == 71


def test_different_version_is_not_accepted_as_same_song():
    requested = Track("Live Album", "Right Artist", "Shared Song (Acoustic)")
    results = [candidate(72, "Shared Song", "Right Artist", "Live Album", version="Live")]

    found, matched = TidalWrapper.__new__(TidalWrapper)._check_results(results, requested)

    assert matched is False
    assert found.tidal_id is None
