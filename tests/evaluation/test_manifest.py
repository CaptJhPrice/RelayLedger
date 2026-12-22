from collections import Counter

import pytest

from evaluation.manifest import WorkloadConfig, generate
from evaluation.naive import create_naive_receiver
from relayledger.settings import Settings
from relayledger.signing import digest
from tools.producer import booking_bytes


def test_reference_manifest_exact_repeated_inputs_and_matched_hash():
    workload = generate(WorkloadConfig(preset="reference", seed=42))
    assert len(workload.submissions) == 10000 and len(workload.identities) == 9000
    counts = Counter(row.event_id for row in workload.submissions)
    assert Counter(counts.values()) == {1: 8000, 2: 1000}
    assert len({row.booking_ref for row in workload.identities}) == 9000
    assert all(
        digest(booking_bytes(row.event_id)) == row.payload_sha256 for row in workload.identities
    )
    assert workload.sha256 == generate(WorkloadConfig(preset="reference", seed=42)).sha256
    assert workload.sha256 != generate(WorkloadConfig(preset="reference", seed=43)).sha256
    assert [row.scheduled_us for row in workload.submissions[:3]] == [0, 50000, 100000]


def test_smoke_guarantees_loss_and_naive_factory_denies_normal_profiles():
    smoke = generate(WorkloadConfig(preset="smoke", loss_rate=0))
    assert len(smoke.identities) == 90 and len(smoke.submissions) == 100
    assert smoke.assigned_losses == 1
    for settings in (
        Settings(profile="demo"),
        Settings(profile="candidate", lab_enabled=True),
        Settings(profile="baseline"),
    ):
        with pytest.raises(ValueError, match="baseline fixture"):
            create_naive_receiver(settings)


def test_naive_schema_exists_only_for_baseline():
    import psycopg

    from relayledger.profiles import Profile

    for name in ("baseline", "candidate", "demo", "test", "queue", "lab", "migration"):
        with Profile(name).connect("migrator") as db:
            found = db.execute("SELECT to_regclass('evaluation_naive.effects')").fetchone()
            assert found is not None and bool(found[0]) == (name == "baseline")
    with (
        Profile("baseline").connect("api") as db,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        db.execute("SELECT count(*) FROM evaluation_naive.effects")
    with Profile("baseline").connect("evaluator") as db:
        assert db.execute("SELECT count(*) FROM evaluation_naive.effects").fetchone() is not None
