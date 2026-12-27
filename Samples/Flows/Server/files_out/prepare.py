"""
Makes today's issue folder. From `Pre_StepOne_MarkerFilesAndModelOutDir.py`.
"""

import os

import rbp

import settings

target = os.path.join(settings.ROOT_PATH, settings.MODEL_OUT_FOLDER_NAME)
if not os.path.isdir(target):
    os.makedirs(target)
print("Issue folder: {}".format(target))
rbp.set_files([])
