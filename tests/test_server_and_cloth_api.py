from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from loom_arena.config import load_config
from loom_arena.server import create_app
from loom_arena.storage import SessionStore


@pytest.fixture
def api():
    with (
        SessionStore(":memory:") as store,
        TestClient(
            create_app(store=store), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)
        ) as client,
    ):
        yield client


class ClothAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.stylesheets = []
        self.preloads = []

    def handle_starttag(self, tag, attrs):
        node = dict(attrs)
        if tag == "script":
            self.scripts.append((node.get("type"), node["src"]))
        elif tag == "link" and node.get("rel") == "stylesheet":
            self.stylesheets.append(node["href"])
        elif tag == "link" and node.get("rel") == "modulepreload":
            self.preloads.append(node["href"])


def test_pages(api):
    assert api.get("/health").json()["status"] == "ok"
    assert api.get("/api/v1/clock/ping").json()["server_ts_ms"] > 0
    assert api.get("/api/v1/cloth/config").json()["interference"]["enabled"]
    # Exercise the graph FastAPI actually serves. Pointer sampling and SDK
    # behaviour are tested using DOM events in frontend/src/cloth.
    for page in ["/cloth", "/cloth/", "/cloth/swipe", "/cloth/chat"]:
        res = api.get(page)
        assert res.status_code == 200 and "http://" not in res.text and "https://" not in res.text
        assert "default-src 'self'" in res.headers["content-security-policy"]
        assets = ClothAssets()
        assets.feed(res.text)
        recording = page in ("/cloth/swipe", "/cloth/chat")
        assert assets.scripts.count((None, "/sdk/arena-bridge.js")) == int(recording)
        modules = [path for kind, path in assets.scripts if kind == "module"]
        assert modules and assets.stylesheets
        for path in [*modules, *assets.preloads, *assets.stylesheets]:
            assert path.startswith("/assets/")
            assert not path.startswith(("/assets/primitives-", "/assets/react-"))
            asset = api.get(path)
            assert asset.status_code == 200 and asset.content
            mime = "text/css" if path in assets.stylesheets else "javascript"
            assert mime in asset.headers["content-type"]
    sdk = api.get("/sdk/arena-bridge.js")
    assert sdk.status_code == 200 and "javascript" in sdk.headers["content-type"]
    assert sdk.content == api.get("/cloth/arena-bridge.js").content
    layout = api.get("/cloth/layout.json").json()
    assert len(layout["cards"]) >= 40 and all(
        "key_" + c in layout["chat_dm"] for c in "abcdefghijklmnopqrstuvwxyz"
    )


def test_api(api):
    path = "/api/v1/"
    rid = api.post(
        path + "runs",
        json={"name": "h", "role": "human_baseline", "baseline_source": "recorded_human"},
    ).json()["run_id"]
    sid = api.post(
        path + "sessions",
        json={"run_id": rid, "slot_id": "p", "account_id": "a", "scene": "chat_dm"},
    ).json()["session_id"]
    point = {"session_id": sid, "x_px": 1, "y_px": 2, "action": "down", "ts_ms": 0}
    route = path + "sessions/" + sid
    assert api.post(path + "ingest/batch", json={"touch_points": [point]}).status_code == 200
    assert api.post(route + "/inject", json={"kind": "match_modal"}).status_code == 409
    with api.websocket_connect("/ws/cloth/" + sid) as ws:
        ws.send_json({"touch_points": [{**point, "session_id": "wrong"}]})
        assert ws.receive_json()["type"] == "error"
        ws.send_json(
            {
                "touch_points": [{**point, "action": "up", "ts_ms": 100}],
                "ui_events": [
                    {
                        "session_id": sid,
                        "ts_ms": 5,
                        "event_type": "chat.scroll",
                        "payload": {"delta_y_px": 25},
                    }
                ],
            }
        )
        assert ws.receive_json() == {"type": "ack", "strokes": 1, "ui_events": 1}
        res = api.post(route + "/inject", json={"kind": "match_modal"})
        assert ws.receive_json() == res.json()
    assert api.get(path + "runs").json()[0]["stroke_count"] == 1
    assert api.post(route + "/end").status_code == 200
    assert api.post(path + "ingest/batch", json={"touch_points": [point]}).status_code == 409
    assert api.post(path + "sessions/missing/end").status_code == 404


def test_role_and_complete_strokes(api):
    rid = api.post(
        "/api/v1/runs",
        json={"name": "phone", "role": "human_baseline", "baseline_source": "recorded_human"},
    ).json()["run_id"]
    session = {"run_id": rid, "slot_id": "a", "scene": "swipe_deck", "account_id": "x"}
    assert (
        api.post(
            "/api/v1/sessions", json={**session, "metadata": {"role": "loom_candidate"}}
        ).status_code
        == 409
    )
    sid = api.post(
        "/api/v1/sessions", json={**session, "metadata": {"role": "human_baseline"}}
    ).json()["session_id"]
    stroke = {
        "session_id": sid,
        "kind": "tap",
        "points": [[0, 0, 0, None, None, None], [2, 3, 100, None, None, None]],
    }
    assert api.post("/api/v1/ingest/batch", json={"strokes": [stroke]}).json()["strokes"] == 1
    assert (
        api.post(
            "/api/v1/ingest/batch",
            json={
                "touch_points": [
                    {"session_id": sid, "action": "down", "x_px": 0, "y_px": 0, "ts_ms": 220}
                ]
            },
        ).status_code
        == 200
    )
    assert api.post(f"/api/v1/sessions/{sid}/end").json()["discarded"] == 1


def test_external_origin_redirect():
    cfg = load_config()
    cfg.cloth.external_origin = "http://192.168.1.20:5173/"
    with SessionStore(":memory:") as store, TestClient(create_app(cfg, store=store)) as client:
        plain = client.get("/cloth/swipe", follow_redirects=False)
        assert plain.status_code in (302, 307)
        assert plain.headers["location"] == "http://192.168.1.20:5173/cloth/swipe"
        with_query = client.get("/cloth/swipe?role=human_baseline", follow_redirects=False)
        assert with_query.status_code in (302, 307)
        assert (
            with_query.headers["location"]
            == "http://192.168.1.20:5173/cloth/swipe?role=human_baseline"
        )
