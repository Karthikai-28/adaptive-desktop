package com.karthi.adaptivelink

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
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
    Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("Your cards", style = MaterialTheme.typography.titleMedium)
            TextButton(onClick = { editing = true }) { Text("Customize cards") }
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
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(DailyCardText.title(kind), style = MaterialTheme.typography.titleMedium)
                    Text(when (kind) {
                        "connection" -> client.computer.name + "\n" + DailyCardText.connection(connection)
                        "health" -> DailyCardText.health(summary.data, health.data)
                        "continue" -> "Choose a laptop window inside Continue"
                        "focus" -> reading.error ?: reading.data?.let { FocusWidget().summary(it) } ?: "Timer unavailable"
                        else -> reading.error ?: reading.data?.let { SessionsWidget().summary(it) } ?: "Sessions unavailable"
                    }, style = MaterialTheme.typography.bodyMedium)
                    if (kind != "continue") Text(reading.caption(), style = MaterialTheme.typography.bodySmall)
                    Row {
                        if (kind == "continue") TextButton(onClick = continueWork) { Text("Open Continue") }
                        else TextButton(onClick = { retry++; if (kind == "connection" || !online) refresh() }, enabled = !busy) { Text("Refresh") }
                        if (kind == "connection") TextButton(onClick = reconnect) { Text("Reconnect") }
                    }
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
