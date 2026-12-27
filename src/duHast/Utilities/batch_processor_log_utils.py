"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Helper functions to process Revit BatchProcessor log files.
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
"""
#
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
#
#

# collection of tools used to process batch processor log files

# todo:
# write out current process IDs (empty text file with process id as file name)
#       script_util.GetSessionId()
# read out process ID from text file and find matching log files
# process log file:
#   - find files processed:
#            11/12/2020 18:01:40 : Processing Revit file (1 of 1) in Revit 2020 session.
#            11/12/2020 18:01:40 :
#            11/12/2020 18:01:40 : 	P:\something\FileName.rvt
#            ....
#            25/11/2020 09:37:34 : 	- Operation completed.
#   - check whether an exception occurred when processing any of the above files:
#       - file(s) not found
#           "WARNING: The following Revit Files do not exist"
#       - .net exception
#           "ERROR: An error occurred while executing the task script!"
#       - timed out occurred and revit process got killed
#           "WARNING: Timed-out"
#   - delete process id pointer file
#   - show user processing results (only when something went wrong(?))

import io
import glob
import time
import os
import json
import re

# custom result class from common library
from duHast.Utilities.Objects import result as res

# library from common library
from duHast.Utilities import files_io as fileIO, files_get as fileGet

#: global variable controlling debug output
debug_mode_ = False

#: Message snippets which indicate processing of a file went bad
EXCEPTION_MESSAGES = [
    "ERROR: An error occurred while executing the task script! Operation",  # revit batch p message when script is buggy
    "WARNING: Timed-out",  # revit batch p message when revit times out
    "Exception: [Exception]",  # Revit Batch P message when an exception occurs
    "\t- \tMessage: An unrecoverable error has occurred.  The program will now be terminated.",  # Revit message when it crashes out
    "Script Exception:",  # custom script message...something the script was meant to do failed
]

# output...
def output(message=""):
    if debug_mode_:
        print(message)


def delete_log_data_files(directory_path):
    """
    Deletes all log marker files in a directory.

    :param directory_path: The directory path containing marker files to be deleted.
    :type directory_path: str

    :return: True if all files where deleted successfully, otherwise False.
    :rtype: bool
    """

    status = True
    # get files in directory
    files_to_delete = fileGet.get_files_with_filter(directory_path, ".txt")
    if len(files_to_delete) > 0:
        status_delete = True
        for file in files_to_delete:
            status_delete = status_delete and fileIO.file_delete(file)
    return status


def adjust_session_id_for_file_name(id):
    """
    Removes chevrons and replace colons with underscores in session id supplied by revit batch processor so it\
        can be used in a file name.

    :param id: Session id supplied by revit batch processor.
    :type id: str

    :return: Re-formatted session id.
    :rtype: str
    """

    # remove colons
    session_id_changed = id.replace(":", "_")
    # remove chevrons
    session_id_changed = session_id_changed[1:-1]
    return session_id_changed


def adjust_session_id_file_name_back(file_name_id):
    """
    Re-introduces chevrons and replaces underscores with colons to match session Id format used in batch processor to a\
        file name using a batch processor supplied id.

    :param file_name_id: A file name containing a session id with all illegal characters replaced.
    :type file_name_id: str

    :return: A session id.
    :rtype: str
    """

    # re-instate colons
    session_id_changed = file_name_id.replace("_", ":")
    # remove chevrons
    session_id_changed = "<" + session_id_changed + ">"
    return session_id_changed


def write_session_id_marker_file(folder_path, session_id):
    """
    Writes out an empty marker file in given directory.

    - File is of type .txt
    - File name is the batch processor session_id used to identify the log file belonging to this process.

    :param folder_path: Directory of where the file will be written to.
    :type folder_path: str
    :param session_id: Session id supplied by revit batch processor.
    :type session_id: str

    :return: True if marker file was written successfully, otherwise False.
    :rtype: bool
    """

    file_name = os.path.join(folder_path, str(session_id) + ".txt")
    status = True
    try:
        f = open(file_name, "w")
        f.close()
    except:
        status = False
    return status


def get_current_session_ids(folder_path, delete_marker_files=True):
    """
    Returns file names of all text files in a given directory representing session Ids.

    Files will be deleted immediately after reading

    :param folder_path: Directory of where test files are located
    :type folder_path: str

    :return: A list of ids in string format.
    :rtype: [str]
    """
    ids = []
    file_list = glob.glob(os.path.join(folder_path, "*.txt"))
    # delete marker files if required
    if delete_marker_files:
        result_delete = True
        for fd in file_list:
            if debug_mode_ == False:
                result_delete = fileIO.file_delete(fd) and result_delete
        if not result_delete:
            output("Failed to delete a marker file!")
    for f in file_list:
        ids.append(
            adjust_session_id_file_name_back(fileIO.get_file_name_without_ext(f))
        )
    return ids


def get_log_files(list_of_session_ids):
    """
    Returns a list of fully qualified filepath to log files matching the provided session Ids.

    :param list_of_session_ids: List of session ids.
    :type list_of_session_ids: [str]

    :return: List of fully qualified file path.
    :rtype: [str]
    """

    # save the current file in epoch
    time_now = time.time()
    file_list = glob.glob(
        os.path.join(os.getenv("LOCALAPPDATA"), "BatchRvt", "*.log")
    )
    log_files = []
    if len(file_list) > 0:
        for l in file_list:
            # check whether file is older than 24h
            file_time = os.path.getmtime(l)
            # 24 hr are 86400 seconds
            time_out = 86400
            if debug_mode_ == True:
                time_out = 8640000
            if time_now - file_time < time_out:
                # read the first two rows of the file to get the id
                id_string = get_session_id_from_log_file(l)
                for id_to_match in list_of_session_ids:
                    if id_to_match == id_string:
                        log_files.append(l)
            else:
                output("File is to old: " + str(l))
    return log_files


def get_session_id_from_log_file(file_path):
    """
    Gets the session id from the second line of a json formatted batch processor log file.

    :param file_path: Fully qualified file path of the log file.
    :type file_path: str

    :return: The session id, or an empty string if the log is too short or damaged to hold one.
    :rtype: str
    """

    records = read_log_file(file_path)
    if len(records) < 2:
        return ""
    try:
        return get_id_from_row(get_message_from_json(records[1]))
    except ValueError:
        return ""


def get_id_from_row(row):
    """
    Extracts the session Id from logfile row.

    sample:
    {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:27","utc":"05:49:27"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"Session ID: <2020-12-17T05:49:27.559Z>"}}

    Note: There are two session id fields in thi string!

    TODO: Do some error handling!

    :param row: A json formatted string with the session id in chevrons.
    :type row: str

    :return: The session id.
    :rtype: str
    """

    first = "<"
    last = ">"
    t = get_text_between(row, first, last)
    return first + t + last


def get_text_between(text, first, last):
    """
    Returns text in between characters

    :param text: Text to parse
    :type text: str
    :param first: String indicating start
    :type first: str
    :param last: String indicating end
    :type last: str

    :return: string in between start and end.
    :rtype: str
    """

    start = text.index(first) + len(first)
    end = text.index(last, start)
    return text[start:end]


def get_message_from_json(data):
    """
    Returns the outer message string from json formatted message field in log file.

    sample:
    {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:27","utc":"05:49:27"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"Session ID: <2020-12-17T05:49:27.559Z>"}}

    This includes leading tab characters

    :param data: json formatted row of logfile
    :type data: str

    :return: The message string
    :rtype: str
    """
    outer_message = data["message"]
    return outer_message["message"]


# ------------------------------------------- log sections -----------------------------
# The same rules as the task server's console (RevitBatchProcessor, server/web/logview.js);
# change them together.

# "15:43:20 : " from the console, "18/05/2021 15:57:53 : " from a plain text log
_TIME = re.compile(r"^(?:\d\d/\d\d/\d{4} )?\d\d:\d\d:\d\d : ")
_TASK_PREFIX = re.compile(r"^\t- ?")
_PROCESSING = re.compile(r"^Processing file \(\d+ of \d+\): (.*)$")
_EXITED = re.compile(r"Revit process \(PID: \d+\) has exited!|WARNING: Timed-out")

ERROR_PATTERNS = [
    re.compile(pattern)
    for pattern in [
        r"(^|- )ERROR:",
        r"Script Exception:",
        r"Exception: \[",
        r"\.NET exception:",
        r"Traceback \(most recent call last\)",
        r"An unrecoverable error has occurred",
        r"WARNING: Timed-out",
        r"\[ REVIT ERROR MESSAGE \]",
        r":: \[False\]\s*$",
    ]
]

WARNING_PATTERNS = [
    re.compile(pattern)
    for pattern in [r"WARNING:", r"busy or unresponsive", r"Revit dialog box detected!"]
]


def _read_lines(file_path):
    """
    The non empty-ended lines of a file, whatever state it is in.
    """

    with io.open(file_path, "r", encoding="utf-8-sig", errors="replace") as source:
        text = source.read()
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [line.rstrip("\r") for line in lines]


def _as_text(line):
    """
    The message of a line of a json formatted log, the line itself of a text log, or None
    for a damaged json line.
    """

    if not line.startswith("{"):
        return line
    try:
        return json.loads(line)["message"]["message"]
    except (ValueError, KeyError, TypeError):
        return None


def _section_lines(section):
    """
    All lines of a section, those of the sections inside it included.
    """

    for item in section["items"]:
        if "items" in item:
            for line in _section_lines(item):
                yield line
        else:
            yield item


def get_log_sections(log_lines, complete=True):
    """
    Splits a log into sections: start up, one per processed file (with the scripts and
    dialog boxes inside it) and shut down. Works on logs which are cut off.

    :param log_lines: The lines of the log, as text or json formatted.
    :type log_lines: list of str
    :param complete: False if the log is still being written.
    :type complete: bool, optional

    :return: Sections, each a dictionary with the keys kind ('startup', 'processing',
        'script', 'dialog' or 'shutdown'), title, file (processing sections only), broken
        (why it never finished, or None) and items (lines and sections). A line is a
        dictionary with the keys text and level ('error', 'warning' or '').
    :rtype: list of dict
    """

    root = {"kind": None, "items": []}
    stack = [root]
    closed = [None]
    state = {"processed": False, "traceback": False}

    def start(kind, title, file_name=None):
        section = {"kind": kind, "title": title, "items": [], "broken": None}
        if kind == "processing":
            section["file"] = file_name
        stack[-1]["items"].append(section)
        stack.append(section)

    def close_to(depth):
        while len(stack) - 1 > depth:
            closed[0] = stack.pop()

    def end(kind):
        for index in range(len(stack) - 1, 0, -1):
            if stack[index]["kind"] == kind:
                close_to(index - 1)
                return

    def broken(reason):
        if closed[0] is not None:
            closed[0]["broken"] = reason

    def in_processing():
        return len(stack) > 1 and stack[1]["kind"] == "processing"

    def level_of(message, body):
        if state["traceback"]:
            # the indented frames, then the line naming the error
            if not body[:1].isspace():
                state["traceback"] = False
            return "error"
        if "Traceback (most recent call last)" in message:
            state["traceback"] = True
        if any(pattern.search(message) for pattern in ERROR_PATTERNS):
            return "error"
        if any(pattern.search(message) for pattern in WARNING_PATTERNS):
            return "warning"
        return ""

    for raw in log_lines:
        raw = _as_text(raw)
        if raw is None:
            continue
        message = _TIME.sub("", raw)
        task = _TASK_PREFIX.match(message) is not None
        body = _TASK_PREFIX.sub("", message)
        processing = _PROCESSING.match(body) if task else None
        level = level_of(message, body)
        finished = False

        if stack[-1]["kind"] == "dialog" and task:
            end("dialog")

        if processing or (
            task and not state["processed"] and body == "Task script operation started."
        ):
            close_to(0)
            if processing:
                path = processing.group(1).strip()
                name = re.split(r"[\\/]", path)[-1]
                start("processing", "Processing " + name, path)
            else:
                start("processing", "Processing")
            state["processed"] = True
        elif in_processing() and _EXITED.search(message):
            close_to(0)
            broken("Revit stopped before the script finished")
            start("shutdown", "Shut down")
            level = "error"
        elif len(stack) == 1:
            if state["processed"]:
                start("shutdown", "Shut down")
            else:
                start("startup", "Start up")

        if body == "Revit dialog box detected!":
            end("dialog")
            start("dialog", "Dialog box")
        elif body.strip().startswith("Dialog box title: ") and any(
            s["kind"] == "dialog" for s in stack[1:]
        ):
            title = body.strip()[18:].strip("'")
            for section in reversed(stack):
                if section["kind"] == "dialog":
                    section["title"] = "Dialog box: " + title
                    break
        elif task and body.startswith("Running script: "):
            end("script")
            if in_processing():
                start("script", "Script " + re.split(r"[\\/]", body[16:].strip())[-1])
        elif task and re.match(r"(Task script operation completed|Closed |Closing )", body):
            end("script")
        elif task and body == "Operation completed." and in_processing():
            end("script")
            finished = True

        stack[-1]["items"].append({"text": raw, "level": level})
        if body == "...sent.":
            end("dialog")
        if finished:
            close_to(0)

    if complete and in_processing():
        close_to(0)
        broken("the log ends before this finished")
    return root["items"]


def process_log_file(file_path, custom_exception_messages=None):
    """
    Processes a batch processor log file:

    - find Revit files processed
    - check for each whether processing finished, and without an exception message

    :param file_path: Fully qualified file path of the log file.
    :type file_path: str
    :param custom_exception_messages: Further messages which mark a file as failed.
    :type custom_exception_messages: list of str, optional

    :return: A list of [file name, status, message].
    :rtype: list
    """

    files_process_status = []
    try:
        files_processed = get_files_processed(file_path)
        files_not_found = get_files_not_found(files_processed)
        for file_to_check in filter_files_not_found(files_processed, files_not_found):
            try:
                status, message = get_process_status(
                    file_to_check, file_path, custom_exception_messages
                )
            except Exception as e:
                status, message = False, "Failed to read the log: {}".format(e)
            files_process_status.append([file_to_check, status, message])
        for f in files_not_found:
            files_process_status.append([f[0], False, ["File not found"]])
    except Exception as e:
        output("process_log_file: " + str(e))
    return files_process_status


# filtering files not found from overall file list
#
# filesProcessed: list of arrays, first entry in array is fully qualified file path
# filesNotFound: list of fully qualified file path
# returns a list of fully qualified file path (of files marked as found)
def filter_files_not_found(files_processed, files_not_found):
    filtered_list = []
    for file_name, status in files_processed:
        flag = False
        for fn, fnStatus in files_not_found:
            if fn == file_name:
                flag = True
                break
        if not flag:
            filtered_list.append(file_name)
    return filtered_list


def get_process_status(file_to_check, log_file_path, custom_exception_messages=None):
    """
    Checks the log section(s) of a file. A file fails if there is an exception message,
    or if the log ends, or Revit stops, before processing of the file finished.

    :param file_to_check: The file name as listed in the log.
    :type file_to_check: str
    :param log_file_path: Fully qualified file path of the log file.
    :type log_file_path: str
    :param custom_exception_messages: Further messages which mark a file as failed.
    :type custom_exception_messages: list of str, optional

    :return: process status and message
    :rtype: bool, str or list of str
    """

    exception_messages = list(EXCEPTION_MESSAGES)
    if custom_exception_messages:
        exception_messages.extend(custom_exception_messages)

    found = None
    for section in get_log_sections(_read_lines(log_file_path)):
        if section["kind"] != "processing" or section["file"] != file_to_check:
            continue
        found = (True, "[ok]")
        for line in _section_lines(section):
            # exception messages are written the way the json log holds them
            message = _TIME.sub("", line["text"])
            if any(m in message for m in exception_messages):
                return False, [message.strip()]
        if section["broken"]:
            return False, ["Processing did not complete: " + section["broken"]]
    if found is None:
        return False, "[Failed to retrieve processing data for file.]"
    return found


def get_file_name_from_data_block(message_block):
    """
    Gets the file name from the messages of one processed file.

    :param message_block: The messages, starting with '- Processing file (x of y): '.
    :type message_block: list of str

    :return: The file path, or for a cloud model 'Model ID: <guid>'. None if not found.
    :rtype: str
    """

    match = _PROCESSING.match(_TASK_PREFIX.sub("", message_block[0]))
    if match is None:
        return None
    name = match.group(1).strip()
    if name != "CLOUD MODEL":
        return name
    for message in message_block:
        if "Model ID:" in message:
            return message[message.index("Model ID:") :].strip()
    return None


def get_files_processed(file_path):
    """
    Reads a batch processor logfile and extracts all file names of files processed.

    :param file_path: The fully qualified file path to log file.
    :type file_path: str

    :return: a list lists containing The fully qualified file path for each file processed and their process status. True for no exception encountered, otherwise false.
        [[filepath, status]]
    :rtype: [[str, bool]]
    """
    # log file structure:
    # start of file list (file server):
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"Revit Files for processing (1):"}}
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":""}}
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"\tP:\\something\\FileName.rvt"}}
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"\tFile exists: YES"}}
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"\tFile size: 86.93MB"}}
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"\tRevit version: Autodesk Revit 2020 (Build: 20200826_1250(x64))"}}
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":""}}
    #   {"date":{"local":"17/12/2020","utc":"17/12/2020"},"time":{"local":"16:49:28","utc":"05:49:28"},"sessionId":"235e2180-dc33-4d61-8773-1005a59344c0","message":{"msgId":"","message":"Starting batch operation..."}}
    # end of file list
    # start of file list (cloud model):
    #   {"date":{"local":"18/05/2021","utc":"18/05/2021"},"time":{"local":"19:20:00","utc":"09:20:00"},"sessionId":"e8a39f45-ca88-464f-a32f-278f0414280f","message":{"msgId":"","message":"Revit Files for processing (1):"}}
    #   {"date":{"local":"18/05/2021","utc":"18/05/2021"},"time":{"local":"19:20:00","utc":"09:20:00"},"sessionId":"e8a39f45-ca88-464f-a32f-278f0414280f","message":{"msgId":"","message":""}}
    #   {"date":{"local":"18/05/2021","utc":"18/05/2021"},"time":{"local":"19:20:00","utc":"09:20:00"},"sessionId":"e8a39f45-ca88-464f-a32f-278f0414280f","message":{"msgId":"","message":"\tCLOUD MODEL"}}
    #   {"date":{"local":"18/05/2021","utc":"18/05/2021"},"time":{"local":"19:20:00","utc":"09:20:00"},"sessionId":"e8a39f45-ca88-464f-a32f-278f0414280f","message":{"msgId":"","message":"\tProject ID: ee514b99-fac1-441a-ba98-6912c4aa4fdb"}}
    #   {"date":{"local":"18/05/2021","utc":"18/05/2021"},"time":{"local":"19:20:00","utc":"09:20:00"},"sessionId":"e8a39f45-ca88-464f-a32f-278f0414280f","message":{"msgId":"","message":"\tModel ID: c15a664d-fab8-4153-8532-b8fa04402528"}}
    #   {"date":{"local":"18/05/2021","utc":"18/05/2021"},"time":{"local":"19:20:00","utc":"09:20:00"},"sessionId":"e8a39f45-ca88-464f-a32f-278f0414280f","message":{"msgId":"","message":"\tRevit version: 2020"}}
    #   {"date":{"local":"18/05/2021","utc":"18/05/2021"},"time":{"local":"19:20:00","utc":"09:20:00"},"sessionId":"e8a39f45-ca88-464f-a32f-278f0414280f","message":{"msgId":"","message":""}}
    # end of file list
    list_of_files = []
    json_data = read_log_file(file_path)
    # get data block showing which files are to be processed
    # there should just be one ...
    log_blocks = get_log_blocks(
        json_data, "Revit Files for processing", ["Starting batch operation..."], False
    )
    if len(log_blocks) > 0:
        unformatted_revit_file_process_messages = log_blocks[0]
        # parse data block and get list of files and file exists status
        # each file block is proceeded by an empty message row
        # last entry is also an empty message block!
        for x in range(len(unformatted_revit_file_process_messages)):
            # check for start of data block
            # Output('unformatted messages '+str(unformatted_revit_file_process_messages))
            if unformatted_revit_file_process_messages[x] == "" and x + 3 <= len(
                unformatted_revit_file_process_messages
            ):
                # check whether cloud model or file server model
                if "CLOUD MODEL" in unformatted_revit_file_process_messages[x + 1]:
                    if x + 3 >= len(unformatted_revit_file_process_messages):
                        break
                    # get file data from next two rows
                    # substitute file name with file GUID, fake the status always exists
                    dummy = [
                        unformatted_revit_file_process_messages[x + 3],
                        "File exists: YES",
                    ]
                else:
                    if x + 2 >= len(unformatted_revit_file_process_messages):
                        break
                    # get file data from next two rows
                    dummy = [
                        unformatted_revit_file_process_messages[x + 1],
                        unformatted_revit_file_process_messages[x + 2],
                    ]
                list_of_files.append(get_file_data(dummy))
    return list_of_files


# method parsing two rows of json formatted data
#
# data list of 2 rows of Json formatted data
# sample of file system:
# 18/05/2021 15:57:53 : 	File exists: YES
# 18/05/2021 15:57:53 : 	File size: 199.38MB
# sample of BIM360:
# 18/05/2021 15:37:23 : 	Project ID: a valid guid
# 18/05/2021 15:37:23 : 	Model ID: a valid guid
# note: when processing BIM360 files batch processor is not checking whether the file exists upfront!
# returns list in format
# [filename, file exists status as bool]
def get_file_data(data):
    # trim white spaces from file name
    file_name = data[0].strip()
    file_status = False
    # check whether file status contains a YES or whether this is a cloud model
    # (RBP does not check upfront whether a cloud model exists!)
    if "YES" in data[1] or "Project ID" in data[1]:
        file_status = True
    return [file_name, file_status]


def get_files_not_found(files_processed):
    """
    Filters list of all files meant to be processed and returns the ones flagged as file not found.

    :param files_processed: array of lists in format: [[filename, status as bool],[filename, status as bool],...]
    :type files_processed: [[str, bool]]

    :return: array of lists in format: [[filename, status as bool],[filename, status as bool],...]
    :rtype: [[str, bool]]
    """

    file_not_found = []
    for f in files_processed:
        if f[1] == False:
            file_not_found.append(f)
    return file_not_found


def get_log_blocks(json_data, start_marker, end_markers, multiple_blocks):
    """
    Gets the blocks of messages between a start and an end marker. A block still open at
    the end of the log is returned too.

    :return: A list of blocks, each a list of messages.
    :rtype: list
    """

    blocks = []
    block = None
    for data in json_data:
        message = get_message_from_json(data)
        if block is None and message.startswith(start_marker):
            block = []
        if block is None:
            continue
        if any(message.startswith(marker) for marker in end_markers):
            blocks.append(block)
            block = None
            if not multiple_blocks:
                break
            continue
        block.append(message)
    if block is not None:
        blocks.append(block)
    return blocks


def read_log_file(file_path):
    """
    Reads a batch processor log file, json formatted or plain text. Damaged lines, such as
    the half written last line of a crashed session, are left out.

    :param file_path: Fully qualified file path of the log file.
    :type file_path: str

    :return: One record per line, shaped like the json formatted log's records.
    :rtype: list of dict
    """

    records = []
    for line in _read_lines(file_path):
        if line.startswith("{"):
            try:
                record = json.loads(line)
                record["message"]["message"]
            except (ValueError, KeyError, TypeError):
                continue
        else:
            record = {"message": {"message": _TIME.sub("", line)}}
        records.append(record)
    return records


def process_log_files(folder_path, debug=False, custom_exception_messages=None):
    """
    Loops over log files and checks whether any exceptions occurred during revit files processing.

    :param folder_path: Fully qualified directory path where marker files are stored.
    :type folder_path: str
    :param debug: Flag indicating whether this is running in debug mode which will output some debug messages, defaults to False
    :type debug: bool, optional
    :param custom_exception_messages: Messages which, when found in the log of a processed file, mark its processing as failed, in addition to EXCEPTION_MESSAGES. Defaults to None.
    :type custom_exception_messages: [str], optional

    :return:
        Result class instance.

        - Process status returned in result.status. False if an exception occurred, otherwise True.
        - result.message will contain message(s) for each revit file found in logs and whether an exception occurred during processing
        - result.result will contain one entry per Revit file which failed to process, a list in format:
          [processed Revit file name, False, message (a list of strings, or a string)]

        On exception:

        - result.status (bool) will be False.
        - result.message will contain the exception message.
        - result.status will be an empty list.

    :rtype: :class:`.Result`

    """

    global debug_mode_
    return_value = res.Result()
    debug_mode_ = debug
    logfile_results = []
    try:
        # get all marker files
        marker_file_ids = get_current_session_ids(folder_path)
        if debug_mode_:
            return_value.append_message(
                "Found marker file(s): {}".format(len(marker_file_ids))
            )
        if len(marker_file_ids) > 0:
            # find log files matching markers
            log_files = get_log_files(marker_file_ids)
            if debug_mode_:
                return_value.append_message(
                    "Found log file(s): {}".format(len(log_files))
                )
            if len(log_files) == len(marker_file_ids):
                data = []
                for lf in log_files:
                    # debug output
                    message = "Processing log file(s): {}".format(lf)
                    # return_value.AppendMessage('Processing log files: ' + lf)
                    data = []
                    try:
                        data = process_log_file(lf, custom_exception_messages)
                        if len(data) > 0:
                            message = (
                                "{} [Got processed Revit file(s) data: {}]".format(
                                    message, len(data)
                                )
                            )
                        else:
                            # dummy run no files processed!
                            message = "{} [No Revit file(s) processed!]".format(message)
                    except Exception as e:
                        message = "{} [An exception occurred: {}]".format(message, e)
                    if debug_mode_:
                        return_value.append_message(message)
                    for d in data:
                        logfile_results.append(d)
                return_value.append_message("\n")
                return_value.append_message("Processed file(s) results:")
                # store results in return object
                for lf_results in logfile_results:
                    list_to_str = "\t".join(map(str, lf_results))
                    return_value.append_message(list_to_str)
                # return the files which failed to process
                return_value.result = [
                    lf_results for lf_results in logfile_results if lf_results[1] is False
                ]
                return_value.status = True
            else:
                return_value.update_sep(
                    False,
                    "Number of log files [{}] does not match required number: {}".format(
                        len(log_files), len(marker_file_ids)
                    ),
                )
        else:
            return_value.update_sep(
                False, "No marker files found in location: {}".format(folder_path)
            )
    except Exception as e:
        return_value.update_sep(False, "Terminated with Exception: {}".format(e))
    return return_value
