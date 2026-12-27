"""
File handling shared by The Chain's steps. Needs neither Revit nor duHast.
"""

import csv
import io
import os
import re
import shutil

import settings

_BACKUP = re.compile(r"\.\d{4}\.rfa$", re.IGNORECASE)


def rows(path):
    with io.open(path, encoding="utf-8-sig", errors="replace") as source:
        return [row for row in csv.reader(source.read().splitlines()) if row]


def files_in(folder, ending):
    """Files of one folder with this ending, in name order, numbers as numbers."""
    if not os.path.isdir(folder):
        return []
    names = [n for n in os.listdir(folder) if n.lower().endswith(ending.lower())]
    names.sort(key=lambda n: [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", n)])
    return [os.path.join(folder, n) for n in names]


def families_in_library():
    found = []
    for folder, _, names in os.walk(settings.REVIT_LIBRARY_PATH):
        for name in names:
            if name.lower().endswith(".rfa") and not _BACKUP.search(name):
                found.append(os.path.join(folder, name))
    return sorted(found)


def listed_in(lists):
    """The existing files named in the first column of these lists, once each."""
    found = []
    for path in lists:
        for row in rows(path):
            if os.path.isfile(row[0]) and row[0] not in found:
                found.append(row[0])
    return found


def write_rows(path, data):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    text = "".join(",".join('"%s"' % c.replace('"', '""') for c in row) + "\r\n" for row in data)
    with io.open(path, "wb") as target:
        target.write(text.encode("utf-8"))


def move_to_done(paths):
    """Keeps used lists, out of the way of the next run."""
    for path in paths:
        done = os.path.join(os.path.dirname(path), "_done")
        if not os.path.isdir(done):
            os.makedirs(done)
        target = os.path.join(done, os.path.basename(path))
        if os.path.exists(target):
            os.remove(target)
        shutil.move(path, target)
