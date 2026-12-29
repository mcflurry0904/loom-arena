"""Test real entry points and dependencies without hardcoding Vite hashes."""

from html.parser import HTMLParser
from pathlib import Path

from loom_arena import web
from loom_arena.ingest import virtual_scene_model
from loom_arena.server import create_app
from loom_arena.storage import SessionStore
from tests.test_console import local_client


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag in ("script", "link", "img"):
            self.urls.add(data.get("src") or data["href"])


def test_entry_graph():
    with SessionStore(":memory:") as db, local_client(create_app(store=db)) as client:
        for page in [
            "/",
            "/mobile",
            "/mobile/",
            "/mobile-assets/index.html",
            "/mobile-assets/puppet.html",
            "/puppet/",
            "/cloth/",
            "/cloth/chat",
            "/cloth/swipe",
        ]:
            entry = client.get(page)
            parser = Links()
            parser.feed(entry.text)
            assert parser.urls and entry.status_code == 200
            for url in parser.urls:
                if url.startswith("data:"):
                    continue
                assert url.startswith("/") and not url.startswith("//")
                response = client.get(url)
                assert response.is_success and response.content
                if url.startswith("/assets/"):
                    assert "immutable" in response.headers["cache-control"]
                if page != "/":
                    assert not url.startswith(("/assets/primitives-", "/assets/react-"))
        assert client.get("/assets/does-not-exist.js").status_code == 404
        assert client.get("/assets/..%5Cstorage.py").status_code == 404
        assert client.get("/mobile-assets/channel.js").status_code == 200
        assert client.get("/console/mark.svg").status_code == 200
        assert client.get("/manifest.json").status_code == 404


def test_missing_build(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "DIST", tmp_path / "missing")
    with SessionStore(":memory:") as db, local_client(create_app(store=db)) as client:
        assert client.get("/health").is_success
        assert client.get("/api/v1/console/library").is_success
        for path in ("/", "/puppet/", "/mobile", "/cloth", "/cloth/chat", "/cloth/swipe"):
            response = client.get(path)
            assert response.status_code == 503
            assert "frontend/" in response.text and "npm run build" in response.text
            assert "尚未构建" in response.text
        assert client.get("/mobile-assets/channel.js").status_code == 503


def test_scene_layout_matches_source_without_dist(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    source = root / "frontend" / "public" / "cloth" / "layout.json"
    assert source.read_bytes() == (web.DIST / "cloth" / "layout.json").read_bytes()
    target = tmp_path / source.relative_to(root)
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    model = virtual_scene_model
    monkeypatch.setattr(model, "__file__", tmp_path / "src/loom_arena/ingest/virtual_scene_model.py")
    assert model._layout.__wrapped__() == model._layout()
