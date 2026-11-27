"""Opt-in local check for a private KLAS grade-inquiry mhtml; never stored in Git.

Set KLAS_MHTML to a local private path; otherwise skipped. Failures disclose only
structural facts, never transcript values.
"""

import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.transcript_parser import parse_transcript

_CODE = re.compile(r"[0-9A-Z]{4}-[0-9]-[0-9]{4}-[0-9]{2}")


@pytest.fixture(scope="module")
def private_mhtml() -> bytes:
    path = os.environ.get("KLAS_MHTML")
    if not path:
        pytest.skip("Private KLAS mhtml is opt-in via KLAS_MHTML.")
    try:
        return Path(path).read_bytes()
    except OSError as error:
        pytest.fail(f"Private mhtml setup failed ({type(error).__name__}).", pytrace=False)


def test_private_mhtml_has_codes_and_no_duplicate_collection(private_mhtml):
    result = parse_transcript(private_mhtml)
    if not result.courses:
        pytest.fail("Private mhtml produced no courses.", pytrace=False)
    if any(not _CODE.fullmatch(course.course_code or "") for course in result.courses):
        pytest.fail("Private mhtml has a course without a well-formed course code.", pytrace=False)
    identities = [(c.year, c.term, c.course_code) for c in result.courses]
    if len(identities) != len(set(identities)):
        pytest.fail("Private mhtml collected a semester table twice.", pytrace=False)
    if result.admission_year is None:
        pytest.fail("Private mhtml produced no admission year.", pytrace=False)


def test_private_mhtml_api_returns_200(private_mhtml):
    response = TestClient(app).post(
        "/transcripts/parse", files={"file": ("private.mhtml", private_mhtml, "multipart/related")}
    )
    if response.status_code != 200:
        pytest.fail(f"Private mhtml API returned HTTP {response.status_code}.", pytrace=False)
