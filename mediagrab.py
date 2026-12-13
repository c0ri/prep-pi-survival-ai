#!/usr/bin/env python3
"""
mediagrab.py
Purpose: Search for and download publicly available survival documents (e.g., first aid, maps, radio ops).
         Honors robots.txt and prioritizes public domain sources. User is responsible for legal use.
Install:
    pip install requests beautifulsoup4 python-dotenv tldextract googlesearch-python
    # Optional (better search): pip install google-search-results
Usage:
    export SERPAPI_KEY="your_key_here"  # Optional for better search
    python mediagrab.py --queries "first aid manual" "ham radio shortwave guide" \
        --domains "archive.org,who.int,redcross.org" --max-results 50 --output-dir downloads
Notes:
    - Downloads to specified output directory (default: downloads/).
    - Saves metadata to <output-dir>/metadata.jsonl.
    - Supports .pdf, .epub, .txt, .jpg, .jpeg, .png for compatibility with local_rag.py.
    - Skips .zip, .mp3, .ogg (unsupported by local_rag.py).
    - Obeys robots.txt and rate-limits requests (1s delay).
"""
import os
import sys
import time
import json
import hashlib
import argparse
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
import tldextract
import urllib.robotparser as robotparser

# Optional libs
try:
    from serpapi import GoogleSearch
    HAS_SERPAPI = True
except ImportError:
    HAS_SERPAPI = False
try:
    from googlesearch import search as google_search
    HAS_GOOGLESEARCH = True
except ImportError:
    HAS_GOOGLESEARCH = False

DOWNLOAD_EXT = {'.pdf', '.epub', '.txt', '.jpg', '.jpeg', '.png'}  # Aligned with local_rag.py
UNSUPPORTED_EXT = {'.zip', '.mp3', '.ogg'}  # Warn if downloaded
USER_AGENT = "Pi-RAG-Vault/1.0 (+https://github.com/c0ri/prep-pi-survival-ai.git)"

session = requests.Session()
session.headers.update({"User-Agent": USER_AGENT})

def heed_robots(base_url, user_agent=USER_AGENT):
    rp = robotparser.RobotFileParser()
    robots_txt = urljoin(base_url, "/robots.txt")
    try:
        rp.set_url(robots_txt)
        rp.read()
    except Exception:
        # Conservative: assume allowed if robots.txt fails
        return rp
    return rp

def safe_get(url, timeout=20, retries=3, delay=1):
    for attempt in range(retries):
        try:
            r = session.get(url, timeout=timeout)
            r.raise_for_status()
            time.sleep(delay)  # Rate limit
            return r
        except Exception as e:
            print(f"[!err] GET {url} -> {e} (attempt {attempt+1}/{retries})")
            if attempt < retries - 1:
                time.sleep(delay * (2 ** attempt))  # Exponential backoff
    return None

def hash_bytes(b):
    return hashlib.sha256(b).hexdigest()

def save_file(url, content, output_dir):
    path = urlparse(url).path
    ext = os.path.splitext(path)[1].lower()
    if not ext:
        ext = '.bin'
    h = hashlib.sha1(url.encode('utf-8')).hexdigest()
    fname = f"{h}{ext}"
    outpath = os.path.join(output_dir, fname)
    if os.path.exists(outpath):
        return outpath, False
    with open(outpath, "wb") as f:
        f.write(content)
    if ext in UNSUPPORTED_EXT:
        print(f"[warn] Saved {outpath} but .zip, .mp3, .ogg are unsupported by local_rag.py.")
    return outpath, True

def download_asset(url, output_dir):
    r = safe_get(url)
    if not r:
        return None
    outpath, created = save_file(url, r.content, output_dir)
    return outpath if created else None

def extract_links(page_html, base_url):
    soup = BeautifulSoup(page_html, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        href = a['href'].split('#')[0]
        if href.startswith('mailto:') or href.startswith('javascript:'):
            continue
        full = urljoin(base_url, href)
        links.add(full)
    return links

def is_allowed_ext(url):
    path = urlparse(url).path.lower()
    _, ext = os.path.splitext(path)
    return ext in DOWNLOAD_EXT or ext in UNSUPPORTED_EXT

def serpapi_search(q, page=1, serpapi_key=None, num=10):
    if not HAS_SERPAPI or not serpapi_key:
        print("[warn] SerpAPI unavailable. Install 'google-search-results' or set SERPAPI_KEY.")
        return []
    params = {"q": q, "engine": "google", "start": (page-1)*num, "num": num, "api_key": serpapi_key}
    try:
        search = GoogleSearch(params)
        results = search.get_dict()
        items = []
        for r in results.get("organic_results", []):
            link = r.get("link")
            if link:
                items.append(link)
        return items
    except Exception as e:
        print(f"[!err] SerpAPI: {e}")
        return []

def fallback_google(q, num=10, domains=None):
    if not HAS_GOOGLESEARCH:
        print("[warn] googlesearch-python unavailable. Install with 'pip install googlesearch-python'.")
        return []
    try:
        query = q
        if domains:
            query = f"{q} site:{' OR site:'.join(domains)}"
        return list(google_search(query, num=num, stop=num))
    except Exception as e:
        print(f"[!err] google_search fallback: {e}")
        return []

def canonical_domain(url):
    ext = tldextract.extract(url)
    return f"{ext.domain}.{ext.suffix}" if ext.suffix else ext.domain

def run_search_and_fetch(queries, seeds=None, max_results=50, depth=0, serpapi_key=None, output_dir="downloads"):
    os.makedirs(output_dir, exist_ok=True)
    metadata_out = open(os.path.join(output_dir, "metadata.jsonl"), "a", encoding="utf-8")
    seen_urls = set()
    count = 0
    for q in queries:
        print(f"[search] Query: {q}")
        results = []
        if serpapi_key:
            page = 1
            per = 10
            while len(results) < max_results:
                found = serpapi_search(q, page=page, serpapi_key=serpapi_key, num=per)
                if not found:
                    break
                results.extend(found)
                page += 1
                if page > 10:  # Safety
                    break
        else:
            results = fallback_google(q, num=min(50, max_results), domains=seeds)
        for url in results[:max_results]:
            if url in seen_urls:
                continue
            seen_urls.add(url)
            parsed = urlparse(url)
            base = f"{parsed.scheme}://{parsed.netloc}"
            rp = heed_robots(base)
            if not rp.can_fetch(USER_AGENT, url):
                print(f"[robots] blocked: {url}")
                continue
            try:
                head = session.head(url, allow_redirects=True, timeout=15)
            except Exception:
                head = None
            if head and 'content-type' in head.headers:
                ctype = head.headers.get('content-type', '')
                if any(x in ctype for x in ['application/pdf', 'application/epub+zip', 'application/zip', 'audio/', 'text/plain', 'image/jpeg', 'image/png']):
                    print(f"[download direct] {url} (ctype: {ctype})")
                    out = download_asset(head.url or url, output_dir)
                    if out:
                        meta = {
                            "search_query": q,
                            "source": url,
                            "local": out,
                            "ctype": ctype,
                            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z")
                        }
                        metadata_out.write(json.dumps(meta, ensure_ascii=False) + "\n")
                        count += 1
                    continue
            page = safe_get(url)
            if not page:
                continue
            links = extract_links(page.text, url)
            for link in links:
                if is_allowed_ext(link):
                    parsed_link_base = urlparse(link)
                    base2 = f"{parsed_link_base.scheme}://{parsed_link_base.netloc}"
                    rp2 = heed_robots(base2)
                    if not rp2.can_fetch(USER_AGENT, link):
                        print(f"[robots] blocked asset: {link}")
                        continue
                    print(f"[asset] fetching {link}")
                    out = download_asset(link, output_dir)
                    if out:
                        meta = {
                            "search_query": q,
                            "page": url,
                            "asset": link,
                            "local": out,
                            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z")
                        }
                        metadata_out.write(json.dumps(meta, ensure_ascii=False) + "\n")
                        count += 1
                        if count >= max_results:
                            break
            if count >= max_results:
                break
            if depth >= 1:
                for link in links:
                    if canonical_domain(link) == canonical_domain(url):
                        if link in seen_urls:
                            continue
                        seen_urls.add(link)
                        rp2 = heed_robots(urljoin(url, "/"))
                        if not rp2.can_fetch(USER_AGENT, link):
                            continue
                        p2 = safe_get(link)
                        if not p2:
                            continue
                        for sublink in extract_links(p2.text, link):
                            if is_allowed_ext(sublink):
                                out = download_asset(sublink, output_dir)
                                if out:
                                    meta = {
                                        "search_query": q,
                                        "page": link,
                                        "asset": sublink,
                                        "local": out,
                                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z")
                                    }
                                    metadata_out.write(json.dumps(meta, ensure_ascii=False) + "\n")
                                    count += 1
                                    if count >= max_results:
                                        break
                        if count >= max_results:
                            break
            if count >= max_results:
                break
        print(f"[progress] downloaded so far: {count}")
    metadata_out.close()
    print("[done] total downloaded:", count)

def build_queries_from_keywords(keywords, filetypes=None, site=None):
    q = " ".join(keywords)
    if site:
        q = f"site:{site} {q}"
    if filetypes:
        q = f"{q} filetype:{filetypes}"
    return q

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download public survival documents")
    parser.add_argument("--queries", nargs="+", help="Search queries (quoted)", required=True)
    parser.add_argument("--domains", type=str, default="", help="Comma-separated domains to prefer")
    parser.add_argument("--max-results", type=int, default=50, help="Max files to download")
    parser.add_argument("--depth", type=int, default=0, help="Crawl depth (0 or 1)")
    parser.add_argument("--output-dir", type=str, default="downloads", help="Output directory")
    args = parser.parse_args()

    serpapi_key = os.environ.get("SERPAPI_KEY")
    if serpapi_key and not HAS_SERPAPI:
        print("[warn] SERPAPI_KEY provided but 'google-search-results' not installed.")
    if not HAS_SERPAPI and not HAS_GOOGLESEARCH:
        print("[error] Neither serpapi nor googlesearch-python installed. Install at least one.")
        sys.exit(1)

    seeds = [d.strip() for d in args.domains.split(",") if d.strip()]
    queries = []
    for q in args.queries:
        queries.append(q)
        for s in seeds:
            queries.append(f"site:{s} {q}")
    
    run_search_and_fetch(
        queries,
        seeds=seeds or None,
        max_results=args.max_results,
        depth=args.depth,
        serpapi_key=serpapi_key,
        output_dir=args.output_dir
    )
