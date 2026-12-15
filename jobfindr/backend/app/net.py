"""Outbound fetching for untrusted URLs: SSRF protection, size limits, redirect re-validation and robots.txt."""
import ipaddress
import socket
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
import httpx
from .config import settings

class FetchError(Exception): ...
class BlockedURL(FetchError): ...

def _url_parts(url: str):
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as e:
        raise BlockedURL("URL is malformed or contains an invalid port.") from e
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise BlockedURL("Only credential-free http and https URLs are allowed.")
    if not 1 <= port <= 65535:
        raise BlockedURL("URL port is outside the valid range.")
    return parts, port

def _resolve_public_host(host: str, port: int) -> str:
    """Resolve once, reject unsafe answers, and return the exact address to connect to."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise FetchError(f"Could not resolve host {host}.") from e
    addresses: list[str] = []
    for info in infos:
        address = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        if settings.allow_private_fetch and settings.env != "production":
            addresses.append(str(address))
            continue
        if not address.is_global:
            raise BlockedURL("URL points to a non-public address.")
        addresses.append(str(address))
    if not addresses:
        raise FetchError(f"Host {host} has no usable address.")
    return addresses[0]

def assert_public_url(url: str) -> str:
    parts, port = _url_parts(url)
    _resolve_public_host(parts.hostname, port)
    return url

def safe_get(url: str, *, max_bytes: int | None = None, timeout: float = 15.0, accept: str = "*/*") -> tuple[bytes, str, str]:
    """GET with DNS pinning, manual redirect re-validation and a strict response cap."""
    max_bytes = max_bytes or settings.fetch_max_bytes
    headers = {"User-Agent": settings.fetch_user_agent, "Accept": accept}
    with httpx.Client(timeout=timeout, follow_redirects=False, headers=headers, trust_env=False) as client:
        for _ in range(4):
            parts, port = _url_parts(url)
            pinned_ip = _resolve_public_host(parts.hostname, port)
            # Connect to the already-vetted IP, while retaining the original Host and TLS SNI.
            host_for_url = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
            netloc = host_for_url + (f":{port}" if parts.port else "")
            pinned_url = parts._replace(netloc=netloc).geturl()
            request_headers = {"Host": parts.netloc}
            extensions = {"sni_hostname": parts.hostname.encode("idna").decode("ascii")}
            try:
                with client.stream("GET", pinned_url, headers=request_headers, extensions=extensions) as r:
                    if r.is_redirect and r.headers.get("location"):
                        url = urljoin(url, r.headers["location"])
                        continue
                    if r.status_code >= 400:
                        raise FetchError(f"HTTP {r.status_code} from {parts.hostname}")
                    buf = bytearray()
                    for chunk in r.iter_bytes():
                        buf.extend(chunk)
                        if len(buf) > max_bytes:
                            raise FetchError("Response too large.")
                    return bytes(buf), r.headers.get("content-type", ""), url
            except httpx.HTTPError as e:
                raise FetchError(f"Could not fetch {parts.hostname}: {e.__class__.__name__}") from e
    raise FetchError("Too many redirects.")

_robots: dict[str, tuple[float, RobotFileParser | None]] = {}

def robots_allowed(url: str) -> bool:
    """Respect robots.txt. 4xx on robots.txt means allowed; 5xx/unreachable means we stay out (conservative)."""
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    cached = _robots.get(origin)
    if cached and time.time() - cached[0] < 3600:
        rp = cached[1]
    else:
        rp = RobotFileParser()
        try:
            body, _, _ = safe_get(origin + "/robots.txt", max_bytes=200_000)
            rp.parse(body.decode("utf-8", "ignore").splitlines())
        except FetchError as e:
            if "HTTP 4" in str(e):
                rp = None
            else:
                _robots[origin] = (time.time(), RobotFileParser()); rp = None
                return False
        _robots[origin] = (time.time(), rp)
    return True if rp is None else rp.can_fetch(settings.fetch_user_agent, url)
