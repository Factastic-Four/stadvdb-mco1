import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

CONTAINER = "mco1-db"


def run_text(command: list[str], timeout: int = 15) -> str | None:
    if shutil.which(command[0]) is None:
        return None
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip()


def read_meminfo_bytes() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                return int(line.split()[1]) * 1024
    except OSError:
        return None
    return None


def total_memory_bytes() -> int | None:
    if platform.system() == "Darwin":
        value = run_text(["sysctl", "-n", "hw.memsize"])
        return int(value) if value and value.isdigit() else None
    return read_meminfo_bytes()


def os_info() -> dict:
    name = platform.platform()
    if platform.system() == "Linux":
        try:
            text = Path("/etc/os-release").read_text()
            match = re.search(r'^PRETTY_NAME="?([^"\n]+)"?', text, re.MULTILINE)
            if match:
                name = match.group(1)
        except OSError:
            pass
    elif platform.system() == "Darwin":
        version = run_text(["sw_vers", "-productVersion"])
        if version:
            name = f"macOS {version}"
    return {
        "name": name,
        "system": platform.system(),
        "kernel": platform.release(),
        "machine": platform.machine(),
    }


def cpu_model() -> str:
    if platform.system() == "Darwin":
        model = run_text(["sysctl", "-n", "machdep.cpu.brand_string"])
        if model:
            return model
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            key = line.split(":", 1)[0].strip().lower()
            if key in ("model name", "hardware", "cpu model"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    lscpu = run_text(["lscpu"])
    if lscpu:
        for line in lscpu.splitlines():
            if line.startswith("Model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or platform.machine()


def cpu_info() -> dict:
    return {"model": cpu_model(), "logical_cores": os.cpu_count()}


def linux_disk_type(path: str) -> str:
    source = run_text(["df", "--output=source", path])
    if not source:
        return "unknown"
    device = source.splitlines()[-1].strip()
    parent = run_text(["lsblk", "-no", "pkname", device])
    name = parent.splitlines()[0].strip() if parent else Path(device).name
    rotational = Path("/sys/block") / name / "queue" / "rotational"
    try:
        spinning = rotational.read_text().strip() == "1"
    except OSError:
        return f"unknown ({device})"
    kind = "hdd" if spinning else ("nvme ssd" if name.startswith("nvme") else "ssd")
    return f"{kind} ({device})"


def mac_disk_type() -> str:
    info = run_text(["diskutil", "info", "/"])
    if not info:
        return "unknown"
    for line in info.splitlines():
        if "Solid State" in line:
            return "ssd" if "Yes" in line else "hdd"
    return "unknown"


def disk_info(path: str = "/") -> str:
    if platform.system() == "Darwin":
        return mac_disk_type()
    if platform.system() == "Linux":
        return linux_disk_type(path)
    return "unknown"


def docker_info(container: str = CONTAINER) -> dict | None:
    version = run_text(["docker", "version", "--format", "{{.Server.Version}}"])
    info = run_text(
        [
            "docker",
            "info",
            "--format",
            "{{.MemTotal}}|{{.NCPU}}|{{.OperatingSystem}}|{{.DockerRootDir}}",
        ]
    )
    if version is None or info is None:
        return None
    memory, cpus, operating_system, root_dir = info.split("|", 3)
    desktop = "docker desktop" in operating_system.lower()
    limits = run_text(
        [
            "docker",
            "inspect",
            container,
            "--format",
            "{{.HostConfig.Memory}}|{{.HostConfig.NanoCpus}}|{{.HostConfig.CpuQuota}}",
        ]
    )
    memory_limit = nano_cpus = 0
    if limits:
        memory_limit, nano_cpus, _ = (int(part) for part in limits.split("|"))
    names = run_text(["docker", "ps", "--format", "{{.Names}} ({{.Image}})"])
    return {
        "server_version": version,
        "docker_desktop": desktop,
        "operating_system": operating_system,
        "memory_total_bytes": int(memory),
        "memory_total_gib": round(int(memory) / 1024**3, 2),
        "memory_total_meaning": (
            "the Docker Desktop VM memory cap"
            if desktop
            else "the host RAM (Docker Engine has no VM cap)"
        ),
        "cpus": int(cpus),
        "container_memory_limit_bytes": memory_limit or None,
        "container_memory_limit": (
            f"{memory_limit / 1024**3:.2f} GiB"
            if memory_limit
            else "none (the container can use all of the memory above)"
        ),
        "container_cpu_limit": (f"{nano_cpus / 1e9:g} CPUs" if nano_cpus else "none"),
        "running_containers": names.splitlines() if names else [],
        "root_dir": root_dir,
    }


def host_info() -> dict:
    docker = docker_info()
    memory = total_memory_bytes()
    data_path = "/"
    if docker and Path(docker["root_dir"]).exists():
        data_path = docker["root_dir"]
    return {
        "os": os_info(),
        "cpu": cpu_info(),
        "ram_bytes": memory,
        "ram_gib": round(memory / 1024**3, 2) if memory else None,
        "disk": disk_info(data_path),
        "python": platform.python_version(),
        "docker": docker,
    }
