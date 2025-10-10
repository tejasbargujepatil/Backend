# subdomain_finder.py
# Uses crt.sh + small brute-force list + DNS resolution to confirm.

import requests
import tldextract
import dns.resolver
from urllib.parse import urlparse
import re

CRT_SH_URL = "https://crt.sh/?q=%25.{domain}&output=json"
DEFAULT_WORDS = [
    "www","api","dev","test","staging","mail","admin","portal","beta","secure",
    "static","cdn","assets","login","oauth","crm","support","shop","billing"
]


def normalize_domain(inp: str) -> str:
    if inp.startswith('http://') or inp.startswith('https://'):
        inp = urlparse(inp).netloc
    inp = re.sub(r":\d+$", "", inp)
    ext = tldextract.extract(inp)
    if ext.domain and ext.suffix:
        return f"{ext.domain}.{ext.suffix}"
    return inp


def query_crtsh(domain: str):
    url = CRT_SH_URL.format(domain=domain)
    try:
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        subs = set()
        for e in data:
            name = e.get('name_value')
            if not name:
                continue
            for n in name.split('\n'):
                n = n.strip().lstrip('*.')
                if n.endswith(domain):
                    subs.add(n.lower())
        return sorted(subs)
    except Exception:
        return []


def resolve(hostname: str, resolver=None):
    resolver = resolver or dns.resolver.Resolver()
    resolver.timeout = 3
    resolver.lifetime = 3
    records = []
    try:
        answers = resolver.resolve(hostname, 'A')
        records += [str(x) for x in answers]
    except Exception:
        pass
    try:
        answers = resolver.resolve(hostname, 'AAAA')
        records += [str(x) for x in answers]
    except Exception:
        pass
    return records


def bruteforce(domain: str, words=None):
    words = words or DEFAULT_WORDS
    found = set()
    for w in words:
        candidate = f"{w}.{domain}"
        if resolve(candidate):
            found.add(candidate)
    return sorted(found)