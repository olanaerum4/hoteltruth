def test_static_pages_served(client):
    r = client.get("/")
    assert r.status_code == 200 and 'id="job-form"' in r.text
    assert 'type="checkbox"' in r.text and "rights_confirmed" in r.text
    job = client.get("/job.html")
    assert job.status_code == 200 and 'id="steps"' in job.text
    js = client.get("/app.js")
    assert js.status_code == 200 and "/api/jobs" in js.text
    assert client.get("/styles.css").status_code == 200


def test_public_config(client, migrated_settings):
    cfg = client.get("/api/config").json()
    assert cfg["max_upload_mb"] == migrated_settings.max_upload_mb
    assert cfg["default_subtitle_style"] == "bold"
    assert "secret" not in str(cfg).lower() and "key" not in str(cfg).lower()


def test_images_have_alt_or_are_decorative(client):
    import re

    for page in ("/", "/job.html"):
        html = client.get(page).text
        for img in re.findall(r"<img[^>]*>", html):
            assert "alt=" in img
        assert 'lang="en"' in html
        assert 'class="skip"' in html
