"""Execute a dedicated bounded local controlled scenario."""

import argparse
import asyncio
import json
from uuid import NAMESPACE_URL, uuid5

from evaluation.coordination import available as evaluation_available
from lab.coordinator import RunRequest, Scenario
from lab.runner import free_ports, run_scenario
from relayledger.settings import Settings


async def main_async(scenario: Scenario, seed: int, timeout: int) -> None:
    if not evaluation_available():
        raise RuntimeError("An evaluation is already active")
    api, sink, proxy = free_ports()
    settings = Settings(
        profile="lab", lab_enabled=True, api_port=api, sink_port=sink, proxy_port=proxy
    )
    owner = uuid5(NAMESPACE_URL, "relayledger/lab/principal/a-operator")
    result = await run_scenario(
        settings, owner, RunRequest(scenario=scenario, seed=seed, timeout_seconds=timeout)
    )
    print(
        json.dumps(
            {
                "run_id": result["run_id"],
                "status": result["status"],
                "scenario": result["scenario"],
            },
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Scenario, choices=list(Scenario), required=True)
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()
    asyncio.run(
        main_async(args.scenario, args.seed, args.timeout), loop_factory=asyncio.SelectorEventLoop
    )


if __name__ == "__main__":
    main()
