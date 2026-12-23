"""The one GitHub web request (T-S2-13): a GET with no redirects and no proxy. The caller checks the egress guard."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

_REPLY_MAX = 2_000_000

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a redirect could carry the token elsewhere
        return None


def fetch_json(url: str, headers: dict[str, str]) -> object:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=10) as reply:
            body = reply.read(_REPLY_MAX + 1)
    except urllib.error.URLError as error:
        raise OSError("GitHub did not answer") from error
    if len(body) > _REPLY_MAX:
        raise ValueError("reply too large")
    return json.loads(body)
