"""
ROSRecover Inference Script — ReAct Agent
=========================================
"""
import os
import sys
import json
import time
import re
import subprocess

# ── Config ─────────────────────────────────────────────────────────
API_BASE_URL = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME   = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-72B-Instruct")
HF_TOKEN     = os.getenv("HF_TOKEN") or os.getenv("API_KEY")
ENV_URL      = os.getenv("ENV_URL", "https://duskwyng-rosrecover.hf.space")

if not HF_TOKEN:
    print("ERROR: Set HF_TOKEN environment variable first.", file=sys.stderr)
    sys.exit(1)

# ── Auto-install deps ───────────────────────────────────────────────
try:
    from openai import OpenAI
    import httpx
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "openai", "httpx", "-q"])
    from openai import OpenAI
    import httpx

llm    = OpenAI(base_url=API_BASE_URL, api_key=HF_TOKEN)
http   = httpx.Client(timeout=60, base_url=ENV_URL)

# ── Environment client ──────────────────────────────────────────────

def env_reset():
    r = http.post("/reset"); r.raise_for_status(); return r.json()

def env_step(thought: str, tool: str, args: dict = None):
    payload = {"thought": thought, "tool": tool, "args": args or {}}
    r = http.post("/step", json=payload); r.raise_for_status(); return r.json()

def env_health():
    try: return http.get("/health").status_code == 200
    except: return False

# ── ReAct System Prompt ─────────────────────────────────────────────
SYSTEM_PROMPT = """\
You are an expert ROS2 software debugger using the ReAct (Reason+Act) pattern.

You will receive a broken ROS2 Python node and must fix it so all unit tests pass.

## Your tools:
- read_file   → see the full node.py with line numbers
- run_tests   → see which tests pass/fail and why
- edit_file   → fix a bug (args: {"old_code": "...", "new_code": "..."})
- ros_docs    → look up ROS2 docs (args: {"topic": "qos|twist|tf2|params|topics|lifecycle|executor|actions|services"})
- list_bugs   → get hints (penalises reward — avoid if possible)

## ReAct format — always respond with this JSON structure:
{
  "thought": "My step-by-step reasoning: what I observe, what the bug is, what I will do and why",
  "tool": "tool_name",
  "args": {}
}

## Debugging strategy:
1. PLAN: start with read_file + run_tests to understand the situation
2. HYPOTHESISE: identify the failing test(s) and what ROS2 mistake causes them
3. FIX: use edit_file with exact old_code → new_code
4. VERIFY: run_tests again to confirm
5. REPEAT for each remaining bug (there may be 2-3)

## Key ROS2 rules to check:
- LaserScan needs qos_profile_sensor_data (not qos_profile_default)
- Ground robot velocity: linear.x forward, angular.z rotation
- TF2: child_frame_id = 'base_link', rotation.w = 1.0 (identity)
- Parameters: declare_parameter BEFORE get_parameter
- Services: must return response; AddTwoInts uses response.sum
- Lifecycle: create publishers in on_configure, not on_activate
- Multi-node: use MultiThreadedExecutor + executor.add_node()
- Timers: period in SECONDS (1.0 not 1000)

Be concise in thoughts. Fix bugs precisely — copy exact strings from read_file output.
"""


def call_llm(messages: list, attempt: int = 0) -> dict:
    """Call LLM and parse ReAct JSON response."""
    try:
        resp = llm.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            temperature=0.1,
            max_tokens=600,
        )
        content = resp.choices[0].message.content.strip()

        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()

        match = re.search(r'\{.*\}', content, re.DOTALL)
        if match:
            content = match.group(0)

        parsed = json.loads(content)
        parsed.setdefault("thought", "")
        parsed.setdefault("tool", "run_tests")
        parsed.setdefault("args", {})
        return parsed

    except (json.JSONDecodeError, Exception) as e:
        if attempt < 2:
            messages.append({
                "role": "user",
                "content": f"Your last response could not be parsed as JSON. Error: {e}. Please respond ONLY with valid JSON: {{\"thought\": \"...\", \"tool\": \"...\", \"args\": {{}}}}"
            })
            return call_llm(messages, attempt + 1)
        return {"thought": "fallback", "tool": "run_tests", "args": {}}


def format_obs_for_llm(result: dict, step: int) -> str:
    obs = result.get("observation", {})
    parts = [
        f"[Step {step}] Tool: {obs.get('tool_used','')}",
        obs.get("output", "")[:800],
    ]
    if obs.get("tests_output"):
        parts.append(obs["tests_output"][:400])
    if obs.get("line_hints"):
        parts.append(f"⚠️ Suspected bug lines: {obs['line_hints']}")
    if obs.get("node_graph"):
        ng = obs["node_graph"]
        parts.append(f"📡 Node publishes: {ng.get('publishes',[])} subscribes: {ng.get('subscribes',[])}")
    parts.append(f"Progress: {obs.get('tests_passed',0)}/{obs.get('tests_total',0)} tests passing")
    return "\n".join(parts)


def log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)

def log_step(step: int, action: str, reward: float, done: bool, error: str = None) -> None:
    error_val = str(error) if error else "null"
    # Format action to avoid massive strings breaking parsing
    action_str = str(action).replace('\\n', ' ').replace('"', "'")
    if len(action_str) > 100:
        action_str = action_str[:97] + "..."
    done_val = str(done).lower()
    print(f"[STEP] step={step} action={action_str} reward={reward:.2f} done={done_val} error={error_val}", flush=True)

def log_end(success: bool, steps: int, score: float, rewards: list) -> None:
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    print(f"[END] success={str(success).lower()} steps={steps} score={score:.3f} rewards={rewards_str}", flush=True)


def run_episode(episode_num: int, max_steps: int = 15) -> dict:
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"🤖 Episode {episode_num} — ReAct Agent", file=sys.stderr)
    print('='*60, file=sys.stderr)

    result = env_reset()
    obs = result["observation"]
    difficulty = obs.get("difficulty", "easy")
    level = obs.get("curriculum_level", 0)
    task_desc = obs['output'].split(chr(10))[1].replace('Task: ', '')

    # == OpenEnv STDOUT Format: [START] ==
    log_start(task=f"scenario_{difficulty}", env="rosrecover", model=MODEL_NAME)

    print(f"📋 [{difficulty.upper()} | Level {level+1}] {task_desc}", file=sys.stderr)

    initial_obs_text = (
        f"=== New ROS2 Debugging Task ===\n"
        f"{obs['output']}\n"
        f"Suspected bug lines: {obs.get('line_hints', [])}\n"
        f"Node graph: {obs.get('node_graph', {})}\n\n"
        f"Start by reading the file and running tests to understand the situation."
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": initial_obs_text},
    ]

    total_reward = 0.0
    steps_taken = 0
    success = False
    rewards_list = []

    for step in range(1, max_steps + 1):
        print(f"\n--- Step {step}/{max_steps} ---", file=sys.stderr)

        action = call_llm(messages)
        thought = action.get("thought", "")
        tool    = action.get("tool", "run_tests")
        args    = action.get("args", {})

        thought_short = thought[:120] + "..." if len(thought) > 120 else thought
        print(f"💭 Thought: {thought_short}", file=sys.stderr)
        print(f"🔧 Action:  {tool}", file=sys.stderr)

        # Execute
        error_msg = None
        try:
            result = env_step(thought, tool, args)
            obs = result["observation"]
            reward = result["reward"]
            done = result["done"]
        except Exception as e:
            error_msg = str(e)
            reward = 0.0
            done = True
            obs = {"tests_passed": 0, "tests_total": 0}

        rewards_list.append(reward)
        total_reward = reward
        steps_taken = step

        # == OpenEnv STDOUT Format: [STEP] ==
        # Remove empty thought text from action string
        if 'thought' in action and not action['thought']:
            del action['thought']
        log_step(step=step, action=json.dumps(action), reward=reward, done=done, error=error_msg)

        print(f"📊 Tests: {obs.get('tests_passed',0)}/{obs.get('tests_total',0)} | Reward: {reward:.3f}", file=sys.stderr)

        messages.append({"role": "assistant", "content": json.dumps(action)})
        messages.append({"role": "user",      "content": format_obs_for_llm(result, step)})

        if done:
            success = obs.get("tests_passed", 0) == obs.get("tests_total", 1)  # avoid /0
            if success:
                print(f"\n✅ SUCCESS in {steps_taken} steps! Reward: {total_reward:.3f}", file=sys.stderr)
            else:
                print(f"\n⏰ Failed. Reward: {total_reward:.3f}", file=sys.stderr)
            break

    # == OpenEnv STDOUT Format: [END] ==
    log_end(success=success, steps=steps_taken, score=total_reward, rewards=rewards_list)

    return {
        "episode": episode_num,
        "steps": steps_taken,
        "tests_passed": obs.get("tests_passed", 0),
        "tests_total": obs.get("tests_total", 0),
        "final_reward": total_reward,
        "success": success,
        "difficulty": difficulty,
    }


def main():
    print("✅ Inference script starting...", file=sys.stderr)

    if not env_health():
        print(f"❌ Environment not running at {ENV_URL}", file=sys.stderr)
        sys.exit(1)

    NUM_EPISODES = 3
    results = []

    for ep in range(1, NUM_EPISODES + 1):
        try:
            metrics = run_episode(ep)
            results.append(metrics)
        except Exception as e:
            print(f"❌ Episode {ep} crashed: {e}", file=sys.stderr)
            log_end(success=False, steps=0, score=0.0, rewards=[0.0])
            results.append({"final_reward": 0.0, "success": False, "difficulty": "?"})
        time.sleep(1)

    print(f"\n✅ Grader run complete.", file=sys.stderr)


if __name__ == "__main__":
    main()
