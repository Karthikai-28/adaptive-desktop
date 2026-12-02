package com.karthi.adaptivelink

import android.app.KeyguardManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.util.Base64
import androidx.activity.compose.setContent
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import kotlinx.coroutines.*
import org.json.JSONObject
import java.security.Signature

/** Pending prompts are memory-only and scoped to the selected computer. */
internal object ClaudeAsks {
    val cards = mutableStateMapOf<String, JSONObject>()
    private var computer = ""
    fun id(ask: String) = 18000 + (ask.hashCode() and 0xFFFF)
    fun handle(context: Context, event: JSONObject) {
        val current = Store(context).computer?.fingerprint.orEmpty()
        if (computer != current) { cards.keys.toList().forEach { remove(context, it) }; computer = current }
        val ask = event.optString("ask")
        if (event.optString("kind") == "claude-withdraw") { remove(context, ask); return }
        val prompt = event.optString("kind") == "claude-ask"
        if (prompt && (ask.isBlank() || event.optDouble("expires") <= System.currentTimeMillis() / 1000.0)) return
        val stored = JSONObject(event.toString()).put("computer", current)
        if (prompt) cards[ask] = stored
        val open = if (prompt) Intent(context, ClaudeAskActivity::class.java).putExtra("ask", ask)
            else if (event.optString("tmux").isNotEmpty()) sessionIntent(context, event.optString("tmux"))
            else Intent(context, DeskActivity::class.java)
        val pending = PendingIntent.getActivity(context, id(if (prompt) ask else event.optString("session_id")), open,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        EventsService.channels(context)
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel("claude", "Claude sessions and permissions", NotificationManager.IMPORTANCE_HIGH).apply {
                enableVibration(true)
                lockscreenVisibility = NotificationCompat.VISIBILITY_PRIVATE
            })
        if (!EventsService.mayNotify(context)) return
        val title = if (prompt) "Claude needs permission · ${event.optString("title")}" else
            "${if (event.optString("kind") == "claude-done") "Finished" else "Waiting for you"} · ${event.optString("project")}" 
        context.getSystemService(NotificationManager::class.java).notify(id(if (prompt) ask else event.optString("session_id")),
            NotificationCompat.Builder(context, "claude").setSmallIcon(R.drawable.ic_launcher)
                .setContentTitle(title).setContentText(event.optString("text")).setContentIntent(pending)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE).setPriority(NotificationCompat.PRIORITY_HIGH)
                .setAutoCancel(true).setTimeoutAfter(if (prompt) ((event.optDouble("expires") * 1000).toLong() - System.currentTimeMillis()).coerceAtLeast(1) else 120000)
                .build())
    }
    fun remove(context: Context, ask: String) {
        cards.remove(ask)
        context.getSystemService(NotificationManager::class.java).cancel(id(ask))
    }
    fun sessionIntent(context: Context, session: String): Intent = LaptopApps.intent(context, Store(context).computer?.fingerprint.orEmpty(), "claude-session:$session")
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
    fun sign(choice: String, nonce: String): String = Signature.getInstance("SHA256withECDSA").run {
        initSign(LinkIdentity.privateKey())
        update(DeskRules.signingMessage(choice, nonce))
        Base64.encodeToString(sign(), Base64.NO_WRAP)
    }
}

/** A real screen lock re-arms the gate; risky approvals authenticate every time. */
internal object DeskAuth {
    private var granted = false
    fun lock() { granted = false }
    fun run(activity: FragmentActivity, always: Boolean = false, action: () -> Unit) {
        val locked = activity.getSystemService(KeyguardManager::class.java).isDeviceLocked
        if (!locked && granted && !always) { action(); return }
        val allowed = BiometricManager.Authenticators.BIOMETRIC_WEAK or BiometricManager.Authenticators.DEVICE_CREDENTIAL
        if (BiometricManager.from(activity).canAuthenticate(allowed) != BiometricManager.BIOMETRIC_SUCCESS) {
            android.widget.Toast.makeText(activity, "Set a phone screen lock to control the computer", android.widget.Toast.LENGTH_LONG).show()
            return
        }
        BiometricPrompt(activity, ContextCompat.getMainExecutor(activity), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) { granted = true; action() }
        }).authenticate(BiometricPrompt.PromptInfo.Builder().setTitle("Allow on your computer")
            .setAllowedAuthenticators(allowed).build())
    }
}

@Composable
internal fun ClaudeCard(activity: FragmentActivity, client: LinkClient, item: JSONObject) {
    val scope = rememberCoroutineScope()
    var busy by remember(item.optString("ask")) { mutableStateOf(false) }
    var note by remember { mutableStateOf("") }
    var expired by remember { mutableStateOf(false) }
    LaunchedEffect(item) {
        delay(((item.optDouble("expires") * 1000).toLong() - System.currentTimeMillis()).coerceAtLeast(0))
        expired = true
        ClaudeAsks.remove(activity, item.optString("ask"))
    }
    fun answer(choice: String) {
        fun send() {
            if (expired || busy || item.optString("computer") != Store(activity).computer?.fingerprint) return
            busy = true
            scope.launch {
                val reply = withContext(Dispatchers.IO) {
                    val signature = if (choice == "deny") "" else runCatching { ClaudeAsks.sign(choice, item.getString("nonce")) }.getOrDefault("")
                    client.post("/v1/claude/answer", JSONObject().put("ask", item.optString("ask")).put("choice", choice).put("signature", signature))
                }
                note = if (reply?.optBoolean("ok") == true) "Answered" else "This request is no longer available"
                ClaudeAsks.remove(activity, item.optString("ask"))
            }
        }
        if (choice == "deny") send() else DeskAuth.run(activity, item.optBoolean("auth")) { send() }
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(item.optString("title"), style = MaterialTheme.typography.titleMedium)
            Text(item.optString("tool"), color = MaterialTheme.colorScheme.primary)
            Text(item.optString("text"), style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                TextButton(onClick = { answer("allow") }, enabled = !busy && !expired) { Text("Allow") }
                TextButton(onClick = { answer("session") }, enabled = !busy && !expired) { Text("For session") }
                TextButton(onClick = { answer("deny") }, enabled = !busy && !expired) { Text("Deny") }
            }
            if (note.isNotEmpty()) Text(note)
        }
    }
}

class ClaudeAskActivity : FragmentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
        setContent {
            MaterialTheme(colorScheme = Colors, typography = LinkTypography, shapes = LinkShapes) {
                Surface(Modifier.fillMaxSize()) {
                    val card = ClaudeAsks.cards[intent.getStringExtra("ask")]
                    val client = Link.client(this)
                    Column(Modifier.systemBarsPadding().padding(16.dp)) {
                        if (card != null && client != null) ClaudeCard(this@ClaudeAskActivity, client, card)
                        else Text("This request is no longer available")
                    }
                }
            }
        }
    }
}
