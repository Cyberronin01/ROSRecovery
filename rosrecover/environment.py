"""
ROSRecover Environment v2 (OpenEnv Native)
Inherits from openenv.core.env_server.Environment for standard compliance.
"""
import os
import re
import sys
import tempfile
import importlib.util
import random
from typing import Tuple, List, Dict, Any, Optional

from openenv.core.env_server import Environment
from .models import Action, Observation, State
from .scenarios import SCENARIOS

# ── Tier definitions ────────────────────────────────────────────────────────
DIFFICULTY_ORDER = ["easy", "medium", "hard"]
WINS_TO_ADVANCE = 2

TOPIC_VARIANTS = {
    "/odom":        ["/odometry_data", "/robot_odom", "/odom_raw"],
    "/cmd_vel":     ["/velocity_cmd",  "/drive_cmd",  "/base_cmd_vel"],
    "/scan":        ["/laser_scan",    "/lidar_data", "/scan_raw"],
    "/temperature": ["/temp",          "/sensor_temp", "/temperature_data"],
}

FRAME_VARIANTS = {
    "base_link": ["robot_base", "body_link", "base_frame"],
}

ROS_DOCS = {
    "qos":       "ROS2 QoS Profiles: qos_profile_sensor_data (BEST_EFFORT), qos_profile_default (RELIABLE).",
    "twist":     "geometry_msgs/Twist: linear.x (forward), angular.z (yaw).",
    "tf2":       "TF2: header.frame_id (parent), child_frame_id (child).",
    "params":    "Declare parameters before use: self.declare_parameter('name', default).",
    "topics":    "/odom (nav_msgs/Odometry), /scan (sensor_msgs/LaserScan), /cmd_vel (geometry_msgs/Twist).",
    "lifecycle": "Lifecycle: on_configure creates publishers; on_activate starts them.",
    "executor":  "Multi-node: use MultiThreadedExecutor + executor.add_node().",
    "actions":   "ActionServer: must call goal_handle.publish_feedback() and goal_handle.succeed().",
    "services":  "Services: callback must return response; AddTwoInts uses response.sum (not result).",
}


class ROSRecoverEnvironment(Environment):
    """OpenEnv-native ROSRecover environment."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._internal_state: Optional[State] = None
        self._workdir: str = tempfile.mkdtemp(prefix="rosrecover_v2_")
        self._curriculum_level: int = 0
        self._wins_at_level: int = 0

    @property
    def state(self) -> State:
        if self._internal_state is None:
            raise RuntimeError("Call reset() first")
        return self._internal_state

    # ── Public API ───────────────────────────────────────────────────────────

    def reset(self, seed: Optional[int] = None, episode_id: Optional[str] = None, **kwargs) -> Observation:
        if seed is not None:
            random.seed(seed)

        target_difficulty = DIFFICULTY_ORDER[min(self._curriculum_level, 2)]
        pool = [s for s in SCENARIOS if s.get("difficulty") == target_difficulty] or SCENARIOS
        scenario = random.choice(pool)

        node_code, variations = self._apply_variation(scenario["node_code"])
        bugs = list(scenario["bugs"]) + [f"(variant) {v}" for v in variations]

        self._write_file("node.py", node_code)
        self._write_file("test_node.py", scenario["test_code"])

        passed, total = self._run_tests()
        line_hints = self._detect_line_hints(node_code)
        node_graph = self._extract_node_graph(node_code)

        self._internal_state = State(
            episode_id=episode_id or f"ep_{scenario['id']}_{random.randint(1000, 9999)}",
            step_count=0,
            scenario_id=str(scenario["id"]),
            node_filename="node.py",
            node_code=node_code,
            test_code=scenario["test_code"],
            bugs_injected=bugs,
            difficulty=target_difficulty,
            step=0,
            max_steps=10,
            done=False,
            tests_passed=passed,
            tests_total=total,
            curriculum_level=self._curriculum_level,
            wins_at_level=self._wins_at_level,
        )

        return Observation(
            tool_used="reset",
            output=(
                f"╔══ ROSRecover v2 [OPENENV NATIVE] ══╗\n"
                f"Difficulty: {target_difficulty.upper()}\n"
                f"Task: {scenario['description']}\n"
                f"Bugs: {len(bugs)} injected.\n"
                f"Tests: {passed}/{total} passing\n"
            ),
            done=False,
            reward=0.0,
            tests_passed=passed,
            tests_total=total,
            tests_output="",
            line_hints=line_hints,
            node_graph=node_graph,
            step=0,
            difficulty=target_difficulty,
            curriculum_level=self._curriculum_level,
        )

    def step(self, action: Action, timeout_s: Optional[float] = None, **kwargs) -> Observation:
        if self._internal_state is None:
            raise RuntimeError("Call reset() first")

        self._internal_state.step += 1
        self._internal_state.step_count += 1

        tool = action.tool.strip().lower()
        args = action.args or {}

        thought_note = f"💭 Thought: {action.thought}\n\n" if action.thought.strip() else ""
        tool_output = self._dispatch_tool(tool, args)

        # Load tests once and reuse both for count and detail
        module = self._load_test_module()
        passed, total, tests_detail = self._evaluate_tests(module)
        self._internal_state.tests_passed = passed
        self._internal_state.tests_total = total

        reward = self._compute_reward(passed, total, tool)
        done = (passed == total) or (self._internal_state.step >= self._internal_state.max_steps)
        self._internal_state.done = done

        if done and passed == total:
            self._wins_at_level += 1
            if self._wins_at_level >= WINS_TO_ADVANCE and self._curriculum_level < 2:
                self._curriculum_level += 1
                self._wins_at_level = 0

        suffix = f"\n\n✅ ALL PASS! Reward: {reward:.3f}" if passed == total else ""
        if done and passed < total:
            suffix = f"\n\n⏰ Time out. Reward: {reward:.3f}"

        return Observation(
            tool_used=tool,
            output=thought_note + tool_output + suffix,
            done=done,
            reward=reward,
            tests_passed=passed,
            tests_total=total,
            tests_output=tests_detail,
            line_hints=self._detect_line_hints(self._read_file("node.py")),
            node_graph=self._extract_node_graph(self._read_file("node.py")),
            step=self._internal_state.step,
            difficulty=self._internal_state.difficulty,
            curriculum_level=self._internal_state.curriculum_level,
        )

    # ── Tool dispatch ────────────────────────────────────────────────────────

    def _dispatch_tool(self, tool: str, args: dict) -> str:
        if tool == "read_file":  return self._tool_read_file()
        if tool == "run_tests":  return self._get_tests_detail()
        if tool == "edit_file":  return self._tool_edit_file(args)
        if tool == "list_bugs":  return self._tool_list_bugs()
        if tool == "ros_docs":   return self._tool_ros_docs(args)
        return f"Unknown tool '{tool}'. Available: read_file, run_tests, edit_file, ros_docs, list_bugs."

    def _tool_read_file(self) -> str:
        code = self._read_file("node.py")
        return "=== node.py ===\n" + "\n".join(f"{i+1:3}: {l}" for i, l in enumerate(code.split("\n")))

    def _tool_edit_file(self, args: dict) -> str:
        old, new = args.get("old_code", ""), args.get("new_code", "")
        current = self._read_file("node.py")
        if old not in current:
            return "❌ Match not found. Use read_file to copy the exact string."
        self._write_file("node.py", current.replace(old, new, 1))
        return "✏️ Edit applied."

    def _tool_list_bugs(self) -> str:
        return "💡 Bugs:\n" + "\n".join(f"  - {b}" for b in self._internal_state.bugs_injected)

    def _tool_ros_docs(self, args: dict) -> str:
        topic = args.get("topic", "").lower().strip()
        return f"📚 Docs [{topic}]: {ROS_DOCS.get(topic, 'Not found. Try: qos, twist, tf2, params, topics, lifecycle, executor, actions, services.')}"

    # ── Test evaluation (single load per call) ───────────────────────────────

    def _load_test_module(self):
        """Dynamically load test_node.py once per invocation."""
        orig = os.getcwd()
        try:
            os.chdir(self._workdir)
            spec = importlib.util.spec_from_file_location(
                f"test_node_{id(self)}", os.path.join(self._workdir, "test_node.py")
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        except Exception:
            return None
        finally:
            os.chdir(orig)

    def _evaluate_tests(self, module) -> Tuple[int, int, str]:
        """Run all tests from an already-loaded module, return (passed, total, detail_str)."""
        if module is None:
            return 0, 3, "Error loading test module."
        
        orig = os.getcwd()
        try:
            os.chdir(self._workdir)
            lines = []
            passed = 0
            for t in module.TESTS:
                ok, msg = self._safe_test(t)
                if ok:
                    passed += 1
                lines.append(f"  {'✅' if ok else '❌'} {t.__name__}: {msg}")
            detail = "=== Test Results ===\n" + "\n".join(lines)
            return passed, len(module.TESTS), detail
        finally:
            os.chdir(orig)

    def _run_tests(self) -> Tuple[int, int]:
        module = self._load_test_module()
        if module is None:
            return 0, 3
        passed = sum(1 for t in module.TESTS if self._safe_test(t)[0])
        return passed, len(module.TESTS)

    def _get_tests_detail(self) -> str:
        module = self._load_test_module()
        _, _, detail = self._evaluate_tests(module)
        return detail

    def _safe_test(self, fn) -> Tuple[bool, str]:
        try:
            return fn()
        except Exception as e:
            return False, f"ERROR: {e}"

    # ── Reward ───────────────────────────────────────────────────────────────

    def _compute_reward(self, passed: int, total: int, tool: str) -> float:
        if total == 0:
            return 0.0
        base = passed / total
        efficiency = 1.0
        if passed == total:
            s = self._internal_state.step
            efficiency = 1.0 if s <= 3 else 0.90 if s <= 5 else 0.75 if s <= 7 else 0.60
        reward = base * efficiency
        if tool == "list_bugs":
            reward = max(0.0, reward - 0.05)
        if self._internal_state.step >= self._internal_state.max_steps and passed < total:
            reward *= 0.5
        return round(reward, 4)

    # ── Variation & analysis ─────────────────────────────────────────────────

    def _apply_variation(self, code: str):
        variations = []
        if random.random() < 0.5:
            return code, variations
        for k, v in TOPIC_VARIANTS.items():
            for w in v:
                if w in code:
                    target = random.choice(v)
                    code = code.replace(w, target, 1)
                    variations.append(f"{w}->{target}")
                    break
        return code, variations

    def _detect_line_hints(self, code: str) -> List[int]:
        hints = []
        patterns = [r"data", r"qos", r"Twist", r"declare", r"robot_base"]
        for i, line in enumerate(code.split("\n"), 1):
            if any(re.search(p, line) for p in patterns):
                hints.append(i)
        return hints[:5]

    def _extract_node_graph(self, code: str) -> Dict[str, Any]:
        pubs = re.findall(r"create_publisher\([^,]+,\s*'([^']+)'", code)
        subs = re.findall(r"create_subscription\([^,]+,\s*'([^']+)'", code)
        return {"publishes": pubs, "subscribes": subs}

    # ── File I/O ─────────────────────────────────────────────────────────────

    def _write_file(self, name: str, code: str):
        with open(os.path.join(self._workdir, name), "w") as f:
            f.write(code)

    def _read_file(self, name: str) -> str:
        with open(os.path.join(self._workdir, name)) as f:
            return f.read()
