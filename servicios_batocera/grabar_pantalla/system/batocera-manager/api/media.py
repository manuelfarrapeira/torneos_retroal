
from config import (
    SCREENSHOTS_DIR,
    RECORDINGS_DIR,
    SCREENSHOT_EXTENSIONS,
    RECORDING_EXTENSIONS
)

from core.files import get_safe_file


def get_screenshot(filename):

    return get_safe_file(
        SCREENSHOTS_DIR,
        filename,
        SCREENSHOT_EXTENSIONS
    )


def get_recording(filename):

    return get_safe_file(
        RECORDINGS_DIR,
        filename,
        RECORDING_EXTENSIONS
    )
