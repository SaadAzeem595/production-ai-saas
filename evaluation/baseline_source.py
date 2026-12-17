"""Locate and isolate the unchanged V1 source for offline runs."""

import importlib
import io
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import zipfile
from contextlib import contextmanager
from contextvars import ContextVar
from unittest.mock import patch

SOURCE_COMMIT = "6e3c0fe0265139cd08e8f02af4ce997c35048b17"
ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATHS = ("app.py", "credits_manager.py", "src", "ui", "config")
HOST_ENV = {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT"}


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def export_source(destination):
    archive = git("archive", "--format=zip", SOURCE_COMMIT, *SOURCE_PATHS)
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        source.extractall(destination)


class UnexpectedNetwork(AssertionError):
    """Abort offline tests even when V1 catches ordinary provider failures."""


@contextmanager
def offline_source(directory, *, current=False):
    """Run inside a disposable source copy with controlled environment and egress."""
    directory = Path(directory).resolve()
    if current:
        for name in (*SOURCE_PATHS, "api_security.py", "checkout.py", "server_auth.py", "database"):
            source = ROOT / name
            if source.is_dir():
                shutil.copytree(source, directory / name, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copyfile(source, directory / name)
    else:
        export_source(directory)
    profile = directory / "profile"
    profile.mkdir()
    env = {key: value for key, value in os.environ.items() if key.upper() in HOST_ENV}
    env.update(
        GRADIO_ANALYTICS_ENABLED="False",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        LITELLM_TELEMETRY="False",
        CREWAI_DISABLE_TELEMETRY="true",
        OTEL_SDK_DISABLED="true",
        OPENROUTER_API_KEY="synthetic-offline-key",
        LOCALAPPDATA=str(profile),
        GRADIO_TEMP_DIR=str(directory / "gradio-temp"),
        TEMP=str(directory),
        TMP=str(directory),
        TMPDIR=str(directory),
    )
    blocked = []

    def expanduser(path):
        value = os.fspath(path)
        decoded = os.fsdecode(value)
        if decoded == "~" or decoded.startswith(("~/", "~\\")):
            expanded = str(profile / decoded[2:])
            return os.fsencode(expanded) if isinstance(value, bytes) else expanded
        return value

    def deny(*args, **kwargs):
        blocked.append(True)
        raise UnexpectedNetwork("Unexpected socket or DNS operation in offline application tests")

    # Windows asyncio may use a loopback socket pair for its wakeup pipe.
    original_connect = socket.socket.connect
    original_socketpair = socket.socketpair
    creating_pair = ContextVar("creating_offline_socket_pair", default=False)

    def connect(sock, address):
        if creating_pair.get() and isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}:
            return original_connect(sock, address)
        return deny()

    def socketpair(*args, **kwargs):
        token = creating_pair.set(True)
        try:
            return original_socketpair(*args, **kwargs)
        finally:
            creating_pair.reset(token)

    original_path = sys.path[:]
    original_directory = Path.cwd()
    prefixes = ("app", "credits_manager", "src", "ui")
    if current:
        prefixes += ("api_security", "checkout", "server_auth", "database")
    old_modules = {
        name: module for name, module in sys.modules.copy().items()
        if name.split(".")[0] in prefixes
    }
    for name in old_modules:
        del sys.modules[name]
    try:
        os.chdir(directory)
        sys.path.insert(0, str(directory))
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(socket.socket, "connect", connect),
            patch.object(socket.socket, "connect_ex", deny),
            patch.object(socket.socket, "sendto", deny),
            patch.object(socket, "getaddrinfo", deny),
            patch.object(socket, "gethostbyname", deny),
            patch.object(socket, "gethostbyname_ex", deny),
            patch.object(socket, "socketpair", socketpair),
            patch.object(os.path, "expanduser", expanduser),
            patch("dotenv.load_dotenv", return_value=False),
        ):
            try:
                yield importlib.import_module
            finally:
                if blocked:
                    raise UnexpectedNetwork(f"{len(blocked)} blocked network operation(s)")
    finally:
        for name in tuple(sys.modules):
            if name.split(".")[0] in prefixes:
                del sys.modules[name]
        sys.modules.update(old_modules)
        sys.path[:] = original_path
        os.chdir(original_directory)
