"""
The families to reload after changes, deepest nesting first. From `_02`'s
`Pre_TaskFileReloadListBuilder.py` and its launcher.

The server processes them one at a time in this order, and each is copied back before the
next opens, so a host loads the already reloaded families.
"""

import os
import shutil

import rbp

import common
import settings

from duHast.Revit.Family.Data.family_base_data_reload_advanced import build_work_lists

lists = common.files_in(settings.CHANGE_LIST_DIRECTORY, settings.REPORT_FILE_EXTENSION)
files = []
if lists:
    combined = os.path.join(rbp.output_folder, "ChangedFilesTaskList.csv")
    changed = [["file Name", "file Path", "revit category"]]
    for path in lists:
        changed += [row for row in common.rows(path)[1:] if row not in changed]
    common.write_rows(combined, changed)

    levels = os.path.join(rbp.output_folder, "levels")
    if os.path.isdir(levels):
        shutil.rmtree(levels)
    os.makedirs(levels)
    report = os.path.join(
        rbp.output_of("family-report"), "_Output", "FamilyBaseDataCombinedReport.csv"
    )
    result = build_work_lists(combined, report, levels)
    print(result.message)
    if not result.status:
        raise Exception("The reload lists could not be built.")
    ordered = []
    for level in common.files_in(levels, ""):
        ordered += [row[0] for row in common.rows(level)]
    # a family listed on several levels is reloaded at its highest one
    for index, path in enumerate(ordered):
        if path not in ordered[index + 1 :] and os.path.isfile(path):
            files.append(path)
    # remembered so that only these lists are put away once the reload has run
    common.write_rows(os.path.join(rbp.output_folder, "lists.txt"), [[p] for p in lists])
print("{} families to reload from {} change lists".format(len(files), len(lists)))
rbp.set_files(files)
