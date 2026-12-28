'''
Takes the models of an RBP file list for later steps, as the RBP window would read it.

Setting:

- gather_list_file: a `.txt` or `.csv` file, relative to the project's root or a full path

Each line names a model: a path, or a cloud model as
`<Revit version> <project id> <model id> [region]`, separated by spaces. Further columns (after
a tab, or in a `.csv`) go with the model, and RBP hands them to the scripts.
'''

import csv
import io
import os

import rbp

name = rbp.value("gather_list_file", "").strip()
if not name:
    raise Exception("Say which list file: the setting 'List file', or the project's value gather_list_file")
path = os.path.join(rbp.project_root, name)
if not os.path.isfile(path):
    raise Exception("There is no list file {}".format(path))

with io.open(path, "r", encoding="utf-8-sig") as source:
    text = source.read()
if path.lower().endswith(".csv"):
    lines = ["\t".join(row) for row in csv.reader(text.splitlines())]
else:
    lines = text.splitlines()
# as RBP does, a line with nothing in its first column is left out
models = [line.strip() for line in lines if line.split("\t")[0].strip()]

for model in models:
    print(model)
print("{} models in {}".format(len(models), path))
rbp.set_files(models)
