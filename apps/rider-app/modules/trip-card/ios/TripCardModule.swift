import ActivityKit
import ExpoModulesCore

public class TripCardModule: Module {
  public func definition() -> ModuleDefinition {
    Name("TripCard")

    Events("onToken")

    AsyncFunction("show") { (card: [String: String], withToken: Bool) in
      try await self.show(card, withToken: withToken)
    }

    AsyncFunction("end") { (tripId: String) in
      await self.end { $0 == tripId }
    }

    AsyncFunction("allow") { (on: Bool) in
      if !on { await self.end { _ in true } }
    }
  }

  private func show(_ card: [String: String], withToken: Bool) async throws {
    guard let tripId = card["trip_id"], ActivityAuthorizationInfo().areActivitiesEnabled else { return }
    let state = TripCardAttributes.ContentState(card: card)
    let content = ActivityContent(state: state, staleDate: state.staleDate)
    await end { $0 != tripId }
    if let running = Activity<TripCardAttributes>.activities.first(where: { $0.attributes.tripId == tripId && $0.activityState != .ended && $0.activityState != .dismissed }) {
      if running.content.state.rev < state.rev { await running.update(content) }
      return
    }
    let attributes = TripCardAttributes(tripId: tripId)
    guard withToken, let activity = try? Activity.request(attributes: attributes, content: content, pushType: .token) else {
      _ = try Activity.request(attributes: attributes, content: content)
      return
    }
    Task { [weak self] in
      for await token in activity.pushTokenUpdates {
        self?.sendEvent("onToken", ["tripId": tripId, "token": token.map { String(format: "%02x", $0) }.joined()])
      }
    }
  }

  private func end(where matches: (String) -> Bool) async {
    for activity in Activity<TripCardAttributes>.activities where matches(activity.attributes.tripId) {
      await activity.end(nil, dismissalPolicy: .immediate)
    }
  }
}
