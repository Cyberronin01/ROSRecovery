"""HTTP client for ROSRecover environment."""
import httpx
from typing import Any, Dict


class ROSRecoverClient:
    def __init__(self, base_url: str = "http://localhost:7860"):
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(timeout=30)

    def reset(self) -> Dict[str, Any]:
        r = self.client.post(f"{self.base_url}/reset")
        r.raise_for_status()
        return r.json()

    def step(self, tool: str, args: Dict[str, Any] = None) -> Dict[str, Any]:
        payload = {"tool": tool, "args": args or {}}
        r = self.client.post(f"{self.base_url}/step", json=payload)
        r.raise_for_status()
        return r.json()

    def get_state(self) -> Dict[str, Any]:
        r = self.client.get(f"{self.base_url}/state")
        r.raise_for_status()
        return r.json()

    def health(self) -> Dict[str, Any]:
        r = self.client.get(f"{self.base_url}/health")
        r.raise_for_status()
        return r.json()
