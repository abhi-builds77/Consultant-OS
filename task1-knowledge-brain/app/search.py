"""Small-corpus vector store. A snapshot contains vocabulary, IDF, latent topics and chunk vectors."""

import io
import json
import os
import re
from typing import Any

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from .store import con, rows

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


class Hybrid:
    def __init__(self) -> None:
        self.rev = -1
        self.items: list[dict[str, Any]] = []
        con.execute("create table if not exists basis(rev int primary key,meta text,data blob)")

    def refresh(self) -> None:
        rev = con.execute("select v from state where k='revision'").fetchone()[0]
        if rev == self.rev:
            return
        self.items = rows(
            "select c.id,c.url,c.body,c.section,c.image,d.title,d.kind,c.vector from chunks c join docs d on c.url=d.url order by c.id"
        )
        if not self.items:
            self.rev = rev
            return
        cached = con.execute("select * from basis where rev=?", (rev,)).fetchone()
        corpus = []
        for r in self.items:
            r["title_terms"] = terms(r["title"])
            r["body_terms"] = terms(r["body"])
            r["keywords"] = r["title_terms"] | terms(r["section"]) | r["body_terms"]
            corpus.append(
                compact(r["title"])
                + " "
                + compact(r["title"] + " " + r["section"] + " " + r["body"])
                + " document"
            )
        if cached:
            self.tf = TfidfVectorizer(vocabulary=json.loads(cached["meta"]))
            saved = np.load(io.BytesIO(cached["data"]), allow_pickle=False)
            self.tf.idf_ = saved["idf"]
            self.components = saved["components"]
            self.vectors = np.stack([np.frombuffer(r["vector"], dtype=np.float32) for r in self.items])
        else:
            self.tf = TfidfVectorizer(max_features=16000)
            matrix = self.tf.fit_transform(corpus)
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
            con.execute("begin")
            try:
                con.execute("delete from basis")
                con.execute(
                    "insert into basis values(?,?,?)",
                    (rev, json.dumps({s: int(i) for s, i in self.tf.vocabulary_.items()}), buf.getvalue()),
                )
                con.executemany(
                    "update chunks set vector=? where id=?",
                    [(vec.tobytes(), r["id"]) for vec, r in zip(self.vectors, self.items, strict=True)],
                )
                con.commit()
            except Exception:
                con.rollback()
                raise
        self.rev = rev

    def search(self, q: str, limit: int = 5, kind: str | None = None) -> list[dict[str, Any]]:
        self.refresh()
        words = terms(q)
        if not words or suspicious(q) or not self.items:
            return []
        vector = normalize(self.tf.transform([compact(q)]) @ self.components.T)
        scores = (self.vectors @ vector.T).ravel()
        result = []
        for row, score in zip(self.items, scores, strict=True):
            if kind and kind != row["kind"]:
                continue
            shared = len(row["keywords"] & words)
            title = row["title_terms"]
            if not shared and score < 0.75:
                continue
            coverage = shared / len(words)
            match = len(title & words) / max(len(title | words), 1)
            ranking = round(
                min(
                    0.99,
                    0.41 * coverage
                    + 0.12 * len(words & row["body_terms"]) / len(words)
                    + 0.25 * max(0, float(score))
                    + 0.22 * match
                    + (0.22 if title == words else 0),
                ),
                3,
            )
            if ranking < 0.13 or suspicious(row["body"]):
                continue
            result.append(
                dict(
                    url=row["url"],
                    title=row["title"],
                    section=row["section"],
                    image=row["image"],
                    kind=row["kind"],
                    excerpt=row["body"][:1400],
                    score=ranking,
                    coverage=round(coverage, 3),
                )
            )
        picked: dict[str, dict[str, Any]] = {}
        snippets = set()
        for hit in sorted(result, key=lambda x: -x["score"]):
            if hit["excerpt"] not in snippets:
                picked.setdefault(hit["url"], hit)
            snippets.add(hit["excerpt"])
        # Short, heading-dense pages often carry the answer in an adjacent section.
        top = list(picked.values())[:limit]
        for hit in top:
            if hit["kind"] != "article" or hit["image"]:
                continue
            nearby = rows(
                "select section,body from chunks where url=? and image='' order by id limit 4", hit["url"]
            )
            passage = "\n".join((r["section"] + " — " if r["section"] else "") + r["body"] for r in nearby)
            if not suspicious(passage) and hit["excerpt"] in passage and len(passage) < 2400:
                hit["excerpt"] = passage
        return top


engine = Hybrid()
