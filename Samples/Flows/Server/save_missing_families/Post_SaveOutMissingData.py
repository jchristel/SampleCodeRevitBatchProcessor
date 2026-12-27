'''
Lists the families saved out, for a follow up report on them.
'''

import os
from csv import QUOTE_MINIMAL

import settings

from duHast.Utilities.console_out import output
from duHast.Utilities.files_csv import write_report_data_as_csv
from duHast.UI.file_list import get_revit_files_incl_sub_dirs

files = get_revit_files_incl_sub_dirs(settings.OUTPUT_FOLDER_COMBINED_FAMILIES, ".rfa")
output("{} families saved out".format(len(files)))
if files:
    written = write_report_data_as_csv(
        file_name=os.path.join(
            settings.OUTPUT_FOLDER, settings.FILE_NAME_SECOND_PROCESS_FAMILIES_REPORT
        ),
        header=[],
        data=[[f.name] for f in files],
        enforce_ascii=True,
        quoting=QUOTE_MINIMAL,
    )
    if not written.status:
        raise Exception("Failed to list the saved families: " + written.message)
# duHast does not say if saving failed, and every host here has families to save
if not files:
    raise Exception(
        "No family was saved out. A Revit viewer cannot save files; this step needs a licence."
    )
