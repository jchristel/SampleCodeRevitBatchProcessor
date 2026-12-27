'''
File list script: the families which the family report found to have missing nested families.

No such family leaves nothing to do, which a chain passes over.
'''

import os

import settings
import rbp

from duHast.UI.file_list import get_files_from_csv_list_file

hosts = []
if os.path.isfile(settings.HOSTS_REPORT):
    hosts = [f.name for f in get_files_from_csv_list_file(settings.HOSTS_REPORT, ".rfa")]
else:
    # the report writes no file when nothing is missing
    print("No missing families report: {}".format(settings.HOSTS_REPORT))

print("{} families with missing nested families".format(len(hosts)))
rbp.set_files(hosts)
