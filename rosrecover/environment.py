"""
ROSRecover Environment v3 — with curriculum, structured observations,
dynamic scenario variation, line hints, and node graph.
"""
import os
import re
import ast
import sys
import tempfile
import importlib.util
import random
from typing import Tuple, List, Dict

from .models import Action, Observation, State
from .scenarios import SCENARIOS

# ── Difficulty tiers ───────────────────────────────────────────────────────────
DIFFICULTY_ORDER = ["easy", "medium", "hard"]
WINS_TO_ADVANCE = 2   # wins at current difficulty before leveling up

# ── Dynamic bug variation — slight random permutation per episode ──────────────
TOPIC_VARIANTS = {
    "/odom":        ["/odometry_data", "/robot_odom", "/odom_raw"],
    "/cmd_vel":     ["/velocity_cmd",  "/drive_cmd",  "/base_cmd_vel"],
    "/scan":        ["/laser_scan",    "/lidar_data", "/scan_raw"],
    "/temperature": ["/temp",          "/sensor_temp","/temperature_data"],
}

FRAME_VARIANTS = {
    "base_link": ["robot_base", "body_link", "base_frame"],
}

# ── ROS2 docs ─────────────────────────────────────────────────────────────────
ROS_DOCS = {
    "qos": """ROS2 QoS Profiles:
  qos_profile_sensor_data — LaserScan, Image, PointCloud2 (BEST_EFFORT)
  qos_profile_default     — commands, reliable topics
  Usage: from rclpy.qos import qos_profile_sensor_data""",

    "twist": """geometry_msgs/Twist fields for ground robots:
  msg.linear.x   = forward speed (m/s)   ← USE THIS
  msg.linear.z   = vertical (not used for ground robots)
  msg.angular.z  = yaw/turn rate (rad/s) ← USE THIS
  msg.angular.x  = roll (not used)""",

    "tf2": """TF2 TransformStamped:
  header.frame_id   = parent frame (e.g. 'world', 'odom')
  child_frame_id    = child  frame (e.g. 'base_link')
  rotation.w = 1.0, x=y=z=0.0  → identity (no rotation)""",

    "params": """ROS2 Parameters — always declare before use:
  self.declare_parameter('name', default_value)  ← FIRST
  value = self.get_parameter('name').value       ← SECOND
  Types: str='text', int=3, float=1.0, positive values only for timeouts""",

    "topics": """Standard ROS2 topic names:
  /odom          → nav_msgs/Odometry
  /scan          → sensor_msgs/LaserScan (needs qos_profile_sensor_data)
  /cmd_vel       → geometry_msgs/Twist
  /camera/image_raw → sensor_msgs/Image
  /chatter       → std_msgs/String""",

    "lifecycle": """ROS2 LifecycleNode transitions:
  on_configure → CREATE publishers/subscribers here
  on_activate  → START data flow (do NOT create publishers here)
  on_deactivate→ STOP data flow
  Return: TransitionCallbackReturn.SUCCESS""",

    "executor": """ROS2 multi-node execution:
  MultiThreadedExecutor  ← for multiple nodes
  executor.add_node(node1); executor.add_node(node2)
  executor.spin()""",

    "actions": """ROS2 Action Server execute_callback:
  1. feedback = MyAction.Feedback(); goal_handle.publish_feedback(feedback)
  2. goal_handle.succeed()
  3. result = MyAction.Result(); return result""",

    "services": """ROS2 Service callback must RETURN response:
  def callback(self, request, response):
      response.sum = request.a + request.b  # AddTwoInts field is 'sum'
      return response   ← REQUIRED""",
}


class ROSRecoverEnvironment:

    def __init__(self):
        self._state: State | None = None
        self._workdir: str = tempfile.mkdtemp(prefix="rosrecover_")
        # Curriculum state (persists across episodes)
        self._curriculum_level: int = 0   # 0=easy,1=medium,2=hard
        self._wins_at_level: int = 0

    # ── Public API ─────────────────────────────────────────────────────────────

    def reset(self) -> Tuple[Observation, State]:
        level = self._curriculum_level
        target_difficulty = DIFFICULTY_ORDER[min(level, 2)]

        # Pick a random scenario at the current curriculum difficulty
        pool = [s for s in SCENARIOS if s.get("difficulty") == target_difficulty]
        if not pool:
            pool = SCENARIOS   # fallback
        scenario = random.choice(pool)

        # Apply dynamic variation to make each run slightly different
        node_code, variations = self._apply_variation(scenario["node_code"])
        bugs = list(scenario["bugs"]) + [f"(variant) {v}" for v in variations]

        self._write_file("node.py", node_code)
        self._write_file("test_node.py", scenario["test_code"])

        passed, total = self._run_tests()
        line_hints = self._detect_line_hints(node_code)
        node_graph = self._extract_node_graph(node_code)

        self._state = State(
            scenario_id=scenario["id"],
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
            curriculum_level=level,
            wins_at_level=self._wins_at_level,
        )

        obs = Observation(
            tool_used="reset",
            output=(
                f"╔══ ROSRecover [{target_difficulty.upper()}] — Level {level+1} ══╗\n"
                f"Task: {scenario['description']}\n"
                f"Bugs: {len(bugs)} injected. Find and fix all of them.\n\n"
                f"Tools: read_file | run_tests | edit_file | list_bugs | ros_docs\n"
                f"⚡ Fewer steps = higher reward. Think before acting!\n"
                f"Tests: {passed}/{total} passing\n"
                f"Suspected lines: {line_hints}"
            ),
            tests_passed=passed,
            tests_total=total,
            tests_output="",
            line_hints=line_hints,
            node_graph=node_graph,
            step=0,
            done=False,
            difficulty=target_difficulty,
            curriculum_level=level,
        )
        return obs, self._state

    def step(self, action: Action) -> Tuple[Observation, float, bool, State]:
        if self._state is None:
            raise RuntimeError("Call reset() first")

        self._state.step += 1
        tool = action.tool.strip().lower()
        args = action.args or {}

        # Log the agent's thought if present
        thought_note = f"💭 Thought: {action.thought}\n\n" if action.thought.strip() else ""
        tool_output = self._dispatch_tool(tool, args)

        passed, total = self._run_tests()
        self._state.tests_passed = passed
        self._state.tests_total = total

        reward = self._compute_reward(passed, total, tool)
        done = (passed == total) or (self._state.step >= self._state.max_steps)
        self._state.done = done

        # Curriculum progression
        if done and passed == total:
            self._wins_at_level += 1
            if self._wins_at_level >= WINS_TO_ADVANCE and self._curriculum_level < 2:
                self._curriculum_level += 1
                self._wins_at_level = 0

        suffix = ""
        if passed == total:
            suffix = f"\n\n✅ ALL PASS! {self._efficiency_label()} | Reward: {reward:.3f}"
            if self._curriculum_level > self._state.curriculum_level:
                suffix += f"\n🎓 LEVELED UP → {DIFFICULTY_ORDER[self._curriculum_level].upper()}"
        elif done:
            suffix = f"\n\n⏰ Time out. {passed}/{total} tests. Reward: {reward:.3f}"

        node_code = self._read_file("node.py")
        line_hints = self._detect_line_hints(node_code)
        node_graph = self._extract_node_graph(node_code)

        obs = Observation(
            tool_used=tool,
            output=thought_note + tool_output + suffix,
            tests_passed=passed,
            tests_total=total,
            tests_output=self._get_tests_detail(),
            line_hints=line_hints,
            node_graph=node_graph,
            step=self._state.step,
            done=done,
            difficulty=self._state.difficulty,
            curriculum_level=self._state.curriculum_level,
        )
        return obs, reward, done, self._state

    def state(self) -> State:
        if self._state is None:
            raise RuntimeError("Call reset() first")
        return self._state

    # ── Tool dispatch ──────────────────────────────────────────────────────────

    def _dispatch_tool(self, tool: str, args: dict) -> str:
        if tool == "read_file":
            return self._tool_read_file()
        elif tool == "run_tests":
            return self._get_tests_detail()
        elif tool == "edit_file":
            return self._tool_edit_file(args)
        elif tool == "list_bugs":
            return self._tool_list_bugs()
        elif tool == "ros_docs":
            return self._tool_ros_docs(args)
        else:
            return f"Unknown tool '{tool}'. Use: read_file, run_tests, edit_file, list_bugs, ros_docs"

    def _tool_read_file(self) -> str:
        code = self._read_file("node.py")
        lines = code.split('\n')
        return "=== node.py ===\n" + '\n'.join(f"{i+1:3}: {l}" for i, l in enumerate(lines))

    def _tool_edit_file(self, args: dict) -> str:
        old = args.get("old_code", "")
        new = args.get("new_code", "")
        if not old or not new:
            return "Error: need 'old_code' and 'new_code'"
        current = self._read_file("node.py")
        if old not in current:
            return f"❌ Exact match not found. Use read_file to see current content."
        self._write_file("node.py", current.replace(old, new, 1))
        self._state.node_code = current.replace(old, new, 1)
        return "✏️ Edit applied. Run run_tests to verify."

    def _tool_list_bugs(self) -> str:
        bugs = self._state.bugs_injected
        return "💡 Bug hints (-5% reward):\n" + "\n".join(f"  {i+1}. {b}" for i, b in enumerate(bugs))

    def _tool_ros_docs(self, args: dict) -> str:
        topic = args.get("topic", "").lower().strip()
        if topic in ROS_DOCS:
            return f"📚 ROS2 Docs [{topic}]:\n\n{ROS_DOCS[topic]}"
        return f"Topics: {', '.join(ROS_DOCS.keys())}"

    # ── Dynamic variation ──────────────────────────────────────────────────────

    def _apply_variation(self, code: str) -> Tuple[str, List[str]]:
        """Randomly swap topic names / frame IDs to prevent memorisation."""
        variations = []
        # 50% chance to apply a variation per run
        if random.random() < 0.5:
            return code, variations
        for correct, wrongs in TOPIC_VARIANTS.items():
            if correct in code and random.random() < 0.4:
                # The buggy topic is already wrong in the scenario, we vary which wrong one
                wrong = random.choice(wrongs)
                # Only vary if the wrong value is already in code (the bug)
                for w in wrongs:
                    if w in code and w != wrong:
                        code = code.replace(w, wrong, 1)
                        variations.append(f"topic variant: {w} → {wrong}")
                        break
        return code, variations

    # ── Structured analysis ────────────────────────────────────────────────────

    def _detect_line_hints(self, code: str) -> List[int]:
        """Return line numbers likely containing bugs (heuristic)."""
        hints = []
        patterns = [
            r"'[^']*_data'",         # /odometry_data style wrong topics
            r"qos_profile_default",  # wrong QoS
            r"\.linear\.z\s*=",     # wrong twist axis
            r"\.angular\.x\s*=",    # wrong twist axis
            r"robot_base",           # wrong frame
            r"rotation\.w\s*=\s*0", # invalid quaternion
            r"get_parameter\(.*\)",  # possibly before declare
            r"'three'",              # string instead of int
            r"response\.result",     # wrong service field
            r"pass\s*$",             # empty callback
            r"SingleThreadedExecutor",  # wrong executor
            r"1000[,)]",             # timer in ms not seconds
        ]
        for i, line in enumerate(code.split('\n'), start=1):
            for pat in patterns:
                if re.search(pat, line):
                    hints.append(i)
                    break
        return hints[:5]  # max 5 hints

    def _extract_node_graph(self, code: str) -> Dict:
        """Extract topic names the node publishes/subscribes to."""
        publishers = re.findall(r"create_publisher\([^,]+,\s*'([^']+)'", code)
        subscribers = re.findall(r"create_subscription\([^,]+,\s*'([^']+)'", code)
        services = re.findall(r"create_service\([^,]+,\s*'([^']+)'", code)
        return {
            "publishes": publishers,
            "subscribes": subscribers,
            "services": services,
        }

    # ── File helpers ───────────────────────────────────────────────────────────

    def _write_file(self, name: str, content: str):
        with open(os.path.join(self._workdir, name), "w") as f:
            f.write(content)

    def _read_file(self, name: str) -> str:
        with open(os.path.join(self._workdir, name)) as f:
            return f.read()

    # ── Test runner ────────────────────────────────────────────────────────────

    def _run_tests(self) -> Tuple[int, int]:
        original = os.getcwd()
        try:
            os.chdir(self._workdir)
            spec = importlib.util.spec_from_file_location(
                f"test_node_{id(self)}", os.path.join(self._workdir, "test_node.py")
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            tests = module.TESTS
            passed = sum(1 for t in tests if self._safe_test(t)[0])
            return passed, len(tests)
        except Exception:
            return 0, 3
        finally:
            os.chdir(original)

    def _get_tests_detail(self) -> str:
        original = os.getcwd()
        try:
            os.chdir(self._workdir)
            spec = importlib.util.spec_from_file_location(
                f"test_node_{id(self)}", os.path.join(self._workdir, "test_node.py")
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            lines = []
            for t in module.TESTS:
                ok, msg = self._safe_test(t)
                lines.append(f"  {'✅' if ok else '❌'} {t.__name__}: {msg}")
            return "=== Test Results ===\n" + "\n".join(lines)
        except Exception as e:
            return f"Test load error: {e}"
        finally:
            os.chdir(original)

    def _safe_test(self, fn):
        try:
            return fn()
        except Exception as e:
            return False, f"ERROR: {e}"

    # ── Reward ─────────────────────────────────────────────────────────────────

    def _compute_reward(self, passed: int, total: int, tool: str) -> float:
        if total == 0:
            return 0.0
        base = passed / total
        efficiency = 1.0
        if passed == total:
            s = self._state.step
            efficiency = 1.0 if s <= 3 else 0.90 if s <= 5 else 0.75 if s <= 7 else 0.60
        reward = base * efficiency
        if tool == "list_bugs":
            reward = max(0.0, reward - 0.05)
        if self._state.step >= self._state.max_steps and passed < total:
            reward *= 0.5
        return round(reward, 4)

    def _efficiency_label(self) -> str:
        s = self._state.step
        return "🏆 PERFECT" if s <= 3 else "⭐ GREAT" if s <= 5 else "👍 GOOD" if s <= 7 else "✅ Solved"
