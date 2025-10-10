# endpoint_crawler.py
# Lightweight crawler that fetches pages (no JS rendering). Returns unique endpoints.

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, parse_qs
import tldextract
import re
import time  # for optional small sleep if needed
import json

REQUEST_HEADERS = {
    "User-Agent": "Vite-Scanner/1.0 (+https://example.com)"
}

LOG_ENDPOINT = "http://127.0.0.1:8000/api/logs"
LOG_TIMEOUT = 2.0  # don't block crawler for long if log endpoint is slow


def normalize_base(domain_or_url: str) -> str:
    if domain_or_url.startswith("http://") or domain_or_url.startswith("https://"):
        return domain_or_url.rstrip("/")
    return "https://" + domain_or_url.rstrip("/")


def same_domain(seed: str, url: str) -> bool:
    try:
        sd = tldextract.extract(seed)
        ud = tldextract.extract(url)
        return sd.domain == ud.domain and sd.suffix == ud.suffix
    except Exception:
        return False


def post_log(payload: dict):
    """
    Try to POST a log to backend /api/logs. Non-fatal if it fails.
    Keeps timeouts small so the crawler remains responsive.
    """
    try:
        # Include module name and timestamp if not provided
        payload.setdefault("module", "Crawler")
        requests.post(LOG_ENDPOINT, json=payload, timeout=LOG_TIMEOUT)
    except Exception:
        # swallow errors — do not interrupt crawling
        pass


def crawl_endpoints(seed_url: str, max_pages: int = 200, max_depth: int = 2, timeout: float = 6.0, progress_callback=None):
    seed_url = normalize_base(seed_url)
    visited = set()
    endpoints = []
    to_visit = [(seed_url, 0)]

    # Log crawl start
    post_log({
        "module": "Crawler",
        "status": "success",
        "endpoint": seed_url,
        "payload": None,
        "message": "Crawl started",
    })

    while to_visit and len(visited) < max_pages:
        url, depth = to_visit.pop(0)
        if url in visited or depth > max_depth:
            continue
        visited.add(url)

        try:
            resp = requests.get(url, headers=REQUEST_HEADERS, timeout=timeout, allow_redirects=True)
            html = resp.text
            status = resp.status_code
        except Exception as exc:
            status = 0
            html = ""
            # log fetch error
            post_log({
                "module": "Crawler",
                "status": "error",
                "endpoint": url,
                "payload": None,
                "message": f"Fetch error: {str(exc)}",
            })

        # Extract query parameters
        parsed = urlparse(url)
        query_params = list(parse_qs(parsed.query).keys())

        # Count form inputs
        try:
            soup = BeautifulSoup(html, 'html.parser')
            forms = soup.find_all('form')
            form_count = len(forms)
            form_params = []
            for f in forms:
                form_params.extend([i.get('name') for i in f.find_all('input') if i.get('name')])
        except Exception:
            form_count = 0
            form_params = []

        # Aggregate params
        params = list(set(query_params + form_params))

        # Add endpoint object
        endpoint_obj = {
            "url": url,
            "method": "GET",  # default
            "params": params,
            "forms": form_count,
            "status": status,
        }

        endpoints.append(endpoint_obj)

        # Post a lightweight log for this discovered endpoint
        post_log({
            "module": "Crawler",
            "status": "success",
            "endpoint": url,
            "payload": json.dumps(params) if params else None,
            "message": f"Discovered endpoint (forms={form_count})",
        })

        # Call progress callback
        if progress_callback:
            try:
                progress_callback(endpoints)
            except Exception:
                pass

        # --- Follow links ---
        try:
            soup = BeautifulSoup(html, 'html.parser')
            for a in soup.find_all('a', href=True):
                href = a['href'].strip()
                full = urljoin(url, href)
                if same_domain(seed_url, full) and full not in visited:
                    to_visit.append((full, depth + 1))
        except Exception:
            pass

    # Crawl finished — final log
    post_log({
        "module": "Crawler",
        "status": "success",
        "endpoint": seed_url,
        "payload": None,
        "message": f"Crawl finished: discovered {len(endpoints)} endpoints",
    })

    return endpoints


# def crawl_endpoints(seed_url: str, max_pages: int = 200, max_depth: int = 2, timeout: float = 6.0, progress_callback=None):
#     """
#     Crawl seed_url and return sorted list of endpoints.
#     If progress_callback is provided, call it with a list of endpoints every time a new endpoint is discovered.
#     """
#     seed_url = normalize_base(seed_url)
#     visited = set()
#     endpoints = set()
#     to_visit = [(seed_url, 0)]

#     while to_visit and len(visited) < max_pages:
#         url, depth = to_visit.pop(0)
#         if url in visited or depth > max_depth:
#             continue
#         visited.add(url)
#         try:
#             resp = requests.get(url, headers=REQUEST_HEADERS, timeout=timeout, allow_redirects=True)
#             html = resp.text
#         except Exception:
#             continue

#         # --- New endpoint discovered ---
#         if url not in endpoints:
#             endpoints.add(url)
#             if progress_callback:
#                 try:
#                     progress_callback(sorted(endpoints))
#                 except Exception:
#                     pass

#         try:
#             soup = BeautifulSoup(html, 'html.parser')
#         except Exception:
#             continue

#         # --- Links ---
#         for a in soup.find_all('a', href=True):
#             href = a['href'].strip()
#             full = urljoin(url, href)
#             parsed = urlparse(full)
#             if parsed.scheme not in ('http', 'https'):
#                 continue
#             if same_domain(seed_url, full):
#                 if full not in endpoints:
#                     endpoints.add(full)
#                     if progress_callback:
#                         try:
#                             progress_callback(sorted(endpoints))
#                         except Exception:
#                             pass
#                 if full not in visited and depth + 1 <= max_depth:
#                     to_visit.append((full, depth + 1))

#         # --- Form actions ---
#         for form in soup.find_all('form'):
#             action = form.get('action') or ''
#             full = urljoin(url, action)
#             if same_domain(seed_url, full) and full not in endpoints:
#                 endpoints.add(full)
#                 if progress_callback:
#                     try:
#                         progress_callback(sorted(endpoints))
#                     except Exception:
#                         pass

#         # --- Script API-like URLs ---
#         for script in soup.find_all('script'):
#             if script.string:
#                 for m in re.findall(r"(https?://[\w\-._~:/?#[\]@!$&'()*+,;=%]+)", script.string):
#                     if same_domain(seed_url, m) and m not in endpoints:
#                         endpoints.add(m)
#                         if progress_callback:
#                             try:
#                                 progress_callback(sorted(endpoints))
#                             except Exception:
#                                 pass

#         # Optional small sleep to avoid flooding (can remove)
#         time.sleep(0.01)

#     return sorted(endpoints)

















# # endpoint_crawler.py
# # Lightweight crawler that fetches pages (no JS rendering). Returns unique endpoints.

# import requests
# from bs4 import BeautifulSoup
# from urllib.parse import urljoin, urlparse
# import tldextract
# import re

# REQUEST_HEADERS = {
#     "User-Agent": "Vite-Scanner/1.0 (+https://example.com)"
# }


# def normalize_base(domain_or_url: str) -> str:
#     if domain_or_url.startswith("http://") or domain_or_url.startswith("https://"):
#         return domain_or_url.rstrip("/")
#     return "https://" + domain_or_url.rstrip("/")


# def same_domain(seed: str, url: str) -> bool:
#     try:
#         sd = tldextract.extract(seed)
#         ud = tldextract.extract(url)
#         return sd.domain == ud.domain and sd.suffix == ud.suffix
#     except Exception:
#         return False


# def crawl_endpoints(seed_url: str, max_pages: int = 200, max_depth: int = 2, timeout: float = 6.0):
#     seed_url = normalize_base(seed_url)
#     visited = set()
#     endpoints = set()
#     to_visit = [(seed_url, 0)]

#     while to_visit and len(visited) < max_pages:
#         url, depth = to_visit.pop(0)
#         if url in visited or depth > max_depth:
#             continue
#         visited.add(url)
#         try:
#             resp = requests.get(url, headers=REQUEST_HEADERS, timeout=timeout, allow_redirects=True)
#             html = resp.text
#         except Exception:
#             continue

#         endpoints.add(url)

#         try:
#             soup = BeautifulSoup(html, 'html.parser')
#         except Exception:
#             continue

#         # links
#         for a in soup.find_all('a', href=True):
#             href = a['href'].strip()
#             full = urljoin(url, href)
#             parsed = urlparse(full)
#             if parsed.scheme not in ('http', 'https'):
#                 continue
#             if same_domain(seed_url, full):
#                 endpoints.add(full)
#                 if full not in visited and depth + 1 <= max_depth:
#                     to_visit.append((full, depth + 1))

#         # form actions
#         for form in soup.find_all('form'):
#             action = form.get('action') or ''
#             full = urljoin(url, action)
#             if same_domain(seed_url, full):
#                 endpoints.add(full)

#         # simple heuristics to detect api-like urls inside scripts
#         for script in soup.find_all('script'):
#             if script.string:
#                 for m in re.findall(r"(https?://[\w\-._~:/?#[\]@!$&'()*+,;=%]+)", script.string):
#                     if same_domain(seed_url, m):
#                         endpoints.add(m)

#     return sorted(endpoints)