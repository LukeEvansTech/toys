"""The phone's JSON. ``tests/fixtures/phone/*.json`` are the exact answers to invented data; the
phone app decodes copies of the same files. Every name, shop and price here is made up."""

import datetime as dt
import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fieldkit import runs
from toys import collection, config, phone, profile, sweep
from toys.db import open_db
from toys.web import create_app

FIXTURES = Path(__file__).parent / "fixtures" / "phone"
NEXT = dt.datetime(2026, 1, 3, 7, 0, tzinfo=dt.timezone.utc)
LIKES = {
    "franchises": {"Sky Pirates": 2, "Moon Knights": 1},
    "studios": {"Example Works": 1},
    "aliases": {},
    "characters": {"Sky Pirates": ["Captain Wren", "Gull"], "Moon Knights": []},
    "never": ["Grim Baron"],
    "notes": ["Big bases are fine.", "No busts."],
}
RECORDS = [
    {
        "id": "P001",
        "item": "Captain Wren 1/6 statue",
        "maker": "Example Works",
        "vendor": "Example Collectibles",
        "order_ref": "EC-1001",
        "date": "2025-11-02",
        "gbp_paid": 320,
        "franchise": "Sky Pirates",
        "state": "received",
        "type": "statue",
        "parcels": [{"name": "Box 1", "carrier": "Example Post", "delivered": True}],
    },
    {
        "id": "P002",
        "item": "Gull diorama",
        "maker": "Example Works",
        "vendor": "Sample Figures",
        "date": "2025-12-20",
        "gbp_paid": 145.5,
        "currency": "USD",
        "amount": 185,
        "franchise": "Sky Pirates",
        "state": "chase: no dispatch date",
        "notes": ["Deposit paid in March."],
    },
    {"id": "P003", "item": "Moon Knight bust", "state": "refunded"},
]


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fake_run(started):
    """A sweep that takes the lock as the real one does and records only its trigger."""

    def run(db, _s, trigger="schedule", **_kw):
        with runs.only(db) as mine:
            if not mine:
                return False
            started.append(trigger)
            return 1

    return run


@pytest.fixture
def made(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith("TOYS_") or name in ("APP_VERSION", "APPRISE_URLS"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("TOYS_DATA", str(tmp_path))
    monkeypatch.setattr(phone.scheduler, "next_time", lambda *a: NEXT)
    s = config.load()
    db = open_db(s.common.db_path)
    started = []
    monkeypatch.setattr(sweep, "run", fake_run(started))
    return TestClient(create_app(s, db)), db, started


def listing(db, lid, source, name, liked, **kw):
    detail = {
        "photos": [f"d{lid}a.jpg", f"d{lid}b.jpg"],
        "text": "A resin statue.\n\nLimited to 300 pieces.",
        "facts": {"scale": "1/6", "edition": "300", "material": "Resin"},
        "complete": True,
        "tries": 1,
    }
    row = {
        "id": lid,
        "source": source,
        "key": f"k{lid}",
        "name": name,
        "url": f"https://shop.example/{lid}",
        "price": "£299.00",
        "tags": '["Statue", "Pre-order"]',
        "first_seen": f"2026-01-0{lid % 3 + 1} 07:0{lid}:00",
        "last_seen": "2026-01-02 07:00:00",
        "liked": liked,
        "reason": f"{name} matches a character you collect" if liked >= 2 else "",
        "judged": "2026-01-02 07:00:00",
        "photo": f"p{lid}.jpg",
        "detail": json.dumps(detail),
        **kw,
    }
    cols = ", ".join(row)
    db.run(f"INSERT INTO listings ({cols}) VALUES ({', '.join('?' * len(row))})", *row.values())


def seed(db):
    profile.save(db, LIKES)
    collection.replace(db, RECORDS)
    listing(db, 1, "Example Collectibles", "Captain Wren on deck", 3)
    listing(db, 2, "Sample Figures", "Captain Wren on deck statue", 3, twin_of=1, price="")
    listing(db, 3, "Sample Figures", "Gull with lantern", 2, photo="")
    listing(db, 4, "Example Collectibles", "Robot pilot", 1, url="javascript:alert(1)")
    listing(db, 5, "Example Collectibles", "Hidden one", 0, dropped=1)
    listing(db, 6, "Example Collectibles", "Not judged yet", 0, judged=None)
    listing(db, 7, "Sample Figures", "Gull and Captain Wren duo", 3)
    listing(db, 8, "Example Collectibles", "Captain Wren 1/4 premium", 2, price="£1,150.00")
    listing(db, 9, "Sample Figures", "Gull night version", 2)
    collection.set_photo(db, "P001", "s1.jpg")
    collection.set_photo(db, "P002", "s2.jpg")
    db.run(
        "INSERT INTO runs (id, started, finished, status, trigger, listings, alerts, error)"
        " VALUES (1, '2026-01-02 07:00:00', '2026-01-02 07:03:10', 'success', 'schedule', 40,"
        " 'sent', NULL)"
    )
    db.run(
        "INSERT INTO run_sources (run_id, name, count, error, seconds, partial)"
        " VALUES (1, 'Example Collectibles', 24, NULL, 3.5, 0),"
        " (1, 'Sample Figures', 16, NULL, 2.25, 0)"
    )


@pytest.mark.parametrize(
    "path, name",
    [
        ("/api/v1/status", "status.json"),
        ("/api/v1/runs", "runs.json"),
        ("/api/v1/new", "new.json"),
        ("/api/v1/new/picks", "new-picks.json"),
        ("/api/v1/new/other", "new-other.json"),
        ("/api/v1/listings/1", "listing.json"),
        ("/api/v1/shelf", "shelf.json"),
        ("/api/v1/collection", "collection.json"),
        ("/api/v1/collection?show=open", "collection-open.json"),
        ("/api/v1/collection/P002", "piece.json"),
        ("/api/v1/likes", "likes.json"),
    ],
)
def test_answers_are_the_recorded_ones(made, path, name):
    client, db, _ = made
    seed(db)
    assert client.get(path).json() == fixture(name)


def test_filters_and_paging_follow_the_pages(made, monkeypatch):
    client, db, _ = made
    seed(db)
    found = client.get("/api/v1/collection", params={"q": "gull", "franchise": "Sky Pirates"})
    assert [i["id"] for i in found.json()["items"]] == ["P002"]
    unset = client.get("/api/v1/collection", params={"franchise": "-"}).json()
    assert [i["id"] for i in unset["items"]] == ["P003"]
    head = client.get("/api/v1/shelf", params={"show": "open"}).json()
    assert (head["pieces"], head["paid"], head["paid_note"]) == (1, "£145.50", "")
    monkeypatch.setattr(phone.api, "PER_PAGE", 2)
    first = client.get("/api/v1/collection").json()
    assert (len(first["items"]), first["pages"], first["total"]) == (2, 2, 3)
    assert [i["id"] for i in client.get("/api/v1/collection?page=2").json()["items"]] == ["P003"]
    assert client.get("/api/v1/collection?page=9").json()["items"] == []
    for path in ("/api/v1/collection?page=0", "/api/v1/new/picks?page=x", "/api/v1/runs?page=-1"):
        bad = client.get(path)
        assert bad.status_code == 400 and bad.json()["error"], path


def test_tones_are_the_shared_words(made):
    client, db, _ = made
    seed(db)
    tones = {i["tone"] for i in client.get("/api/v1/collection").json()["items"]}
    tones.add(client.get("/api/v1/collection/P001").json()["tone"])
    assert tones == {"warn", "plain"}


def test_what_is_not_shown_has_no_answer(made):
    client, db, _ = made
    seed(db)
    for path in (
        "/api/v1/listings/5",
        "/api/v1/listings/6",
        "/api/v1/listings/99",
        "/api/v1/collection/P999",
        "/api/v1/new/hidden",
    ):
        got = client.get(path)
        assert got.status_code == 404 and set(got.json()) == {"error"}, path
    assert client.get("/api/v1/listings/one").status_code == 422
    text = client.get("/api/v1/new/other").text
    assert "javascript:" not in text and "Hidden one" not in text and "Not judged" not in text


def test_nothing_loaded_yet_is_said_so(made):
    client, _, _ = made
    assert client.get("/api/v1/shelf").json()["loaded"] is False
    assert client.get("/api/v1/new").json()["groups"][0]["count"] == 0
    assert client.get("/api/v1/likes").json()["franchises"] == []


def test_likes_are_saved_from_the_phone_as_from_the_page(made):
    client, db, _ = made
    seed(db)
    got = client.get("/api/v1/likes").json()
    body = {
        "seen": got["version"],
        "characters": [
            {"name": "Sky Pirates", "text": "Captain Wren\nGull, Mate Finch"},
            {"name": " Star Rangers ", "text": "Ranger Vale"},
        ],
        "never": "Grim Baron, Count Dusk",
        "notes": "Big bases are fine.\n\n",
    }
    saved = client.put("/api/v1/likes", json=body)
    assert saved.status_code == 200
    p = profile.load(db)
    assert p["characters"] == {
        "Sky Pirates": ["Captain Wren", "Gull", "Mate Finch"],
        "Star Rangers": ["Ranger Vale"],
    }
    # A franchise new to the likes is added with none owned; one left off keeps its count.
    assert p["franchises"] == {"Sky Pirates": 2, "Moon Knights": 1, "Star Rangers": 0}
    assert p["never"] == ["Grim Baron", "Count Dusk"] and p["notes"] == ["Big bases are fine."]
    assert p["studios"] == {"Example Works": 1}
    assert saved.json()["version"] == profile.current(db) != got["version"]
    # The same body again was made from likes that have since changed.
    stale = client.put("/api/v1/likes", json=body | {"never": "Nobody"})
    assert stale.status_code == 409
    assert stale.json() == {
        "error": "This has changed since it was loaded. Reload it.",
        "current": profile.current(db),
    }
    assert profile.load(db)["never"] == ["Grim Baron", "Count Dusk"]


def test_a_likes_write_that_is_not_allowed_or_not_readable_changes_nothing(made):
    client, db, _ = made
    seed(db)
    before = profile.load(db)
    seen = client.get("/api/v1/likes").json()["version"]
    blank = {"seen": seen, "characters": [{"name": "  ", "text": "x"}], "never": "", "notes": ""}
    refused = client.put("/api/v1/likes", json=blank)
    assert refused.status_code == 422 and refused.json() == {"error": "A franchise needs a name."}
    unreadable = client.put("/api/v1/likes", json={"seen": seen, "never": 3})
    assert unreadable.status_code == 422 and set(unreadable.json()) == {"error"}
    assert profile.load(db) == before


def test_check_the_shops_now_starts_one_sweep(made):
    client, db, started = made
    got = client.post("/api/v1/sweep")
    assert (got.status_code, got.json()) == (202, {"started": True})
    for _ in range(50):  # the sweep runs on its own thread
        if started:
            break
        time.sleep(0.02)
    assert started == ["manual"]
    with runs.only(db):  # a sweep the Runs page, the schedule or a command started
        busy = client.post("/api/v1/sweep")
    assert busy.status_code == 422 and busy.json() == {"error": "A sweep is already running."}
    assert started == ["manual"]


def test_pages_still_render_after_the_shared_reads(made):
    client, db, _ = made
    seed(db)
    for path in ("/", "/?show=open&franchise=-", "/orders", "/item/P002", "/new", "/listing/1"):
        assert client.get(path).status_code == 200, path
    item = client.get("/item/P002").text
    assert "£145.50 (185.00 USD)" in item and "Box 1" not in item and "No reference" in item
    assert "Box 1 · Example Post · delivered" in client.get("/item/P001").text
    assert "No price shown" in client.get("/new").text


def test_a_piece_is_worded_as_its_page_words_it(made):
    client, db, _ = made
    seed(db)
    p = client.get("/api/v1/collection/P002").json()
    assert p["bought"] == "Sat 20 Dec 2025"
    assert p["state"] == "Chase: no dispatch date"
    assert {"label": "Bought", "value": "Sat 20 Dec 2025"} in p["facts"]
    page = client.get("/item/P002").text
    assert "Sat 20 Dec 2025" in page and "Chase: no dispatch date" in page
    shelf = client.get("/").text
    assert "Chase: no dispatch date" in shelf and "chase: no dispatch date" not in shelf
