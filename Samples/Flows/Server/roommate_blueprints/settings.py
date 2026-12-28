"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
This module contains the flows global settings.
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Settings of the RoomMate blueprints block.

- duHast and room_m are loaded from the installed RoomMate pyRevit extension, not from this repository.

"""

#!/usr/bin/python
# -*- coding: utf-8 -*-
#
# License:
#
#
# Revit Batch Processor Sample Code
#
# BSD License
# Copyright 2026, Jan Christel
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
#

import sys
import os

# The installed RoomMate extension (the RoomMate installer, or build-extension.ps1 -Deploy). Its lib folder holds
# room_m and the duHast RoomMate pins. It goes FIRST on the path so that copy of duHast is the one imported.
ROOMMATE_EXTENSION_LIB = os.path.join(
    os.environ.get("APPDATA", ""), r"pyRevit\Extensions\RoomMate.extension\lib"
)
sys.path.insert(0, ROOMMATE_EXTENSION_LIB)

from duHast.Utilities.files_io import get_directory_path_from_file_path

SCRIPT_DIRECTORY = get_directory_path_from_file_path(__file__)
sys.path += [SCRIPT_DIRECTORY]

import json
import rbp  # the task server's project and run

# The RoomMate project the models belong to (its id, as the server's project list shows it).
ROOMMATE_PROJECT_ID = rbp.value("roommate_project_id", rbp.project)

# The RoomMate server. Empty: the address kept in each model (Server button), then the ROOMMATE_SERVER
# environment variable, then %APPDATA%\RoomMate\server.json, as the buttons use.
# Set: used for every model of this run, e.g. "http://192.168.0.97:5151".
ROOMMATE_SERVER = rbp.value("roommate_server", "")


def structured(name, default=None):
    """A project value that is a list or an object. It may arrive as JSON text or already parsed: both are read."""
    value = rbp.value(name, default)
    if isinstance(value, (list, dict)) or value is None:
        return value
    text = str(value).strip()
    return json.loads(text) if text[:1] in ("[", "{") else value


# The phase whose placed rooms are offered.
PHASE = rbp.value("roommate_phase", "")

# One entry per blueprint: [{"room": "123456", "sheets": ["A101", "A102"], "name": "Kitchen"}]. The name is optional
# (the room's name). A room with no sheet is refused. Push the rooms and FF&E first: the server builds the blueprint
# from them, and this block does not compare the model with the last FF&E push.
BLUEPRINTS = structured("roommate_blueprints", None)
