package vn.goan.tripcard

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

class TripCardReceiver : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    val tripId = intent.data?.schemeSpecificPart ?: return
    TripCard.removed(context.applicationContext, tripId)
  }
}
