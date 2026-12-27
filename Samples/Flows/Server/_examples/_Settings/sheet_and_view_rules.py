# Copy to the project's `_Settings` folder and edit.
import clr
from duHast.Revit.Views import delete as rViewDel
from duHast.Utilities import files_io as fileIO
from duHast.Utilities.Objects import result as res
from duHast.Utilities import compare as compare
from duHast.Revit.Common import file_io as rFileIO
import Autodesk.Revit.DB as rdb
clr.AddReference('System.Core')
clr.ImportExtensions(System.Linq)

SHEET_RULES = [
    ['FileOne', # project file name start (would apply to files FileOneOne and FileOneTwo)
        [
            ['Parameter Name', compare.does_not_equal, 'Parameter Value'] # sheet condition rule
        ]
    ],
    ['FileTwo', # project file name start
        [
            ['Parameter Name', compare.does_not_equal, 'Parameter Value'], # sheet condition rule
            ['Parameter Name', compare.does_not_equal, 'Parameter Value'] # sheet condition rule
        ]
    ]
]
VIEW_RULES = [
    ['File', # project file name start
        [
            ['Parameter Name', compare.does_not_equal, 'Parameter Value'], # view condition rule
            ['Parameter Name', compare.does_not_equal, 'Parameter Value'], # view condition rule
            ['Parameter Name', compare.does_not_equal, 'Parameter Value'] # view condition rule
        ]
    ]
]
