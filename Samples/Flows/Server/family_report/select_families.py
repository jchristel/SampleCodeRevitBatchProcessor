'''
File list script: every family below a folder of the project.

A project uses it with: "families": { "script": "family_report/select_families.py" }
The folder is the project value `family_folder`, by default `Library` in the project's root.
'''

import os

import rbp

folder = os.path.join(rbp.project_root, rbp.value("family_folder", "Library"))
families = []
for directory, _, names in os.walk(folder):
    for name in names:
        stem, extension = os.path.splitext(name)
        # not Revit's numbered backups, e.g. door.0001.rfa
        backup = os.path.splitext(stem)[1][1:]
        if extension.lower() == ".rfa" and not (len(backup) == 4 and backup.isdigit()):
            families.append(os.path.join(directory, name))

print("{} families in {}".format(len(families), folder))
rbp.set_files(sorted(families))
