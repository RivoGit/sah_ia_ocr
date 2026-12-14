"""Lecture des liens envoyés à OCR Assistant, sans exposer le réseau interne (protection SSRF).

- http(s) sur les ports standard uniquement, jamais d'identifiants dans l'adresse ;
- l'adresse IP est vérifiée à la connexion, et c'est elle qui est utilisée : un nom de domaine ne peut pas
  pointer vers une IP publique au contrôle puis vers le réseau interne ensuite (DNS rebinding) ;
- chaque redirection est contrôlée de la même façon ; taille et durée totale limitées.
"""
import ipaddress
import re
import socket
import time
import zlib
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit

import httpcore

MAX_BYTES = 10 * 1024 * 1024
MAX_REDIRECTS = 5
TOTAL_SECONDS = 25.0
CONNECT_SECONDS = 8.0

URL_SAFE = "%/:=&?~+!$,;'@()*[]-._"  # les autres caractères (accents, espaces) sont encodés
URL_RE = re.compile(r"https?://[^\s<>\"'«»]+", re.I)
PRIVATE_LINK = "Lien privé ({0}) : partagez-le avec « Tous les utilisateurs disposant du lien », ou envoyez une capture"
REFUSED_LINK = "Ce site refuse la lecture automatique ({0}) : envoyez plutôt une capture"
PORTS = (None, 80, 443)


class LinkError(Exception):
    """Message affichable à l'utilisateur."""


@dataclass
class Fetched:
    url: str
    content: bytes
    content_type: str
    filename: str


def find_urls(text: str) -> list[str]:
    """Liens du message, sans doublon ni ponctuation finale."""
    out: list[str] = []
    for raw in URL_RE.findall(text or ""):
        url = raw.rstrip(".,;:!?")
        if url.endswith(")") and "(" not in url:
            url = url[:-1]
        if url not in out:
            out.append(url)
    return out


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or url)[:80]


# ---------------------------------------------------------------- connexion contrôlée

def is_public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if embedded is None and ip in ipaddress.ip_network("64:ff9b::/96"):  # NAT64
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if embedded is not None:
            return is_public_ip(str(embedded))
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def _resolve(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise LinkError(f"Lien introuvable : {host}") from exc
    ips = list(dict.fromkeys(str(i[4][0]) for i in infos))
    if not ips or not all(is_public_ip(ip) for ip in ips):
        raise LinkError(f"Lien refusé (adresse non publique) : {host}")
    return ips


class _DeadlineStream(httpcore.NetworkStream):
    """Flux réseau borné par une échéance globale (un serveur très lent ne bloque pas l'API)."""

    def __init__(self, inner: httpcore.NetworkStream, deadline: float) -> None:
        self._inner, self._deadline = inner, deadline

    def _left(self, timeout: float | None) -> float:
        left = self._deadline - time.monotonic()
        if left <= 0:
            raise httpcore.ReadTimeout("échéance dépassée")
        return min(left, timeout) if timeout else left

    def read(self, max_bytes, timeout=None):
        return self._inner.read(max_bytes, self._left(timeout))

    def write(self, buffer, timeout=None):
        return self._inner.write(buffer, self._left(timeout))

    def close(self):
        self._inner.close()

    def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        return _DeadlineStream(self._inner.start_tls(ssl_context, server_hostname, self._left(timeout)), self._deadline)

    def get_extra_info(self, info):
        return self._inner.get_extra_info(info)


class _PublicOnlyBackend(httpcore.SyncBackend):
    def __init__(self, deadline: float) -> None:
        super().__init__()
        self._deadline = deadline

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        last: Exception | None = None
        for ip in _resolve(host, port)[:3]:
            left = self._deadline - time.monotonic()
            if left <= 0:
                break
            try:  # connexion à l'IP vérifiée ; le certificat TLS reste contrôlé sur le nom de domaine
                stream = super().connect_tcp(ip, port, min(CONNECT_SECONDS, left), local_address, socket_options)
                return _DeadlineStream(stream, self._deadline)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                last = exc
        raise last or httpcore.ConnectTimeout("échéance dépassée")

    def connect_unix_socket(self, *args, **kwargs):
        raise LinkError("Lien refusé")


def _check_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise LinkError("Lien invalide") from exc
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.password:
        raise LinkError("Lien invalide")
    if port not in PORTS:
        raise LinkError(f"Lien refusé (adresse non publique) : {host}")
    return host


def _body(resp: httpcore.Response, encoding: str) -> bytes:
    inflate = zlib.decompressobj(wbits=47) if encoding in ("gzip", "x-gzip", "deflate") else None
    if encoding not in ("", "identity") and inflate is None:
        raise LinkError("Lien illisible (encodage non pris en charge)")
    out = bytearray()
    for chunk in resp.iter_stream():
        out += inflate.decompress(chunk, MAX_BYTES + 1 - len(out)) if inflate else chunk
        if len(out) > MAX_BYTES:
            raise LinkError(f"Fichier trop volumineux (> {MAX_BYTES // 1024 // 1024} Mo)")
    return bytes(out)


def fetch(url: str) -> Fetched:
    deadline = time.monotonic() + TOTAL_SECONDS
    url = export_url(url)
    original = host_of(url)
    with httpcore.ConnectionPool(network_backend=_PublicOnlyBackend(deadline), max_connections=2) as pool:
        for _ in range(MAX_REDIRECTS + 1):
            host = _check_url(url)
            if host.endswith("accounts.google.com") or host in ("login.microsoftonline.com", "login.live.com"):
                raise LinkError(PRIVATE_LINK.format(original))
            try:
                with pool.stream("GET", quote(url.split("#")[0], safe=URL_SAFE), headers={
                    "Host": urlsplit(url).netloc, "User-Agent": "Mozilla/5.0 (compatible; OCR-Assistant/1.0)",
                    "Accept": "*/*", "Accept-Encoding": "identity", "Accept-Language": "fr,en;q=0.8",
                }, extensions={"timeout": {"connect": CONNECT_SECONDS, "read": 15.0, "write": 10.0, "pool": 5.0}}) as resp:
                    h = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in resp.headers}
                    if resp.status in (301, 302, 303, 307, 308) and h.get("location"):
                        url = urljoin(url, h["location"])
                        continue
                    if resp.status in (401, 403):
                        google = original.endswith("google.com")
                        raise LinkError((PRIVATE_LINK if google else REFUSED_LINK).format(original))
                    if resp.status >= 400:
                        raise LinkError(f"Lien illisible ({original}, erreur {resp.status})")
                    content = _body(resp, h.get("content-encoding", "").strip().lower())
                    return Fetched(url, content, h.get("content-type", "").lower(), _filename(url, h))
            except LinkError:
                raise
            except (httpcore.TimeoutException, TimeoutError) as exc:
                raise LinkError(f"Lien trop lent à répondre : {original}") from exc
            except Exception as exc:  # réseau, TLS, protocole, adresse mal formée
                raise LinkError(f"Lien illisible : {original}") from exc
    raise LinkError(f"Trop de redirections : {original}")


def _filename(url: str, headers: dict[str, str]) -> str:
    cd = headers.get("content-disposition", "")
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I)
    if m:
        return unquote(m.group(1))[:120]
    m = re.search(r'filename="?([^";]+)"?', cd, re.I)
    if m:
        return m.group(1)[:120]
    return (unquote(urlsplit(url).path).rstrip("/").rsplit("/", 1)[-1] or host_of(url))[:120]


# ---------------------------------------------------------------- Google Drive

def export_url(url: str) -> str:
    """Liens Google Sheets / Docs / Drive : adresse du contenu lui-même plutôt que de la page d'édition."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host not in ("docs.google.com", "drive.google.com"):
        return url
    query = {**parse_qs(parts.query), **parse_qs(parts.fragment)}
    m = re.search(r"/(spreadsheets|document|presentation|file)/(?:u/\d+/)?d/([\w-]{10,})", parts.path)
    kind, doc_id = (m.group(1), m.group(2)) if m else ("file", (query.get("id") or [""])[0])
    if not re.fullmatch(r"[\w-]{10,}", doc_id or ""):
        return url
    if kind == "spreadsheets":
        gid = (query.get("gid") or [""])[0]
        return f"https://docs.google.com/spreadsheets/d/{doc_id}/export?format=csv" + (f"&gid={gid}" if gid.isdigit() else "")
    if kind == "document":
        return f"https://docs.google.com/document/d/{doc_id}/export?format=txt"
    if kind == "presentation":
        return f"https://docs.google.com/presentation/d/{doc_id}/export/pdf"
    return f"https://drive.google.com/uc?export=download&id={doc_id}"


# ---------------------------------------------------------------- page web → texte

class _TextParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "head"}
    BREAK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.title = ""
        self._skip: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag == "body":
            self._skip.clear()  # balise d'en-tête mal fermée
        elif tag in self.SKIP:
            self._skip.append(tag)
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag in self.BREAK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in self._skip:
            del self._skip[self._skip.index(tag):]
        elif tag in self.BREAK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.out.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    p = _TextParser()
    p.feed(html)
    p.close()
    lines = (re.sub(r"[ \t\r\f\v\xa0]+", " ", ln).strip(" |") for ln in "".join(p.out).splitlines())
    return p.title.strip()[:200], "\n".join(ln for ln in lines if ln)
