"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Revit Batch Processor task script: RoomMate blueprints: push a room's layout sheets as a blueprint.
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The Blueprint button without its window (room_m.unattended.blueprints_unattended). A name the project already
has becomes a pending revision, to accept or reject in the viewer.

- needs the RoomMate pyRevit extension installed on this machine (see settings.py)
- reads the model and pushes to the RoomMate server; the model is not changed, so it is not saved
- every step is also written to RoomMate.log, in the RoomMate folder of the application data
- not yet run in Revit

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

import os

import settings as settings  # sets up all commonly used variables and path locations!

from duHast.Utilities.console_out import output

# the server for every model of this run, when the settings name one (else the model's own, as the buttons do)
if settings.ROOMMATE_SERVER:
    os.environ["ROOMMATE_SERVER"] = settings.ROOMMATE_SERVER

from room_m.unattended import blueprints_unattended


def say(message):
    """Print a line to the Revit Batch Processor log (or the console when debugging)."""
    output(message, revit_script_util.Output)


# ---------------------------------- main ----------------------------------

if __name__ == "__main__":
    output("This script runs in Revit Batch Processor; nothing to do outside it.")
else:
    import revit_script_util

    doc = revit_script_util.GetScriptDocument()
    say("RoomMate blueprints.... start: {}".format(revit_script_util.GetRevitFilePath()))
    result = blueprints_unattended(
        doc,
        settings.ROOMMATE_PROJECT_ID,
        settings.PHASE,
        settings.BLUEPRINTS,
        say=say,
    )
    outcome = result.result[0] if result.result else {"blueprints": []}
    say("Blueprints pushed: {} [{}]".format(len(outcome["blueprints"]), result.status))
    say("RoomMate blueprints.... finished")
