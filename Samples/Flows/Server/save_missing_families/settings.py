'''
Folders and file names of this step, under the RBP task server.

The hosts and the list of known families come from the family report run before it, and
everything written goes in this run's own output folder.
'''

import os
import sys

import rbp

# add the script directory to path
SCRIPT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
sys.path += [SCRIPT_DIRECTORY]

REPORT_FILE_EXTENSION = ".csv"

# the output of the family report
_REPORT_OUTPUT = os.path.join(rbp.output_of("family-report"), "_Output")
HOSTS_REPORT = os.path.join(_REPORT_OUTPUT, "HostsMissingFamilies" + REPORT_FILE_EXTENSION)
BASE_DATA_REPORT = os.path.join(
    _REPORT_OUTPUT, "FamilyBaseDataCombinedReport" + REPORT_FILE_EXTENSION
)

OUTPUT_FOLDER = rbp.output_folder
# where the missing families are saved to
OUTPUT_FOLDER_COMBINED_FAMILIES = os.path.join(OUTPUT_FOLDER, "combined")
FILE_NAME_SECOND_PROCESS_FAMILIES_REPORT = "SecondProcessFamilies" + REPORT_FILE_EXTENSION

if not os.path.isdir(OUTPUT_FOLDER_COMBINED_FAMILIES):
    try:
        os.makedirs(OUTPUT_FOLDER_COMBINED_FAMILIES)
    except OSError:
        if not os.path.isdir(OUTPUT_FOLDER_COMBINED_FAMILIES):
            raise
