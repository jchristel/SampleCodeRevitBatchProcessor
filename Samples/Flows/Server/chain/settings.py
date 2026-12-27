'''
Settings of The Chain's scripts, taken from the server's project instead of fixed folders.

Values a project or step can set, folders relative to the project's root:

- library_folder: the family library (the root itself)
- input_folder: directive files and `.task` lists (`_Input`)
- change_list_folder: lists of changed families, read by the reload (`_ChangeLists`)
'''

import os

import rbp


def _folder(name, default):
    return os.path.join(rbp.project_root, rbp.value(name, default))


SCRIPT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
REVIT_LIBRARY_PATH = _folder("library_folder", "")
REVIT_LIBRARY_INCLUDE_SUB_DIRS_IN_SEARCH = True
INPUT_DIRECTORY = _folder("input_folder", "_Input")
CHANGE_LIST_DIRECTORY = _folder("change_list_folder", "_ChangeLists")
WORKING_DIRECTORY = rbp.output_folder

FILE_EXTENSION_OF_FILES_TO_PROCESS = ".rfa"
REPORT_FILE_EXTENSION = ".csv"
TEMP_FILE_EXTENSION = ".temp"
PREDEFINED_TASK_FILE_EXTENSION = ".task"
PREDEFINED_TASK_FILE_NAME_PREFIX = "ChangeList"

FILE_DATA_TO_COMBINE = [
    ["_marker_", "CopyFilesTaskList" + REPORT_FILE_EXTENSION],
    ["_changed_", "ChangedFilesTaskList" + REPORT_FILE_EXTENSION],
]
FILE_DATA_COPY_FILES_INDEX = 0
FILE_DATA_CHANGED_FILES_INDEX = 1

ADD_DEFAULT_PARAMETERS = False
DELETE_SHARED_PARAMETER_LIST_FILE_PATH = os.path.join(INPUT_DIRECTORY, "UnwantedSharedParameterGUIDS.csv")
CHANGE_SHARED_PARAMETER_TO_FAMILY_PARAMETER_PATH = os.path.join(INPUT_DIRECTORY, "ChangeSharedParameterToFamilyParameter.csv")
SWAP_SHARED_PARAMETER_DIRECTIVE_PATH = os.path.join(INPUT_DIRECTORY, "SharedParameterSwapping.csv")
SHARED_PARAMETER_FILE_PATH = os.path.join(INPUT_DIRECTORY, "Shared_Parameters_Sample.txt")
