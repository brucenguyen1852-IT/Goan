import ActivityKit
import Foundation

struct TripCardAttributes: ActivityAttributes {
  struct ContentState: Codable, Hashable {
    var card: [String: String]
  }

  var tripId: String
}

extension TripCardAttributes.ContentState {
  private func date(_ key: String) -> Date? {
    card[key].flatMap(Double.init).map { Date(timeIntervalSince1970: $0 / 1000) }
  }

  var rev: Double { card["rev"].flatMap(Double.init) ?? 0 }
  var eta: Date? { date("eta") }
  var progress: Double? { card["progress"].flatMap(Double.init).map { min(max($0 / 100, 0), 1) } }

  var staleDate: Date? {
    guard let sent = date("rev"), let seconds = (card["stale_s"] ?? card["keep_s"]).flatMap(Double.init) else { return nil }
    return sent.addingTimeInterval(seconds)
  }

  var span: ClosedRange<Date>? {
    guard let eta, let sent = date("rev"), eta > sent else { return nil }
    let whole = eta.timeIntervalSince(sent) / (1 - min(progress ?? 0, 0.97))
    return eta.addingTimeInterval(-whole)...eta
  }
}
