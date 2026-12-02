package com.karthi.adaptivelink

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import org.json.JSONObject

/** Advisory snapshots; timer and permission actions stay in the authenticated desk. */
abstract class DeskWidget : LinkWidgetBase() {
    abstract val title: String
    abstract val endpoint: String
    abstract fun summary(data: JSONObject): String

    override suspend fun draw(context: Context, client: LinkClient?): RemoteViews {
        val data = client?.get(endpoint)
        return RemoteViews(context.packageName, R.layout.widget_status).apply {
            setTextViewText(R.id.status_name, title)
            setTextViewText(R.id.status_line, when {
                Store(context).computer == null -> "Open Adaptive Link to pair"
                data == null -> "Offline · tap to refresh"
                data.has("error") -> data.optString("error")
                else -> summary(data)
            })
            setTextViewText(R.id.status_detail, "Snapshot · tap to refresh")
            setOnClickPendingIntent(R.id.status_root, tap(context, "look"))
            setOnClickPendingIntent(R.id.status_name, if (Store(context).computer == null) open(context)
                else PendingIntent.getActivity(context, 17801,
                    Intent(context, DeskActivity::class.java), PendingIntent.FLAG_IMMUTABLE))
        }
    }
}

class FocusWidget : DeskWidget() {
    override val title = "Focus timer"
    override val endpoint = "/v1/focus"
    override fun summary(data: JSONObject): String = when (data.optString("status")) {
        "RUNNING" -> "${data.optString("formatted")} remaining"
        "PAUSED" -> "Paused · ${data.optString("formatted")}"
        "IDLE" -> "No active timer"
        "EXPIRED" -> "Timer finished"
        else -> "Timer unavailable"
    }
}

class SessionsWidget : DeskWidget() {
    override val title = "Claude sessions"
    override val endpoint = "/v1/claude/sessions"
    override fun summary(data: JSONObject): String {
        val sessions = data.optJSONArray("sessions") ?: return "Sessions unavailable"
        val rows = (0 until sessions.length()).mapNotNull { sessions.optJSONObject(it) }
        val waiting = rows.count { it.optString("state") == "waiting" }
        val working = rows.count { it.optString("state") == "working" }
        return if (rows.isEmpty()) "No active sessions" else "$working working · $waiting waiting"
    }
}
