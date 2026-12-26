"""Runs lives against one copy of the integration. Started by ``fleet.py``.

Reads one plan per line on standard input and prints one result per line. The
copy under test comes first on ``sys.path``, so any release can be tested by
the simulator of today.
"""

from __future__ import annotations

import json
import logging
import sys
import warnings
from pathlib import Path


def main() -> None:
    integration = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(integration))
    warnings.simplefilter("ignore")
    logging.basicConfig(handlers=[logging.NullHandler()])
    import homeassistant.components.automation
    import homeassistant.components.binary_sensor
    import homeassistant.components.event
    import homeassistant.components.sensor
    import homeassistant.components.websocket_api  # noqa: F401 - their clocks are taken over too

    from tests_sim.world import take_over_clocks

    take_over_clocks()
    import custom_components.ukraine_alarm_pro.config_flow

    assert Path(custom_components.__path__[0]).parent == integration
    from tests_sim.life import run_life
    from tests_sim.mutants import broken_on_purpose

    results = sys.stdout
    sys.stdout = sys.stderr
    for line in sys.stdin:
        plan = json.loads(line)
        with broken_on_purpose(plan.get("mutant")):
            result = run_life(plan)
        print(json.dumps(result, default=str), file=results, flush=True)


if __name__ == "__main__":
    main()
