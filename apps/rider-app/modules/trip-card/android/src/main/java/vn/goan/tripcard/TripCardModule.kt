package vn.goan.tripcard

import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class TripCardModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("TripCard")

    AsyncFunction("end") { tripId: String ->
      appContext.reactContext?.let { TripCard.end(it.applicationContext, tripId, System.currentTimeMillis()) }
      Unit
    }
  }
}
