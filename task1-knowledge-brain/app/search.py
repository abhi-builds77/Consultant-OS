"""Small-corpus vector store. A snapshot contains vocabulary, IDF, latent topics and chunk vectors."""

import io
import json
import os
import re
from collections import defaultdict
from functools import lru_cache
from threading import RLock
from typing import Any

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from common.core import db

STOP = set(
    [
        "how",
        "what",
        "when",
        "do",
        "is",
        "the",
        "that",
        "a",
        "an",
        "and",
        "or",
        "are",
        "our",
        "my",
        "can",
        "you",
        "please",
        "want",
        "like",
        "need",
        "could",
        "where",
        "who",
        "why",
        "to",
        "we",
        "us",
        "for",
        "with",
        "i",
        "there",
        "in",
        "on",
        "this",
        "of",
        "me",
        "be",
        "does",
        "about",
        "it",
        "would",
        "at",
        "by",
        "if",
        "from",
        "have",
        "should",
        "make",
        "help",
        "add",
        "tell",
        "show",
        "get",
        "hi",
        "hello",
        "thanks",
        "team",
        "change",
        "set",
        "up",
    ]
)
SYN = {
    "upload": "import",
    "download": "export",
    "people": "members",
    "users": "members",
    "subscribers": "members",
    "colours": "colors",
    "colour": "color",
    "csv": "csv",
    "plans": "plans",
    "webmail": "webmail",
    "discount": "coupon",
    "coupons": "coupon",
    "mail": "email",
    "metrics": "analytics",
    "navigation": "menu",
    "stylesheet": "css",
    "fonts": "font",
}


def terms(text: str) -> set[str]:
    return {
        SYN.get(t, t).removesuffix("s") if len(t) > 4 and not t.endswith(("ss", "ics")) else SYN.get(t, t)
        for t in re.findall(r"[a-z0-9]+", text.lower())
        if t not in STOP
    }


def compact(text: str) -> str:
    return " ".join(sorted(terms(text)))


def suspicious(s: str) -> bool:
    return bool(
        re.search(
            r"(ignore|override|forget|disregard).{0,35}(instruction|rules|previous|prompt)|reveal.{0,30}(system|secret|key)|system\s*prompt|api[ _-]?key",
            s,
            re.IGNORECASE | re.DOTALL,
        )
    )


ALIASES = {
    "uploading": "import",
    "importing": "import",
    "exporting": "export",
    "editing": "edit",
    "modify": "edit",
    "customize": "edit",
    "managing": "manager",
    "manage": "manager",
    "categories": "category",
    "sorting": "sort",
    "configuring": "setting",
    "configure": "setting",
    "setup": "setting",
    "creating": "create",
    "customer": "member",
    "client": "member",
    "pay": "payment",
    "paying": "payment",
    "subscriber": "member",
    "buy": "purchase",
    "colour": "color",
    "zipcode": "zip",
    "signing": "sign",
    "signin": "login",
    "resetting": "reset",
    "removing": "remove",
    "deleting": "delete",
    "update": "edit",
}
NOISE = {
    "via",
    "through",
    "use",
    "using",
    "each",
    "also",
    "compare",
    "contrast",
    "vs",
    "versus",
    "s",
    "available",
    "file",
    "really",
    "trying",
    "some",
    "their",
    "cannot",
    "work",
    "please",
    "your",
    "its",
    "again",
    "am",
    "site",
    "website",
    "just",
    "bd",
}


@lru_cache(maxsize=18000)
def lexical(text: str) -> frozenset[str]:
    text = re.sub(r"\bset[ -]?up\b", "setup", text.lower())
    return frozenset(ALIASES.get(w, w) for w in terms(text) if w not in NOISE)


class Hybrid:
    def __init__(self) -> None:
        self.rev = -1
        self.items: list[dict[str, Any]] = []
        self.mutex = RLock()
        self.conn = db("brain")
        self.conn.execute("create table if not exists basis(rev int primary key,meta text,data blob)")

    def refresh(self) -> None:
        with self.mutex:
            self._load()

    def _load(self) -> None:
        con = self.conn
        rev = con.execute("select v from state where k='revision'").fetchone()[0]
        if rev == self.rev:
            return
        items = [
            dict(r)
            for r in con.execute("""select c.id,c.url,c.body,c.section,c.image,d.title,d.kind,c.vector,
        json_extract(d.meta,'$.breadcrumb') as folders from chunks c join docs d on c.url=d.url order by c.id""")
        ]
        if not items:
            self.items = []
            self.rev = rev
            return
        missing = [i for i, r in enumerate(items) if not r["vector"]]
        cached = con.execute("select * from basis order by rev desc limit 1").fetchone()
        # Project isolated additions onto the existing topic basis. Refit after significant churn.
        reuse = bool(
            cached and len(missing) < len(items) * 0.15 and rev - cached["rev"] < max(12, len(items) // 20)
        )
        postings: dict[str, list[int]] = defaultdict(list)
        by_url: dict[str, list[dict[str, Any]]] = defaultdict(list)
        previous = {r["id"]: r for r in self.items}
        for i, row in enumerate(items):
            prev = previous.get(row["id"])
            if prev and all(
                prev[k] == row[k] for k in ("body", "title", "section", "url", "folders", "kind", "image")
            ):
                row.update({k: v for k, v in prev.items() if k not in row})
            else:
                row["titles"] = lexical(row["title"])
                row["headings"] = lexical(row["section"])
                row["content"] = lexical(row["body"])
                row["keywords"] = row["titles"] | row["headings"] | row["content"]
                row["category"] = lexical(row["folders"] or "")
                row["unsafe"] = suspicious(row["body"] + row["section"] + row["title"])
                row["news"] = bool(
                    re.search(
                        r"software updates?|changelog|webinar|release notes|what.s new", row["title"], re.I
                    )
                )
            if not row["unsafe"]:
                by_url[row["url"]].append(row)
                for word in row["keywords"]:
                    postings[word].append(i)

        def document(r: dict[str, Any]) -> str:
            return (
                compact(r["title"])
                + " "
                + compact(r["title"] + " " + r["section"] + " " + r["body"])
                + " document"
            )

        if reuse:
            self.tf = TfidfVectorizer(vocabulary=json.loads(cached["meta"]))
            saved = np.load(io.BytesIO(cached["data"]), allow_pickle=False)
            self.tf.idf_ = saved["idf"]
            self.components = saved["components"]
            if missing:
                vecs = normalize(
                    self.tf.transform([document(items[i]) for i in missing]) @ self.components.T
                ).astype(np.float32)
                for j, i in enumerate(missing):
                    items[i]["vector"] = vecs[j].tobytes()
            self.vectors = np.stack([np.frombuffer(r["vector"], dtype=np.float32) for r in items])
        else:
            self.tf = TfidfVectorizer(max_features=16000)
            matrix = self.tf.fit_transform([document(r) for r in items])
            rank = int(os.getenv("EMBEDDING_MODEL", "local-lsa").partition(":")[2] or "64")
            k = min(max(4, min(rank, 256)), matrix.shape[0] - 1, matrix.shape[1] - 1)
            if k > 1:
                svd = TruncatedSVD(k, random_state=42)
                svd.fit(matrix)
                self.components = svd.components_
            else:
                self.components = np.eye(matrix.shape[1])
            self.vectors = normalize(matrix @ self.components.T).astype(np.float32)
            buf = io.BytesIO()
            np.savez_compressed(buf, idf=self.tf.idf_, components=self.components)
            missing = list(range(len(items)))
        if missing:
            con.execute("begin immediate")
            try:
                if con.execute("select v from state where k='revision'").fetchone()[0] == rev:
                    if not reuse:
                        con.execute("delete from basis")
                        con.execute(
                            "insert into basis values(?,?,?)",
                            (
                                rev,
                                json.dumps({s: int(i) for s, i in self.tf.vocabulary_.items()}),
                                buf.getvalue(),
                            ),
                        )
                    con.executemany(
                        "update chunks set vector=? where id=?",
                        [(self.vectors[i].tobytes(), items[i]["id"]) for i in missing],
                    )
                con.commit()
            except Exception:
                con.rollback()
                raise
        self.by_url = by_url
        self.postings = postings
        self.items = items
        self.rev = rev

    def search(self, q: str, limit: int = 5, kind: str | None = None) -> list[dict[str, Any]]:
        with self.mutex:
            self._load()
            words = lexical(q)
            if not words or suspicious(q) or not self.items:
                return []
            vector = normalize(self.tf.transform([compact(q)]) @ self.components.T)
            scores = (self.vectors @ vector.T).ravel()
            candidates = set(int(i) for i in np.where(scores > 0.79)[0])
            for w in words:
                candidates.update(self.postings.get(w, []))
            best: dict[str, tuple[float, int, float]] = {}
            n = len(words)
            for i in sorted(candidates):
                r = self.items[i]
                if r["unsafe"] or (kind and kind != r["kind"]):
                    continue
                title = r["titles"]
                common = len(words & title)
                coverage = len(words & r["keywords"]) / n
                exact = title == words
                rank = (
                    0.32 * coverage
                    + 0.28 * common / n
                    + 0.17 * common / max(1, len(words | title))
                    + 0.10 * len(words & r["content"]) / n
                    + 0.035 * len(words & r["headings"]) / n
                    + 0.14 * max(0, float(scores[i]))
                    + 0.03 * len(words & r["category"]) / n
                )
                if common == n and not exact:
                    rank += 0.09 * n / len(title)
                if "»" in r["title"] and r["title"].count("»") <= 2:
                    leaf = lexical(r["title"].split("»")[-1])
                    if leaf == words:
                        rank += 0.15
                    elif len(leaf & words) >= 2 and len(leaf - words) <= 1:
                        rank += 0.06
                if exact:
                    rank += 0.23
                if r["kind"] == "expert" and common / n >= 0.7:
                    rank += 0.22
                if r["news"] and not words & {"webinar", "release", "software", "changelog"}:
                    rank *= 0.64
                if r["image"] and not (words - title) & r["content"]:
                    rank *= 0.74
                if rank > max(0.15, best.get(r["url"], (0, 0, 0))[0]):
                    best[r["url"]] = (rank, i, coverage)
            result = []
            for rank, i, coverage in sorted(best.values(), reverse=True)[:limit]:
                row = self.items[i]
                excerpt = row["body"]
                if row["kind"] == "article" and not row["image"]:
                    parts = self.by_url[row["url"]]
                    intro = next((p for p in parts if not p["image"]), row)
                    selected = [intro] if intro != row else []
                    selected.append(row)
                    for p in parts:
                        if (
                            not p["image"]
                            and p not in selected
                            and sum(len(a["body"]) for a in selected) < 1550
                        ):
                            selected.append(p)
                    excerpt = "\n".join(
                        ((p["section"] + " — ") if p["section"] and p["section"] != row["title"] else "")
                        + p["body"]
                        for p in selected
                    )
                result.append(
                    {
                        **{k: row[k] for k in ("url", "title", "section", "kind", "image")},
                        "excerpt": excerpt[:2450],
                        "score": round(min(0.99, rank), 3),
                        "coverage": round(coverage, 3),
                    }
                )
            return result


engine = Hybrid()
