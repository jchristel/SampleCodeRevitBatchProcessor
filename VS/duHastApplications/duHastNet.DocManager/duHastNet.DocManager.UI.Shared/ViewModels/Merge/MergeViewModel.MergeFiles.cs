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


using duHastNet.DocManager.Core.Models.CurrentFolder;
using duHastNet.DocManager.UI.Shared.ViewModels.Merge.MergeLog;
using duHastNet.Utils.WPF.Interfaces;
using duHastNet.Utils.WPF.Stores;
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;

namespace duHastNet.DocManager.UI.Shared.ViewModels.Merge;

/// <summary>
/// Partial class for MergeViewModel containing file merging logic
/// </summary>
public partial class MergeViewModel : AppViewModelBase, IActivatable
{
    /// <summary>
    /// Merges incoming files with red and yellow status into their target locations
    /// Uses CurrentFolderManager to handle file operations including superseding old files
    /// </summary>
    /// <returns>Task representing the async operation</returns>
    private async Task MergeFilesAsync()
    {
        try
        {
            _messageStore.EnqueueMessage(
                "Merging files into target folders...",
                MessageTypes.Information, dismissAfterSeconds: 3);

            // Get documents to merge (green and yellow status)
            // Green = Ok 
            // Yellow = Warnings (safe to merge but with caution)
            var documentsToMerge = DocumentMatchViewModel.MatchedDocuments
                .Where(d => d.MatchStatus == DocumentMatchStatus.WarningRevisionNotSequential ||
                            d.MatchStatus == DocumentMatchStatus.Ok)
                .ToList();

            if (!documentsToMerge.Any())
            {
                _messageStore.EnqueueMessage(
                    "No files with warnings or matched status to merge.",
                    MessageTypes.Information, dismissAfterSeconds: 3);
                return;
            }

            // For documents with yellow status (warnings) that have matches,
            // we can use the supersede functionality to move old files and bring in new ones
            var documentsWithMatches = documentsToMerge
                .Where(d => d.HasMatch)
                .ToList();

            int filesMovedSuccessfully = 0;
            int filesMovedFailed = 0;

            // Handle documents with matches (can supersede old versions)
            if (documentsWithMatches.Any())
            {
                _messageStore.EnqueueMessage(
                    $"Processing {documentsWithMatches.Count} files with matches (will supersede old versions)...",
                    MessageTypes.Information, dismissAfterSeconds: 3);

                // Get current documents from manager for supersede operation
                var currentDocuments = _manager.GetAllDocuments().ToList();

                // Use CurrentFolderManager to supersede documents
                // This will:
                // 1. Move old files to superseded folder
                // 2. Move new files to current folder
                bool supersedeSuccessful = _currentFolderManager.SupersedeDocuments(currentDocuments);

                var filed = GetFiledDocumentPaths();
                var successfulMoves = documentsWithMatches.Count(d => filed.ContainsKey(d.IncomingFilePath));
                filesMovedSuccessfully = successfulMoves;
                filesMovedFailed = documentsWithMatches.Count - successfulMoves;

                if (!supersedeSuccessful)
                {
                    // Check errors from CurrentFolderManager
                    var errorMessages = _currentFolderManager.Errors.Select(e => e.Message).ToList();

                    if (errorMessages.Any())
                    {
                        _messageStore.EnqueueMessage(
                            $"File merge completed with errors. Moved: {successfulMoves}, Failed: {filesMovedFailed}. " +
                            $"First error: {errorMessages.First()}",
                            MessageTypes.Warning, dismissAfterSeconds: 20);
                    }
                    else
                    {
                        _messageStore.EnqueueMessage(
                            $"File merge completed. Moved: {successfulMoves} files.",
                            MessageTypes.Information, dismissAfterSeconds: 3);
                    }
                }
            }

            // Final summary
            if (filesMovedFailed > 0)
            {
                _messageStore.EnqueueMessage(
                    $"File merge completed with some issues. " +
                    $"Successfully moved: {filesMovedSuccessfully}, Failed: {filesMovedFailed}. " +
                    $"Check individual file messages for details.",
                    MessageTypes.Warning, dismissAfterSeconds: 20);
            }
            else
            {
                _messageStore.EnqueueMessage(
                    $"File merge completed successfully! Moved {filesMovedSuccessfully} files to target locations.",
                    MessageTypes.Information, dismissAfterSeconds: 3);
            }
        }
        catch (Exception ex)
        {
            _messageStore.EnqueueMessage(
                $"Error during file merge: {ex.Message}",
                MessageTypes.Error);
        }

        await Task.CompletedTask; // For async signature consistency
    }

    /// <summary>
    /// Incoming path to filed path, for every incoming file which has been filed.
    /// </summary>
    private Dictionary<string, string> GetFiledDocumentPaths()
    {
        return _currentFolderManager.GetMatchedDocuments()
            .Where(status => status.NewDocumentPath != null && status.FiledPath != null)
            .ToDictionary(status => status.NewDocumentPath!, status => status.FiledPath!);
    }

    /// <summary>
    /// Shows the merge log dialog with all process messages from the merge operation
    /// </summary>
    private void ShowMergeLog()
    {
        try
        {
            // Get all processing statuses from the CurrentFolderManager
            var processingStatuses = _currentFolderManager.GetMatchedDocuments();

            // Create the dialog ViewModel
            var dialogViewModel = new MergeLogDialogViewModel(processingStatuses);

            // Show the dialog
            _dialogService.ShowDialog(dialogViewModel);
        }
        catch (Exception ex)
        {
            _messageStore.EnqueueMessage(
                $"Error displaying merge log: {ex.Message}",
                MessageTypes.Error);
        }
    }
}
