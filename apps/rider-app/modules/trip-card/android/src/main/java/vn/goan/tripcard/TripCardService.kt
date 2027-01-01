package vn.goan.tripcard

import com.google.firebase.messaging.RemoteMessage
import expo.modules.notifications.service.ExpoFirebaseMessagingService

class TripCardService : ExpoFirebaseMessagingService() {
  override fun onMessageReceived(remoteMessage: RemoteMessage) {
    val data = remoteMessage.data
    if (data["type"] == "trip_live" && data["op"] != null) {
      TripCard.receive(applicationContext, data)
    } else {
      super.onMessageReceived(remoteMessage)
    }
  }
}
