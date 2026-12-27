"""
The families needing a sub category change: from the last family report and the
directives in the input folder. From `_01_Z`'s `Pre_TaskFileListBuilder.py`.
"""

import os

import rbp

import settings

from duHast.Revit.Family.Data.family_data_family_utils import (
    read_root_families_from_report,
    get_report_file_path,
)
from duHast.Revit.Family.family_change_category_utils import (
    get_sub_category_change_directives,
    get_families_requiring_sub_category_change,
)
from duHast.Revit.Categories.Data.Objects.category_data_processor_defaults import (
    DATA_REPORT_NAME,
)

REPORTS = os.path.join(rbp.output_of("family-report"), "_Output")
report = get_report_file_path(REPORTS, DATA_REPORT_NAME)
if report is None:
    raise Exception("No family categories report found in: {}".format(REPORTS))
roots = read_root_families_from_report(report)
if not roots.status:
    raise Exception(roots.message)
directives = get_sub_category_change_directives(settings.INPUT_DIRECTORY)
if not directives.status:
    raise Exception(directives.message)
files = []
for path in get_families_requiring_sub_category_change(roots.result, directives.result):
    if os.path.isfile(path) and path not in files:
        files.append(path)
print("{} families to change".format(len(files)))
rbp.set_files(files)
