"""
Renames family files as the directives in the input folder say, then lists the host
families whose nested families need renaming. From `Pre_ModifyLibraryRenameFamilyFiles.py`.

This changes the library before any Revit starts.
"""

import os

import rbp

import common
import settings

from duHast.Revit.Family.family_rename_files_utils import get_rename_directives
from duHast.Revit.Family.family_rename_files import rename_family_files
from duHast.Revit.Family.Data.family_rename_find_host_families import (
    find_host_families_with_nested_families_requiring_rename,
)

renamed = rename_family_files(settings.INPUT_DIRECTORY)
print(renamed.message)
hosts = find_host_families_with_nested_families_requiring_rename(settings.INPUT_DIRECTORY)
print(hosts.message)
if not (renamed.status and hosts.status):
    raise Exception("Renaming the family files failed; see the messages above.")

directives = get_rename_directives(settings.INPUT_DIRECTORY).result
files = []
for host in hosts.result or []:
    path = host.family_file_path
    for directive in directives:
        # a host which was itself renamed is found under its new name
        if directive.file_path and directive.file_path == path:
            path = path[: -len(directive.name + ".rfa")] + directive.new_name + ".rfa"
            break
    if os.path.isfile(path) and path not in files:
        files.append(path)
print("{} host families to change".format(len(files)))
rbp.set_files(files)
