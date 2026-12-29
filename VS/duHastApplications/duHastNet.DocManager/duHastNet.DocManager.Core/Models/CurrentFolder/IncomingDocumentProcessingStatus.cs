//
//License:
//
//
// Revit Batch Processor Sample Code
//
// BSD License
// Copyright 2025, Jan Christel
// All rights reserved.

// Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

// - Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
// - Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
// - Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.
//
// This software is provided by the copyright holder "as is" and any express or implied warranties, including, but not limited to, the implied warranties of merchantability and fitness for a particular purpose are disclaimed.
// In no event shall the copyright holder be liable for any direct, indirect, incidental, special, exemplary, or consequential damages (including, but not limited to, procurement of substitute goods or services; loss of use, data, or profits;
// or business interruption) however caused and on any theory of liability, whether in contract, strict liability, or tort (including negligence or otherwise) arising in any way out of the use of this software, even if advised of the possibility of such damage.
//
//
//

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

namespace duHastNet.DocManager.Core.Models.CurrentFolder
{
    public class IncomingDocumentProcessingStatus
    {
        /// <summary>
        /// a class to hold
        /// - the fully qualified file path of the new document
        /// - process log messages
        /// - the database update status if applicable
        /// </summary>

        /// process messages collected during processing
        private List<(string message, Stores.ProcessMessageTypes messageType, Type? exceptionType)> _processMessages;
        public List<(string message, Stores.ProcessMessageTypes messageType, Type? exceptionType)> ProcessMessages { get => _processMessages; }

        /// <summary>
        /// Add process messages collected during processing
        /// </summary> 
        public void AddProcessMessage(string message, Stores.ProcessMessageTypes messageType)
        {
            _processMessages.Add((message, messageType, null));
        }

        /// <summary>
        /// Overload to add exception messages as error process messages
        /// Automatically updates IsDuplicate and DuplicateFilePaths when IncomingFileDuplicateException is added
        /// <paramref name="ex"/> The exception to add the message from
        /// </summary>
        public void AddProcessMessage(Exception ex)
        {
            _processMessages.Add((ex.Message, Stores.ProcessMessageTypes.Error, ex.GetType()));

            // Auto-update duplicate fields when IncomingFileDuplicateException is added
            if (ex is Exceptions.IncomingFileDuplicateException duplicateEx)
            {
                IsDuplicate = true;
                DuplicateFilePaths = duplicateEx.DuplicateFilePaths;
            }
        }

        /// the fully qualified file path of the new document
        private readonly string _newDocumentPath;

        /// the fully qualified file path of the new document
        public string? NewDocumentPath { get => _newDocumentPath; }

        /// <summary>
        /// The matched document id in the database if applicable
        /// null indicates no match found!
        /// </summary>
        public int? MatchedDocumentId { get; set; }

        public string? IncomingDocumentRevision { get; set; }

        /// <summary>
        /// Where the incoming file was filed to; null as long as it has not been moved.
        /// </summary>
        public string? FiledPath { get; set; }

        /// <summary>
        /// Indicates if this is a duplicate document (multiple files with same file type matched to same document)
        /// </summary>
        public bool IsDuplicate { get; set; }

        /// <summary>
        /// Gets the list of other file paths that are duplicates of this document
        /// </summary>
        public List<string> DuplicateFilePaths { get; set; }

        /// <summary>
        /// check if during processing any errors were logged
        /// </summary>
        public bool GetProcessStatus()
        {
            // processing is successful if no error messages were logged
            return !_processMessages.Any(x => x.messageType == Stores.ProcessMessageTypes.Error);
        }

        /// <summary>
        /// Checks if this document has a revision error (InvalidRevisionFormatException)
        /// </summary>
        public bool HasRevisionError()
        {
            return _processMessages.Any(x => 
                x.messageType == Stores.ProcessMessageTypes.Error && 
                x.exceptionType == typeof(Exceptions.InvalidRevisionFormatException));
        }

        /// <summary>
        /// Checks if this document has a duplicate error (IncomingFileDuplicateException)
        /// </summary>
        public bool HasDuplicateError()
        {
            return _processMessages.Any(x => 
                x.messageType == Stores.ProcessMessageTypes.Error && 
                x.exceptionType == typeof(Exceptions.IncomingFileDuplicateException));
        }

        /// <summary>
        /// Checks if this document has a document not found error (DocumentNotFoundException)
        /// </summary>
        public bool HasDocumentNotFoundError()
        {
            return _processMessages.Any(x => 
                x.messageType == Stores.ProcessMessageTypes.Error && 
                x.exceptionType == typeof(Exceptions.DocumentNotFoundException));
        }

        /// <summary>
        /// Gets the revision error message if one exists
        /// </summary>
        /// <returns>The error message or null if no revision error exists</returns>
        public string? GetRevisionErrorMessage()
        {
            return _processMessages
                .FirstOrDefault(x => 
                    x.messageType == Stores.ProcessMessageTypes.Error && 
                    x.exceptionType == typeof(Exceptions.InvalidRevisionFormatException))
                .message;
        }

        /// <summary>
        /// Gets the duplicate error message if one exists
        /// </summary>
        /// <returns>The error message or null if no duplicate error exists</returns>
        public string? GetDuplicateErrorMessage()
        {
            return _processMessages
                .FirstOrDefault(x => 
                    x.messageType == Stores.ProcessMessageTypes.Error && 
                    x.exceptionType == typeof(Exceptions.IncomingFileDuplicateException))
                .message;
        }

        /// <summary>
        /// Gets the document not found error message if one exists
        /// </summary>
        /// <returns>The error message or null if no document not found error exists</returns>
        public string? GetDocumentNotFoundErrorMessage()
        {
            return _processMessages
                .FirstOrDefault(x => 
                    x.messageType == Stores.ProcessMessageTypes.Error && 
                    x.exceptionType == typeof(Exceptions.DocumentNotFoundException))
                .message;
        }

        /// <summary>
        /// Gets all error messages
        /// </summary>
        /// <returns>List of all error messages</returns>
        public List<string> GetAllErrorMessages()
        {
            return _processMessages
                .Where(x => x.messageType == Stores.ProcessMessageTypes.Error)
                .Select(x => x.message)
                .ToList();
        }

        /// <summary>
        /// Gets the highest priority error type based on the error hierarchy
        /// Priority: Revision Error > Duplicate Error > Document Not Found > None
        /// </summary>
        /// <returns>The highest priority error type</returns>
        public ProcessingErrorType GetHighestPriorityError()
        {
            if (HasRevisionError())
                return ProcessingErrorType.RevisionError;
            
            if (HasDuplicateError())
                return ProcessingErrorType.DuplicateError;
            
            if (HasDocumentNotFoundError())
                return ProcessingErrorType.DocumentNotFoundError;

            return ProcessingErrorType.None;
        }

        /// <summary>
        /// Initializes a new instance of the <see cref="IncomingDocumentProcessingStatus"/> class.
        /// </summary>
        /// <param name="newDocumentPath"></param>
        public IncomingDocumentProcessingStatus(string newDocumentPath)
        {
            _newDocumentPath = newDocumentPath;
            _processMessages = [];
            DuplicateFilePaths = [];
        }
    }

    /// <summary>
    /// Enum representing the types of processing errors
    /// </summary>
    public enum ProcessingErrorType
    {
        /// <summary>
        /// No error occurred
        /// </summary>
        None,

        /// <summary>
        /// Revision format error (highest priority)
        /// </summary>
        RevisionError,

        /// <summary>
        /// Duplicate document error (second priority)
        /// </summary>
        DuplicateError,

        /// <summary>
        /// Document not found error (third priority)
        /// </summary>
        DocumentNotFoundError
    }
}
