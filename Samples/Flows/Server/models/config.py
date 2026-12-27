"""
Folders and rule lists of a project, for the model scripts.
"""

import os

import rbp


def folder(name, default=None):
    """A folder set on the project or step, relative to the project's root. Without a
    value: `default`, or else this run's output folder."""
    value = rbp.value(name, default)
    return os.path.join(rbp.project_root, value) if value is not None else rbp.output_folder


def load(name):
    """The rules in `_Settings/<name>.py` of the project. A value `<name>` names another
    file. Stops the run when there is none, rather than guessing what to change."""
    path = os.path.join(rbp.project_root, rbp.value(name, os.path.join("_Settings", name + ".py")))
    if not os.path.isfile(path):
        raise Exception("This block needs rules in: {}".format(path))
    found = {}
    with open(path) as source:
        code = compile(source.read(), path, "exec")
    exec(code, found)
    return type("Rules", (object,), found)
