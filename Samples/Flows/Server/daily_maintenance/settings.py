"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Module containing settings used in all flow scripts.
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- adds the following directories to the environment

    - duHast library

- populates a number of variables used in all flow scripts
"""

#!/usr/bin/python
# -*- coding: utf-8 -*-
# License:
#
#
# Revit Batch Processor Sample Code
#
# BSD License
# Copyright 2023, Jan Christel
# All rights reserved.

# Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

# - Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
# - Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
# - Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.
#
# This software is provided by the copyright holder "as is" and any express or implied warranties, including, but not limited to, the implied warranties of merchantability and fitness for a particular purpose are disclaimed.
# In no event shall the copyright holder be liable for any direct, indirect, incidental, special, exemplary, or consequential damages (including, but not limited to, procurement of substitute goods or services; loss of use, data, or profits;
# or business interruption) however caused and on any theory of liability, whether in contract, strict liability, or tort (including negligence or otherwise) arising in any way out of the use of this software, even if advised of the possibility of such damage.
#

import os
import clr
clr.AddReference("System")
from System import Environment

# Get the user's Documents folder path
USER_PATH = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile)

DU_HAST_DIRECTORY = (
    r"C:\Users\jchristel\Documents\GitHub\SampleCodeRevitBatchProcessor\duHast\src"
)
# set path to common library
import sys

sys.path += [DU_HAST_DIRECTORY]

from duHast.Utilities.files_io import get_directory_path_from_file_path
from duHast.Utilities.directory_io import get_parent_directory
from duHast.Utilities.compare import does_not_equal

#: get the script location
SCRIPT_DIRECTORY = get_directory_path_from_file_path(__file__)
# add the script directory to path
sys.path += [SCRIPT_DIRECTORY]
#: build flow directory name
FLOW_DIRECTORY = get_parent_directory(SCRIPT_DIRECTORY)

#: any data output to go here
import os
import rbp  # the task server's project and run


def _in_project(name, default=None):
    """A folder or file set on the project or step, relative to the project's root.
    Without a value: `default`, or else this run's output folder."""
    value = rbp.value(name, default)
    return os.path.join(rbp.project_root, value) if value is not None else rbp.output_folder

OUTPUT_FOLDER = rbp.output_folder

#: log marker file location
LOG_MARKER_DIRECTORY = os.path.join(FLOW_DIRECTORY, r"_LogMarker")

#: log file destination folder name
LOGFILE_COPY_TO_DIRECTORY = os.path.join(FLOW_DIRECTORY, r"_LogFilesFromRTV")

#: WSM marker file location
WSM_MARKER_DIRECTORY = LOG_MARKER_DIRECTORY

# directory containing revit batch processor task files
TASK_LIST_DIRECTORY = os.path.join(FLOW_DIRECTORY, r"_TaskList")

# number of task files to be used / created
NO_OF_TASK_LIST_FILES = 3
# file extension of files to be processed
FILE_EXTENSION_OF_FILES_TO_PROCESS = ".rvt"

# flag indicating whether this is a cloud based project
IS_CLOUD_PROJECT = False

#: the project directory
PROJECT_DIRECTORY = rbp.project_root

# files to process directory
PATH_TO_FILES_TO_PROCESS = _in_project("models_folder", "Project Files")

# path to workset default visibility settings
WORKSET_DEFAULT_VISIBILITY_SETTINGS = _in_project("workset_visibility", "_Settings/ProjectsWorksets.txt")

# path to library folders
PATH_TO_CLINICAL_LIBRARY = _in_project("clinical_library", "Project Library/__Clinical")
PATH_TO_BESPOKE_JOINERY_LIBRARY = _in_project("joinery_library", "Project Library/__BespokeJoinery")
PATH_TO_UNIONS_LIBRARY = _in_project("unions_library", "Project Library/__Unions")

# families edited in the last x minutes will be reloaded, others will be ignored
RELOAD_TIME_SPAN_MINUTES = 11520 #5760  # 4 days

#network path mapper to local drive directories map
NETWORK_PATH_MAPPER = {
    PATH_TO_CLINICAL_LIBRARY: os.path.join(USER_PATH, r"Clinical"),
    PATH_TO_UNIONS_LIBRARY: os.path.join(USER_PATH, r"Unions"),
    PATH_TO_BESPOKE_JOINERY_LIBRARY:  os.path.join(USER_PATH, r"Bespoke"),
}

# reports by file extensions used
REPORT_EXTENSION_LEVELS = "_Levels"
REPORT_EXTENSION_SHEETS = "_Sheets"
REPORT_EXTENSION_SHEETS_SHORT = "_Sheets_Short"
REPORT_EXTENSION_GRIDS = "_Grids"
REPORT_EXTENSION_WORKSETS = "_Worksets"
REPORT_EXTENSION_SHARED_PARAMETERS = "_SharedParameters"
REPORT_EXTENSION_GEO_DATA = "_GeoData"
REPORT_EXTENSION_FAMILIES = "_Families"
REPORT_EXTENSION_MARKED_VIEWS = "_MarkedViews"
REPORT_EXTENSION_VIEWS = "_Views"
REPORT_EXTENSION_WALL_TYPES = "_Wall_Types"
REPORT_EXTENSION_FFE_TAG_INSTANCES = "_FFE_Tags"
REPORT_EXTENSION_CAD_LINKS = "_CAD_Links"
REPORT_EXTENSION_REVIT_LINKS = "_Revit_Links"
REPORT_EXTENSION_VIEW_TEMPLATE_OVERRIDES = "_VT_Overrides"
REPORT_EXTENSION_WARNING_TYPES = "_Warning_Types"
REPORT_EXTENSION_FAM_LIB_VS_PROJECT= "_Project_Fam_Compare"

# combined report file names
COMBINED_REPORT_NAME_LEVELS = "ProjectsLevels.csv"
COMBINED_REPORT_NAME_SHEETS = "ProjectsSheets.csv"
COMBINED_REPORT_NAME_SHEETS_SHORT = "SheetData_Short.csv"
COMBINED_REPORT_NAME_GRIDS = "ProjectsGrids.csv"
COMBINED_REPORT_NAME_WORKSETS = "ProjectsWorksets.csv"
COMBINED_REPORT_NAME_SHARED_PARAMETERS = "ProjectsSharedParametersCombinedReport.csv"
COMBINED_REPORT_NAME_GEO_DATA = "ProjectsGeoData.txt"
COMBINED_REPORT_NAME_FAMILIES = "ProjectsFamilies.csv"
COMBINED_REPORT_NAME_MARKED_VIEWS = "MarkedViews.csv"
COMBINED_REPORT_NAME_VIEWS = "Views.csv"
COMBINED_REPORT_NAME_WALL_TYPES = "Wall_Types.csv"
COMBINED_REPORT_NAME_CAD_LINKS = "CAD_Links.csv"
COMBINED_REPORT_NAME_REVIT_LINKS = "Revit_Links.csv"
COMBINED_REPORT_NAME_VIEW_TEMPLATE_OVERRIDES = "VT_Overrides.json"
COMBINED_REPORT_NAME_VIEW_TEMPLATE_FILTER_OVERRIDES = "VT_Filter_Overrides.json"
COMBINED_REPORT_NAME_WARNING_TYPES = "WarningTypes.csv"
COMBINED_REPORT_NAME_FAM_LIB_VS_PROJECT = "All_Projects_Fam_Compare.csv"

# list containing default worksets for levels grids, scope boxes per project file
DEFAULT_WORKSETS = [["Revit", ["Shared Levels and Grids"]]]

# file containing unwanted shared parameters which will get auto deleted
# in format name <tab> GUID
UNWANTED_SHARED_PARAMETER_FILE = "UnwantedSharedParameters.csv"

# temp file name extension
TEMP_FILE_NAME_EXTENSION = ".temp"

# report file extension
REPORT_FILE_NAME_EXTENSION = ".csv"

# json report file extension
REPORT_JSON_FILE_EXTENSION = ".json"

# log file extension
LOG_FILE_NAME_EXTENSION = ".log"

# log file name prefix:
LOG_FILE_NAME_PREFIX = "LogFile"

# list containing view rules per project file
# views with properties listed here will not be marked as deleted
# script will stop processing rules after the first file match...
# put more specific rules to front of list!!
VIEW_KEEP_RULES = [
    [
        "Revit",
        [
            ["MyViewParameter", does_not_equal, "my parameter value"],
        ],
    ]
]

# list containing names of files in which no family reload is to be undertaken
EXCLUDE_FILES_FROM_FAMILY_RELOAD = ["NONE"]

# These are the properties to be reported on in filtered views reports
VIEW_DATA_FILTERS = [
    "View Name",
    "Title on Sheet",
    "View Template",
    "Design Stage",
]

# These are the properties to be reported on in filtered sheet reports
SHEET_DATA_PROPERTIES = [
    "Current Revision Date",
    "Current Revision Description",
    "Current Revision",
    "Sheet Number",
    "Sheet Name",
    "Sheet Prefix",
]

# list custom family parameter values to include in reporting
FAMILY_PARAMETERS_TO_REPORT = [
    "Sample Parameter One",
    "Sample Parameter Two",
    "Sample Parameter Three",
]

# FFE tag type name to be reported on prior family reload so
# tags can be moved back if reload shifted them
MULTI_CATEGORY_TAG_TYPE_NAME = "Label Only"

# list of files of which to combine View template reports into json formatted hash tables
VIEW_TEMPLATE_FILE_LIST = []

# json formatted view template hash files start with:
VIEW_TEMPLATE_HASH_FILE_PREFIX = "VT"

# json formatted view template hash files end on:
VIEW_TEMPLATE_HASH_FILE_SUFFIX = "Overrides"

# ignore file used in family comparison
COMPARISON_IGNORE_FILE_PATH = os.path.join(SCRIPT_DIRECTORY,"type_ignore_file.csv")


# list of files of which to check families in project file vs library
FAM_COMPARISON_FILE_LIST = [
    "Project File 1",
    "Project File 2",
]

# list of files of which to check families in project file vs library
FAM_COMPARISON_FILE_LIST = [
    "File Name One",
    "File Name Two",
]

# project specific settings for the xml library writer

XML_PARAMETER_PRE_FIX = ["Sample Prefix One", "Sample Prefix Two"]

def filter_xml_data(data):
    """ filters out not needed data for the xml writer
    
        Data columns are in format:
        PROJECT FILE NAME	FAMILY NAME	CATEGORY	TYPE NAME	DATE REPORTED	TIME REPORTED	PARAMETER NAME	PARAMETER TYPE	PARAMETER STORAGE TYPE	PARAMETER UNIT	PARAMETER VALUE

    
    """

    filter_data = []

    try:
        # loop over data and filter out unneeded families
        for d in data:
            # loop over prefixes and check if family name starts with one of them
            for p in XML_PARAMETER_PRE_FIX:
                if d[6].startswith(p):
                    filter_data.append(d)
                    break

    except Exception as e:
        print("Failed to filter data with error: {}".format(e))

    return filter_data


# temp folder for file combine operations
TEMP_FOLDER_OUT_FILES_PROCESSING = r"duHast\temp"