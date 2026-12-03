package com.karthi.adaptivelink

import android.appwidget.AppWidgetManager
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Bundle
import android.view.View
import android.widget.FrameLayout
import android.widget.TextView
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.ui.Modifier
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.*
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class DailyCardsInstrumentedTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context = instrumentation.targetContext
    private fun isolated(prefix: String): Context = object : ContextWrapper(context) {
        override fun getApplicationContext(): Context = this
        override fun getSharedPreferences(name: String, mode: Int) = context.getSharedPreferences("$prefix-$name", mode)
    }
    private fun shell(command: String) {
        instrumentation.uiAutomation.executeShellCommand(command).use { fd ->
            java.io.FileInputStream(fd.fileDescriptor).use { it.readBytes() }
        }
    }
    private fun wakeDevice() {
        shell("svc power stayon true")
        shell("input keyevent KEYCODE_WAKEUP")
        val keyguard = context.getSystemService(android.app.KeyguardManager::class.java)
        if (keyguard.isDeviceLocked) {
            shell("input swipe 540 1800 540 500 300")
            Thread.sleep(700)
            shell("input text 2580"); shell("input keyevent KEYCODE_ENTER")
            val until = System.currentTimeMillis() + 8000
            while (keyguard.isDeviceLocked && System.currentTimeMillis() < until) Thread.sleep(100)
        }
        assertFalse("Test device must be unlocked", keyguard.isDeviceLocked)
        shell("cmd statusbar collapse")
    }
    private fun uiTexts(): String {
        fun walk(node: android.view.accessibility.AccessibilityNodeInfo?): List<String> {
            if (node == null) return emptyList()
            return listOf("${node.packageName}: ${node.text} / ${node.contentDescription}") +
                (0 until node.childCount).flatMap { walk(node.getChild(it)) }
        }
        return walk(instrumentation.uiAutomation.rootInActiveWindow).joinToString(" | ").take(2400)
    }
    private fun awaitNodes(text: String): List<android.view.accessibility.AccessibilityNodeInfo> {
        val until = System.currentTimeMillis() + 8000
        do {
            instrumentation.waitForIdleSync()
            fun find(node: android.view.accessibility.AccessibilityNodeInfo?): List<android.view.accessibility.AccessibilityNodeInfo> {
                if (node == null) return emptyList()
                val own = if (node.text?.toString()?.contains(text) == true || node.contentDescription?.toString()?.contains(text) == true) listOf(node) else emptyList()
                return own + (0 until node.childCount).flatMap { find(node.getChild(it)) }
            }
            val nodes = find(instrumentation.uiAutomation.rootInActiveWindow)
            if (nodes.isNotEmpty()) return nodes
            Thread.sleep(100)
        } while (System.currentTimeMillis() < until)
        return emptyList()
    }
    private val computer = Computer("Test laptop", listOf("127.0.0.1"), 47933, 47934, "c".repeat(64))
    private val summary = JSONObject("""{"memory":{"total":8589934592,"available":4294967296},"load":[1.25],"disks":[{"free":10737418240}]}""")
    private val health = JSONObject("""{"battery":{"percent":75,"charging":true}}""")
    private fun paired(prefix: String): Context = isolated(prefix).also {
        it.getSharedPreferences("link", 0).edit().clear().commit()
        Store(it).computer = computer
    }
    @Test fun widgetsRenderSavedReadingsAndLargeTextWithoutClippedActions() = runBlocking {
        val source = paired("daily-render")
        DailyCardStore(source, computer.fingerprint).apply {
            save("/v1/machine/summary", summary); save("/v1/machine/health", health)
            save("/v1/status", JSONObject("""{"capabilities":{},"via":"lan"}"""))
        }
        for ((widget, height) in listOf(StatusWidget() to 90, HealthWidget() to 220, ContinueWidget() to 120)) {
            val views = widget.draw(source, null)
            for (scale in listOf(1f, 1.5f)) for (expanded in listOf(false, true)) {
                val render = context.createConfigurationContext(Configuration(context.resources.configuration).apply { fontScale = scale })
                val width = if (expanded) 350 else if (widget is StatusWidget) 180 else 250
                val tall = if (expanded) height + 90 else height
                val options = Bundle().apply { putInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, tall) }
                val fitted = widget.fit(android.widget.RemoteViews(views), options)
                instrumentation.runOnMainSync {
                    val view = fitted.apply(render, FrameLayout(render))
                    val density = render.resources.displayMetrics.density
                    val w = (width * density).toInt(); val h = (tall * density).toInt()
                    view.measure(View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY))
                    view.layout(0, 0, w, h)
                    for (id in if (widget is ContinueWidget) listOf(R.id.daily_refresh) else listOf(R.id.daily_refresh, R.id.daily_open)) {
                        val button = view.findViewById<TextView>(id)
                        assertTrue(button.hasOnClickListeners())
                        val bounds = android.graphics.Rect(); button.getDrawingRect(bounds)
                        (view as android.view.ViewGroup).offsetDescendantRectToMyCoords(button, bounds)
                        assertTrue("button extends below widget", bounds.bottom <= h)
                        assertTrue(button.height >= button.lineHeight)
                        assertEquals("Widget action must fit on one line", 1, button.lineCount)
                    }
                    val bodyView = view.findViewById<TextView>(R.id.daily_body)
                    assertTrue("${widget.javaClass.simpleName} scale=$scale expanded=$expanded body=${bodyView.height} line=${bodyView.lineHeight}", bodyView.height >= bodyView.lineHeight)
                    val body = bodyView.text.toString()
                    when (widget) {
                        is HealthWidget -> { assertTrue(body.contains("75%")); assertTrue(body.contains("CPU load (1 min)")) }
                        is StatusWidget -> assertTrue(body.startsWith("Unreachable"))
                        is ContinueWidget -> assertEquals(computer.name, body)
                    }
                    val bitmap = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                    view.draw(Canvas(bitmap))
                    val dir = File(context.getExternalFilesDir(null), "widget-previews").apply { mkdirs() }
                    File(dir, "${widget.javaClass.simpleName}-$scale-$expanded.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
                    bitmap.recycle()
                }
            }
        }
    }
    @Test fun refreshesCoalesceAndLateResultsCannotCrossComputers() = runBlocking {
        val source = paired("daily-fetch")
        var calls = 0
        val entered = CompletableDeferred<Unit>(); val release = CompletableDeferred<Unit>()
        val first = async {
            DailyCardData.fetch(source, computer.fingerprint, "/v1/machine/summary") { calls++; entered.complete(Unit); release.await(); summary }
        }
        entered.await()
        val second = async(start = CoroutineStart.UNDISPATCHED) {
            DailyCardData.fetch(source, computer.fingerprint, "/v1/machine/summary") { calls++; summary }
        }
        release.complete(Unit)
        assertTrue(first.await().fresh); assertTrue(second.await().fresh); assertEquals(1, calls)
        val other = computer.copy(fingerprint = "d".repeat(64))
        val late = DailyCardData.fetch(source, computer.fingerprint, "/v1/machine/health") {
            Store(source).computer = other; health
        }
        assertNull(late.data)
        assertNull(DailyCardStore(source, other.fingerprint).read("/v1/machine/health").data)
        Store(source).switchTo(computer.fingerprint)
        val offline = DailyCardData.fetch(source, computer.fingerprint, "/v1/machine/summary") { null }
        assertNotNull(offline.data); assertFalse(offline.fresh)
        val denied = DailyCardData.fetch(source, computer.fingerprint, "/v1/machine/summary") { JSONObject("""{"error":"disabled"}""") }
        assertNull(denied.data); assertEquals("disabled", denied.error)
        assertNull(DailyCardStore(source, computer.fingerprint).read("/v1/machine/summary").data)
    }
    @Test fun preferencesStaySeparateAndContinueRequestsAreAllowlisted() {
        val source = paired("daily-settings")
        val a = DailyCardStore(source, computer.fingerprint)
        val b = DailyCardStore(source, "b".repeat(64))
        source.getSharedPreferences("daily-cards-${computer.fingerprint}", 0).edit().clear().commit()
        source.getSharedPreferences("daily-cards-${"b".repeat(64)}", 0).edit().clear().commit()
        assertEquals(DailyCardRules.defaults, a.order())
        a.order(listOf("focus", "health")); assertEquals(DailyCardRules.defaults, b.order())
        a.order(emptyList()); assertTrue(a.order().isEmpty())
        val request = Intent().putExtra(ContinueRequest.EXTRA, "continue").putExtra(WidgetTarget.EXTRA, computer.fingerprint)
        assertEquals("continue", ContinueRequest.requested(source, request))
        Store(source).computer = computer.copy(fingerprint = "e".repeat(64))
        assertNull(ContinueRequest.requested(source, request))
        request.putExtra(ContinueRequest.EXTRA, "app")
        assertNull(ContinueRequest.requested(source, request))
    }

    @Test fun continueWaitsForAuthenticationThenOpensOnlyTheChooser() {
        val store = Store(context)
        val previous = store.computer
        val existed = store.computers.any { it.fingerprint == computer.fingerprint }
        val locked = store.lockOnOpen; val needsUnlock = store.needsUnlock
        val savedShell = store.shellState(computer.fingerprint)
        var activity: MainActivity? = null
        fun launch(): MainActivity = instrumentation.startActivitySync(Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)
            .putExtra(ContinueRequest.EXTRA, "continue").putExtra(WidgetTarget.EXTRA, computer.fingerprint)) as MainActivity
        try {
            wakeDevice()
            store.computer = computer; store.switchTo(computer.fingerprint)
            store.shellState(computer.fingerprint, "{\"route\":\"home\",\"stack\":\"home\"}")
            assertTrue("Configure the test emulator's screen lock first", context.getSystemService(android.app.KeyguardManager::class.java).isDeviceSecure)
            store.lockOnOpen = true; store.needsUnlock = true
            activity = launch()
            instrumentation.waitForIdleSync()
            instrumentation.runOnMainSync { assertNotNull(activity!!.requestedContinue) }
            assertFalse(awaitNodes("Unlock to control your computer").isEmpty())
            Thread.sleep(2000)
            shell("input text 2580"); shell("input keyevent KEYCODE_ENTER")
            val until = System.currentTimeMillis() + 10_000
            while (System.currentTimeMillis() < until) {
                instrumentation.waitForIdleSync()
                if (JSONObject(store.shellState(computer.fingerprint)).optString("route") == "continue") break
                Thread.sleep(100)
            }
            assertEquals("continue", JSONObject(store.shellState(computer.fingerprint)).optString("route"))
            instrumentation.runOnMainSync { assertNull(activity!!.requestedContinue) }
            val nodes = awaitNodes("Choose a window to continue")
            assertFalse("Widget must show the chooser: ${uiTexts()}", nodes.isEmpty())
        } finally {
            instrumentation.runOnMainSync { activity?.finish() }
            instrumentation.waitForIdleSync()
            store.shellState(computer.fingerprint, savedShell)
            if (!existed) { store.switchTo(computer.fingerprint); store.computer = null }
            previous?.let { store.switchTo(it.fingerprint) }
            store.lockOnOpen = locked; store.needsUnlock = needsUnlock
            Link.forget()
        }
    }
    @Test fun mobileCardsCanBeHiddenAndReorderedThroughTheScreen() {
        val store = Store(context)
        val previous = store.computer
        val existed = store.computers.any { it.fingerprint == computer.fingerprint }
        val locked = store.lockOnOpen; val needsUnlock = store.needsUnlock
        val cards = DailyCardStore(context, computer.fingerprint)
        val savedOrder = cards.order()
        var activity: MainActivity? = null
        fun click(text: String, checkable: Boolean = false) {
            val nodes = awaitNodes(text)
            val target = nodes.mapNotNull { node ->
                var current: android.view.accessibility.AccessibilityNodeInfo? = node
                while (current != null && (!current.isClickable || (checkable && !current.isCheckable))) current = current.parent
                current
            }.firstOrNull()
            assertNotNull("No clickable control: $text; ${uiTexts()}", target)
            assertTrue(target!!.performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK))
            instrumentation.waitForIdleSync()
            Thread.sleep(150)
        }
        try {
            wakeDevice()
            store.computer = computer; store.switchTo(computer.fingerprint)
            store.lockOnOpen = false; store.needsUnlock = false
            cards.order(DailyCardRules.defaults)
            activity = instrumentation.startActivitySync(Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)) as MainActivity
            instrumentation.runOnMainSync {
                activity!!.setContent {
                    MaterialTheme(colorScheme = Colors, typography = LinkTypography, shapes = LinkShapes) {
                        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                            DailyCards(activity!!, Link.client(context)!!, true, false, false, null,
                                refresh = {}, reconnect = {}, continueWork = {}, usage = { Text("AI usage") }, onOrder = {})
                        }
                    }
                }
            }
            instrumentation.waitForIdleSync(); Thread.sleep(200)
            click("Customize cards")
            click("Computer health", checkable = true)
            assertFalse("health" in cards.order())
            click("Computer health", checkable = true)
            assertEquals("health", cards.order().last())
            click("Move Computer health up")
            assertEquals(listOf("connection", "continue", "health", "usage"), cards.order())
            click("Done")
        } finally {
            instrumentation.runOnMainSync { activity?.finish() }
            instrumentation.waitForIdleSync()
            cards.order(savedOrder)
            if (!existed) { store.switchTo(computer.fingerprint); store.computer = null }
            previous?.let { store.switchTo(it.fingerprint) }
            store.lockOnOpen = locked; store.needsUnlock = needsUnlock
            Link.forget()
        }
    }

}
