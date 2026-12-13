import json
import os
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from common.core import db, digest, now

con = db("brain")
con.executescript("""
create table if not exists docs(url text primary key,kind text,title text,body text,meta text,hash text,updated text);
create table if not exists chunks(id integer primary key,url text references docs on delete cascade,section text,body text,image text,vector blob);
create index if not exists parent on chunks(url);
create table if not exists vision(hash text primary key,description text,model text);
create table if not exists history(id integer primary key,started text,finished text,status text,counts text);
create table if not exists checkpoint(source text primary key,url text,stamp text,etag text,modified text,seen text);
create table if not exists tickets(id integer primary key,question text,context text,status text,created text);
create table if not exists revisions(id integer primary key,ticket integer,answer text,expert text,created text);
create table if not exists chats(id integer primary key,session text,question text,response text,created text);
create table if not exists feedback(id integer primary key,chat integer references chats,rating int,note text,created text);
create table if not exists state(k text primary key,v integer);
insert or ignore into state values('revision',0);
""")


def rows(sql: str, *args: Any) -> list[dict[str, Any]]:
    return [dict(r) for r in con.execute(sql, args)]


def canonical(url: str) -> str:
    u = urlsplit(url)
    return urlunsplit((u.scheme.lower(), u.netloc.lower(), u.path.rstrip("/") or "/", u.query, ""))


def split(body: str) -> list[tuple[str, str]]:
    n = max(200, int(os.getenv("CHUNK_SIZE", "1200")))
    step = n - max(0, min(n // 2, int(os.getenv("OVERLAP", "150"))))
    parts = re.split(r"^#{1,6} (.*)$", body, flags=re.MULTILINE)
    pairs = [("", parts[0]), *zip(parts[1::2], parts[2::2], strict=True)]
    return [
        (h, b[i : i + n].strip())
        for h, b in pairs
        for i in range(0, len(b.strip()), step)
        if b[i : i + n].strip() and (i == 0 or len(b[i : i + n].strip()) > 10)
    ]


def drop(url: str) -> None:
    con.execute("delete from docs where url=?", (url,))
    con.execute("update state set v=v+1 where k='revision'")


def index(url: str, title: str, body: str, kind: str = "article", **meta: Any) -> bool:
    signature = digest(json.dumps([title, body, meta], sort_keys=True))
    if con.execute("select 1 from docs where url=? and hash=?", (url, signature)).fetchone():
        return False
    chunks = [(url, h, b, "") for h, b in split(body)]
    chunks.extend(
        (url, "Screenshot", im["description"], im["url"])
        for im in meta.get("images", [])
        if im.get("description")
    )
    # Preserve the document identity and vectors for unchanged passages on image refresh.
    prior = con.execute("select title from docs where url=?", (url,)).fetchone()
    con.execute("begin immediate")
    try:
        con.execute("update state set v=v+1 where k='revision'")
        old = (
            {
                (c["section"], c["body"], c["image"]): c["vector"]
                for c in rows("select section,body,image,vector from chunks where url=?", url)
            }
            if prior and prior["title"] == title
            else {}
        )
        con.execute("delete from chunks where url=?", (url,))
        con.execute(
            "insert into docs values(?,?,?,?,?,?,?) on conflict(url) do update set kind=excluded.kind,title=excluded.title,body=excluded.body,meta=excluded.meta,hash=excluded.hash,updated=excluded.updated",
            (url, kind, title, body, json.dumps(meta), signature, now()),
        )
        con.executemany(
            "insert into chunks(url,section,body,image,vector) values(?,?,?,?,?)",
            [(*c, old.get(c[1:])) for c in chunks],
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return True
