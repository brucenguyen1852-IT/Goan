import ActivityKit
import SwiftUI
import WidgetKit

@main
struct TripCardWidgets: WidgetBundle {
  var body: some Widget {
    TripCardWidget()
  }
}

struct TripCardWidget: Widget {
  var body: some WidgetConfiguration {
    ActivityConfiguration(for: TripCardAttributes.self) { context in
      TripCardLock(state: context.state, stale: context.isStale)
        .activityBackgroundTint(.white)
        .activitySystemActionForegroundColor(Color(red: 0.07, green: 0.35, blue: 0.58))
        .widgetURL(URL(string: "goan://trip/\(context.attributes.tripId)"))
    } dynamicIsland: { context in
      DynamicIsland {
        DynamicIslandExpandedRegion(.bottom) {
          TripCardView(state: context.state, stale: context.isStale)
            .environment(\.colorScheme, .dark)
            .padding(.horizontal, 4)
        }
      } compactLeading: {
        Image("Car").resizable().scaledToFit().frame(height: 16)
      } compactTrailing: {
        TripCardClock(state: context.state, stale: context.isStale)
      } minimal: {
        TripCardRing(state: context.state, stale: context.isStale)
      }
      .keylineTint(Color("Done"))
      .widgetURL(URL(string: "goan://trip/\(context.attributes.tripId)"))
    }
  }
}

struct TripCardLock: View {
  @Environment(\.isLuminanceReduced) private var dimmed
  let state: TripCardAttributes.ContentState
  let stale: Bool

  var body: some View {
    TripCardView(state: state, stale: stale)
      .padding(16)
      .background(Color("Paper"))
      .environment(\.colorScheme, dimmed ? .dark : .light)
  }
}

struct TripCardView: View {
  @Environment(\.isLuminanceReduced) private var dimmed
  let state: TripCardAttributes.ContentState
  let stale: Bool

  private var calm: Bool { stale && state.card["stale_title"] != nil }

  private var title: Text {
    if calm { return Text(verbatim: state.card["stale_title"] ?? "") }
    if dimmed, state.eta != nil, let still = state.card["stale_title"] { return Text(verbatim: still) }
    if let lead = state.card["lead"], let eta = state.eta, eta > .now {
      return Text("\(lead) \(Text(timerInterval: Date.now...eta, countsDown: true, showsHours: false))")
    }
    return Text(verbatim: state.card["title"] ?? "")
  }

  var body: some View {
    VStack(alignment: .leading, spacing: 4) {
      title
        .font(.headline)
        .monospacedDigit()
        .foregroundStyle(Color("Ink"))
        .lineLimit(2)
        .minimumScaleFactor(0.8)
      Text(verbatim: state.card[calm ? "stale_text" : "text"] ?? "")
        .font(.subheadline)
        .foregroundStyle(Color("Ink").opacity(0.86))
        .lineLimit(2)
        .minimumScaleFactor(0.85)
      if let progress = state.progress {
        TripCardRoad(progress: progress).padding(.top, 4)
      }
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .dynamicTypeSize(...DynamicTypeSize.accessibility1)
  }
}

struct TripCardRoad: View {
  let progress: Double
  private let car = CGSize(width: 53, height: 28)

  var body: some View {
    GeometryReader { box in
      let run = max(box.size.width - car.width, 0)
      ZStack(alignment: .bottomLeading) {
        Capsule().fill(Color("Rest")).frame(width: run, height: 6).offset(x: car.width / 2, y: -3)
        Capsule().fill(Color("Done")).frame(width: max(run * progress, 6), height: 6).offset(x: car.width / 2, y: -3)
        Circle().fill(Color("Goal")).frame(width: 12, height: 12).offset(x: car.width / 2 + run - 6)
        Image("Car").resizable().scaledToFit().frame(width: car.width, height: car.height).offset(x: run * progress, y: -2)
      }
      .frame(maxHeight: .infinity, alignment: .bottom)
    }
    .frame(height: 30)
    .environment(\.layoutDirection, .leftToRight)
    .accessibilityHidden(true)
  }
}

struct TripCardClock: View {
  let state: TripCardAttributes.ContentState
  let stale: Bool

  var body: some View {
    if !stale, let eta = state.eta, eta > .now {
      Text(timerInterval: Date.now...eta, countsDown: true, showsHours: false)
        .monospacedDigit()
        .multilineTextAlignment(.trailing)
        .frame(width: 44)
        .foregroundStyle(.white)
    } else {
      Image(systemName: state.progress == 1 ? "checkmark" : "ellipsis").foregroundStyle(.white)
    }
  }
}

struct TripCardRing: View {
  let state: TripCardAttributes.ContentState
  let stale: Bool

  var body: some View {
    if !stale, let span = state.span {
      ProgressView(timerInterval: span, countsDown: false) {} currentValueLabel: {}
        .progressViewStyle(.circular)
        .tint(Color("Goal"))
    } else {
      Image("Car").resizable().scaledToFit().padding(2)
    }
  }
}
