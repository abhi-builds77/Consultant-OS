import asyncio
import ipaddress
import os
import time
from typing import Any
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup
from defusedxml import ElementTree

from .store import canonical

MAP = os.getenv("SITEMAP_URL", "https://support.brilliantdirectories.com/support/sitemap.xml")
HOSTS = set(os.getenv("ALLOWED_HOSTS", "support.brilliantdirectories.com").split(","))
AGENT = "ConsultantOS/1.0"


def safe(url: str, image: bool = False) -> str:
    u = urlsplit(url)
    allowed = u.hostname in HOSTS or (
        image
        and u.hostname == "s3.amazonaws.com"
        and (u.path.startswith("/cdn.freshdesk.com/") or u.path == "/robots.txt")
    )
    if (
        not allowed
        or u.scheme != "https"
        or u.port not in (None, 443)
        or u.username
        or "\\" in url
        or not u.hostname
    ):
        raise ValueError("Untrusted URL")
    return u.hostname


class Web:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.locks: dict[str, asyncio.Lock] = {}
        self.next: dict[str, float] = {}
        self.rules: dict[str, RobotFileParser] = {}
        self.checked: set[str] = set()

    async def fetch(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        image: bool = False,
        robots: bool = False,
        depth: int = 0,
    ) -> httpx.Response:
        if depth > 4:
            raise ValueError("Redirect limit")
        host = safe(url, image)
        if host not in self.checked:
            info = await asyncio.get_running_loop().getaddrinfo(host, 443)
            if not info or any(not ipaddress.ip_address(addr[4][0]).is_global for addr in info):
                raise ValueError("Private address")
            self.checked.add(host)
        if not robots and host not in self.rules:
            rule = RobotFileParser()
            res = await self.fetch("https://" + host + "/robots.txt", image=image, robots=True)
            rule.parse([] if res.status_code in (401, 403, 404, 410) else res.text.splitlines())
            self.rules[host] = rule
        delay = max(0.25, float(os.getenv("CRAWL_DELAY", "1")))
        if not robots:
            if not self.rules[host].can_fetch(AGENT, url):
                raise ValueError("Robots denied")
            delay = max(delay, float(self.rules[host].crawl_delay(AGENT) or 0))
        for attempt in range(3):
            async with self.locks.setdefault(host, asyncio.Lock()):
                await asyncio.sleep(max(0, self.next.get(host, 0) - time.monotonic()))
                self.next[host] = time.monotonic() + delay
            try:
                async with self.client.stream(
                    "GET", url, headers={"User-Agent": AGENT, **(headers or {})}, follow_redirects=False
                ) as res:
                    if res.is_redirect:
                        return await self.fetch(
                            urljoin(url, res.headers["location"]), None, image, robots, depth + 1
                        )
                    if res.status_code == 429 or res.status_code >= 500:
                        retry = res.headers.get("retry-after", "")
                        if retry.isdigit():
                            self.next[host] = time.monotonic() + int(retry)
                        res.raise_for_status()
                    if res.status_code not in (304, 404, 410) and not (
                        robots and image and res.status_code in (401, 403)
                    ):
                        res.raise_for_status()
                    buf = bytearray()
                    async for block in res.aiter_bytes(65536):
                        buf.extend(block)
                        if len(buf) > (4500000 if image else 12000000):
                            raise ValueError("Too large")
                    return httpx.Response(
                        res.status_code,
                        headers={k: v for k, v in res.headers.items() if k != "content-encoding"},
                        content=bytes(buf),
                        request=res.request,
                    )
            except httpx.HTTPError as exc:
                if (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code < 500
                    and exc.response.status_code != 429
                ):
                    raise
                if attempt == 2:
                    raise
                await asyncio.sleep(2**attempt)
        raise RuntimeError("Fetch exhausted")

    async def discover(self, url: str = MAP, seen: set[str] | None = None) -> dict[str, str]:
        if seen is None:
            seen = set()
        if url in seen or len(seen) > 100:
            raise ValueError("Bad sitemap tree")
        seen.add(url)
        root = ElementTree.fromstring((await self.fetch(url)).content)
        docs: dict[str, str] = {}
        for item in root:
            loc = item.findtext("{*}loc")
            if not loc:
                raise ValueError("Missing location")
            if item.tag.endswith("sitemap"):
                docs.update(await self.discover(loc, seen))
            elif item.tag.endswith("url"):
                safe(loc)
                docs[canonical(loc)] = item.findtext("{*}lastmod") or ""
            else:
                raise ValueError("Invalid entry")
        if not docs:
            raise ValueError("Empty sitemap")
        return docs


def extract(html: str, url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("h1,title")
    title = soup.select_one("h1") or title
    crumb = [a.get_text(" ", strip=True) for a in soup.select(".breadcrumb a")]
    article = soup.select_one("article,main,.article-body,[itemprop=articleBody]")
    if not article or not title:
        raise ValueError("No article")
    for node in article.select(
        "nav,footer,header,script,style,noscript,form,iframe,.the-article-link,.copy-link-to-section,.article-vote,.article-footer-content,.attachments,.copy-btn"
    ):
        node.decompose()
    images: dict[str, str] = {}
    for img in article.select("img"):
        src = img.get("data-src") or img.get("src")
        if src and not str(src).startswith("data:"):
            images[urljoin(url, str(src))] = str(img.get("alt", ""))[:500]
    for h in article.select("h1,h2,h3,h4,h5,h6"):
        h.replace_with("\n## " + h.get_text(" ", strip=True) + "\n")
    for row in article.select("tr"):
        row.replace_with(
            "\n" + " | ".join(cell.get_text(" ", strip=True) for cell in row.select("td,th")) + "\n"
        )
    for li in article.select("li"):
        li.insert(0, "\n• ")
    for p in article.select("br,p,div,ul,ol"):
        p.insert_after("\n")
    text = "\n".join(" ".join(line.split()) for line in article.get_text().splitlines() if line.strip())
    link = soup.select_one("link[rel=canonical]")
    target = canonical(urljoin(url, str(link["href"]))) if link else canonical(url)
    safe(target)
    if not text and not images:
        raise ValueError("No content")
    return dict(
        url=target,
        title=title.get_text(" ", strip=True),
        body=text,
        breadcrumb=crumb,
        links=list(
            dict.fromkeys(
                urljoin(url, str(a["href"]))
                for a in article.select("a[href]")
                if urljoin(url, str(a["href"])).startswith("https://")
            )
        ),
        images=[dict(url=k, alt=v, status="unprocessed") for k, v in images.items()],
    )
