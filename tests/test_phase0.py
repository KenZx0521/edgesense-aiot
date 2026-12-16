import hashlib
import zipfile

import pytest

from scripts import check_data, check_models


def test_data_checks_contents_and_digest(tmp_path, monkeypatch):
    archive = tmp_path / "uci.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("test.txt", "data")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    monkeypatch.setattr(check_data, "SHA256", digest)
    assert check_data.verify(archive) == digest
    archive.write_bytes(archive.read_bytes().replace(b"data", b"oops"))
    with pytest.raises(ValueError, match="expected"):
        check_data.verify(archive)
    monkeypatch.setattr(check_data, "SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="Invalid ZIP"):
        check_data.verify(archive)


def decision(choice, **probs):
    return {"answers": {"action": {"choice": choice, "probabilities": probs}}}


def test_valid_replies():
    check_models.check_decision(decision("BOOST", KEEP=0, BOOST=1, REVIEW=0))
    check_models.check_comparison({"done": True, "response": "OK"})


@pytest.mark.parametrize("invalid", [
    decision("OTHER", KEEP=1, BOOST=0, REVIEW=0),
    decision("KEEP", KEEP=1, BOOST=0),
    decision("KEEP", KEEP=1, BOOST=0, REVIEW=0, EXTRA=0),
    decision("KEEP", KEEP=True, BOOST=0, REVIEW=0),
    decision("KEEP", KEEP=1.1, BOOST=0, REVIEW=0),
    decision("KEEP", KEEP=1, BOOST=-0.1, REVIEW=0),
    decision("KEEP", KEEP="1", BOOST=0, REVIEW=0),
])
def test_invalid_choice_or_probabilities(invalid):
    with pytest.raises(ValueError):
        check_models.check_decision(invalid)


@pytest.mark.parametrize("done,text", [(False, "OK"), (True, "  "), (True, None)])
def test_incomplete_generation(done, text):
    with pytest.raises(ValueError):
        check_models.check_comparison({"done": done, "response": text})
