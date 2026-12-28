"""Requests to a site, and uploads that go on when the connection drops."""

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from ..errors import Problem

WAITS = 1, 2, 4, 8, 16, 30, 60, 60, 60  # seconds between tries


class Unavailable(Problem):
    """The site couldn't be reached or had an error of its own, so the same request may work later."""


class Refused(Problem):
    """The site answered that it won't do this. body is its whole answer."""

    def __init__(self, message, status, body):
        super().__init__(message)
        self.status, self.body = status, body


def ask(url, data=None, headers=None, method=None, timeout=600):
    """(status, answer, response headers) of one request."""
    where = url.split("?")[0]  # the rest can carry tokens, so it is never shown
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read().decode(), res.headers
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        if e.code >= 500:
            raise Unavailable(f"{where} answered {e.code}: {body[:800]}")
        return e.code, body, e.headers
    except (OSError, http.client.HTTPException) as e:
        raise Unavailable(f"{where}: the connection failed ({e})")


def finished(url, status, body):
    """The answer to a request that worked. Any other is a Problem."""
    if status // 100 == 2:
        return json.loads(body) if body else {}
    raise Refused(f"{url.split('?')[0]} answered {status}: {body[:800]}", status, body)


def call(url, params=None, data=None, headers=None, method=None):
    """(json answer, response headers) of a request that has to work."""
    if params:
        url += "?" + urllib.parse.urlencode(params)
    status, body, answered = ask(url, data, headers, method)
    return finished(url, status, body), answered


def send_json(url, body, headers=None):
    """As call(), with body sent as JSON."""
    return call(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json; charset=UTF-8", **(headers or {})},
    )


def form(fields):
    return urllib.parse.urlencode(fields).encode()


def tries(action):
    """What action() returns, tried again while the site is unavailable. Only for requests that are safe to repeat."""
    for pause in WAITS:
        try:
            return action()
        except Unavailable:
            time.sleep(pause)
    return action()


def wait_for(state, every=10, minutes=30):
    """The first answer of state() that isn't None, asked again and again while a site works on a video."""
    for _ in range(minutes * 60 // every):
        found = tries(state)
        if found is not None:
            return found
        time.sleep(every)
    raise Problem(f"the site was still working on the video after {minutes} minutes; nothing was published")


def parts(video, size):
    """(number from 1, first byte, bytes) for each part of a file."""
    with video.open("rb") as f:
        number, start = 1, 0
        while data := f.read(size):
            yield number, start, data
            number, start = number + 1, start + len(data)


def upload(video, push, progress, start=0):
    """Upload a file and return the site's answer, going on from where it stopped when the connection drops.
    push(rest of the file, its first byte, size) is one try. progress() is what the site says about the upload: its
    answer if it is finished, or else the number of bytes it has, or None if it can't say yet."""
    size, waits = video.stat().st_size, iter(WAITS)
    while True:
        try:
            with video.open("rb") as rest:
                rest.seek(start)
                return push(rest, start, size)
        except Unavailable as e:
            why = e
        has = None
        while has is None:
            pause = next(waits, None)
            if pause is None:
                raise Problem(f"the upload stopped at {start / size:.0%}. Run the same command again. {why}")
            time.sleep(pause)
            try:
                has = progress()
            except Unavailable as e:
                why = e
        if isinstance(has, dict):
            return has
        if has > start:
            waits = iter(WAITS)
        start = has
        print(f"The connection dropped. Going on from {start / size:.0%}", flush=True)
