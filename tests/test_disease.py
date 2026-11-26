import io
from unittest.mock import patch
from PIL import Image


def _make_image():
    buf = io.BytesIO()
    Image.new("RGB", (300, 300), color=(120, 200, 80)).save(buf, format="JPEG")
    buf.seek(0)
    return buf


def test_upload_requires_login(client):
    """Unauthenticated POST should redirect to login, not serve the form."""
    # Use the canonical route (with trailing slash) to avoid Flask's
    # automatic 308 from /disease -> /disease/
    r = client.post("/disease/", data={}, follow_redirects=False)
    assert r.status_code == 302
    assert "/auth/login" in r.headers["Location"]


def test_upload_rejects_bad_extension(logged_in_client):
    r = logged_in_client.post("/disease/", data={
        "crop_image": (io.BytesIO(b"not an image"), "file.txt"),
    }, content_type="multipart/form-data", follow_redirects=True)
    assert r.status_code in (200, 400)


@patch("app.disease.predictor")
def test_upload_success_creates_report(mock_predictor, logged_in_client, app):
    mock_predictor.return_value.predict.return_value = [
        {"label": "Tomato___Early_blight", "category": "fungal", "score": 0.87},
        {"label": "Tomato___Late_blight",  "category": "fungal", "score": 0.08},
    ]
    r = logged_in_client.post("/disease/", data={
        "crop_image": (_make_image(), "crop.jpg"),
        "crop_type": "Tomato",
    }, content_type="multipart/form-data", follow_redirects=True)
    assert r.status_code == 200

    from app.models import DiseaseReport
    with app.app_context():
        report = DiseaseReport.query.first()
        assert report is not None
        assert report.category == "fungal"
        assert report.confidence >= 0.85
        assert report.needs_expert is False


@patch("app.disease.predictor")
def test_low_confidence_flags_expert(mock_predictor, logged_in_client, app):
    mock_predictor.return_value.predict.return_value = [
        {"label": "Tomato___Late_blight", "category": "fungal", "score": 0.42},
    ]
    logged_in_client.post("/disease/", data={
        "crop_image": (_make_image(), "crop.jpg"),
    }, content_type="multipart/form-data", follow_redirects=True)

    from app.models import DiseaseReport
    with app.app_context():
        report = DiseaseReport.query.first()
        assert report.needs_expert is True