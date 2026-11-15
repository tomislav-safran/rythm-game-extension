import subprocess

from .errors import ProcessingError


def run_process(command: list[str], timeout: float, stage: str):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=True)
    except subprocess.TimeoutExpired as exc:
        raise ProcessingError(f"{stage}_timeout", f"{stage.capitalize()} exceeded its time limit.", 504) from exc
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ProcessingError(f"{stage}_failed", f"{stage.capitalize()} failed. Check server logs and tool availability.") from exc
