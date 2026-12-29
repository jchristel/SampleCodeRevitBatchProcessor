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

using CommunityToolkit.Mvvm.Input;
using duHastNet.Utils.WPF.Stores;
using System.IO;

namespace duHastNet.DocManager.UI.Shared.ViewModels.Settings.Database
{

    /// <summary>
    /// Commands partial class for SettingsViewModel
    /// </summary>
    public partial class DatabaseConnectionViewModel
    {
        #region Database Commands

        /// <summary>
        /// Command to create a new database - shows save dialog then creates database
        /// </summary>
        [RelayCommand]
        private async Task CreateDatabaseAsync()
        {
            try
            {
                IsBusy = true;

                // Inform user
                _messageStore.EnqueueMessage("Creating database...", MessageTypes.Information, dismissAfterSeconds: 3);

                // Use dialog service instead of direct dialog
                var selectedPath = _dialogService.ShowSaveFileDialog(
                    "Create New Database",
                    "Database files (*.db)|*.db|SQLite files (*.sqlite)|*.sqlite|All files (*.*)|*.*",
                    ".db");

                if (string.IsNullOrEmpty(selectedPath))
                {
                    // User cancelled
                    return;
                }

                // Update the database path
                DatabasePath = selectedPath;

                // Create the database using DocManagerApi
                var setupResult = await _docManagerApi.SetupDatabaseAsync(DatabasePath, overwriteExisting: true);

                if (setupResult.Success)
                {
                    // Load data into Manager
                    var loadResult = await _docManagerApi.LoadDataIntoManagerAsync(_manager);

                    if (loadResult.Success)
                    {
                        // Success - update connection status and statistics
                        IsConnected = true;

                        // Initialize custom fields after data load
                        InitializeCustomFields();

                        //check meta mapping is still correct:
                        var updatedFields = _manager.CloudDocManager?.MetaDataMapper?.CleanupMappings([.. _manager.GetAllCustomPropertyNames()]);

                        //Notify metadata mapping that database changed
                        _manager.CloudDocManager?.RaiseMappingsChanged();

                        // Inform user of success with auto-dismiss and list updated fields if any
                        if (updatedFields != null && updatedFields.Count > 0)
                        {
                            var fieldsList = string.Join(", ", updatedFields);
                            _messageStore.EnqueueMessage(
                                $"Database created successfully: {Path.GetFileName(DatabasePath)}. Metadata mappings updated due to missing custom fields: {fieldsList}",
                                MessageTypes.Warning,
                                5); // Auto-dismiss after 5 seconds
                        }
                        else
                        {
                            // Inform user of success with auto-dismiss
                            _messageStore.EnqueueMessage(
                                $"Database created successfully: {Path.GetFileName(DatabasePath)}",
                                MessageTypes.Information,
                                2); // Auto-dismiss after 2 seconds
                        }

                        UpdateStatistics();
                    }
                    else
                    {
                        // Database created but data load failed
                        IsConnected = true;
                    }

                    OnPropertyChanged(nameof(IsDatabaseReady));
                    OnPropertyChanged(nameof(CurrentDatabasePath));
                    OnPropertyChanged(nameof(IsDataLoaded));
                }
                else
                {
                    var errorMessage = string.Join("; ", setupResult.Errors);
                    _messageStore.EnqueueMessage(
                        $"Failed to create database: {errorMessage}",
                        MessageTypes.Error); // No auto-dismiss for errors

                    // Failed - database not created
                    IsConnected = false;
                }
            }
            catch (Exception ex)
            {
                // Inform user of error
                _messageStore.EnqueueMessage(
                    $"Error creating database: {ex.Message}",
                    MessageTypes.Error);

                IsConnected = false;
            }
            finally
            {
                IsBusy = false;
            }
        }

        /// <summary>
        /// Command to connect to an existing database
        /// </summary>
        [RelayCommand]
        private async Task ConnectDatabaseAsync()
        {
            try
            {
                IsBusy = true;

                // Connect to existing database using the API method
                var connectResult = await _docManagerApi.ConnectDatabaseAsync(DatabasePath);

                if (connectResult.Success)
                {
                    // Load data into Manager
                    var loadResult = await _docManagerApi.LoadDataIntoManagerAsync(_manager);

                    if (loadResult.Success)
                    {
                        // Success - update connection status and statistics
                        IsConnected = true;

                        // Initialize custom fields after data load
                        InitializeCustomFields();

                        //check meta mapping is still correct:
                        var updatedFields = _manager.CloudDocManager?.MetaDataMapper?.CleanupMappings([.. _manager.GetAllCustomPropertyNames()]);

                        // Notify metadata mapping that database changed
                        _manager.CloudDocManager?.RaiseMappingsChanged();

                        UpdateStatistics();

                        // Inform user of success with auto-dismiss and list updated fields if any
                        if (updatedFields != null && updatedFields.Count > 0)
                        {
                            var fieldsList = string.Join(", ", updatedFields);
                            _messageStore.EnqueueMessage(
                                $"Database connected successfully: {Path.GetFileName(DatabasePath)}. Metadata mappings updated due to missing custom fields: {fieldsList}",
                                MessageTypes.Warning,
                                5); // Auto-dismiss after 5 seconds
                        }
                        else
                        {
                            // Inform user of success with auto-dismiss
                            _messageStore.EnqueueMessage(
                                $"Database connected successfully: {Path.GetFileName(DatabasePath)}",
                                MessageTypes.Information,
                                2); // Auto-dismiss after 2 seconds
                        }
                    }
                    else
                    {
                        // Database connected but data load failed
                        IsConnected = true;

                        _messageStore.EnqueueMessage(
                            "Database connected, but data load failed. Please check the logs for more details.",
                            MessageTypes.Warning,
                            5); // Auto-dismiss after 5 seconds
                    }

                    OnPropertyChanged(nameof(IsDatabaseReady));
                    OnPropertyChanged(nameof(CurrentDatabasePath));
                    OnPropertyChanged(nameof(IsDataLoaded));
                }
                else
                {
                    // Failed - connection failed
                    var errorMessage = string.Join("; ", connectResult.Errors);
                    _messageStore.EnqueueMessage(
                        $"Failed to connect to database: {errorMessage}",
                        MessageTypes.Error); // No auto-dismiss for errors

                    IsConnected = false;
                }
            }
            catch (Exception)
            {
                IsConnected = false;
            }
            finally
            {
                IsBusy = false;
            }
        }

        /// <summary>
        /// Command to browse for an existing database file
        /// </summary>
        [RelayCommand]
        private void BrowseDatabase()
        {
            try
            {

                var filePath = _dialogService.ShowOpenFileDialog(
                    "Select Database File",
                    "Database files (*.db)|*.db|SQLite files (*.sqlite)|*.sqlite|All files (*.*)|*.*");

                // Check for cancellation
                if (filePath == null || filePath.Length == 0)
                {
                    // User cancelled
                    return;
                }

                //set database path
                DatabasePath = filePath[0];
            }
            catch (Exception)
            {
                // Handle silently or add logging
            }
        }

        /// <summary>
        /// Command to test database connection
        /// </summary>
        [RelayCommand]
        private async Task TestDatabaseAsync()
        {
            try
            {
                IsBusy = true;

                var testResult = await _docManagerApi.TestDatabaseAsync();

                if (testResult.Success)
                {
                    _messageStore.EnqueueMessage(
                        testResult.Message,
                        MessageTypes.Information,
                        5); // Auto-dismiss after 5 seconds
                }
                else
                {
                    var errorMessage = testResult.HasErrors
                        ? string.Join("; ", testResult.Errors)
                        : testResult.Message;
                    _messageStore.EnqueueMessage(
                        $"Database test failed: {errorMessage}",
                        MessageTypes.Error); // No auto-dismiss for errors
                }
            }
            catch (Exception ex)
            {
                _messageStore.EnqueueMessage(
                    $"Database test failed: {ex.Message}",
                    MessageTypes.Error);
            }
            finally
            {
                IsBusy = false;
            }
        }

        #endregion

        #region Import/Export Commands

        /// <summary>
        /// Command to import documents from external source
        /// </summary>
        [RelayCommand]
        private async Task ImportDocumentsAsync()
        {
            try
            {
                IsBusy = true;
                _messageStore.EnqueueMessage("Importing documents...", MessageTypes.Information, dismissAfterSeconds: 3);

                // Check if data is loaded
                if (!_manager.IsDataLoaded)
                {
                    _messageStore.EnqueueMessage("No data loaded. Please connect to a database first.", MessageTypes.Error);
                    return;
                }

                // Show open file dialog
                var selectedPath = _dialogService.ShowOpenFileDialog(
                    "Import Documents",
                    "CSV files (*.csv)|*.csv|All files (*.*)|*.*");

                // Check for cancellation
                if (selectedPath == null || selectedPath.Length == 0)
                {
                    _messageStore.EnqueueMessage("Import cancelled.", MessageTypes.Information, dismissAfterSeconds: 3);
                    return;
                }

                // Create import service with unit of work
                var importService = new Core.Services.DocumentImportService(_docManagerApi.GetUnitOfWork()
                    ?? throw new InvalidOperationException("No database is connected."));

                // Perform import on background thread, passing the revision history mode
                var result = await Task.Run(() => importService.ImportDocumentsAsync(selectedPath[0], UseFullRevisionHistoryMode));

                // Reload data into manager
                await _docManagerApi.ReloadDataIntoManagerAsync(_manager);
                UpdateStatistics();

                if (result.IsImportSuccessful)
                {
                    _messageStore.EnqueueMessage(
                        $"Successfully imported: {result.DocumentsCreated} documents created, {result.DocumentsProcessed - result.DocumentsCreated} updated",
                        MessageTypes.Information, dismissAfterSeconds: 3);
                }
                else
                {
                    var errorMessage = result.HasErrors
                        ? $"Import completed with errors. {result.Message}. First error: {result.Errors.FirstOrDefault()}"
                        : result.Message;

                    _messageStore.EnqueueMessage(errorMessage, MessageTypes.Error);
                }
            }
            catch (Exception ex)
            {
                _messageStore.EnqueueMessage($"Import failed: {ex.Message}", MessageTypes.Error);
            }
            finally
            {
                IsBusy = false;
            }
        }

        /// <summary>
        /// Command to export documents to external format
        /// </summary>
        [RelayCommand]
        private async Task ExportDocumentsAsync()
        {
            try
            {
                IsBusy = true;
                _messageStore.EnqueueMessage("Exporting documents...", MessageTypes.Information, dismissAfterSeconds: 3);

                // Check if data is loaded
                if (!_manager.IsDataLoaded)
                {
                    _messageStore.EnqueueMessage("No data loaded. Please connect to a database first.", MessageTypes.Error);
                    return;
                }

                // Show save file dialog
                var selectedPath = _dialogService.ShowSaveFileDialog(
                    "Export Documents",
                    "CSV files (*.csv)|*.csv|All files (*.*)|*.*",
                    "Documents.csv");

                // Check for cancellation
                if (string.IsNullOrEmpty(selectedPath))
                {
                    _messageStore.EnqueueMessage("Export cancelled.", MessageTypes.Information, dismissAfterSeconds: 3);
                    return;
                }

                // Get data from manager
                var documents = _manager.GetAllDocuments().ToList();
                var customFieldDefinitions = _manager.GetActiveCustomFieldDefinitions().ToList();
                var revisions = _manager.GetAllRevisions().ToList();

                // Create export service and perform export, passing the revision history mode
                var exportService = new Core.Services.DocumentExportService();
                var success = await Task.Run(() =>
                    exportService.ExportDocuments(
                        selectedPath,
                        documents,
                        customFieldDefinitions,
                        revisions,
                        UseFullRevisionHistoryMode));

                if (success)
                {
                    _messageStore.EnqueueMessage(
                        $"Successfully exported {documents.Count} documents to {Path.GetFileName(selectedPath)}",
                        MessageTypes.Information, dismissAfterSeconds: 3);
                }
                else
                {
                    _messageStore.EnqueueMessage("Export failed. Please check the file path and try again.", MessageTypes.Error);
                }
            }
            catch (Exception ex)
            {
                _messageStore.EnqueueMessage($"Export failed: {ex.Message}", MessageTypes.Error);
            }
            finally
            {
                IsBusy = false;
            }
        }

        /// <summary>
        /// Command to export revisions to CSV format
        /// </summary>
        [RelayCommand]
        private async Task ExportRevisionsAsync()
        {
            try
            {
                IsBusy = true;
                _messageStore.EnqueueMessage("Exporting revisions...", MessageTypes.Information, dismissAfterSeconds: 3);

                // Check if data is loaded
                if (!_manager.IsDataLoaded)
                {
                    _messageStore.EnqueueMessage("No data loaded. Please connect to a database first.", MessageTypes.Error);
                    return;
                }

                // Show save file dialog
                var selectedPath = _dialogService.ShowSaveFileDialog(
                    "Export Revisions",
                    "CSV files (*.csv)|*.csv|All files (*.*)|*.*",
                    "Revisions.csv");

                // Check for cancellation
                if (string.IsNullOrEmpty(selectedPath))
                {
                    _messageStore.EnqueueMessage("Export cancelled.", MessageTypes.Information, dismissAfterSeconds: 3);
                    return;
                }

                // Get revisions from manager
                var revisions = _manager.GetAllRevisions().ToList();

                // Create export service and perform export
                var exportService = new Core.Services.RevisionExportService();
                var success = await Task.Run(() =>
                    exportService.ExportRevisions(selectedPath, revisions));

                if (success)
                {
                    _messageStore.EnqueueMessage(
                        $"Successfully exported {revisions.Count} revisions to {Path.GetFileName(selectedPath)}",
                        MessageTypes.Information, dismissAfterSeconds: 3);
                }
                else
                {
                    _messageStore.EnqueueMessage("Export failed. Please check the file path and try again.", MessageTypes.Error);
                }
            }
            catch (Exception ex)
            {
                _messageStore.EnqueueMessage($"Export failed: {ex.Message}", MessageTypes.Error);
            }
            finally
            {
                IsBusy = false;
            }
        }

        /// <summary>
        /// Command to import revisions from CSV format
        /// </summary>
        [RelayCommand]
        private async Task ImportRevisionsAsync()
        {
            try
            {
                IsBusy = true;
                _messageStore.EnqueueMessage("Importing revisions...", MessageTypes.Information, dismissAfterSeconds: 3);

                // Check if data is loaded
                if (!_manager.IsDataLoaded)
                {
                    _messageStore.EnqueueMessage("No data loaded. Please connect to a database first.", MessageTypes.Error);
                    return;
                }

                // Show open file dialog
                var selectedPath = _dialogService.ShowOpenFileDialog(
                    "Import Revisions",
                    "CSV files (*.csv)|*.csv|All files (*.*)|*.*");

                // Check for cancellation
                if (selectedPath == null || selectedPath.Length == 0)
                {
                    _messageStore.EnqueueMessage("Import cancelled.", MessageTypes.Information, dismissAfterSeconds: 3);
                    return;
                }

                // Create import service with unit of work
                var importService = new Core.Services.RevisionImportService(_docManagerApi.GetUnitOfWork()
                    ?? throw new InvalidOperationException("No database is connected."));

                // Perform import on background thread
                var result = await Task.Run(() => importService.ImportRevisionsAsync(selectedPath[0]));

                // Reload data into manager
                await _docManagerApi.ReloadDataIntoManagerAsync(_manager);
                UpdateStatistics();

                if (result.IsImportSuccessful)
                {
                    _messageStore.EnqueueMessage(
                        $"Successfully imported: {result.DocumentsCreated} revisions created, {result.DocumentsProcessed - result.DocumentsCreated} updated",
                        MessageTypes.Information, dismissAfterSeconds: 3);
                }
                else
                {
                    var errorMessage = result.HasErrors
                        ? $"Import completed with errors. {result.Message}. First error: {result.Errors.FirstOrDefault()}"
                        : result.Message;

                    _messageStore.EnqueueMessage(errorMessage, MessageTypes.Error);
                }
            }
            catch (Exception ex)
            {
                _messageStore.EnqueueMessage($"Import failed: {ex.Message}", MessageTypes.Error);
            }
            finally
            {
                IsBusy = false;
            }
        }

        #endregion

        #region Helper Methods

        /// <summary>
        /// Updates statistics from the Manager
        /// </summary>
        #endregion

        private void UpdateStatistics()
        {
            //TODO
        }
    }

}