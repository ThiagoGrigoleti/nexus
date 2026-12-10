import json
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class RemoteError(OSError):
    pass


class RateLimited(RemoteError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, body=None, headers=None, timeout=12, method=None, response_limit=2_000_000):
    try:
        with build_opener(NoRedirect()).open(Request(url, body, headers or {}, method=method), timeout=timeout) as response:
            data = response.read(response_limit + 1)
            if len(data) > response_limit:
                raise RemoteError("Remote response exceeds configured limit")
            return data, response.headers
    except HTTPError as error:
        if error.code == 429:
            raise RateLimited("Provider rate limited the request") from None
        raise RemoteError("Remote request failed") from None
    except (URLError, TimeoutError, ValueError):
        raise RemoteError("Remote request failed") from None


def request_json(url, data=None, headers=None, timeout=12):
    body = json.dumps(data).encode() if data is not None else None
    raw, _ = request(url, body, {"Content-Type": "application/json", **(headers or {})}, timeout)
    return json.loads(raw)

