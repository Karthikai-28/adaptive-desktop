package com.karthi.adaptivelink

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.*
import org.json.JSONObject

@Composable
internal fun DailyCards(activity: MainActivity, client: LinkClient, home: Boolean, foreground: Boolean,
                        online: Boolean, status: JSONObject?, refresh: () -> Unit, reconnect: () -> Unit,
                        continueWork: () -> Unit, usage: @Composable () -> Unit,
                        onOrder: (List<String>) -> Unit) {
    val target = client.computer.fingerprint
    val store = remember(target) { DailyCardStore(activity, target) }
    var order by remember(target) { mutableStateOf(store.order()) }
    var editing by remember { mutableStateOf(false) }
    var retry by remember { mutableIntStateOf(0) }
    var readings by remember(target) { mutableStateOf(emptyMap<String, CardReading>()) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(order) { onOrder(order) }
    val endpoints = buildList {
        if ("health" in order) addAll(listOf("/v1/machine/summary", "/v1/machine/health"))
        if ("focus" in order) add("/v1/focus")
        if ("sessions" in order) add("/v1/claude/sessions")
    }
    LaunchedEffect(target, home, foreground, online, endpoints, retry) {
        if (!DailyCardRules.poll(home, foreground, order.isNotEmpty())) return@LaunchedEffect
        busy = true
        try {
            do {
                val result = withContext(Dispatchers.IO) {
                    endpoints.associateWith { DailyCardData.read(activity, client.takeIf { online }, target, it) }
                }
                if (Store(activity).computer?.fingerprint == target) readings = result
                busy = false
                delay(30_000)
            } while (isActive)
        } finally { busy = false }
    }
    if (!home) return
    Column(Modifier.fillMaxWidth().padding(horizontal = HomeTiles.GUTTER.dp), verticalArrangement = Arrangement.spacedBy(HomeTiles.GAP.dp)) {
        Row(Modifier.fillMaxWidth().padding(start = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Your cards", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            TileAction(Icons.Default.Tune, "Customize cards") { editing = true }
        }
        order.forEach { kind ->
            if (kind == "usage") { usage(); return@forEach }
            val connection = if (online && DailyCardText.valid("/v1/status", status)) CardReading(status, System.currentTimeMillis(), true)
                else store.read("/v1/status")
            val summary = readings["/v1/machine/summary"] ?: store.read("/v1/machine/summary")
            val health = readings["/v1/machine/health"] ?: store.read("/v1/machine/health")
            val reading = when (kind) {
                "connection" -> connection
                "health" -> listOf(summary, health).filter { it.data != null }.minByOrNull { it.at }?.copy(fresh = summary.fresh && health.fresh) ?: CardReading()
                "focus" -> readings["/v1/focus"] ?: store.read("/v1/focus")
                "sessions" -> readings["/v1/claude/sessions"] ?: store.read("/v1/claude/sessions")
                else -> CardReading()
            }
            val refreshCard = { retry++; if (kind == "connection" || !online) refresh() }
            when (kind) {
                "continue" -> HomeTile("Continue work", Icons.Default.PlayCircle, onClick = continueWork,
                    action = TileButton(Icons.Default.ChevronRight, "Open Continue", continueWork)) {
                    TileText("Pick up a laptop window where you left it")
                }
                "connection" -> HomeTile(DailyCardText.title(kind), if (connection.fresh) Icons.Default.Link else Icons.Default.LinkOff,
                    caption = reading.caption(), action = TileButton(Icons.Default.Sync, "Reconnect", reconnect)) {
                    TileText(client.computer.name + " · " + DailyCardText.connection(connection))
                }
                "health" -> HomeTile(DailyCardText.title(kind), Icons.Default.Memory, caption = reading.caption(),
                    action = TileButton(Icons.Default.Refresh, "Refresh ${DailyCardText.title(kind)}", refreshCard, busy)) {
                    MetricGrid(DailyCardText.healthRows(summary.data, health.data))
                }
                else -> HomeTile(DailyCardText.title(kind), if (kind == "focus") Icons.Default.Timer else Icons.Default.Terminal, caption = reading.caption(),
                    action = TileButton(Icons.Default.Refresh, "Refresh ${DailyCardText.title(kind)}", refreshCard, busy)) {
                    TileText(if (kind == "focus") reading.error ?: reading.data?.let { FocusWidget().summary(it) } ?: "Timer unavailable"
                        else reading.error ?: reading.data?.let { SessionsWidget().summary(it) } ?: "Sessions unavailable")
                }
            }
        }
    }
    if (editing) AlertDialog(onDismissRequest = { editing = false }, title = { Text("Customize cards") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                (order + DailyCardRules.all.filter { it !in order }).forEach { id ->
                    Column {
                        Row {
                            Checkbox(modifier = Modifier.semantics { contentDescription = DailyCardText.title(id) }, checked = id in order, onCheckedChange = { enabled ->
                                order = if (enabled) order + id else order - id; store.order(order)
                            })
                            Text(DailyCardText.title(id), Modifier.padding(top = 12.dp))
                        }
                        if (id in order) Row {
                            TextButton(modifier = Modifier.semantics { contentDescription = "Move ${DailyCardText.title(id)} up" }, enabled = order.indexOf(id) > 0, onClick = { order = DailyCardRules.move(order, id, -1); store.order(order) }) { Text("Move up") }
                            TextButton(modifier = Modifier.semantics { contentDescription = "Move ${DailyCardText.title(id)} down" }, enabled = order.indexOf(id) < order.lastIndex, onClick = { order = DailyCardRules.move(order, id, 1); store.order(order) }) { Text("Move down") }
                        }
                    }
                }
            }
        }, confirmButton = { TextButton(onClick = { editing = false }) { Text("Done") } })
}

/** One rhythm for every Home card: a title row with a single small action at the top right. */
internal object HomeTiles {
    const val GUTTER = 12
    const val GAP = 10
    const val RADIUS = 18
}

internal class TileButton(val icon: ImageVector, val description: String, val onClick: () -> Unit, val busy: Boolean = false)

@Composable
internal fun TileAction(icon: ImageVector, description: String, busy: Boolean = false, onClick: () -> Unit) {
    Box(Modifier.size(40.dp), contentAlignment = Alignment.Center) {
        if (busy) CircularProgressIndicator(Modifier.size(14.dp), strokeWidth = 1.5.dp)
        else IconButton(onClick = onClick, modifier = Modifier.size(40.dp)) {
            Icon(icon, description, Modifier.size(17.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
internal fun HomeTile(title: String, icon: ImageVector, modifier: Modifier = Modifier, caption: String? = null,
                      action: TileButton? = null, onClick: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    Surface(
        shape = RoundedCornerShape(HomeTiles.RADIUS.dp), color = MaterialTheme.colorScheme.surfaceContainer,
        border = BorderStroke(0.5.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = modifier.fillMaxWidth().then(if (onClick != null) Modifier.clip(RoundedCornerShape(HomeTiles.RADIUS.dp)).clickable(onClick = onClick) else Modifier),
    ) {
        Column(Modifier.padding(start = 14.dp, end = 4.dp, top = 2.dp, bottom = 12.dp)) {
            Row(Modifier.fillMaxWidth().heightIn(min = 40.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(icon, null, Modifier.size(16.dp), tint = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.width(8.dp))
                Text(title, Modifier.weight(1f), style = MaterialTheme.typography.labelLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                action?.let { TileAction(it.icon, it.description, it.busy, it.onClick) }
            }
            Column(Modifier.padding(end = 10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                content()
                caption?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            }
        }
    }
}

@Composable
internal fun TileText(text: String) = Text(text, style = MaterialTheme.typography.bodyMedium)

/** Label/value pairs two to a row, each in its own small well. */
@Composable
internal fun MetricGrid(rows: List<Pair<String, String>>) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        rows.chunked(2).forEach { pair ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                pair.forEach { (label, value) ->
                    Column(Modifier.weight(1f).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh)
                        .padding(horizontal = 10.dp, vertical = 8.dp)) {
                        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
                        Text(value, style = MaterialTheme.typography.labelLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                if (pair.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}
