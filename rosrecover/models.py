"""
ROSRecover V2 — OpenEnv-native models.
Uses dataclasses inherited from openenv.core.env_server base classes.
"""
from typing import Any, Dict, List, Optional
from pydantic import Field

from openenv.core.env_server import (
    Action as BaseAction,
    Observation as BaseObservation,
    State as BaseState,
)

class Action(BaseAction):
    """Agent action: selects a tool and provides arguments + reasoning."""
    tool: str = ""
    args: Dict[str, Any] = Field(default_factory=dict)
    thought: str = ""

class Observation(BaseObservation):
    """Structured observation returned after each action."""
    tool_used: str = ""
    output: str = ""
    # Test state
    tests_passed: int = 0
    tests_total: int = 0
    tests_output: str = ""
    # Structured hints
    line_hints: List[int] = Field(default_factory=list)
    # Node graph summary
    node_graph: Dict[str, Any] = Field(default_factory=dict)
    # Step info
    step: int = 0
    difficulty: str = "easy"
    curriculum_level: int = 0

class State(BaseState):
    """Full environment state — tracks scenario, curriculum and code."""
    scenario_id: str = ""
    node_filename: str = "node.py"
    node_code: str = ""
    test_code: str = ""
    bugs_injected: List[str] = Field(default_factory=list)
    difficulty: str = "easy"
    step: int = 0
    max_steps: int = 10
    done: bool = False
    tests_passed: int = 0
    tests_total: int = 0
    curriculum_level: int = 0
    wins_at_level: int = 0
