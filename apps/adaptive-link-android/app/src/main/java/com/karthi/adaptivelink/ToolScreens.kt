package com.karthi.adaptivelink

import android.Manifest
import android.content.ComponentName
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.view.PreviewView
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.InsertDriveFile
import androidx.compose.material.icons.filled.Cameraswitch
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Upload
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType
import okhttp3.RequestBody
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.BufferedSink
import okio.source
import org.json.JSONObject
import java.net.URLEncoder

// --------------------------------------------------------------------- run

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun RunPage(client: LinkClient, store: Store, onBack: () -> Unit) {
    var command by remember { mutableStateOf("") }
    var output by remember { mutableStateOf("") }
    var running by remember { mutableStateOf<WebSocket?>(null) }
    var keep by remember { mutableStateOf(false) }
    var history by remember { mutableStateOf(store.commandHistory) }
    var saved by remember { mutableStateOf(store.savedCommands) }
    var naming by remember { mutableStateOf(false) }
    var name by remember { mutableStateOf("") }
    var removing by remember { mutableStateOf<SavedCommand?>(null) }
    val scroll = rememberScrollState()

    DisposableEffect(Unit) { onDispose { running?.close(1000, null) } }
    LaunchedEffect(output) { scroll.scrollTo(scroll.maxValue) }

    fun run(text: String, detach: Boolean = keep) {
        if (text.isBlank() || running != null) return
        history = (listOf(text) + history.filter { it != text }).take(30)
        store.commandHistory = history
        output = "$ $text\n"
        running = client.socket("/v1/exec", object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                webSocket.send(JSONObject().put("cmd", text).put("cwd", "~").put("detach", detach).toString())
            }

            override fun onMessage(webSocket: WebSocket, message: String) {
                val json = JSONObject(message)
                when {
                    json.has("o") -> output = (output + json.getString("o")).takeLast(60_000)
                    json.has("exit") -> { output += "\n[finished: ${json.getInt("exit")}]\n"; running = null }
                    json.has("started") -> { output += "[started and left running, pid ${json.getInt("started")}]\n"; running = null }
                    json.has("error") -> { output += "[${json.getString("error")}]\n"; running = null }
                }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                output += if (response?.code == 403) "[Running commands is turned off on the computer]\n" else "[connection lost]\n"
                running = null
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) { running = null }
        })
    }

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar("Run", onBack)
        Column(Modifier.padding(horizontal = 14.dp).weight(1f)) {
            OutlinedTextField(
                value = command, onValueChange = { command = it },
                placeholder = { Text("A command to run on the computer") },
                // Or say it: what is heard is put here to be looked at before it is run.
                trailingIcon = { Dictate { command = it } },
                singleLine = true, modifier = Modifier.fillMaxWidth(),
                textStyle = androidx.compose.ui.text.TextStyle(fontFamily = FontFamily.Monospace),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Go),
                keyboardActions = KeyboardActions(onGo = { run(command) }),
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Switch(checked = keep, onCheckedChange = { keep = it })
                Spacer(Modifier.width(8.dp))
                Muted("Start and leave running (a player, an app)", Modifier.weight(1f))
                if (running != null) {
                    OutlinedButton(onClick = { running?.send("{\"kill\":true}") }) { Text("Stop") }
                } else {
                    if (command.isNotBlank() && saved.none { it.command == command }) {
                        TextButton(onClick = { name = ""; naming = true }) { Text("Save") }
                    }
                    Button(onClick = { run(command) }) { Text("Run") }
                }
            }
            if (saved.isNotEmpty()) {
                // One tap runs it; a long press offers to take it out.
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    saved.forEach { one ->
                        Box(Modifier.clip(RoundedCornerShape(10.dp)).background(MaterialTheme.colorScheme.primary)
                            .combinedClickable(onClick = { command = one.command; run(one.command, one.detach) },
                                onLongClick = { removing = one })
                            .padding(horizontal = 14.dp, vertical = 9.dp)) {
                            Text(one.name, color = MaterialTheme.colorScheme.onPrimary, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
                Spacer(Modifier.height(6.dp))
            }
            if (history.isNotEmpty()) {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    history.take(12).forEach { past ->
                        AssistChip(onClick = { command = past }, label = { Text(past.take(28)) })
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
            Card(Modifier.fillMaxWidth().weight(1f)) {
                Text(
                    output.ifEmpty { "Output appears here." },
                    fontFamily = FontFamily.Monospace, fontSize = 12.sp,
                    modifier = Modifier.fillMaxSize().verticalScroll(scroll),
                )
            }
            Spacer(Modifier.height(10.dp))
        }
    }
    if (naming) {
        AlertDialog(
            onDismissRequest = { naming = false },
            title = { Text("Save this command") },
            text = {
                Column {
                    Text(command, fontFamily = FontFamily.Monospace, fontSize = 12.sp, maxLines = 4)
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(value = name, onValueChange = { name = it.take(40) }, singleLine = true,
                        placeholder = { Text("A name for its button") }, modifier = Modifier.fillMaxWidth())
                    if (keep) Muted("It will be started and left running.")
                }
            },
            confirmButton = {
                TextButton(enabled = name.isNotBlank(), onClick = {
                    saved = (saved + SavedCommand(name.trim(), command, keep)).take(SavedCommand.LIMIT)
                    store.savedCommands = saved
                    naming = false
                }) { Text("Keep") }
            },
            dismissButton = { TextButton(onClick = { naming = false }) { Text("Cancel") } },
        )
    }
    removing?.let { one ->
        AlertDialog(
            onDismissRequest = { removing = null },
            title = { Text("Remove “${one.name}”?") },
            text = { Text(one.command, fontFamily = FontFamily.Monospace, fontSize = 12.sp, maxLines = 6) },
            confirmButton = {
                TextButton(onClick = { saved = saved - one; store.savedCommands = saved; removing = null }) { Text("Remove") }
            },
            dismissButton = { TextButton(onClick = { removing = null }) { Text("Cancel") } },
        )
    }
}

// ------------------------------------------------------------------- files

private data class Entry(val name: String, val dir: Boolean, val size: Long)

/** A file on the phone, streamed to the computer without loading it into memory. */
internal class UriBody(private val context: Context, private val uri: Uri) : RequestBody() {
    override fun contentType(): MediaType? = null
    override fun writeTo(sink: BufferedSink) {
        context.contentResolver.openInputStream(uri)!!.use { sink.writeAll(it.source()) }
    }
}

internal fun displayName(context: Context, uri: Uri): String {
    context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
        if (cursor.moveToFirst()) return cursor.getString(0) ?: "file"
    }
    return uri.lastPathSegment ?: "file"
}

@Composable
fun FilesPage(activity: MainActivity, client: LinkClient, start: String = "~", onOpen: ((String) -> Unit)? = null, onPin: ((String) -> Unit)? = null, onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var path by remember { mutableStateOf("~") }
    var parent by remember { mutableStateOf("") }
    val entries = remember { mutableStateListOf<Entry>() }
    var note by remember { mutableStateOf("") }
    var chosen by remember { mutableStateOf<Entry?>(null) }

    fun encoded(value: String) = URLEncoder.encode(value, "UTF-8")

    fun load(target: String) = scope.launch {
        val listing = client.get("/v1/files?path=${encoded(target)}")
        if (listing == null || listing.has("error")) {
            note = listing?.optString("error") ?: "Cannot reach the computer"
            return@launch
        }
        path = listing.getString("path")
        parent = listing.optString("parent")
        val array = listing.getJSONArray("entries")
        entries.clear()
        for (index in 0 until array.length()) {
            val item = array.getJSONObject(index)
            entries += Entry(item.getString("name"), item.getBoolean("dir"), item.optLong("size"))
        }
        note = ""
    }
    LaunchedEffect(start) { load(start) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) scope.launch {
            val name = displayName(activity, uri)
            note = "Sending $name…"
            val result = client.upload(name, UriBody(activity, uri))
            note = if (result?.optBoolean("ok") == true) "Sent to ${result.optString("path")}" else "Sending failed"
        }
    }

    fun download(entry: Entry) = scope.launch {
        note = "Downloading ${entry.name}…"
        val saved = withContext(Dispatchers.IO) {
            val response = client.open("/v1/file?path=${encoded("$path/${entry.name}")}") ?: return@withContext false
            response.use {
                if (!it.isSuccessful) return@withContext false
                val values = ContentValues().apply { put(MediaStore.Downloads.DISPLAY_NAME, entry.name) }
                // Android gives up finding a free name after 32 copies of one, and says so by throwing.
                val target = runCatching { activity.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) }
                    .getOrNull() ?: return@withContext false
                activity.contentResolver.openOutputStream(target)!!.use { out -> it.body!!.byteStream().copyTo(out) }
                true
            }
        }
        note = if (saved) "${entry.name} is in this phone's Downloads" else "Download failed"
    }

    TopBar("Files", onBack) {
        if (onPin != null) TextButton(onClick = { onPin(path) }) { Text("Pin folder") }
        IconButton(onClick = { activity.awayOnPurpose = true; picker.launch("*/*") }) { Icon(Icons.Filled.Upload, "Send a file to the computer") }
    }
    Column(Modifier.fillMaxSize().padding(horizontal = 14.dp)) {
        Muted(path)
        if (note.isNotEmpty()) Text(note, color = MaterialTheme.colorScheme.primary, fontSize = 13.sp)
        Spacer(Modifier.height(6.dp))
        LazyColumn(Modifier.weight(1f)) {
            if (parent.isNotEmpty()) item {
                FileRow("..", true, "") { load(parent) }
            }
            items(entries) { entry ->
                FileRow(entry.name, entry.dir, if (entry.dir) "" else Protocol.formatSize(entry.size)) {
                    if (entry.dir) load("$path/${entry.name}") else chosen = entry
                }
            }
        }
    }

    chosen?.let { entry ->
        AlertDialog(
            onDismissRequest = { chosen = null },
            title = { Text(entry.name) },
            text = {
                Column {
                    Text(Protocol.formatSize(entry.size))
                    // In the mobile desktop, opening on the phone comes first;
                    // the computer's own screen (a film on the TV) stays one tap away.
                    if (onOpen != null) TextButton(onClick = {
                        chosen = null
                        onOpen("$path/${entry.name}")
                    }) { Text("Open in phone session") }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    chosen = null
                    scope.launch {
                        val opened = client.post("/v1/open", JSONObject().put("path", "$path/${entry.name}"))
                        note = if (opened?.optBoolean("ok") == true) "Opened on the computer" else "Could not open it"
                    }
                }) { Text("Open on computer") }
            },
            dismissButton = { TextButton(onClick = { chosen = null; download(entry) }) { Text("Download to phone") } },
        )
    }
}

@Composable
private fun FileRow(name: String, dir: Boolean, detail: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 11.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            if (dir) Icons.Filled.Folder else Icons.AutoMirrored.Filled.InsertDriveFile, null, Modifier.size(22.dp),
            tint = if (dir) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.width(12.dp))
        Text(name, Modifier.weight(1f), maxLines = 1)
        if (detail.isNotEmpty()) Muted(detail)
    }
    HorizontalDivider(color = MaterialTheme.colorScheme.surface)
}

// ------------------------------------------------------------------ camera

@Composable
fun CameraPage(activity: MainActivity, client: LinkClient, onBack: () -> Unit) {
    var granted by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(activity, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    var front by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf("Starting…") }
    var microphone by remember { mutableStateOf(false) }
    var heard by remember { mutableStateOf("Starting…") }
    val askToHear = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { microphone = it }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    LaunchedEffect(Unit) {
        if (!granted) {
            activity.awayOnPurpose = true
            permission.launch(Manifest.permission.CAMERA)
        }
    }

    TopBar("Webcam", onBack) {
        IconButton(onClick = { front = !front }) { Icon(Icons.Filled.Cameraswitch, "Switch camera") }
    }
    Column(Modifier.fillMaxSize().padding(14.dp)) {
        if (!granted) {
            Muted("Adaptive Link needs the camera permission to use this phone as a webcam.")
            return@Column
        }
        Muted(note)
        Spacer(Modifier.height(8.dp))
        val preview = remember { PreviewView(activity) }
        AndroidView(factory = { preview }, modifier = Modifier.fillMaxWidth().weight(1f))
        DisposableEffect(front) {
            val streamer = CameraStreamer(activity, client) { note = it }
            streamer.start(activity, preview, front)
            onDispose { streamer.stop() }
        }
        Spacer(Modifier.height(8.dp))
        Muted("On the computer, choose “Phone Camera” as the camera in your meeting app or browser. It stops when you leave this screen.")
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Muted("This phone's microphone as well", Modifier.weight(1f))
            Switch(checked = microphone, onCheckedChange = { wanted ->
                if (wanted && ContextCompat.checkSelfPermission(activity, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                    activity.awayOnPurpose = true
                    askToHear.launch(Manifest.permission.RECORD_AUDIO)
                } else microphone = wanted
            })
        }
        if (microphone) {
            Muted(heard)
            DisposableEffect(Unit) {
                val streamer = MicStreamer(client) { heard = it }
                streamer.start()
                onDispose { streamer.stop() }
            }
        }
    }
}

// -------------------------------------------------------------------- more

private fun notificationAccessGranted(context: Context): Boolean {
    val enabled = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners").orEmpty()
    return enabled.contains(ComponentName(context, NotificationRelay::class.java).flattenToString())
}

@Composable
fun MorePage(
    activity: MainActivity, client: LinkClient, store: Store, state: LinkState,
    onBack: () -> Unit, onUnpaired: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var note by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf<Pair<String, String>?>(null) }
    var relay by remember { mutableStateOf(store.relayNotifications && notificationAccessGranted(activity)) }
    var lock by remember { mutableStateOf(store.lockOnOpen) }
    var unpair by remember { mutableStateOf(false) }
    var clipboardBoth by remember { mutableStateOf(store.syncClipboard) }
    var findable by remember { mutableStateOf(store.findPhone) }
    var approving by remember { mutableStateOf(store.approvals) }
    var here by remember { mutableStateOf(store.presence) }
    var messages by remember { mutableStateOf(store.phoneMessages) }
    var photos by remember { mutableStateOf(store.copyPhotos) }
    var remote by remember { mutableStateOf(store.remoteNotification) }
    var casting by remember { mutableStateOf(store.castFromComputer) }
    var meetingAudio by remember { mutableStateOf(store.phoneAudio) }
    // What each of those needs from Android is asked for when it is turned on.
    val askFor = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { granted ->
        if (granted.values.any { !it }) note = "Without that permission the phone cannot do it."
    }
    var alerts by remember { mutableStateOf(store.computerAlerts) }
    var computerNotes by remember { mutableStateOf(store.computerNotifications) }
    var officeAlerts by remember { mutableStateOf(store.officeAlerts) }
    // Android 13 and later ask before an app may show notifications at all.
    val askToNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (!granted) note = "Without that permission the phone cannot show them."
    }
    val askForMeetingAudio = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        meetingAudio = granted
        store.phoneAudio = granted
        note = if (granted) "Phone Microphone and Phone Speaker will appear while the computer is connected."
            else "Microphone permission is needed to use the phone for meetings."
        EventsService.sync(activity)
    }

    fun listen() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && store.listens &&
            ContextCompat.checkSelfPermission(activity, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            activity.awayOnPurpose = true
            askToNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        EventsService.sync(activity)
    }

    fun power(action: String) = scope.launch {
        val result = client.post("/v1/power", JSONObject().put("action", action))
        note = when {
            result == null -> "Cannot reach the computer"
            result.has("error") -> result.getString("error")
            else -> "Done"
        }
    }

    TopBar("More", onBack)
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (note.isNotEmpty()) Text(note, color = MaterialTheme.colorScheme.primary)

        Section("Clipboard") {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = {
                    scope.launch {
                        val current = client.get("/v1/clipboard")
                        val event = current?.let { JSONObject().put("kind", "clipboard").put("text", it.optString("text"))
                            .put("item", it.optJSONObject("item")) }
                        note = if (event != null && ClipboardSync.receive(activity, client, event))
                            "Copied the computer's clipboard to this phone"
                        else "The computer's clipboard is empty or not shareable"
                    }
                }) { Text("Get from computer") }
                OutlinedButton(onClick = {
                    scope.launch {
                        note = if (ClipboardSync.sendCurrent(activity, client))
                            "Sent this phone's clipboard to the computer"
                        else "This phone's clipboard is empty or not shareable"
                    }
                }) { Text("Send to computer") }
            }
        }

        Section("Computer") {
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { power("lock") }) { Text("Lock") }
                OutlinedButton(onClick = { power("unlock") }) { Text("Unlock") }
                OutlinedButton(onClick = { power("screen-off") }) { Text("Screen off") }
                OutlinedButton(onClick = { confirm = "suspend" to "Suspend the computer? You will not be able to wake it from the phone." }) { Text("Suspend") }
                OutlinedButton(onClick = { confirm = "reboot" to "Restart the computer? Unsaved work will be lost." }) { Text("Restart") }
                OutlinedButton(onClick = { confirm = "poweroff" to "Shut the computer down? Unsaved work will be lost, and it cannot be started from the phone." }) { Text("Shut down") }
            }
            if (!state.can("power")) Muted("Power actions are turned off on the computer.")
        }

        Section("This phone's notifications") {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Muted("Show them on the computer", Modifier.weight(1f))
                Switch(checked = relay, onCheckedChange = { wanted ->
                    store.relayNotifications = wanted
                    relay = wanted && notificationAccessGranted(activity)
                    if (wanted && !notificationAccessGranted(activity)) {
                        note = "Allow Adaptive Link in the list that opens, then come back."
                        activity.awayOnPurpose = true
                        activity.startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                    }
                })
            }
        }

        Section("The computer's alerts and notifications") {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Muted("Alerts on this phone: a disk nearly full, a low battery, a command that has finished", Modifier.weight(1f))
                Switch(checked = alerts, onCheckedChange = { alerts = it; store.computerAlerts = it; listen() })
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Muted("The computer's own notifications as well", Modifier.weight(1f))
                Switch(checked = computerNotes, onCheckedChange = { computerNotes = it; store.computerNotifications = it; listen() })
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Muted("Agent Office: failed or blocked work and approvals at once, finished work quietly grouped", Modifier.weight(1f))
                Switch(checked = officeAlerts, onCheckedChange = { officeAlerts = it; store.officeAlerts = it; listen() })
            }
        }

        Section("The phone and the computer together") {
            Together("Clipboard: what is copied on one can be pasted on the other", clipboardBoth) {
                clipboardBoth = it; store.syncClipboard = it; listen()
            }
            if (clipboardBoth) Muted("Also needs \"link-cli.py allow clipboard on\" on the computer. Android lets this phone read its clipboard only while the app is open, so what you copy here goes over when you come to the app.")
            Together("Find this phone: the computer can make it ring (link-cli.py ring)", findable) {
                findable = it; store.findPhone = it; listen()
            }
            Together("Approve with this phone's fingerprint: unlocking the computer, sudo", approving) {
                approving = it; store.approvals = it; listen()
            }
            Together("Tell the computer this phone is here, so it can lock when the phone leaves", here) {
                here = it; store.presence = it; listen()
            }
            if (here) Muted("Also needs \"link-cli.py allow proximity on\" on the computer.")
            Together("Calls and text messages on the computer, and texts sent from it", messages) { wanted ->
                messages = wanted; store.phoneMessages = wanted
                if (wanted) {
                    activity.awayOnPurpose = true
                    askFor.launch(arrayOf(Manifest.permission.RECEIVE_SMS, Manifest.permission.SEND_SMS,
                        Manifest.permission.READ_PHONE_STATE, Manifest.permission.READ_CALL_LOG))
                }
                listen()
            }
            Together("Copy new photos to the computer's Pictures/Phone", photos) { wanted ->
                photos = wanted; store.copyPhotos = wanted
                if (wanted) {
                    activity.awayOnPurpose = true
                    askFor.launch(arrayOf(if (android.os.Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_IMAGES
                        else Manifest.permission.READ_EXTERNAL_STORAGE))
                }
                listen()
            }
            Together("Lock and play/pause as buttons on a notification (a watch shows them too)", remote) {
                remote = it; store.remoteNotification = it; listen()
            }
            Together("This phone's screen in a window on the computer, and used from there", casting) {
                casting = it; store.castFromComputer = it; listen()
            }
            if (casting) {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { activity.awayOnPurpose = true; Cast.start(activity) }) { Text("Show it there now") }
                    if (!PhoneControl.enabled(activity)) OutlinedButton(onClick = {
                        activity.awayOnPurpose = true
                        activity.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                    }) { Text("Allow it to be used from there") }
                }
                Muted(if (PhoneControl.enabled(activity)) "Clicks and typing in the computer's window are done on this phone. \"link-cli.py phone-screen\" on the computer asks for it from there."
                    else "Until you allow it in Android's accessibility settings, the computer shows this phone's screen but cannot use it.")
            }
            Together("Use this phone's microphone and speaker for meetings", meetingAudio) { wanted ->
                if (wanted && ContextCompat.checkSelfPermission(activity, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                    activity.awayOnPurpose = true
                    askForMeetingAudio.launch(Manifest.permission.RECORD_AUDIO)
                } else {
                    meetingAudio = wanted
                    store.phoneAudio = wanted
                    listen()
                }
            }
            if (meetingAudio) Muted("On the laptop, choose “Phone Microphone” and “Phone Speaker” in the meeting app. The phone may stay locked with its screen off; Adaptive Link keeps a visible background notification while they are available.")
            if (store.listens) Muted("The phone stays connected to the computer for these, and says so in its notification shade.")
            if (store.listens) BackgroundAccess(activity)
        }

        Section("How the link is") { DoctorNotes(client) }

        Section("Security") {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Muted("Ask for fingerprint or screen lock when opened", Modifier.weight(1f))
                Switch(checked = lock, onCheckedChange = { lock = it; store.lockOnOpen = it })
            }
            Spacer(Modifier.height(4.dp))
            Muted("Paired with ${client.computer.name}. This phone's key is held in its secure hardware and cannot be copied to another device.")
            val account = remember { Cloud(activity).email }
            if (account.isNotEmpty()) {
                Spacer(Modifier.height(4.dp))
                Muted("Signed in as $account, which is how the computer is found away from its network. The account cannot connect by itself: only this phone's key can.")
            }
            Spacer(Modifier.height(8.dp))
            OutlinedButton(onClick = { unpair = true }) { Text("Unpair this phone", color = MaterialTheme.colorScheme.error) }
        }
        Spacer(Modifier.height(20.dp))
    }

    confirm?.let { (action, question) ->
        AlertDialog(
            onDismissRequest = { confirm = null },
            text = { Text(question) },
            confirmButton = { TextButton(onClick = { confirm = null; power(action) }) { Text("Yes") } },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text("Cancel") } },
        )
    }
    if (unpair) {
        AlertDialog(
            onDismissRequest = { unpair = false },
            title = { Text("Unpair this phone?") },
            text = {
                Text(if (store.computers.size > 1) "This phone forgets ${client.computer.name}; the other computers stay paired. To stop ${client.computer.name} accepting this phone, also run link-cli.py unpair there."
                    else "This phone's key is destroyed. To stop the computer accepting it as well, also run link-cli.py unpair there.")
            },
            confirmButton = {
                TextButton(onClick = {
                    unpair = false
                    // The key is this phone's for every computer it is paired
                    // with: it goes only when the last of them does.
                    if (store.computers.size <= 1) {
                        LinkIdentity.delete()
                        Cloud(activity).signOut()
                    }
                    store.computer = null
                    store.relayNotifications = false
                    store.computerAlerts = false
                    store.computerNotifications = false
                    store.officeAlerts = false
                    store.lastOfficeNotification = 0L
                    store.syncClipboard = false; store.findPhone = false; store.approvals = false
                    store.presence = false; store.phoneMessages = false; store.copyPhotos = false
                    store.remoteNotification = false
                    store.castFromComputer = false
                    Cast.stop(activity)
                    EventsService.sync(activity)
                    Link.forget()
                    onUnpaired()
                }) { Text("Unpair") }
            },
            dismissButton = { TextButton(onClick = { unpair = false }) { Text("Cancel") } },
        )
    }
}

@Composable
private fun Together(label: String, on: Boolean, change: (Boolean) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Muted(label, Modifier.weight(1f))
        Switch(checked = on, onCheckedChange = change)
    }
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column {
            Text(title, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(8.dp))
            content()
        }
    }
}

/**
 * Android's battery saver can cut the network of an app left in the background, and some phones
 * (OnePlus, Oppo, Xiaomi) also refuse to start it again after an update or a restart unless it may
 * auto-launch. Both are the owner's choice in Android's own settings; this only shows the way there.
 */
@Composable
private fun BackgroundAccess(activity: MainActivity) {
    val power = activity.getSystemService(android.os.PowerManager::class.java)
    var exempt by remember { mutableStateOf(power.isIgnoringBatteryOptimizations(activity.packageName)) }
    val lifecycle = androidx.lifecycle.compose.LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val watcher = androidx.lifecycle.LifecycleEventObserver { _, event ->
            if (event == androidx.lifecycle.Lifecycle.Event.ON_RESUME) exempt = power.isIgnoringBatteryOptimizations(activity.packageName)
        }
        lifecycle.addObserver(watcher)
        onDispose { lifecycle.removeObserver(watcher) }
    }
    Muted(if (exempt) "Battery saver leaves the connection alone." else
        "Battery saver may drop the connection while the phone lies still. Let Adaptive Link run unrestricted to stay connected.")
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (!exempt) OutlinedButton(onClick = {
            activity.awayOnPurpose = true
            @android.annotation.SuppressLint("BatteryLife")
            val ask = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + activity.packageName))
            runCatching { activity.startActivity(ask) }.onFailure { activity.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        }) { Text("Stay connected") }
        OutlinedButton(onClick = {
            activity.awayOnPurpose = true
            activity.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + activity.packageName)))
        }) { Text("Auto-launch and battery") }
    }
    Muted("On OnePlus and similar phones also allow auto-launch there, so the connection comes back after a restart or an update.")
}
