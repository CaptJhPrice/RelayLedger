# RelayLedger

A local webhook delivery platform and independent synthetic booking receiver. The project targets Windows with native Python, PostgreSQL and React, using a zero-cost toolchain.

## Development status

The implementation contract and evidence register live in [.project](.project). Setup, API, reliability and benchmark results will be documented as verified. The application is under construction.

- [Architecture](docs/architecture/)
- [Development](docs/development/)
- [API](docs/api/)
- [Security](docs/security/)
- [Benchmarks](docs/benchmarks/)
- [Demonstrations](docs/demonstrations/)

No real bookings or external webhook destinations are used.

## Verified starting point

The sender API now accepts signed synthetic events, commits immutable events and jobs and exposes signed producer status. See [local setup and API](docs/development/toolchain.md) and [signed examples](docs/api/contracts.md). Receiver and worker features are being implemented next.
