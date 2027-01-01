package vn.goan.tripcard

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.util.Log
import android.widget.RemoteViews
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.graphics.drawable.IconCompat
import org.json.JSONObject

internal object TripCard {
  private const val TAG = "TripCard"
  private const val STORE = "goan_trip_card"
  private const val GATE = "goan_trip_card_gate"
  private const val QUIET = "trip-live"
  private const val LOUD = "trip"
  private const val DAY_MS = 86_400_000L

  @Synchronized
  fun receive(context: Context, data: Map<String, String>) {
    val tripId = data["trip_id"] ?: return
    val rev = data["rev"]?.toLongOrNull() ?: return
    if (gate(context).getBoolean("off", false)) return
    val before = load(context, tripId)
    if (before != null && rev <= before.optLong("rev")) return
    if (data["op"] == "end") return end(context, tripId, rev)

    val card = JSONObject(data)
    val hidden = before?.optString("hidden").orEmpty()
    if (hidden.isNotEmpty() && hidden == data["stage"] && data["alert"] != "1") {
      save(context, tripId, card.put("hidden", hidden))
      return
    }
    show(context, tripId, card, calm = false)
  }

  @Synchronized
  fun close(context: Context, tripId: String) {
    end(context, tripId, maxOf(System.currentTimeMillis(), load(context, tripId)?.optLong("rev") ?: 0L))
  }

  @Synchronized
  fun allow(context: Context, on: Boolean) {
    gate(context).edit().putBoolean("off", !on).commit()
    if (on) return
    val store = context.getSharedPreferences(STORE, Context.MODE_PRIVATE)
    for (tripId in store.all.keys) NotificationManagerCompat.from(context).cancel("trip-$tripId", 0)
    store.edit().clear().commit()
  }

  private fun end(context: Context, tripId: String, rev: Long) {
    NotificationManagerCompat.from(context).cancel("trip-$tripId", 0)
    save(context, tripId, JSONObject().put("rev", rev))
  }

  @Synchronized
  fun removed(context: Context, tripId: String) {
    val card = load(context, tripId) ?: return
    val until = card.optLong("until")
    if (until == 0L) return
    if (System.currentTimeMillis() < until - 1_000) {
      save(context, tripId, card.put("hidden", card.optString("stage")))
    } else if (card.has("stale_title") && !card.optBoolean("calm")) {
      show(context, tripId, card.put("alert", "0"), calm = true)
    }
  }

  private fun show(context: Context, tripId: String, card: JSONObject, calm: Boolean) {
    val loud = card.optString("alert") == "1"
    val title = card.optString(if (calm) "stale_title" else "title")
    val text = card.optString(if (calm) "stale_text" else "text")
    val progress = card.optString("progress").toIntOrNull()?.coerceIn(0, 100)
    val minutes = card.optString("minutes").takeIf { it.isNotEmpty() && !calm }
    val seconds = card.optString(if (calm || !card.has("stale_s")) "keep_s" else "stale_s").toLongOrNull() ?: 300L

    val builder = NotificationCompat.Builder(context, channel(context, loud))
      .setSmallIcon(R.drawable.trip_card_icon)
      .setColor(ContextCompat.getColor(context, R.color.trip_card_done))
      .setContentTitle(title)
      .setContentText(text)
      .setContentIntent(open(context, tripId))
      .setDeleteIntent(gone(context, tripId))
      .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
      .setPriority(if (loud) NotificationCompat.PRIORITY_MAX else NotificationCompat.PRIORITY_LOW)
      .setCategory(NotificationCompat.CATEGORY_PROGRESS)
      .setOngoing(true)
      .setOnlyAlertOnce(!loud)
      .setShowWhen(false)
      .setTimeoutAfter(seconds * 1_000)
      .setRequestPromotedOngoing(true)
    if (loud) builder.setDefaults(NotificationCompat.DEFAULT_ALL)
    if (minutes != null) builder.setShortCriticalText("$minutes phút")

    if (progress != null && Build.VERSION.SDK_INT >= 36) {
      builder.setStyle(track(context, progress))
    } else if (progress != null) {
      builder
        .setStyle(NotificationCompat.DecoratedCustomViewStyle())
        .setCustomContentView(views(context, R.layout.trip_card_small, title, text, progress))
        .setCustomBigContentView(views(context, R.layout.trip_card_big, title, text, progress))
    }

    save(context, tripId, card.put("until", System.currentTimeMillis() + seconds * 1_000).put("calm", calm))
    try {
      NotificationManagerCompat.from(context).notify("trip-$tripId", 0, builder.build())
    } catch (e: SecurityException) {
      Log.w(TAG, "notifications are off")
    }
  }

  private fun track(context: Context, progress: Int): NotificationCompat.ProgressStyle =
    NotificationCompat.ProgressStyle()
      .setStyledByProgress(true)
      .setProgressSegments(
        listOf(
          NotificationCompat.ProgressStyle.Segment(94).setColor(ContextCompat.getColor(context, R.color.trip_card_done)),
          NotificationCompat.ProgressStyle.Segment(6).setColor(ContextCompat.getColor(context, R.color.trip_card_goal)),
        ),
      )
      .setProgress(progress)
      .setProgressTrackerIcon(IconCompat.createWithResource(context, R.drawable.trip_card_car))

  private fun views(context: Context, layout: Int, title: String, text: String, progress: Int): RemoteViews =
    RemoteViews(context.packageName, layout).apply {
      setTextViewText(R.id.trip_card_title, title)
      if (layout == R.layout.trip_card_big) setTextViewText(R.id.trip_card_text, text)
      setProgressBar(R.id.trip_card_bar, 100, progress, false)
      setFloat(R.id.trip_card_road, "setWeightSum", 100f / progress.coerceAtLeast(1))
    }

  private fun channel(context: Context, loud: Boolean): String {
    if (Build.VERSION.SDK_INT < 26) return QUIET
    val manager = context.getSystemService(NotificationManager::class.java)
    if (loud && manager.getNotificationChannel(LOUD) != null) return LOUD
    if (manager.getNotificationChannel(QUIET) == null) {
      val quiet = NotificationChannel(QUIET, context.getString(R.string.trip_card_channel), NotificationManager.IMPORTANCE_LOW)
      quiet.lockscreenVisibility = NotificationCompat.VISIBILITY_PUBLIC
      quiet.setShowBadge(false)
      manager.createNotificationChannel(quiet)
    }
    return QUIET
  }

  private fun open(context: Context, tripId: String): PendingIntent {
    val intent = Intent(Intent.ACTION_VIEW, Uri.parse("goan://trip/$tripId"))
      .setPackage(context.packageName)
      .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
    return PendingIntent.getActivity(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
  }

  private fun gone(context: Context, tripId: String): PendingIntent {
    val intent = Intent(context, TripCardReceiver::class.java).setData(Uri.fromParts("trip", tripId, null))
    return PendingIntent.getBroadcast(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
  }

  private fun gate(context: Context) = context.getSharedPreferences(GATE, Context.MODE_PRIVATE)

  private fun load(context: Context, tripId: String): JSONObject? =
    context.getSharedPreferences(STORE, Context.MODE_PRIVATE).getString(tripId, null)?.let { runCatching { JSONObject(it) }.getOrNull() }

  private fun save(context: Context, tripId: String, card: JSONObject) {
    val store = context.getSharedPreferences(STORE, Context.MODE_PRIVATE)
    val old = System.currentTimeMillis() - DAY_MS
    val edit = store.edit()
    for (key in store.all.keys) {
      if (key != tripId && (load(context, key)?.optLong("rev") ?: 0L) < old) edit.remove(key)
    }
    edit.putString(tripId, card.toString()).commit()
  }
}
