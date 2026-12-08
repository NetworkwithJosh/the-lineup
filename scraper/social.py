"""Post the weekly meetup image to Bluesky and Mastodon.

Each network is skipped quietly until its secrets are set in GitHub:
  Bluesky:  BSKY_HANDLE (e.g. thelineup.bsky.social) + BSKY_APP_PASSWORD (an app password, not the real one)
  Mastodon: MASTODON_URL (e.g. https://infosec.exchange) + MASTODON_TOKEN (scope: write:statuses write:media)
"""
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

UA = {"User-Agent": "thelineup-poster/1.0"}
LINK = "https://thelineup.dev"
TAGS = ["cybersecurity", "infosec", "networking"]


def _req(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})}, method=method or ("POST" if data is not None else "GET"))
    with urllib.request.urlopen(req, timeout=60) as r:
        t = r.read()
        return json.loads(t) if t else None


def _json(url, body, headers=None):
    return _req(url, json.dumps(body).encode(), {"Content-Type": "application/json", **(headers or {})})


# ---------------- Bluesky ----------------
def bluesky_text(name, sub, total):
    head = f"Cyber, AI & IT meetups in {name} this week ({sub}): {total} on the list."
    return f"{head}\n\nFull list, updated daily: {LINK}\n\n" + " ".join("#" + t for t in TAGS)


def bluesky_facets(text):
    """Bluesky needs byte ranges to make links and hashtags clickable."""
    b = text.encode()
    facets = []
    i = b.find(LINK.encode())
    if i >= 0:
        facets.append({"index": {"byteStart": i, "byteEnd": i + len(LINK.encode())},
                       "features": [{"$type": "app.bsky.richtext.facet#link", "uri": LINK}]})
    for t in TAGS:
        tag = ("#" + t).encode()
        j = b.find(tag)
        if j >= 0:
            facets.append({"index": {"byteStart": j, "byteEnd": j + len(tag)},
                           "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": t}]})
    return facets


def post_bluesky(img_path, text, alt):
    handle, pw = os.environ.get("BSKY_HANDLE", "").strip(), os.environ.get("BSKY_APP_PASSWORD", "").strip()
    if not (handle and pw):
        print("bluesky: no secrets set, skipped"); return
    api = "https://bsky.social/xrpc"
    s = _json(f"{api}/com.atproto.server.createSession", {"identifier": handle, "password": pw})
    auth = {"Authorization": f"Bearer {s['accessJwt']}"}
    blob = _req(f"{api}/com.atproto.repo.uploadBlob", img_path.read_bytes(), {**auth, "Content-Type": "image/png"})["blob"]
    rec = {"$type": "app.bsky.feed.post", "text": text, "facets": bluesky_facets(text),
           "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "langs": ["en"],
           "embed": {"$type": "app.bsky.embed.images", "images": [{"image": blob, "alt": alt[:2000],
                                                                   "aspectRatio": {"width": 1080, "height": 1350}}]}}
    out = _json(f"{api}/com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec}, auth)
    print("bluesky: posted", out.get("uri", ""))


# ---------------- Mastodon ----------------
def mastodon_text(caption):
    return caption if len(caption) <= 490 else caption[:caption.rfind("\n", 0, 400)] + f"\n…and more.\n\nFull list: {LINK}\n\n" + " ".join("#" + t for t in TAGS)


def post_mastodon(img_path, text, alt):
    base, tok = os.environ.get("MASTODON_URL", "").strip().rstrip("/"), os.environ.get("MASTODON_TOKEN", "").strip()
    if not (base and tok):
        print("mastodon: no secrets set, skipped"); return
    auth = {"Authorization": f"Bearer {tok}"}
    bnd = uuid.uuid4().hex
    body = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"description\"\r\n\r\n{alt[:1400]}\r\n"
            f"--{bnd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{img_path.name}\"\r\n"
            f"Content-Type: {mimetypes.guess_type(img_path.name)[0] or 'image/png'}\r\n\r\n").encode() + img_path.read_bytes() + f"\r\n--{bnd}--\r\n".encode()
    media = _req(f"{base}/api/v2/media", body, {**auth, "Content-Type": f"multipart/form-data; boundary={bnd}"})
    out = _json(f"{base}/api/v1/statuses", {"status": text, "media_ids": [media["id"]], "visibility": "public", "language": "en"},
                {**auth, "Idempotency-Key": f"lineup-{img_path.stem}-{datetime.now():%Y%W}"})
    print("mastodon: posted", out.get("url", ""))


def post_all(made, sub):
    """Post the first region's image (NYC & NJ). One post per network per week, so it never reads as spam."""
    if not made:
        return
    name, path, caption, total = made[0]
    alt = f"The Lineup: cyber meetups in {name}, {sub}. " + "; ".join(l[2:] for l in caption.splitlines() if l.startswith("• "))
    for fn, text in ((post_bluesky, bluesky_text(name, sub, total)), (post_mastodon, mastodon_text(caption))):
        try:
            fn(path, text, alt)
        except urllib.error.HTTPError as exc:
            print(fn.__name__, "failed:", exc, exc.read()[:300], file=sys.stderr)
        except Exception as exc:
            print(fn.__name__, "failed:", exc, file=sys.stderr)
