"""
The models step one saved into today's issue folder. From `Pre_StepTwo_FilesOut.py`.
"""

import os

import rbp

import settings

from duHast.UI import file_list as fl

folder = os.path.join(settings.ROOT_PATH, settings.MODEL_OUT_FOLDER_NAME)
files = sorted(
    item.name for item in fl.get_revit_files(folder, settings.FILE_EXTENSION_OF_FILES_TO_PROCESS)
)
print("{} models in {}".format(len(files), folder))
rbp.set_files(files)
