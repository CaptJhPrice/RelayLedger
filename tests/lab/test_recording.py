from pathlib import Path

from lab.recording import RecordingEnvelope, canonical
from relayledger.signing import digest


def test_bundled_recording_integrity_and_sanitized_references() -> None:
    path = Path("web/src/features/replay/flagship.recording.json")
    envelope = RecordingEnvelope.model_validate_json(path.read_bytes())
    recording = envelope.recording
    assert digest(canonical(recording)) == envelope.sha256
    assert len(recording.facts) == 11
    assert recording.events == recording.delivered == recording.reservations == 1
    assert recording.attempts == 2
    assert len({row.receipt_ref for row in recording.facts if row.receipt_ref}) == 1
    assert all(
        fact.receipt_ref is None or fact.receipt_ref.startswith("receipt-")
        for fact in recording.facts
    )
    assert sorted(fact.relative_ms for fact in recording.facts) == [
        fact.relative_ms for fact in recording.facts
    ]
    assert all("lab-" not in fact.detail for fact in recording.facts)
