"""
Runs after a change step: copies the saved families back over the library ones and lists
what changed, for the reload. From The Chain's `Post_ModifyLibraryFamily.py` and its
siblings.
"""

import datetime
import os
import shutil

import rbp

import common
import settings


def combined(kind):
    """The header and rows of the marker files the Revit sessions left."""
    header, data = None, []
    for path in common.files_in(settings.WORKING_DIRECTORY, kind + ".temp"):
        found = common.rows(path)
        header = found[0]
        data += found[1:]
    return header, data


_, copies = combined("_marker_")
failed = []
# the reload step has copied each family back already
if rbp.task != "reload-families":
    for source, target in (row[:2] for row in copies):
        try:
            shutil.copy2(source, target)
            os.remove(source)
        except (IOError, OSError) as error:
            failed.append("{}: {}".format(target, error))
print("{} families changed".format(len(copies)))

header, changed = combined("_changed_")
if changed:
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    report = os.path.join(rbp.output_folder, "ChangedFilesTaskList.csv")
    common.write_rows(report, [header] + changed)
    if rbp.task != "reload-families":
        name = "{}_{}.csv".format(rbp.task, stamp)
        common.write_rows(os.path.join(settings.CHANGE_LIST_DIRECTORY, name), [header] + changed)

if rbp.task == "reload-families":
    used = os.path.join(rbp.output_of("select-reload-families"), "lists.txt")
    if os.path.isfile(used):
        common.move_to_done([row[0] for row in common.rows(used) if os.path.isfile(row[0])])

if failed:
    raise Exception("Not copied back:\n" + "\n".join(failed))
