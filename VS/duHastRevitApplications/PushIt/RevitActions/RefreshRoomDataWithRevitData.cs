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

using Autodesk.Revit.DB;
using duHastNet.PushIt.Models;
using System.Collections.Generic;

namespace duHastNet.PushIt.RevitActions
{
    public class RefreshRoomDataWithRevitData : RevitActionBase, duHastNet.RevitUtils.RevitActions.IRevitAction
    {

        private readonly ViewModels.RoomsMainViewModel _roomsMainViewModel;
        public ViewModels.RoomsMainViewModel RoomsMainViewModel => _roomsMainViewModel;

        //current set or push it mock rooms
        private List<RoomRevit>? _roomsData;

        public (string messageAction, Utils.WPF.Stores.MessageTypes messageActionType) Execute(Document doc)
        {
            try
            {
                // refresh the rooms data model rooms from the SoA with the rooms from the revit model
                List<Models.RoomDataModel> updatedSoARooms = RefreshRoomData(
                    doc,
                    RevitModel._roomsContainer.GetAllRooms(),
                    RevitModel.GetEnabledCategoryNames()
                 );

                // refresh new rooms
                List<Models.RoomDataModel> updatedNewRooms = RefreshRoomData(
                    doc,
                    RevitModel._roomsContainer.GetAllNewRooms(),
                    RevitModel.GetEnabledCategoryNames()
                );

                // refresh split rooms — same pattern as new rooms
                List<Models.RoomDataModel> updatedSplitRooms = RefreshRoomData(
                    doc,
                    RevitModel._roomsContainer.GetAllSplitRooms(),
                    RevitModel.GetEnabledCategoryNames()
                );

                // clear all rooms (SoA, new, and split) then re-add the refreshed lists
                RevitModel.ClearAllRooms();

                int countSoARooms = 0;
                if (updatedSoARooms != null)
                {
                    foreach (var room in updatedSoARooms)
                        RevitModel.AddRoom(room);
                    countSoARooms = updatedSoARooms.Count;
                }

                int countNewRooms = 0;
                if (updatedNewRooms != null && updatedNewRooms.Count > 0)
                {
                    foreach (var room in updatedNewRooms)
                        RevitModel.AddNewRoom(room);
                    countNewRooms = updatedNewRooms.Count;
                }

                int countSplitRooms = 0;
                if (updatedSplitRooms != null && updatedSplitRooms.Count > 0)
                {
                    foreach (var room in updatedSplitRooms)
                        RevitModel.AddSplitRoom(room);
                    countSplitRooms = updatedSplitRooms.Count;
                }

                return ($"{countSoARooms} SoA rooms, {countNewRooms} new rooms and {countSplitRooms} split rooms updated from the Revit model.", Utils.WPF.Stores.MessageTypes.Information);


            }
            catch (System.Exception ex)
            {
                //log the exception
                AddMessage($"Error refreshing room data from Revit: {ex.Message}", Utils.WPF.Stores.MessageTypes.Error);
            }

            // build the return message depending on error count
            return GetReturnValue("Refreeshed pushed room count from Revit.");
        }

        /// <summary>
        /// Refresh the rooms data model with the rooms from the revit model
        /// </summary>
        /// <param name="doc"></param>
        /// <param name="roomsDataModel"></param>
        /// <param name="supportedCategoryName"></param>
        /// <returns></returns>
        public List<Models.RoomDataModel> RefreshRoomData(
            Document doc,
            List<Models.RoomDataModel> roomsDataModel,
            List<string> supportedCategoryName)
        {

            // check if we already have the current set of revit rooms
            _roomsData ??= Utilities.Revit.FamilyGet.GetAllSupportedFamilies(
                    doc: doc,
                    revitDataModel: RevitModel,
                    supportedCategoryNames: supportedCategoryName,
                    AddMessage: AddMessage);


            //if the update failed return the rooms data model unchanged
            if (_roomsData == null )
            {
                return roomsDataModel;
            }

            //Note:
            //if there are no mock rooms of the defined categories in the model any more or never where ( _roomsData count is 0 )
            //the list of matching rooms in revit will be cleared from the room in the data model in the function call below

            // get the documents current design set and option
            (string designSetName, string designOptionName) = Utilities.Revit.DesignSetAndOptionUtils.GetActiveDesignSetAndOptionName(doc);

            // update the ui with the current design set and option
            _roomsMainViewModel.ActiveDesignOptionName = designOptionName;
            _roomsMainViewModel.ActiveDesignSetName = designSetName;

            // update rooms data model with revit rooms
            roomsDataModel = Utilities.UpdateRoomDataModelWithRoomsRevitModelUtils.UpdateRoomDataModelWithRoomsRevitModel(
                 roomsDataModel: roomsDataModel,
                 roomsRevit: _roomsData,
                 revitModelActiveDesignSetName: designSetName,
                 revitModelActiveDesignOptionName: designOptionName);

            return roomsDataModel;
        }


        public RefreshRoomDataWithRevitData(
            RevitDataModel revitModel,
            ViewModels.RoomsMainViewModel roomsMainViewModel,
            List<Models.RoomRevit>? revitMockRooms = null)
        {
            RevitModel = revitModel;
            _roomsMainViewModel = roomsMainViewModel;
            _roomsData = revitMockRooms;
        }
    }
}
