---
title: ROSRecover
emoji: 🤖
colorFrom: blue
colorTo: green
sdk: docker
pinned: false
---

# ROSRecover 🤖🪲

**ROSRecover** is an agentic Reinforcement Learning environment built for the OpenEnv Hackathon. It tasks an LLM agent with acting as a software debugger to diagnose, fix, and verify broken ROS2 Python nodes.

## 🌟 Real-World Motivation
Robotics software is notoriously difficult to debug. ROS2 systems involve distributed nodes, complex QoS profiles, TF2 transform trees, and multi-threaded executors. When a robot fails in the field, diagnosing whether it's a misnamed topic, an inverted twist axis, or an invalid quaternion can take hours. 

**ROSRecover** models this genuine software engineering task. It evaluates whether frontier LLMs can step into a codebase, use command-line-like tools to run tests, parse tracebacks, consult documentation, and patch code autonomously.

## 🛠️ Action & Observation Spaces

The environment follows a Tool-Calling action space designed for ReAct agents.

### Observation Space
A rich, structured JSON response containing:
* `tool_used` (str): The last tool the agent invoked.
* `output` (str): Feedback from the tool (e.g., file contents, test results).
* `tests_passed` / `tests_total` (int): Current success metric.
* `tests_output` (str): Raw string output of the `pytest`-style runner.
* `line_hints` (List[int]): Heuristic detection of suspicious lines (speeds up debugging).
* `node_graph` (Dict): Automatically extracted dictionary of what topics the node publishes/subscribes to.

### Action Space
The agent responds with a JSON object defining its next action:
```json
{
  "thought": "My reasoning for what to do next...",
  "tool": "edit_file",
  "args": {
    "old_code": "self.timer = self.create_timer(1000, cb)",
    "new_code": "self.timer = self.create_timer(1.0, cb)"
  }
}
```
**Available Tools:**
1. `read_file`: View `node.py` with line numbers.
2. `run_tests`: Execute the verification suite and see tracebacks.
3. `edit_file`: Replace string segment `old_code` with `new_code`.
4. `ros_docs`: Look up simulated ROS2 documentation (e.g., args: `{"topic": "qos"}`).
5. `list_bugs`: Provides direct hints but costs a `-0.05` reward penalty.

## 🎯 Tasks & Difficulty Progression
The environment features **10 distinct ROS2 bug scenarios**, dynamically rotated through a curriculum:

* **Level 1 (Easy)**: Basic API mistakes. 
  * *Example*: Velocity axes inverted (`msg.linear.z` instead of `x`). Timer periods in milliseconds instead of seconds.
* **Level 2 (Medium)**: Middleware configuration errors.
  * *Example*: LaserScan subscribers using `qos_profile_default` instead of `qos_profile_sensor_data`. Missing `publish_feedback()` in Action Servers.
* **Level 3 (Hard)**: Lifecycle and Composition logic.
  * *Example*: Missing `on_configure` callbacks. Attempting multi-node composition with a `SingleThreadedExecutor`.

**Dynamic Variation**: To prevent mere memorization, topic names (e.g., `/odom` -> `/odometry_data`) and frame IDs are randomly mutated each episode.

### Meaningful Reward Shaping
The score is continuous `[0.0 - 1.0]`. 
* **Partial Progress**: `reward = tests_passed / tests_total`
* **Efficiency Bonus**: The score is multiplied by an efficiency factor. Fixing the script in ≤3 steps yields a `1.0` multiplier. Fixing it in 8 steps yields a `0.6` multiplier. The agent is incentivized to reason, not guess.

## 🚀 Setup & Usage Instructions

### 1. Build and Run the Environment (Containerized)
The environment runs completely self-contained in a Docker container (no native ROS2 installation required).
```bash
docker build -t rosrecover .
docker run -d -p 7860:7860 rosrecover
```

### 2. Run the Baseline Inference Agent
The included `inference.py` script implements a robust **ReAct (Reason + Act)** pattern using the HuggingFace OpenAI client wrapper.

```bash
export HF_TOKEN="your_huggingface_token"
export MODEL_NAME="Qwen/Qwen2.5-72B-Instruct"

python inference.py
```

### 3. Baseline Scores
Using `Qwen/Qwen2.5-72B-Instruct`:
* **Success Rate:** 3/3 Episodes
* **Average Steps to Solve:** 2.6 steps
* **Grader Score:** 1.000 

The agent successfully transitions from reading code, forming hypotheses, querying `ros_docs`, applying exact string-replacement patches, and verifying tests until completion.
