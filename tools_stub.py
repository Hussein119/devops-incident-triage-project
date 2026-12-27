"""Track 3 tools. Implement them over data/services.json."""
from langchain.tools import tool


@tool
def get_service_status(service: str) -> str:
    """Return env, replicas, p95 latency, error rate and disk use for a service."""
    raise NotImplementedError


@tool
def read_logs(service: str, lines: int = 20) -> str:
    """Return the latest log lines for a service."""
    raise NotImplementedError


@tool
def scale_service(service: str, replicas: int) -> str:
    """Set the number of replicas. NEEDS APPROVAL for any prod service."""
    raise NotImplementedError


@tool
def restart_service(service: str) -> str:
    """Restart a service. NEEDS APPROVAL always."""
    raise NotImplementedError
