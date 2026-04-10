"""
ROSRecover V2 client — OpenEnv EnvClient subclass.
Allows any OpenEnv-compatible RL framework to interact with the environment.
"""
from dataclasses import asdict
from typing import Any

from openenv.core import EnvClient, StepResult

from rosrecover.models import Action, Observation


class ROSRecoverClient(EnvClient[Action, Observation, Any]):
    """HTTP client for the ROSRecover V2 environment."""

    def _step_payload(self, action: Action) -> dict:
        return asdict(action)

    def _parse_result(self, payload: dict) -> StepResult[Observation]:
        obs_data = payload.get("observation", {})
        return StepResult(
            observation=Observation(**obs_data),
            reward=payload.get("reward", 0.0),
            done=payload.get("done", False),
        )

    def _parse_state(self, payload: dict) -> Any:
        return payload
