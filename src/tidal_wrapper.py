import logging
import requests
import tidalapi
import concurrent.futures
import unicodedata
from typing import Union
from src.tidalfy_common import Playlist, Track


class TidalWrapper:
    def __init__(self):
        self._session = tidalapi.Session()
        # is there a way to do some of this without logging into tidal?
        login, future = self._session.login_oauth()  # TODO: auto redirect/open new window
        self.login_url = login.verification_uri_complete
        self.login_future = future

    def get_playlist(self, url: str) -> Playlist:
        tidal_playlist_id = url.split('/')[-1]
        tidal_playlist = self._session.get_playlist_tracks(tidal_playlist_id)

        track_list = []
        for track in tidal_playlist:
            album = track.album.name
            artist = track.artist.name
            title = track.name
            new_track = Track(album, artist, title)
            new_track.tidal_id = track.id
            track_list.append(new_track)

        playlist_name = self._session.get_playlist(tidal_playlist_id).name
        common_playlist = Playlist(playlist_name, track_list, tidal_id=tidal_playlist_id)

        return common_playlist

    def create_playlist(self, playlist: Playlist) -> Playlist:
        playlist.tidal_id = self._create_playlist(playlist.name)
        playlist = self._get_tracks(playlist)
        self._add_tracks(playlist)
        return playlist

    def _get_tracks(self, playlist: Playlist) -> Playlist:
        """
        add spotify id's to tracks in Playlist obj
        :param playlist:
        :return:
        """
        updated_track_list = []
        for track in playlist.track_list:
            updated_track_list.append(self._search_for_track(track))
        playlist.track_list = updated_track_list
        return playlist

    def _search_for_track(self, track: Track) -> Union[Track, None]: #TODO: address multiple artists
        results = self._session.search(field="track", value=track.title).tracks
        track, match = self._check_results(results, track)

        return track

    def _add_tracks(self, playlist: Playlist) -> None:

        for track in playlist.track_list:
            if track.tidal_id:
                tidal_add_track_url = (
                        "https://listen.tidal.com/v1/playlists/"
                        + str(playlist.tidal_id)
                        + "/items"
                )
                print(f'Tidal Track_id:{track.tidal_id}')
                r = requests.post(
                    tidal_add_track_url,
                    headers={'authorization': self._session.token_type + ' ' + self._session.access_token,
                             'If-None-Match': '*'},
                    data={
                        'onArtifactNotFound': 'SKIP',
                        'onDupes': 'SKIP',
                        "trackIds": track.tidal_id}
                )
                r.raise_for_status()
                logging.getLogger(__name__).info("Added: %s - %s", track.artist, track.title)

    def _create_playlist(self, playlist_name):  # func courtesy spotify2tidal
        """Create a tidal playlist and return its ID.
        Parameters
        ----------
        playlist_name: str
            Name of the playlist to create
        """

        tidal_create_playlist_url = (
                "https://listen.tidal.com/v1/users/"
                + str(self._session.user.id)
                + "/playlists"
        )

        r = requests.post(
            tidal_create_playlist_url,
            data={"title": playlist_name, "description": ""},
            headers={'authorization': self._session.token_type + ' ' + self._session.access_token}
        )
        print(r.raise_for_status())

        logging.getLogger(__name__).debug(
            "Created playlist: %s", playlist_name
        )

        return r.json()["uuid"]

    def _check_results(self, results: list, track: Track) -> tuple:
        def normalize(value):
            return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

        title = normalize(track.title)
        artist = normalize(track.artist)
        album = normalize(track.album)
        best = None
        best_album_match = False
        for result in results:
            name = normalize(result.name)
            version = getattr(result, "version", None)
            titles = {name}
            if version:
                titles.update((
                    normalize(f"{result.name} ({version})"),
                    normalize(f"{result.name} - {version}"),
                ))
            credited_artists = [result.artist, *(getattr(result, "artists", None) or [])]
            if title not in titles or not any(
                normalize(credited.name) == artist for credited in credited_artists
            ):
                continue
            album_match = normalize(result.album.name) == album
            if best is None or (album_match and not best_album_match):
                best = result
                best_album_match = album_match
        if best is None:
            return track, False
        track.tidal_id = best.id
        return track, True
