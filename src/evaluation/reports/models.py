"""Typed report format shared by local comparison and exports."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from evaluation.manifest import WorkloadConfig
from evaluation.reports.metrics import Distribution


class Correctness(BaseModel):
    submissions: int
    expected: int
    accepted: int
    jobs: int
    delivered: int
    effects: int
    identities_with_effect: int
    extra_effects: int
    duplicate_identities: int
    missing: int
    unaccepted: int
    accepted_missing: int
    unexpected_events: int
    unexpected_effects: int
    orphan_rows: int
    new_acceptances: int
    duplicate_submissions: int
    ingress_rejects: int
    identity_conflicts: int
    attempts: int
    proxy_calls: int
    assigned_losses: int
    injected_losses: int
    expected_baseline_extra: int
    dead: int
    dead_entries: int
    pending: int
    late_observations: int
    stale_acknowledgments_accepted: int | None
    outstanding_leases: int
    retries_before_due: int


class Performance(BaseModel):
    elapsed_seconds: float
    submission_seconds: float
    drain_seconds: float
    throughput: float | None
    offered_rate: float | None
    delivery_success_pct: float | None
    effect_coverage_pct: float | None
    retry_amplification: float | None
    retry_excess: float | None
    dead_letter_pct: float | None
    end_to_end: Distribution
    api_http: Distribution
    receiver_http: Distribution
    claim: Distribution
    pool_checkout: Distribution
    schedule_drift: Distribution
    retry_lateness: Distribution
    transient_statuses: dict[str, int]


class Resources(BaseModel):
    samples: int
    peak_active: int | None
    peak_due: int | None
    peak_delayed: int | None
    peak_leased: int | None
    peak_dead: int | None
    average_host_cpu_pct: float | None
    cpu_pct_by_role: dict[str, float | None]
    peak_rss_mib_by_role: dict[str, float | None]
    peak_app_rss_mib: float | None
    min_available_mib: float | None
    peak_blocked: int | None
    blocked_samples: int
    backlog_recovery_seconds: float | None = None
    worker_recovery_seconds: float | None = None
    tenant_fairness: float | None = None
    cross_tenant_disclosures: int | None = None


class RunReport(BaseModel):
    schema_version: Literal[1] = 1
    run_id: str
    pair_id: str
    profile: str
    variant: str
    status: str
    verdict: str
    workload_sha256: str
    revision: str | None = None
    dirty: bool | None = None
    config: WorkloadConfig | None = None
    host: dict[str, Any] | None = None
    database_revision: str | None = None
    correctness: Correctness | None = None
    performance: Performance | None = None
    resources: Resources | None = None
    source_hashes: dict[str, str]
    findings: list[str]
    limitations: list[str]


class PairedCall(BaseModel):
    call: int
    committed: bool
    dropped: bool
    receipt_ref: str | None
    reservation_ref: str | None
    elapsed_ms: float


class PairedLane(BaseModel):
    variant: str
    claim_count: int
    effects: int
    calls: list[PairedCall]


class PairedDemo(BaseModel):
    event_ref: str
    baseline: PairedLane
    candidate: PairedLane


class PairReport(BaseModel):
    schema_version: Literal[1] = 1
    pair_id: str
    status: str
    preset: str
    seed: int
    workload_sha256: str
    baseline: RunReport | None
    candidate: RunReport | None
    comparable: bool
    verified: bool
    findings: list[str]
    deltas: dict[str, float | None]
    demo: PairedDemo | None
