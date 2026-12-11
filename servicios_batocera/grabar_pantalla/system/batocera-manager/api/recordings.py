
from config import (
    RECORDINGS_DIR,
    RECORDING_EXTENSIONS
)

from core.files import (
    list_files,
    delete_file
)


def get_recordings():

    return list_files(
        RECORDINGS_DIR,
        RECORDING_EXTENSIONS
    )


def remove_recording(filename):

    return delete_file(
        RECORDINGS_DIR,
        filename,
        RECORDING_EXTENSIONS
    )
