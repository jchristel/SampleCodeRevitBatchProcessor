'''
Gathers the Revit files of a folder for later steps, without a user interface.

From `Samples/Flows/Pre_BuildFileList.py`. The server shares the files between Revit
instances, so no task list files are written.

Settings, all optional:

- gather_folder: the folder to search, relative to the project's root (the root itself)
- gather_subfolders: `no` to leave the folders below it alone
- gather_name_contains: only files whose name contains this, ignoring case
'''

import os

import rbp

from duHast.UI import file_list as fl

folder = os.path.join(rbp.project_root, rbp.value("gather_folder", ""))
subfolders = rbp.value("gather_subfolders", "yes").strip().lower() != "no"
wanted = rbp.value("gather_name_contains", "").lower()
# `.rvt` for the task providing models, `.rfa` for the one providing families
extension = ".rfa" if rbp.task == "gather-families" else ".rvt"

if not os.path.isdir(folder):
    raise Exception("There is no folder {}".format(folder))
get_files = fl.get_revit_files_incl_sub_dirs if subfolders else fl.get_revit_files
files = [
    item.name
    for item in get_files(folder, extension)
    if wanted in os.path.basename(item.name).lower()
]
for path in sorted(files):
    print(path)
print("{} {} files in {}".format(len(files), extension, folder))
rbp.set_files(sorted(files))
