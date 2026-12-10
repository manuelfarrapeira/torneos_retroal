
import shutil
import subprocess

from config import (
    SCREENSHOT_COMMAND,
    RECORD_COMMAND
)


def find_command(command):
    result = shutil.which(command)

    if not result:
        raise RuntimeError(
            f"No se encuentra el comando {command}"
        )

    return result


def execute(command, arguments=None, timeout=45):

    executable = find_command(command)

    result = subprocess.run(
        [executable] + (arguments or []),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False
    )

    return result


def take_screenshot():

    return execute(
        SCREENSHOT_COMMAND,
        timeout=45
    )


def recording_status():

    try:

        result = execute(
            RECORD_COMMAND,
            ["status"],
            timeout=10
        )

        output = (
            (result.stdout or "") +
            "\n" +
            (result.stderr or "")
        ).upper()

        if "RECORDING" in output:
            return "recording"

        if "READY" in output:
            return "stopped"

        return "unknown"

    except Exception as error:

        print("[Batocera Manager] Status:", error)

        return "unknown"


def start_recording():

    return execute(
        RECORD_COMMAND,
        ["start"],
        timeout=30
    )


def stop_recording():

    return execute(
        RECORD_COMMAND,
        ["stop"],
        timeout=30
    )
