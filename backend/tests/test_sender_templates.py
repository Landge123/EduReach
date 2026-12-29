import pytest
from app.integrations.messaging.whatsapp.msg91.templates import normalize_sender, approved_templates


def test_sender_format():
    assert normalize_sender("98765 43210") == "919876543210"
    assert normalize_sender("+91-9876543210") == "919876543210"
    assert normalize_sender("919876543210") == "919876543210"
    assert normalize_sender("+1 415 555 0123") == "14155550123"
    with pytest.raises(ValueError):
        normalize_sender("abc123")


def test_approved_only():
    data = {"status": "success", "data": [{"name": "markating", "languages": [
        {"language": "en", "status": "approved"},
        {"language": "hi", "status": "pending"},
    ]}]}
    assert approved_templates(data) == [{"name": "markating", "language": "en"}]
    with pytest.raises(ValueError):
        approved_templates({"status": "fail", "data": []})
