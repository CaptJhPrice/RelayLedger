import type { Models } from "../../api/client";

type JsonObject = Record<string, unknown>;
function object(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function integer(value: unknown, max = 1000000): value is number {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= 0 &&
    value <= max
  );
}
function string(value: unknown, max = 512): value is string {
  return typeof value === "string" && value.length <= max;
}
function digest(value: unknown): value is string {
  return typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
}
export function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (object(value))
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .map((key) => [key, canonical(value[key])]),
    );
  return value;
}

export async function validateRecording(
  value: unknown,
): Promise<Models["RecordingEnvelope"]> {
  if (!object(value) || !digest(value.sha256) || !object(value.recording))
    throw new Error("Invalid recording envelope");
  const r = value.recording;
  if (
    r.schema_version !== 1 ||
    r.label !== "Recorded synthetic run" ||
    !string(r.run_ref, 32) ||
    !string(r.scenario, 64) ||
    !integer(r.seed, 2147483647) ||
    !string(r.status, 16) ||
    !string(r.revision, 64) ||
    typeof r.dirty !== "boolean" ||
    !digest(r.source_report_sha256) ||
    !digest(r.source_manifest_sha256) ||
    ![r.events, r.attempts, r.delivered, r.reservations].every((n) =>
      integer(n),
    ) ||
    !Array.isArray(r.facts) ||
    r.facts.length > 768
  )
    throw new Error("Invalid recording metadata");
  let previous = 0;
  const keys = new Set<string>();
  for (const fact of r.facts) {
    if (
      !object(fact) ||
      !string(fact.key, 96) ||
      keys.has(fact.key) ||
      !["sender", "receiver"].includes(String(fact.track)) ||
      !string(fact.title, 128) ||
      !string(fact.detail, 4000) ||
      !integer(fact.relative_ms, 300000) ||
      fact.relative_ms < previous
    )
      throw new Error("Invalid recording order or fact");
    for (const field of ["generation", "attempt", "retry_due_ms"])
      if (fact[field] != null && !integer(fact[field]))
        throw new Error("Invalid recorded number");
    for (const field of ["worker_ref", "receipt_ref"])
      if (fact[field] != null && !string(fact[field], 64))
        throw new Error("Invalid recorded reference");
    previous = fact.relative_ms;
    keys.add(fact.key);
  }
  if ((await recordingDigest(r)) !== value.sha256)
    throw new Error("Recording digest mismatch");
  return value as unknown as Models["RecordingEnvelope"];
}

export async function recordingDigest(value: unknown): Promise<string> {
  const bytes = new TextEncoder().encode(JSON.stringify(canonical(value)));
  const hash = Array.from(
    new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
  )
    .map((n) => n.toString(16).padStart(2, "0"))
    .join("");
  return hash;
}
