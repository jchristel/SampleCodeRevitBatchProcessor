"""
The families to change: those listed in the `.task` files of the input folder, or else
the whole library. From The Chain's `Pre_FileSelectNoUI.py`.
"""

import rbp

import common
import settings

lists = common.files_in(settings.INPUT_DIRECTORY, settings.PREDEFINED_TASK_FILE_EXTENSION)
files = common.listed_in(lists) if lists else common.families_in_library()
print("{} families from {}".format(len(files), lists or settings.REVIT_LIBRARY_PATH))
rbp.set_files(files)
