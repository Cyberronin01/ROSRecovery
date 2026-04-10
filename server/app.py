"""FastAPI server for ROSRecover v2 — OpenEnv compliant."""
import uvicorn
from openenv.core.env_server import create_app

from rosrecover.environment import ROSRecoverEnvironment
from rosrecover.models import Action, Observation

_global_env = ROSRecoverEnvironment()

def env_factory():
    return _global_env

app = create_app(env_factory, Action, Observation)
app.title = "ROSRecover V2"
app.description = "An RL environment where an LLM agent debugs broken ROS2 Python nodes."


def main():
    """Entry point for the OpenEnv server."""
    uvicorn.run(app, host="0.0.0.0", port=7860)


if __name__ == "__main__":
    main()
