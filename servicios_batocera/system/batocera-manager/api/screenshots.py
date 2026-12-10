
from config import (
    SCREENSHOTS_DIR,
    SCREENSHOT_EXTENSIONS
)

from core.files import (
    list_files,
    delete_file
)


def get_screenshots():

    return list_files(
        SCREENSHOTS_DIR,
        SCREENSHOT_EXTENSIONS
    )


def remove_screenshot(filename):

    return delete_file(
        SCREENSHOTS_DIR,
        filename,
        SCREENSHOT_EXTENSIONS
    )
