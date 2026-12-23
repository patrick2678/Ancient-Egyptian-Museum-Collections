"""Use immutable response bodies both for resumable downloads and for offline replay."""

import csv
import hashlib
import json
import logging
import random
import re
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests

from bce import utc
from common import CFG

logger = logging.getLogger(__name__)

API = CFG["api"]
FIELDS = ["file", "source_url", "retrieved_at_utc", "sha256", "rows", "notes"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(raw, allow_empty=False):
    index = raw / "MANIFEST.csv"
    if allow_empty and not index.exists() and not any(raw.iterdir()):
        return {}
    if not index.exists():
        raise FileNotFoundError(
            "No raw manifest. Configure the team selection and run --download first."
        )
    with index.open(encoding="utf8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError("Manifest header mismatch")
        rows = list(reader)
    seen = {}
    for entry in rows:
        name = entry["file"]
        if name in seen or Path(name).name != name or not re.match(r"\d{8}T\d{6}Z_", name):
            raise ValueError(f"Invalid or duplicate filename {name}")
        if digest((raw / name).read_bytes()) != entry["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {name}")
        try:
            utc(entry["retrieved_at_utc"])
        except ValueError:
            logger.error("Invalid UTC timestamp for %s", name)
            raise
        seen[name] = entry
    if not seen or set(seen) != {p.name for p in raw.iterdir() if p.name != index.name}:
        raise ValueError("Empty manifest or unlisted raw snapshot")
    logger.info("Verified %d SHA-256 hashes", len(seen))
    return seen


def delay(header, attempt):
    wait = API["backoff_seconds"] * 2**attempt
    if not header:
        return wait
    try:
        return max(wait, float(header))
    except ValueError:
        return max(wait, (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds())


class Cache:
    def __init__(self, raw, online):
        self.raw = raw
        self.online = online
        raw.mkdir(parents=True, exist_ok=True)
        self.files = verify(raw, allow_empty=online)
        self.by_url = {e["source_url"]: name for name, e in self.files.items()}
        self.session = requests.Session()
        email = CFG["team"]["contact"]
        if online and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email or ""):
            raise ValueError("A contact email is required for online collection")
        self.agent = f"EgyptianMuseumCatalogue/1.0 (student data wrangling project; mailto:{email})"
        self.session.headers.update({"User-Agent": self.agent})
        self.wait = max(1, API["wait_seconds"])
        self.last = 0
        self.used = set()

    def fetch(self, url, label, ext, count, params=None):
        url = requests.Request("GET", url, params=params).prepare().url
        if url in self.by_url:
            name = self.by_url[url]
            self.used.add(name)
            data = (self.raw / name).read_bytes()
            if count(data) != int(self.files[name]["rows"]):
                raise ValueError(f"Manifest row mismatch in {name}")
            return name, data
        if not self.online:
            raise ValueError(f"Offline snapshot missing: {url}")
        for attempt in range(API["retries"] + 1):
            time.sleep(max(0, self.wait - (time.monotonic() - self.last)))
            response = None
            try:
                headers = {"AIC-User-Agent": self.agent} if url.startswith(API["chicago"]) else {}
                response = self.session.get(
                    url, timeout=API["timeout_seconds"], headers=headers, allow_redirects=False
                )
                response.raise_for_status()
                if response.status_code != 200:
                    raise ValueError(f"Unexpected HTTP {response.status_code}")
                body = response.content
                n = count(body)
                self.last = time.monotonic()
                break
            except (requests.RequestException, ValueError, KeyError) as error:
                self.last = time.monotonic()
                logger.warning("Failed %s attempt %d: %s", label, attempt + 1, error)
                if attempt == API["retries"]:
                    raise
                time.sleep(
                    delay(
                        response.headers.get("Retry-After") if response is not None else None, attempt
                    )
                )
        now = datetime.now(UTC)
        name = f"{now:%Y%m%dT%H%M%SZ}_{label}.{ext}"
        with (self.raw / name).open("xb") as out:
            out.write(body)
        entry = dict(
            zip(FIELDS, [name, url, now.strftime("%Y-%m-%dT%H:%M:%SZ"), digest(body), n, label])
        )
        with (self.raw / "MANIFEST.csv").open("a", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            if not f.tell():
                writer.writeheader()
            writer.writerow(entry)
        self.files[name] = entry
        self.by_url[url] = name
        self.used.add(name)
        logger.info("Saved %s (%s rows)", name, n)
        return name, body

    def json(self, url, label, counter, params=None):
        name, body = self.fetch(url, label, "json", lambda b: counter(json.loads(b)), params)
        return name, json.loads(body)


def wikipedia(cache):
    from scraping import extract

    _, robots = cache.fetch(API["robots"], "wiki_robots", "txt", lambda _: 0)
    rules = RobotFileParser()
    rules.parse(robots.decode("utf8").splitlines())
    if not rules.can_fetch(cache.agent, API["wiki"]):
        raise PermissionError("Wikipedia robots.txt disallows this page")
    cache.wait = max(cache.wait, rules.crawl_delay(cache.agent) or 0)
    name, html = cache.fetch(API["wiki"], "wiki_pharaohs", "html", lambda b: len(extract(b)))
    return name, extract(html)


def met_pool(cache):
    sample = CFG["sample"]
    ids = []
    while len(ids) < 10000:
        params = {
            "departmentId": 10,
            "q": "Egypt",
            "dateBegin": sample["start_year"],
            "dateEnd": sample["end_year"],
            "limit": min(API["met_limit"], 10000 - len(ids)),
            "offset": len(ids),
        }
        _, page = cache.json(
            API["met_search"], f"met_search_{len(ids):05d}", lambda x: len(x["objectIDs"]), params
        )
        if not page["objectIDs"]:
            raise ValueError("Empty Met search page")
        ids.extend(page["objectIDs"])
        if len(ids) >= page["total"]:
            break
    return ids


def next_chicago(page, base, params):
    """Some search responses expose only page numbers; prefer a supplied link."""
    if "next_url" in page:
        link = page["next_url"]
        if not link:
            return None
        url = urljoin(base, link)
        if urlsplit(url).netloc != urlsplit(base).netloc or urlsplit(url).scheme != "https":
            raise ValueError("Unexpected Chicago pagination origin")
        return url
    if page["current_page"] >= page["total_pages"]:
        return None
    return (
        requests.Request("GET", base, params={**params, "page": page["current_page"] + 1}).prepare().url
    )


def chicago_pool(cache):
    base = API["chicago"] + "/search"
    params = {
        "query[bool][filter][0][term][place_of_origin.keyword]": "Egypt",
        "query[bool][filter][1][range][date_start][lte]": CFG["sample"]["end_year"],
        "query[bool][filter][2][range][date_end][gte]": CFG["sample"]["start_year"],
        "fields": "id",
        "limit": API["chicago_limit"],
        "sort[id]": "asc",
    }
    url = requests.Request("GET", base, params=params).prepare().url
    visited, ids = set(), []
    while url:
        if url in visited:
            raise ValueError("Chicago pagination loop")
        visited.add(url)
        _, result = cache.json(url, f"chicago_search_{len(visited):03d}", lambda x: len(x["data"]))
        ids.extend(x["id"] for x in result["data"])
        url = next_chicago(result["pagination"], base, params)
    if len(set(ids)) != result["pagination"]["total"]:
        raise ValueError("Chicago search returned incomplete or repeated IDs")
    return ids


def draw(ids, n, museum):
    pool = sorted(set(ids))
    if not 0 < n <= len(pool):
        raise ValueError(f"{museum}: requested {n} from {len(pool)} unique IDs")
    return random.Random(f"{CFG['sample']['seed']}:{museum}").sample(pool, n)


def collect(cache, n):
    if any(v is None for v in CFG["sample"].values()):
        raise ValueError("Complete the sample settings in config.yaml")
    if CFG["sample"]["size"] != 2 * CFG["sample"]["per_museum"]:
        raise ValueError("The two museum draws must add to the requested sample size")
    if not CFG["team"]["twist"]:
        logger.info("Working sample without an instructor-confirmed personal twist")
    start, end = CFG["sample"]["start_year"], CFG["sample"]["end_year"]
    if not all(isinstance(x, int) and x != 0 for x in (start, end)) or start > end:
        raise ValueError("Use an ordered window of signed whole years without zero")
    wiki = wikipedia(cache)
    met, chicago = met_pool(cache), chicago_pool(cache)
    chosen = {"Met": draw(met, n, "Met"), "Chicago": draw(chicago, n, "Chicago")}
    records = []
    for oid in chosen["Met"]:
        name, obj = cache.json(
            API["met_objects"] + str(oid),
            f"met_object_{oid}",
            lambda x, expected=oid: int(x["objectID"] == expected),
        )
        if obj["objectID"] != oid:
            raise ValueError(f"Wrong Met object for {oid}")
        records.append(("Met", name, 0, obj))
    fields = "id,title,date_display,date_start,date_end,artist_display,place_of_origin,medium_display,updated_at"
    for i in range(0, n, API["chicago_limit"]):
        batch = chosen["Chicago"][i : i + API["chicago_limit"]]
        params = {"ids": ",".join(map(str, batch)), "fields": fields}
        name, page = cache.json(
            API["chicago"], f"chicago_objects_{i:04d}", lambda x: len(x["data"]), params
        )
        if sorted(x["id"] for x in page["data"]) != sorted(batch):
            raise ValueError("Chicago did not return every sampled ID exactly once")
        records.extend(("Chicago", name, j, obj) for j, obj in enumerate(page["data"]))
    if set(cache.files) != cache.used:
        raise ValueError("Mixed snapshots. Use a separate raw folder for a new selection.")
    return wiki, records, {"Met": len(set(met)), "Chicago": len(set(chicago))}
