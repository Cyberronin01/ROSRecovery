from pydantic import BaseModel
from typing import List, Dict, Any, Optional


class Action(BaseModel):
    """Action the LLM agent takes. Must include a 'thought' (chain-of-thought reasoning)."""
    thought: str = ""        # ReAct: agent's reasoning before acting
    tool: str                # read_file | run_tests | edit_file | list_bugs | ros_docs
    args: Dict[str, Any] = {}


class Observation(BaseModel):
    """Structured observation returned after each action."""
    tool_used: str
    output: str
    # Test state
    tests_passed: int
    tests_total: int
    tests_output: str
    # Structured hints (line numbers of likely issues)
    line_hints: List[int] = []
    # Node graph summary (topics published/subscribed)
    node_graph: Dict[str, Any] = {}
    # Step info
    step: int
    done: bool
    # Curriculum info
    difficulty: str = "easy"
    curriculum_level: int = 0


class State(BaseModel):
    """Full environment state."""
    scenario_id: int
    node_filename: str
    node_code: str
    test_code: str
    bugs_injected: List[str]
    difficulty: str = "medium"
    step: int
    max_steps: int
    done: bool
    tests_passed: int
    tests_total: int
    # Curriculum tracking
    curriculum_level: int = 0     # 0=easy, 1=medium, 2=hard
    wins_at_level: int = 0        # wins needed to advance level
