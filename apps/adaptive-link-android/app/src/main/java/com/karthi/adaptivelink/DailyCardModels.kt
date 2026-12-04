package com.karthi.adaptivelink

import org.json.JSONObject
import java.util.Locale

internal object DailyCardRules {
    val defaults = listOf("connection", "health", "continue", "usage")
    val all = defaults + listOf("focus", "sessions")
    fun order(saved: List<String>?): List<String> = saved?.filter { it in all }?.distinct() ?: defaults
    fun move(items: List<String>, id: String, offset: Int): List<String> {
        val from = items.indexOf(id)
        if (from < 0 || from + offset !in items.indices) return items
        return items.toMutableList().apply { add(from + offset, removeAt(from)) }
    }
    fun poll(home: Boolean, foreground: Boolean, enabled: Boolean) = home && foreground && enabled
    fun route(route: String?, target: String?, selected: String?, paired: List<String>): String? =
        route?.takeIf { it == "continue" && !target.isNullOrEmpty() && target == selected && target in paired }
    fun age(at: Long, now: Long = System.currentTimeMillis()): String = when {
        at <= 0 -> "Not updated yet"
        now - at < 60_000 -> "Updated just now"
        now - at < 3_600_000 -> "Updated ${(now - at) / 60_000}m ago"
        else -> "Updated ${(now - at) / 3_600_000}h ago"
    }
}

internal object DailyCardText {
    fun title(kind: String) = when (kind) {
        "connection" -> "Computer connection"; "health" -> "Computer health"
        "continue" -> "Continue work"; "usage" -> "AI usage"
        "focus" -> "Focus timer"; else -> "Claude sessions"
    }
    fun valid(endpoint: String, data: JSONObject?): Boolean = data != null && !data.has("error") && data.optBoolean("ok", true) && when (endpoint) {
        "/v1/status" -> data.has("capabilities")
        "/v1/machine/summary" -> data.optJSONObject("memory") != null && data.optJSONArray("load") != null
        "/v1/machine/health" -> data.has("battery")
        "/v1/focus" -> data.optString("status") in listOf("RUNNING", "PAUSED", "IDLE", "EXPIRED")
        "/v1/claude/sessions" -> data.optJSONArray("sessions") != null
        "/v1/ai-usage" -> UsageState.valid(data)
        else -> false
    }
    fun connection(reading: CardReading): String = if (!reading.fresh) "Unreachable" else
        "Connected · " + when (reading.data?.optString("via")) { "usb" -> "USB"; "lan" -> "LAN"; "direct" -> "Direct"; else -> "Link" }
    private fun number(data: JSONObject?, key: String): Double? = data?.optDouble(key)?.takeIf { it.isFinite() && it >= 0 }
    private fun gb(value: Double) = String.format(Locale.getDefault(), "%.1f GB", value / 1073741824)
    fun healthRows(summary: JSONObject?, health: JSONObject?): List<Pair<String, String>> {
        val battery = health?.optJSONObject("battery")
        val percent = number(battery, "percent")?.takeIf { it <= 100 }
        val memory = summary?.optJSONObject("memory")
        val total = number(memory, "total")?.takeIf { it > 0 }
        val available = number(memory, "available")
        val load = summary?.optJSONArray("load")?.optDouble(0)?.takeIf { it.isFinite() && it >= 0 }
        val disks = summary?.optJSONArray("disks")
        val free = disks?.let { (0 until it.length()).mapNotNull { i -> number(it.optJSONObject(i), "free") }.takeIf { it.isNotEmpty() } }
        return listOf(
            "Battery" to (percent?.let { "${it.toInt()}%" + if (battery?.optBoolean("charging") == true) " · charging" else "" } ?: "Unavailable"),
            "Memory" to (if (total != null && available != null && available <= total) "${gb(total - available)} / ${gb(total)}" else "Unavailable"),
            "CPU load (1 min)" to (load?.let { String.format(Locale.getDefault(), "%.2f", it) } ?: "Unavailable"),
            "Disk free" to (free?.joinToString(" · ") { gb(it) } ?: "Unavailable"),
        )
    }
    fun health(summary: JSONObject?, health: JSONObject?): String =
        healthRows(summary, health).joinToString("\n") { (label, value) -> "$label: $value" }
}

internal data class CardReading(val data: JSONObject? = null, val at: Long = 0, val fresh: Boolean = false, val error: String? = null) {
    fun caption(): String = (if (!fresh && data != null) "Saved · " else "") + DailyCardRules.age(at)
}
