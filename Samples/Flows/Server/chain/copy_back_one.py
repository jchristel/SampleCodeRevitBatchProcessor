"""
Runs in Revit after the reload script: puts the saved family back into the library at
once, so that families processed after it load the new one.
"""

import os
import shutil

import revit_script_util
from duHast.Utilities.console_out import output

import common
import settings

name = os.path.splitext(os.path.basename(revit_script_util.GetRevitFilePath()))[0]
marker = os.path.join(settings.WORKING_DIRECTORY, name + "_marker_.temp")
if os.path.isfile(marker):
    for row in common.rows(marker)[1:]:
        shutil.copy2(row[0], row[1])
        output("Copied back: {}".format(row[1]), revit_script_util.Output)
