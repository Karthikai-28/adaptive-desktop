package com.karthi.adaptivelink

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews

internal object ContinueRequest {
    const val EXTRA = "daily_card_route"
    fun requested(context: Context, intent: Intent?): String? {
        val store = Store(context)
        return DailyCardRules.route(intent?.getStringExtra(EXTRA), intent?.getStringExtra(WidgetTarget.EXTRA),
            store.computer?.fingerprint, store.computers.map { it.fingerprint })
    }
    fun intent(context: Context): PendingIntent {
        val target = Store(context).computer?.fingerprint.orEmpty()
        val intent = Intent(context, MainActivity::class.java).setAction("com.karthi.adaptivelink.CONTINUE")
            .setData(Uri.parse("adaptive-widget://continue/$target")).putExtra(EXTRA, "continue")
            .putExtra(WidgetTarget.EXTRA, target).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        return PendingIntent.getActivity(context, 17802, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }
}

class StatusWidget : LinkWidgetBase() {
    override suspend fun draw(context: Context, client: LinkClient?): RemoteViews {
        val computer = Store(context).computer
        val reading = computer?.let { DailyCardData.read(context, client, it.fingerprint, "/v1/status") } ?: CardReading()
        return RemoteViews(context.packageName, R.layout.widget_daily).apply {
            setTextViewText(R.id.daily_title, computer?.name ?: "Computer connection")
            setTextViewText(R.id.daily_body, if (computer == null) "Open Adaptive Link to pair" else reading.error ?: DailyCardText.connection(reading))
            setTextViewText(R.id.daily_stamp, reading.caption())
            setTextViewText(R.id.daily_open, "Reconnect")
            setOnClickPendingIntent(R.id.daily_title, open(context))
            setOnClickPendingIntent(R.id.daily_refresh, tap(context, "look"))
            setOnClickPendingIntent(R.id.daily_open, tap(context, "reconnect"))
        }
    }
    override fun fit(views: RemoteViews, options: Bundle): RemoteViews = views.apply {
        setInt(R.id.daily_body, "setMaxLines", 1)
        setViewVisibility(R.id.daily_stamp, if (options.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, 120) < 120) View.GONE else View.VISIBLE)
    }
}

class HealthWidget : LinkWidgetBase() {
    override suspend fun draw(context: Context, client: LinkClient?): RemoteViews {
        val computer = Store(context).computer
        val summary = computer?.let { DailyCardData.read(context, client, it.fingerprint, "/v1/machine/summary") } ?: CardReading()
        val health = computer?.let { DailyCardData.read(context, client, it.fingerprint, "/v1/machine/health") } ?: CardReading()
        val oldest = listOf(summary, health).filter { it.data != null }.minByOrNull { it.at } ?: CardReading()
        return RemoteViews(context.packageName, R.layout.widget_daily).apply {
            setTextViewText(R.id.daily_title, "Computer health")
            setTextViewText(R.id.daily_body, if (computer == null) "Open Adaptive Link to pair" else DailyCardText.health(summary.data, health.data))
            setTextViewText(R.id.daily_stamp, oldest.copy(fresh = summary.fresh && health.fresh).caption())
            setOnClickPendingIntent(R.id.daily_refresh, tap(context, "look"))
            setOnClickPendingIntent(R.id.daily_open, open(context))
        }
    }
}

class ContinueWidget : LinkWidgetBase() {
    override suspend fun draw(context: Context, client: LinkClient?): RemoteViews = RemoteViews(context.packageName, R.layout.widget_daily).apply {
        setTextViewText(R.id.daily_title, "Continue work")
        setTextViewText(R.id.daily_body, Store(context).computer?.name ?: "Open Adaptive Link to pair")
        setTextViewText(R.id.daily_stamp, "Choose a window inside the app")
        setTextViewText(R.id.daily_refresh, "Open Continue")
        setOnClickPendingIntent(R.id.daily_refresh, if (Store(context).computer == null) open(context) else ContinueRequest.intent(context))
        setViewVisibility(R.id.daily_open, View.GONE)
    }
}
