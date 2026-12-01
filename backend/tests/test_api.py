def test_scan_is_stored_and_returned(client, fixture_url):
    url = f"{fixture_url}/bad_page.html"

    created = client.post("/scan", json={"url": url})

    assert created.status_code == 201
    body = created.json()
    assert body["url"] == url
    assert body["warnings"] == []
    assert "image-alt" in [v["rule_id"] for v in body["violations"]]
    assert client.get(f"/scan/{body['scan_id']}").json() == body


def test_unknown_scan_returns_404(client):
    assert client.get("/scan/999").status_code == 404
