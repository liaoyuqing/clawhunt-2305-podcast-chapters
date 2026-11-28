"""Redaction: the unified entry every transcript passes through."""

from __future__ import annotations

import pytest

from app.models import Segment, Transcript
from app.redact import EMAIL_MARK, ID_MARK, PHONE_MARK, redact_text, redact_transcript

PHONE = "13800138000"
EMAIL = "weilan@example-fictional.cn"
ID_NUMBER = "110101199003071234"


def test_phone_email_and_id_are_replaced():
    text = "打 %s，邮件 %s，证件 %s。" % (PHONE, EMAIL, ID_NUMBER)
    cleaned, counts = redact_text(text)
    assert PHONE_MARK in cleaned and EMAIL_MARK in cleaned and ID_MARK in cleaned
    assert counts == {"email": 1, "id_card": 1, "phone": 1}


def test_originals_disappear_and_length_changes():
    text = "对接人手机 %s，邮箱 %s。" % (PHONE, EMAIL)
    cleaned, _ = redact_text(text)
    for secret in (PHONE, EMAIL):
        assert secret not in cleaned
    assert len(cleaned) != len(text)
    assert cleaned.startswith("对接人手机 ")


def test_redact_transcript_reports_span_and_keeps_shape(transcripts):
    episode = transcripts["ep03"]
    redacted, report = redact_transcript(episode)
    assert len(redacted.segments) == len(episode.segments)
    assert [seg.seq for seg in redacted.segments] == [seg.seq for seg in episode.segments]
    assert report.hits == 2  # one mobile number, one address in ep03
    assert report.chars_after < report.chars_before
    joined = "".join(seg.text for seg in redacted.segments)
    assert PHONE not in joined and EMAIL not in joined


def test_clean_episode_reports_zero_hits(transcripts):
    redacted, report = redact_transcript(transcripts["ep01"])
    assert report.hits == 0
    assert report.chars_after == report.chars_before
    assert redacted.segments[0].text == transcripts["ep01"].segments[0].text


def test_short_number_sequence_is_not_mistaken_for_a_phone():
    text = "2026 年 3 月第 12 期"
    cleaned, counts = redact_text(text)
    assert cleaned == text
    assert counts == {"email": 0, "id_card": 0, "phone": 0}
