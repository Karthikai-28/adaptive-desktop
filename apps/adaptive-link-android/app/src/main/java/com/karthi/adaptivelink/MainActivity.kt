package com.karthi.adaptivelink

import android.os.Build
import android.os.Bundle
import android.app.KeyguardManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.view.KeyEvent
import android.view.WindowManager
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_WEAK
import androidx.biometric.BiometricManager.Authenticators.DEVICE_CREDENTIAL
import androidx.biometric.BiometricPrompt
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import kotlinx.coroutines.launch

enum class Page {
    Home, Apps, Screen, Trackpad, Ink, Media, Presenter, Run, Files, Camera, Tasks, Devices, Network, Desktop,
    Bluetooth, DisplaySound, Services, Windows, Controls, Gamepad, Scan, More, Office, Island, Desk,
    /** The laptop's screen, edge to edge and under the finger, from the moment it opens. */
    FullControl,
}

/** Apple dark appearance with true OLED black canvas and curated accents. */
internal val Colors = darkColorScheme(
    primary = Color(0xFF0A84FF),
    onPrimary = Color.White,
    primaryContainer = Color(0xFF102B48),
    onPrimaryContainer = Color(0xFFD6E9FF),
    secondary = Color(0xFF64AFFF),
    onSecondary = Color.Black,
    secondaryContainer = Color(0xFF263345),
    onSecondaryContainer = Color(0xFFE5EFFF),
    tertiary = Color(0xFFAEAEB2),
    tertiaryContainer = Color(0xFF2C2C2E),
    outline = Color(0xFF636366),
    outlineVariant = Color(0xFF38383A),
    surfaceContainer = Color(0xFF1C1C1E),
    surfaceContainerHigh = Color(0xFF2C2C2E),
    surfaceContainerHighest = Color(0xFF3A3A3C),
    background = Color(0xFF000000),
    onBackground = Color(0xFFF5F5F7),
    surface = Color(0xFF1C1C1E),
    onSurface = Color(0xFFF5F5F7),
    surfaceVariant = Color(0xFF2C2C2E),
    onSurfaceVariant = Color(0xFF8E8E93),
    error = Color(0xFFFF453A),
)

class MainActivity : FragmentActivity() {
    /** The app's contents are shown only after the owner has unlocked it. */
    private var unlocked by mutableStateOf(false)
    private var lockMessage by mutableStateOf("")
    internal var requestedPage by mutableStateOf(Page.Home)
        private set
    /** A laptop app a home-screen shortcut or widget asked for (LaptopApps.kt). */
    internal var requestedApp by mutableStateOf<String?>(null)
        private set
    internal var requestedContinue by mutableStateOf<Intent?>(null)
        private set
    internal fun consumeContinue() {
        requestedContinue = null
        intent?.removeExtra(ContinueRequest.EXTRA)
    }
    /** Material You: the wallpaper's colours, switched from Home's menu. */
    internal var wallpaperColours by mutableStateOf(false)

    /**
     * Set while the app itself has sent the owner somewhere and is waiting
     * for them to come back: the QR scanner, the file picker, Android's
     * notification-access screen. Leaving for one of those is not leaving
     * the app, and must not lock it - locking discards the screen that is
     * waiting for the answer, and with it the code that was just scanned.
     */
    var awayOnPurpose = false
    private val screenLockReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == Intent.ACTION_SCREEN_OFF) {
                DeskAuth.lock()
                Store(context).needsUnlock = true
                unlocked = false
            }
        }
    }

    /** While presenting, the volume buttons turn the pages. */
    var volumeKeys: ((up: Boolean) -> Unit)? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // What is on the computer's screen should not end up in the phone's
        // recent-apps thumbnails or in a screenshot taken by another app.
        window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        val store = Store(this)
        requestedPage = requestedPage(intent)
        requestedApp = requestedApp(intent)
        requestedContinue = intent?.takeIf { it.hasExtra(ContinueRequest.EXTRA) }
        wallpaperColours = store.wallpaperColours
        unlocked = !store.lockOnOpen || !store.needsUnlock
        registerReceiver(screenLockReceiver, IntentFilter(Intent.ACTION_SCREEN_OFF))

        EventsService.sync(this)
        WidgetRefreshJob.cancelLegacyUsage(this)

        setContent {
            val scheme = if (wallpaperColours && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) dynamicDarkColorScheme(this)
                .copy(background = Color.Black) else Colors
            MaterialTheme(colorScheme = scheme, typography = LinkTypography, shapes = LinkShapes) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    if (unlocked) App(this) else Locked(lockMessage) { unlock() }
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        // App switching is ordinary Android multitasking. Only a real device
        // lock re-arms the privacy gate.
        val store = Store(this)
        if (getSystemService(KeyguardManager::class.java).isDeviceLocked) {
            store.needsUnlock = true
            unlocked = false
        }
        awayOnPurpose = false
        if (!unlocked) unlock()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        requestedPage = requestedPage(intent)
        requestedApp = requestedApp(intent)
        requestedContinue = intent?.takeIf { it.hasExtra(ContinueRequest.EXTRA) }
    }

    /** The app a shortcut asked for, on the computer it was made for (switched to if paired). */
    private fun requestedApp(intent: Intent?): String? {
        val (app, computer) = LaptopApps.requested(this, intent) ?: return null
        val store = Store(this)
        if (computer.isNotEmpty() && store.computer?.fingerprint != computer) store.switchTo(computer)
        return app
    }

    internal fun consumeRequestedApp() {
        requestedApp = null
        intent?.removeExtra(LaptopApps.EXTRA_APP)
    }

    private fun requestedPage(intent: Intent?): Page = intent.also { OfficeAlerts.opened(this, it) }?.getStringExtra(EXTRA_PAGE)?.let {
        runCatching { Page.valueOf(it) }.getOrNull()
    } ?: Page.Home

    internal fun consumeRequestedPage() {
        requestedPage = Page.Home
        intent?.removeExtra(EXTRA_PAGE)
    }

    /**
     * The clipboard, phone to computer. Android lets an app read it only
     * while the app is in front, so this is when it is sent: on coming to
     * the app, if it has changed and the owner has the clipboard shared.
     */
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        val store = Store(this)
        if (!hasFocus || !unlocked || !store.syncClipboard) return
        val client = Link.client(this) ?: return
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.IO).launch {
            if (client.host != null || client.connect() != null) ClipboardSync.sendCurrent(this@MainActivity, client)
        }
    }

    override fun onDestroy() {
        runCatching { unregisterReceiver(screenLockReceiver) }
        super.onDestroy()
    }

    private fun unlock() {
        val store = Store(this)
        if (!store.lockOnOpen) {
            store.needsUnlock = false
            unlocked = true
            return
        }
        // Before Android 11 a prompt cannot ask for the screen lock alone.
        val allowed = BIOMETRIC_WEAK or DEVICE_CREDENTIAL
        if (BiometricManager.from(this).canAuthenticate(allowed) != BiometricManager.BIOMETRIC_SUCCESS) {
            // No fingerprint and no screen lock on this phone: there is
            // nothing to ask for. Say so rather than pretend to be locked.
            lockMessage = "This phone has no screen lock. Set one in Settings to protect Adaptive Link."
            unlocked = true
            return
        }
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    lockMessage = ""
                    store.needsUnlock = false
                    unlocked = true
                }

                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                    lockMessage = errString.toString()
                }
            })
        prompt.authenticate(
            BiometricPrompt.PromptInfo.Builder()
                .setTitle("Adaptive Link")
                .setSubtitle("Unlock to control your computer")
                .setAllowedAuthenticators(allowed)
                .build()
        )
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent?): Boolean {
        val handler = volumeKeys
        if (handler != null && (keyCode == KeyEvent.KEYCODE_VOLUME_UP || keyCode == KeyEvent.KEYCODE_VOLUME_DOWN)) {
            handler(keyCode == KeyEvent.KEYCODE_VOLUME_UP)
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onKeyUp(keyCode: Int, event: KeyEvent?): Boolean {
        if (volumeKeys != null && (keyCode == KeyEvent.KEYCODE_VOLUME_UP || keyCode == KeyEvent.KEYCODE_VOLUME_DOWN))
            return true
        return super.onKeyUp(keyCode, event)
    }

    fun phoneName(): String = "${Build.MANUFACTURER.replaceFirstChar { it.uppercase() }} ${Build.MODEL}"

    companion object {
        const val EXTRA_PAGE = "com.karthi.adaptivelink.PAGE"
    }
}

@Composable
private fun Locked(message: String, onUnlock: () -> Unit) {
    Column(
        Modifier.fillMaxSize().systemBarsPadding().padding(32.dp),
        verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            Modifier.size(80.dp).clip(CircleShape)
                .background(Color(0xFF1C1C1E))
                .border(1.dp, Color(0x330A84FF), CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            Icon(Icons.Filled.Lock, "Lock", Modifier.size(36.dp), tint = Color(0xFF0A84FF))
        }
        Spacer(Modifier.height(24.dp))
        Text("Adaptive Link", fontSize = 24.sp, fontWeight = FontWeight.Bold, color = Color(0xFFF5F5F7))
        Spacer(Modifier.height(8.dp))
        Text(
            message.ifBlank { "Touch sensor or screen lock to continue" },
            color = Color(0xFF8E8E93), fontSize = 13.sp,
        )
        Spacer(Modifier.height(32.dp))
        Button(
            onClick = onUnlock,
            shape = RoundedCornerShape(22.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF0A84FF)),
            modifier = Modifier.height(48.dp).padding(horizontal = 16.dp),
        ) {
            Text("Unlock", fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
        }
    }
}

@Composable
private fun App(activity: MainActivity) {
    val store = remember { Store(activity) }
    var computer by remember { mutableStateOf(store.computer) }
    var page by remember { mutableStateOf(Page.Home) }
    val state = remember { LinkState() }
    // Where the Files screen opens: home, or a drive chosen under Devices.
    var folder by remember { mutableStateOf("~") }

    LaunchedEffect(activity.requestedPage) {
        if (activity.requestedPage != Page.Home) {
            page = activity.requestedPage
            activity.consumeRequestedPage()
        }
    }

    LaunchedEffect(computer) { LinkWidget.refresh(activity); LinkWidgetBase.refreshAll(activity) }

    // Pairing with another computer, beside the ones there already are.
    var adding by remember { mutableStateOf(false) }

    if (page == Page.Island) {
        BackHandler { page = Page.Home }
        Column(Modifier.fillMaxSize().systemBarsPadding()) { IslandSettings(activity) { page = Page.Home } }
        return
    }
    val paired = computer
    if (paired == null || adding) {
        LaunchedEffect(activity.requestedContinue) { activity.consumeContinue() }
        BackHandler(enabled = adding) { adding = false }
        Column(Modifier.fillMaxSize().systemBarsPadding()) {
            if (adding) TopBar("Pair another computer", onBack = { adding = false })
            PairScreen(activity, onIsland = { page = Page.Island }) {
                adding = false
                page = Page.Home
                state.status = null
                computer = store.computer
                EventsService.sync(activity)
            }
        }
        return
    }
    val client = remember(paired.fingerprint) { Link.client(activity)!! }

    BackHandler(enabled = page != Page.Home) { page = Page.Home }

    val home: @Composable () -> Unit = {
        HomeScreen(client, state, onOpen = { page = it }, computers = store.computers, onAdd = { adding = true }, onSwitch = { chosen ->
            store.switchTo(chosen.fingerprint)
            state.status = null
            page = Page.Home
            computer = store.computer
            // What listens in the background listens to the one chosen.
            EventsService.sync(activity)
        })
    }

    LaunchedEffect(activity.requestedApp) {
        if (activity.requestedApp != null && store.computer?.fingerprint != computer?.fingerprint) computer = store.computer
    }
    MobileDesktop(activity, client, store, state, externalPage = page, consumed = { page = Page.Home },
        externalApp = activity.requestedApp, appConsumed = { activity.consumeRequestedApp() }, connections = home) { chosen, back ->
        Pages(activity, client, store, state, chosen, folder, { if (it == Page.Home) back() else page = it }, { folder = it }) {
            computer = store.computer
            page = Page.Home
            back()
        }
    }

}

/** The screen that was chosen from the home screen. */
@Composable
private fun Pages(
    activity: MainActivity, client: LinkClient, store: Store, state: LinkState, page: Page, folder: String,
    go: (Page) -> Unit, setFolder: (String) -> Unit, onUnpaired: () -> Unit,
) {
    Column(Modifier.fillMaxSize()) {
        when (page) {
            Page.Desk -> LaunchedEffect(Unit) { activity.startActivity(Intent(activity, net.oxog.phonebox.deskpanel.MainActivity::class.java)); go(Page.Home) }
            Page.Home -> Unit
            Page.Island -> IslandSettings(activity) { go(Page.Home) }
            Page.Apps -> AppsPage(activity, client, store) { go(Page.Home) }
            Page.Screen -> ScreenPage(activity, client, store) { go(Page.Home) }
            Page.FullControl -> ScreenPage(activity, client, store, appTitle = "Full screen control", startFull = true) { go(Page.Home) }
            Page.Trackpad -> TrackpadPage(activity, client, onInk = { go(Page.Ink) }) { go(Page.Home) }
            Page.Ink -> InkStudioPage(activity, client, onMirror = { go(Page.Screen) }) { go(Page.Home) }
            Page.Media -> MediaPage(client) { go(Page.Home) }
            Page.Presenter -> PresenterPage(activity, client) { go(Page.Home) }
            Page.Run -> RunPage(client, store) { go(Page.Home) }
            Page.Files -> FilesPage(activity, client, folder) { setFolder("~"); go(Page.Home) }
            Page.Tasks -> TasksPage(client) { go(Page.Home) }
            Page.Devices -> DevicesPage(client, onBack = { go(Page.Home) }, onBrowse = { setFolder(it); go(Page.Files) })
            Page.Network -> NetworkPage(client) { go(Page.Home) }
            Page.Desktop -> DesktopPage(client) { go(Page.Home) }
            Page.Bluetooth -> BluetoothPage(client) { go(Page.Home) }
            Page.DisplaySound -> DisplaySoundPage(client) { go(Page.Home) }
            Page.Services -> ServicesPage(client) { go(Page.Home) }
            Page.Windows -> WindowsPage(client) { go(Page.Home) }
            Page.Controls -> ControlsPage(activity, client, store, onBack = { go(Page.Home) }, onGamepad = { go(Page.Gamepad) })
            Page.Gamepad -> GamepadPage(client) { go(Page.Controls) }
            Page.Scan -> ScanPage(activity, client) { go(Page.Home) }
            Page.Camera -> CameraPage(activity, client) { go(Page.Home) }
            Page.Office -> OfficePage(activity, client) { go(Page.Home) }
            Page.More -> MorePage(activity, client, store, state, onBack = { go(Page.Home) }, onUnpaired = onUnpaired)
        }
    }
}
