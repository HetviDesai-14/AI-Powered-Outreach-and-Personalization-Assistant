"""Fetch one public HTTPS job page, or accept a pasted description."""
import http.client
import ipaddress
import json
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

LIMIT = 2_000_000
ROBOTS_LIMIT = 500_000
AGENT_NAME = 'ContextMail'
USER_AGENT = AGENT_NAME + '/1.0'


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.blocks = [], []
        self.skip = 0
        self.ld = None

    def handle_starttag(self, name, attrs):
        if name == 'script' and 'ld+json' in (dict(attrs).get('type') or '').lower():
            self.ld = []
        if name in ('script','style','nav','footer','noscript','svg'):
            self.skip += 1
        if name in ('br','li','p','section','div','h1','h2','h3'):
            self.text.append('\n')

    def handle_data(self, text):
        if self.ld is not None:
            self.ld.append(text)
        if not self.skip:
            self.text.append(text)

    def handle_endtag(self, name):
        if name == 'script' and self.ld is not None:
            self.blocks.append(''.join(self.ld))
            self.ld = None
        if name in ('script','style','nav','footer','noscript','svg'):
            self.skip = max(0, self.skip-1)


def plain(parts):
    lines = (' '.join(x.split()) for x in ''.join(parts).splitlines())
    return '\n'.join(x for x in lines if x)


def parse_page(html):
    page = Page()
    page.feed(html)
    for block in page.blocks:
        try:
            obj = json.loads(block)
        except ValueError:
            continue
        nodes = obj if isinstance(obj, list) else [obj]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if isinstance(node.get('@graph'), list):
                nodes.extend(node['@graph'])
            if 'JobPosting' not in str(node.get('@type')) or not node.get('description'):
                continue
            org = node.get('hiringOrganization', {})
            name = org.get('name','') if isinstance(org,dict) else ''
            details = Page()
            details.feed(str(node['description']))
            return f"{name}\n{node.get('title','')}\n{plain(details.text)}".strip()
    return plain(page.text)


def public_target(url):
    u = urlsplit(url)
    if (u.scheme != 'https' or not u.hostname or u.username is not None
            or u.port not in (443,None) or '\\' in url or len(url)>2500):
        raise ValueError('Enter a public HTTPS job URL.')
    addresses = socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)
    for entry in addresses:
        ip = ipaddress.ip_address(entry[4][0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError('Only public job pages are supported.')
    return u, addresses[0][4][0]


def _get(url, accept, limit):
    """GET one public HTTPS URL, following up to five redirects.

    Every hop is re-validated as public, the validated address is pinned, and TLS is
    still checked against the original host name.
    Returns (status, content_type, charset, body). The body is read up to limit+1 bytes.
    """
    for _ in range(5):
        u, ip = public_target(url)
        conn = http.client.HTTPSConnection(u.hostname,timeout=12)
        try:
            # Pin the validated address and still check TLS against the original host.
            with socket.create_connection((ip,443),timeout=12) as sock:
                conn.sock = ssl.create_default_context().wrap_socket(sock,server_hostname=u.hostname)
                path = (u.path or '/') + ('?'+u.query if u.query else '')
                conn.request('GET',path,headers={'User-Agent':USER_AGENT,'Accept':accept})
                response = conn.getresponse()
                if response.status in (301,302,303,307,308):
                    url = urljoin(url,response.getheader('Location',''))
                    continue
                body = response.read(limit+1)
                return (response.status, response.getheader('Content-Type',''),
                        response.headers.get_content_charset() or 'utf-8', body)
        finally:
            conn.close()
    raise ValueError('Too many redirects. Paste the posting instead.')


def robots_allows(url):
    """Honor the site's robots.txt for the entered URL (RFC 9309 behavior).

    No robots.txt (4xx) means allowed. A server error or network failure means not allowed.
    """
    u, _ = public_target(url)
    try:
        status, _type, charset, body = _get(f'https://{u.hostname}/robots.txt','text/plain',ROBOTS_LIMIT)
    except (OSError, http.client.HTTPException):
        return False
    if 400 <= status < 500:
        return True
    if status != 200 or len(body) > ROBOTS_LIMIT:
        return False
    rules = RobotFileParser()
    rules.parse(body.decode(charset,'replace').splitlines())
    return rules.can_fetch(AGENT_NAME,url)


def fetch(url):
    if not robots_allows(url):
        raise ValueError("This site's robots.txt does not allow automated access. Paste the posting instead.")
    status, kind, charset, body = _get(url,'text/html',LIMIT)
    if status != 200 or 'html' not in kind:
        raise ValueError(f'Job page unavailable (HTTP {status}). Paste the posting instead.')
    if len(body) > LIMIT:
        raise ValueError('Page too large. Paste the job description.')
    text = parse_page(body.decode(charset,'replace'))
    if len(text) < 100:
        raise ValueError('No readable job description. Paste the text instead.')
    return text[:24000]


def chunks(text, size=900, overlap=120):
    if not 0 <= overlap < size:
        raise ValueError('Invalid overlap.')
    text = text.strip()
    start = 0
    while start < len(text):
        end = min(start+size,len(text))
        if end<len(text):
            cut = text.rfind(' ',start+size//2,end)
            if cut>start+overlap:
                end = cut
        part = text[start:end].strip()
        if part:
            yield part
        if end==len(text):
            break
        start = end-overlap
