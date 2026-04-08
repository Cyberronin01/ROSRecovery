"""FastAPI server for ROSRecover OpenEnv environment."""
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from rosrecover import Action, Observation, State, ROSRecoverEnvironment

app = FastAPI(title="ROSRecover", description="ROS2 Bug-Fix RL Environment")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

env = ROSRecoverEnvironment()


@app.post("/reset", response_model=dict)
async def reset():
    obs, state = env.reset()
    return {"observation": obs.model_dump(), "state": state.model_dump()}


@app.post("/step", response_model=dict)
async def step(action: Action):
    obs, reward, done, state = env.step(action)
    return {
        "observation": obs.model_dump(),
        "reward": reward,
        "done": done,
        "state": state.model_dump(),
    }


@app.get("/state", response_model=dict)
async def get_state():
    state = env.get_state()
    return state.model_dump()


@app.get("/health")
async def health():
    return {"status": "ok", "env": "ROSRecover"}


@app.get("/")
async def root():
    return {
        "name": "ROSRecover",
        "description": "An RL environment where an LLM agent debugs broken ROS2 Python nodes.",
        "tools": ["read_file", "run_tests", "edit_file", "list_bugs"],
        "reward": "Normalized 0-1 based on tests passing",
    }


def main():
    """Entry point for the OpenEnv server."""
    uvicorn.run("server.app:app", host="0.0.0.0", port=7860, reload=False)


if __name__ == "__main__":
    main()
