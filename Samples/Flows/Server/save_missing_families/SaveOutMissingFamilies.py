'''
Saves out the nested families of a host family which the family report does not know.

The host is not saved.
'''

import clr

import settings

import revit_script_util

from duHast.Utilities.console_out import output
from duHast.Revit.Family.Data.Objects.family_base_data_processor import (
    FamilyBaseProcessor,
)
from duHast.Revit.Family.Data.Objects.family_data_collector import (
    RevitFamilyDataCollector,
)

clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")

doc = revit_script_util.GetScriptDocument()

processors = [
    FamilyBaseProcessor(
        settings.BASE_DATA_REPORT,  # reference list of known families
        settings.OUTPUT_FOLDER_COMBINED_FAMILIES,  # where to write families to
        revit_script_util.GetSessionId(),  # keeps the families of a session apart
    )
]
family_name = doc.Title
if family_name.lower().endswith(".rfa"):
    family_name = family_name[:-4]

status = RevitFamilyDataCollector(processors).process_family(
    doc, family_name, doc.OwnerFamily.FamilyCategory.Name
)
output(
    "{} .... status: {}".format(status.message, status.status),
    revit_script_util.Output,
)
# tell the server, rather than only printing it
if not status.status:
    raise Exception("Not all missing families could be saved; see the messages above.")
