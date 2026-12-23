# Security

RelayLedger is a local synthetic exercise. Restrict all application listeners to loopback, use isolated database profiles and separate runtime credentials, and never use real bookings. Keep vulnerability reports in a private owner-controlled channel with a sanitized reproduction, affected revision, expected/observed behavior and impact. Do not include secrets or real personal information. Follow the [threat model](docs/security/threat-model.md) and [system security review](docs/security/review.md).

The repository remains private. Runtime credentials, owner-local backup material, raw runs and private teaching notes are ignored. `tools/rl.py check RL-15-03` scans reachable Git paths and blobs for forbidden storage, common token formats and exact current local credential values, and reports only rule and path for a finding. Commit author metadata requires a separate review if the owner later requests public visibility. No public release or remote runner is enabled.
