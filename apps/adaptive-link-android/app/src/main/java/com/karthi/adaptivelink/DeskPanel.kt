package com.karthi.adaptivelink

import android.app.NotificationManager
import android.app.PendingIntent
import android.content.*
import android.os.BatteryManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.WindowManager
import androidx.activity.compose.setContent
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.core.app.NotificationCompat
import androidx.fragment.app.FragmentActivity
import kotlinx.coroutines.*
import org.json.JSONObject
import java.time.LocalTime
import java.time.format.DateTimeFormatter

internal object DeskMode {
    var online by mutableStateOf(false)
    var charging by mutableStateOf(false)
    private var installed = false
    private var offered = false
    private val handler = Handler(Looper.getMainLooper())
    fun connected(context: Context, value: Boolean) = handler.post {
        online = value
        val app = context.applicationContext
        if (!installed) {
            installed = true
            app.registerReceiver(object : BroadcastReceiver() {
                override fun onReceive(context: Context, intent: Intent) {
                    if (intent.action == Intent.ACTION_SCREEN_OFF) { DeskAuth.lock(); return }
                    charging = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
                    offer(app)
                }
            }, IntentFilter(Intent.ACTION_BATTERY_CHANGED).apply { addAction(Intent.ACTION_SCREEN_OFF) })
        }
        offer(app)
    }
    private fun offer(context: Context) {
        if (!online || !charging) { offered = false; return }
        if (offered) return
        offered = true
        val open = Intent(context, net.oxog.phonebox.deskpanel.MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra("automatic", true)
        // Android may deny background launches. The notification remains a supported entry point.
        runCatching { context.startActivity(open) }
        if (EventsService.mayNotify(context)) {
            val pending = PendingIntent.getActivity(context, 17800, open, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            context.getSystemService(NotificationManager::class.java).notify(17800,
                NotificationCompat.Builder(context, EventsService.CHANNEL_SERVICE).setSmallIcon(R.drawable.ic_launcher)
                    .setContentTitle("Desk Panel").setContentText("Charging and connected · tap to open")
                    .setContentIntent(pending).setAutoCancel(true).build())
        }
    }
}

class DeskActivity : FragmentActivity() {
    var panelVisible by mutableStateOf(false)
        private set
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setShowWhenLocked(true)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        setContent {
            MaterialTheme(colorScheme = Colors, typography = LinkTypography, shapes = LinkShapes) {
                Surface(Modifier.fillMaxSize(), color = androidx.compose.ui.graphics.Color.Black) {
                    val client = remember { Link.client(this) }
                    if (client != null) DeskPanel(this, client) else Text("Pair a computer to open Desk Panel")
                }
            }
        }
    }
    override fun onStart() {
        super.onStart()
        panelVisible = true
        if (DeskMode.online && DeskMode.charging) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }
    override fun onStop() {
        panelVisible = false
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        super.onStop()
    }
}

@Composable
internal fun DeskPanel(activity: DeskActivity, client: LinkClient) {
    var config by remember { mutableStateOf(JSONObject()) }
    var snapshots by remember { mutableStateOf(mapOf<String, JSONObject>()) }
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var touched by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var note by remember { mutableStateOf("") }
    var online by remember { mutableStateOf(DeskMode.online) }
    var confirming by remember { mutableStateOf<JSONObject?>(null) }
    val scope = rememberCoroutineScope()
    val tiles = config.optJSONArray("tiles")?.let { values -> (0 until values.length()).map { values.getString(it) } }
        ?: listOf("claude", "usage", "media", "focus", "machine", "buttons", "office")
    val hour = LocalTime.now().hour
    val start = config.optInt("night_start", 22)
    val end = config.optInt("night_end", 7)
    val night = DeskRules.night(hour, start, end, config.optBoolean("locked"))
    val dim = now - touched > config.optInt("idle_seconds", 120) * 1000L
    val visible = if (night) tiles.filter { it == "claude" } else tiles
    val currentComputer = remember { Store(activity).computer?.fingerprint }
    LaunchedEffect(Unit) {
        while (isActive) {
            now = System.currentTimeMillis()
            if (Store(activity).computer?.fingerprint != currentComputer) { activity.finish(); break }
            if (!DeskMode.charging && activity.intent.getBooleanExtra("automatic", false)) { activity.finish(); break }
            delay(1000)
        }
    }
    LaunchedEffect(visible, activity.panelVisible) {
        if (!activity.panelVisible) return@LaunchedEffect
        while (isActive) {
            val result = withContext(Dispatchers.IO) {
                if (client.host == null) client.connect()
                val settings = client.get("/v1/desk")?.takeUnless { it.has("error") }
                val data = mutableMapOf<String, JSONObject>()
                if (settings != null) for (tile in visible.filter { it in settings.optJSONArray("tiles").strings() }) {
                    val path = when (tile) {
                        "claude" -> "/v1/claude/sessions"
                        "usage" -> "/v1/ai-usage"
                        "media" -> "/v1/media"
                        "focus" -> "/v1/focus"
                        "machine" -> "/v1/tasks"
                        "office" -> "/v1/office/api/inbox?state=NEEDS_ATTENTION,IN_PROGRESS&limit=1"
                        else -> null
                    }
                    if (path != null) client.get(path)?.let { data[tile] = it }
                    if (tile == "machine") client.get("/v1/machine/health")?.let { data["health"] = it }
                }
                settings to data
            }
            online = result.first != null
            result.first?.let { config = it }
            snapshots = result.second
            delay(5000)
        }
    }
    DisposableEffect(online, DeskMode.charging, dim, night, activity.panelVisible) {
        if (DeskRules.keepAwake(DeskMode.charging, online, activity.panelVisible)) activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        activity.window.attributes = activity.window.attributes.apply { screenBrightness = if (dim || night) .03f else -1f }
        onDispose { activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); activity.window.attributes = activity.window.attributes.apply { screenBrightness = -1f } }
    }
    fun act(path: String, body: JSONObject) = DeskAuth.run(activity) {
        scope.launch {
            val reply = withContext(Dispatchers.IO) { client.post(path, body) }
            note = if (reply != null && !reply.has("error") && reply.optBoolean("ok", true)) "Done" else reply?.optString("error") ?: "Computer unavailable"
        }
    }
    Column(Modifier.fillMaxSize().systemBarsPadding().padding(12.dp)
        .offset { val shift = DeskRules.shift(now); IntOffset(shift, -shift) }
        .pointerInput(dim) {
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                val waking = dim
                touched = System.currentTimeMillis()
                if (waking) {
                    down.consume()
                    do { val event = awaitPointerEvent(PointerEventPass.Initial); event.changes.forEach { it.consume() } }
                    while (event.changes.any { it.pressed })
                }
            }
        }) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(if (night) LocalTime.now().format(DateTimeFormatter.ofPattern("HH:mm")) else "Desk Panel", style = MaterialTheme.typography.headlineSmall)
            TextButton(onClick = { activity.finish() }) { Text("Close") }
        }
        if (!online) Text("Computer asleep or disconnected · reconnecting")
        if (note.isNotEmpty()) Text(note, style = MaterialTheme.typography.bodySmall)
        ClaudeAsks.cards.values.filter { it.optString("computer") == currentComputer }.firstOrNull()?.let { ClaudeCard(activity, client, it) }
        LazyVerticalGrid(columns = GridCells.Adaptive(250.dp), verticalArrangement = Arrangement.spacedBy(8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(visible, key = { it }) { tile ->
                val data = snapshots[tile]
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(tile.replaceFirstChar { it.uppercase() }, style = MaterialTheme.typography.titleMedium)
                        when (tile) {
                            "claude" -> {
                                val sessions = data?.optJSONArray("sessions").rows()
                                if (sessions.isEmpty()) Text("No active Claude sessions")
                                sessions.forEach { item ->
                                    Text("${item.optString("project")} · ${item.optString("state")} · ${((now / 1000 - item.optLong("at")) / 60).coerceAtLeast(0)}m", style = MaterialTheme.typography.bodySmall)
                                    if (item.optString("tmux").isNotEmpty()) TextButton(onClick = {
                                        DeskAuth.run(activity) { activity.startActivity(ClaudeAsks.sessionIntent(activity, item.optString("tmux"))) }
                                    }) { Text("Open session") }
                                }
                            }
                            "usage" -> UsageState.providers.forEach { provider ->
                                Text("${provider.replaceFirstChar { it.uppercase() }} · ${UsageState.percent(data, provider, false)?.toInt()?.let { "$it%" } ?: "unavailable"} · weekly ${UsageState.percent(data, provider, true)?.toInt()?.let { "$it%" } ?: "—"}", style = MaterialTheme.typography.bodySmall)
                            }
                            "media" -> {
                                val player = data?.optJSONArray("players").rows().firstOrNull()
                                Text(player?.optString("title")?.ifBlank { "Nothing playing" } ?: "Nothing playing")
                                Row { listOf("previous" to "Previous", "play-pause" to "Play/pause", "next" to "Next").forEach { (action, label) ->
                                    TextButton(onClick = { act("/v1/media", JSONObject().put("action", action)) }) { Text(label, style = MaterialTheme.typography.labelSmall) }
                                } }
                                Row { listOf("down" to "Volume −", "up" to "Volume +").forEach { (action, label) ->
                                    TextButton(onClick = { act("/v1/volume", JSONObject().put("action", action)) }) { Text(label) }
                                } }
                            }
                            "focus" -> {
                                Text(data?.optString("formatted")?.ifBlank { null } ?: data?.optString("error") ?: "No timer")
                                Row { TextButton(onClick = { act("/v1/focus", JSONObject().put("action", "start").put("seconds", 1500)) }) { Text("Start 25 min") }
                                    TextButton(onClick = { act("/v1/focus", JSONObject().put("action", "stop")) }) { Text("Stop") } }
                            }
                            "machine" -> {
                                val summary = data?.optJSONObject("summary")
                                val memory = summary?.optJSONObject("memory")
                                Text("Load ${summary?.optJSONArray("load")?.optDouble(0) ?: "—"} · memory ${memory?.let { ((it.optLong("total") - it.optLong("available")) / 1073741824.0).let { n -> "%.1f GB".format(n) } } ?: "—"}", style = MaterialTheme.typography.bodySmall)
                                val temperatures = snapshots["health"]?.optJSONArray("temperatures").rows()
                                temperatures.maxOfOrNull { it.optDouble("celsius") }?.let { Text("${it.toInt()}°C", style = MaterialTheme.typography.bodySmall) }
                                val process = data?.optJSONArray("processes").rows().firstOrNull()
                                if (process != null) {
                                    Text(process.optString("name"), style = MaterialTheme.typography.bodySmall)
                                    TextButton(onClick = { confirming = process }) { Text("End process") }
                                } else Text("Task access unavailable")
                            }
                            "buttons" -> Store(activity).controls.take(6).forEach { control ->
                                TextButton(onClick = { DeskAuth.run(activity) { scope.launch { note = press(activity, client, control) } } }) { Text(control.label) }
                            }
                            "office" -> {
                                val inbox = data?.optJSONArray("items").rows()
                                Text(if (data == null) "Office unavailable" else "${data.optInt("total", inbox.size)} items")
                                inbox.firstOrNull()?.let { Text(it.optString("title"), style = MaterialTheme.typography.bodySmall) }
                            }
                        }
                    }
                }
            }
        }
    }
    confirming?.let { process -> AlertDialog(onDismissRequest = { confirming = null }, title = { Text("End ${process.optString("name")}?") },
        text = { Text("Unsaved work in this process may be lost.") }, confirmButton = { TextButton(onClick = {
            confirming = null; act("/v1/tasks/signal", JSONObject().put("pid", process.optInt("pid")).put("action", "stop"))
        }) { Text("End") } }, dismissButton = { TextButton(onClick = { confirming = null }) { Text("Cancel") } }) }
}
