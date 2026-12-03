import http.client
import json
import re
import threading

import pytest

from fisca_free import DISCLAIMER_LONG
from fisca_free.engine.cca import cca_classes
from fisca_free.jurisdictions.base import BUILTIN_CODES
from fisca_free.models import HomeOfficeInput
from fisca_free.setup_server import SECURITY_HEADERS, TOKEN_HEADER, SetupHandler, create_server, meta, read_asset, setup_url


@pytest.fixture
def server(workspace):
    srv = create_server(workspace, port=0)
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def request(srv, method, path, body=None, headers=None):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    hdrs = {"Host": f"127.0.0.1:{port}"}
    if method == "POST":
        hdrs[TOKEN_HEADER] = srv.token
    hdrs.update(headers or {})
    conn.request(method, path, body=body, headers=hdrs)
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp, data


def test_binds_loopback_only(server):
    assert server.server_address[0] == "127.0.0.1"


def test_refuses_other_hosts(workspace):
    with pytest.raises(ValueError):
        create_server(workspace, host="0.0.0.0")


def test_index_with_security_headers(server):
    resp, body = request(server, "GET", "/")
    assert resp.status == 200 and b"Not tax advice" in body
    for k, v in SECURITY_HEADERS.items():
        assert resp.getheader(k) == v
    assert "frame-ancestors 'none'" in resp.getheader("Content-Security-Policy")


def test_meta(server):
    resp, body = request(server, "GET", "/api/meta")
    data = json.loads(body)
    assert resp.status == 200 and "claude" in data["harnesses"] and "NOT TAX ADVICE" in data["disclaimer"]


@pytest.mark.parametrize("path", ["/../pyproject.toml", "/%2e%2e/secret", "/missing.html", "/__init__.py"])
def test_unknown_paths_404(server, path):
    resp, _ = request(server, "GET", path)
    assert resp.status == 404


def test_foreign_host_rejected(server):
    resp, _ = request(server, "GET", "/", headers={"Host": "evil.example:80"})
    assert resp.status == 403


def test_foreign_origin_rejected(server):
    resp, _ = request(server, "POST", "/api/profile", body=b"{}",
                      headers={"Origin": "http://evil.example", "Content-Type": "application/json"})
    assert resp.status == 403


def test_post_profile(server, workspace):
    payload = {"jurisdiction": "CA-QC", "tax_year": 2025, "disclaimer_accepted": True, "harness": "cursor"}
    resp, body = request(server, "POST", "/api/profile", body=json.dumps(payload).encode(),
                         headers={"Content-Type": "application/json"})
    assert resp.status == 200 and json.loads(body)["ok"] is True
    assert json.loads((workspace / "fisca-profile.json").read_text())["harness"] == "cursor"


def test_post_requires_disclaimer(server, workspace):
    payload = {"jurisdiction": "CA-QC", "tax_year": 2025}
    resp, _ = request(server, "POST", "/api/profile", body=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    assert resp.status == 400 and not (workspace / "fisca-profile.json").exists()


def test_post_wrong_content_type(server):
    resp, _ = request(server, "POST", "/api/profile", body=b"x=1",
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert resp.status == 415


UI_FILES = ("index.html", "setup.css", "setup.js")


def ui(name):
    return read_asset(name).decode("utf-8")


def js_block(tag):
    match = re.search(r"/\* %s:start \*/\s*var \w+ = (.*?);\s*/\* %s:end \*/" % (tag, tag), ui("setup.js"), re.S)
    return json.loads(match.group(1))


@pytest.mark.parametrize("path,ctype", [("/setup.css", "text/css; charset=utf-8"),
                                        ("/setup.js", "text/javascript; charset=utf-8")])
def test_ui_assets_served_with_csp(server, path, ctype):
    resp, body = request(server, "GET", path)
    assert resp.status == 200 and resp.getheader("Content-Type") == ctype and len(body) > 1000
    assert resp.getheader("Content-Security-Policy") == SECURITY_HEADERS["Content-Security-Policy"]


def test_ui_has_no_inline_code_or_remote_assets():
    html = ui("index.html")
    assert "<style" not in html and " style=" not in html
    assert re.findall(r"<script(?![^>]*\bsrc=)", html) == []
    assert re.search(r"\son[a-z]+\s*=", html) is None
    for name in UI_FILES:
        text = ui(name)
        for banned in ("http://", "https://", "@import", "url(", chr(0x2014), " " + "-" * 2 + " "):
            assert banned not in text, (name, banned)
    for banned in ("innerHTML", "eval(", "document.write", ".style."):
        assert banned not in ui("setup.js"), banned


def test_ui_bundled_defaults_match_the_engine():
    live = meta()
    live.pop("version")
    live["jurisdictions"] = [j for j in live["jurisdictions"] if j["code"] in BUILTIN_CODES]
    assert js_block("fallback-meta") == live
    assert list(js_block("cca-classes")) == list(cca_classes())
    assert [f[0] for f in js_block("home-fields")] == [*HomeOfficeInput.UTILITY_FIELDS, *HomeOfficeInput.OTHER_FIELDS]
    assert DISCLAIMER_LONG in ui("index.html")


def test_post_profile_with_ui_details(server, workspace):
    payload = {
        "schema_version": 1, "jurisdiction": "CA-QC", "tax_year": 2024, "filing_type": "sole_proprietor",
        "gst_hst_qst_registered": True, "home_office": True, "vehicle": False, "cca_enabled": True,
        "multi_currency": False, "harness": "claude", "disclaimer_accepted": True,
        "created_at": "2025-01-01T00:00:00+00:00",
        "home_office_details": {"business_share": "0.15", "heating": "1200.50", "electricity": "0.5",
                                "insurance": "0", "maintenance": "0", "rent": "7", "mortgage_interest": "0",
                                "property_taxes": "0", "condo_fees": "0", "other": "0"},
        "capital_assets": [{"description": "Laptop", "cca_class": "50", "cost": "2400", "opening_ucc": "0",
                            "disposal_proceeds": "0", "business_share": "0.8", "acquisition_date": "2024-03-01",
                            "aiip": True}],
    }
    resp, _ = request(server, "POST", "/api/profile", body=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    assert resp.status == 200
    assert (workspace / "fisca-profile.json").read_text() == json.dumps(payload, indent=2) + "\n"


def _profile_body():
    return json.dumps({"jurisdiction": "CA-QC", "tax_year": 2025, "disclaimer_accepted": True}).encode()


def test_setup_url_carries_token_in_fragment(server):
    url = setup_url(server)
    assert url.endswith("/#t=" + server.token) and len(server.token) >= 32


def test_each_server_gets_a_fresh_token(workspace):
    a, b = create_server(workspace, port=0), create_server(workspace, port=0)
    try:
        assert a.token != b.token
    finally:
        a.server_close()
        b.server_close()


@pytest.mark.parametrize("token", [None, "", "wrong-token-value-0000000000000000"])
def test_post_without_valid_token_rejected(server, workspace, token):
    headers = {"Content-Type": "application/json"}
    port = server.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    hdrs = {"Host": f"127.0.0.1:{port}", **headers}
    if token is not None:
        hdrs[TOKEN_HEADER] = token
    conn.request("POST", "/api/profile", body=_profile_body(), headers=hdrs)
    resp = conn.getresponse()
    resp.read()
    conn.close()
    assert resp.status == 403 and not (workspace / "fisca-profile.json").exists()


def test_content_type_must_match_exactly(server):
    resp, _ = request(server, "POST", "/api/profile", body=_profile_body(),
                      headers={"Content-Type": "application/jsonx"})
    assert resp.status == 415
    resp, _ = request(server, "POST", "/api/profile", body=_profile_body(),
                      headers={"Content-Type": "application/json; charset=utf-8"})
    assert resp.status == 200


def test_handler_has_socket_timeout():
    assert SetupHandler.timeout == 10


def test_huge_tax_year_returns_json_400(server):
    resp, body = request(server, "POST", "/api/profile",
                         body=b'{"jurisdiction": "CA-QC", "tax_year": 1e999, "disclaimer_accepted": true}',
                         headers={"Content-Type": "application/json"})
    assert resp.status == 400 and "error" in json.loads(body)


def test_huge_amount_exponent_rejected(server, workspace):
    body = json.dumps({"jurisdiction": "CA-QC", "tax_year": 2025, "disclaimer_accepted": True,
                       "other_income": "1E+999999999"}).encode()
    resp, _ = request(server, "POST", "/api/profile", body=body, headers={"Content-Type": "application/json"})
    assert resp.status == 400 and not (workspace / "fisca-profile.json").exists()


def test_invalid_year_for_jurisdiction_rejected(server, workspace):
    body = json.dumps({"jurisdiction": "CA-ON", "tax_year": 2018, "disclaimer_accepted": True}).encode()
    resp, data = request(server, "POST", "/api/profile", body=body, headers={"Content-Type": "application/json"})
    assert resp.status == 400 and "2018" in json.loads(data)["error"]


def test_symlinked_profile_returns_json_error(server, workspace, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "victim.json"
    outside.write_text("keep")
    (workspace / "fisca-profile.json").symlink_to(outside)
    resp, body = request(server, "POST", "/api/profile", body=_profile_body(),
                         headers={"Content-Type": "application/json"})
    assert resp.status == 400 and "error" in json.loads(body)
    assert outside.read_text() == "keep"


def test_js_sends_session_token():
    js = ui("setup.js")
    assert "'X-Fisca-Token': SESSION_TOKEN" in js and "history.replaceState" in js
