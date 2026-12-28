"""Signing in."""

import threading
import time
import urllib.parse
import urllib.request

import pytest
from fakes import only_mine

from shotpost import files
from shotpost.errors import Problem
from shotpost.posting import accounts
from shotpost.posting.sites import linkedin, tiktok


@pytest.fixture
def browser(monkeypatch):
    """A browser that signs in at once and comes back with a code. Its list holds the addresses it was sent to."""
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    visited = []

    def visit(url):
        visited.append(asked := dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query)))
        back = f"{asked['redirect_uri']}?{urllib.parse.urlencode(dict(code='c0de', state=asked['state']))}"
        threading.Thread(target=lambda: urllib.request.urlopen(back).read()).start()

    monkeypatch.setattr(accounts.webbrowser, "open", visit)
    return visited


def test_a_browser_sign_in_ends_with_a_code(browser):
    code, redirect = accounts.browser_code("https://site.example/auth", dict(client_id="me"))
    assert code == "c0de" and redirect.startswith("http://127.0.0.1:")
    assert browser[0]["client_id"] == "me" and browser[0]["response_type"] == "code"


def test_a_port_in_use_is_named(browser):
    server = accounts.http.server.HTTPServer(("127.0.0.1", 0), None)
    with server, pytest.raises(Problem, match=f"port {server.server_port} on this computer is in use"):
        accounts.browser_code("https://site.example/auth", {}, server.server_port)


def test_tiktok_and_linkedin_get_the_address_registered_with_the_app(browser, monkeypatch, tmp_path):
    monkeypatch.setattr(files, "CONFIG", tmp_path)
    monkeypatch.setattr("builtins.input", lambda _: "id")
    for module in (tiktok, linkedin):
        monkeypatch.setattr(module.getpass, "getpass", lambda _: "secret")
    answer = dict(access_token="t", refresh_token="r", refresh_expires_in=86400, expires_in=86400, name="A Person")
    monkeypatch.setattr(tiktok, "call", lambda *_, **__: (answer, {}))
    monkeypatch.setattr(linkedin, "call", lambda *_, **__: (answer, {}))
    tiktok.TikTok().setup()
    linkedin.LinkedIn().setup()
    assert [visit["redirect_uri"] for visit in browser] == [
        "http://127.0.0.1:8765/callback/",
        "http://localhost:8765/callback",
    ]
    assert len(browser[0]["code_challenge"]) == 64  # hexadecimal, as TikTok wants it
    for name in ("tiktok", "linkedin"):
        assert accounts.load(name)["ends"] - time.time() == pytest.approx(86400, abs=60)
        assert only_mine(tmp_path / f"{name}.json")


def test_a_site_that_is_not_set_up_says_what_to_run(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "CONFIG", tmp_path)
    with pytest.raises(Problem, match="shotpost setup mastodon"):
        accounts.load("mastodon")


@pytest.mark.parametrize("size, sizes", [(3, [3]), (9_999_999, [9_999_999]), (25_000_000, [10_000_000, 15_000_000])])
def test_tiktok_chunks_leave_the_rest_to_the_last_one(size, sizes):
    assert [after - first for first, after in tiktok.chunks(size)] == sizes


def test_linkedin_shows_reserved_characters_as_they_are_and_keeps_hashtags():
    assert linkedin.escaped("#eggs (2) # a_b") == r"#eggs \(2\) \# a\_b"
