package com.karthi.adaptivelink

import android.content.Intent
import android.view.View
import android.view.ViewGroup
import android.webkit.WebView
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class PhoneboxInstrumentedTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()

    @Test fun bundledPanelLoadsEveryWidgetAndProtectsUsbProvider() {
        val context = instrumentation.targetContext
        val provider = context.packageManager.resolveContentProvider("com.karthi.adaptivelink.phonebox.usb", 0)
        assertNotNull(provider)
        assertEquals(context.packageName, provider!!.packageName)
        assertEquals("android.permission.DUMP", provider.readPermission)
        assertEquals("android.permission.DUMP", provider.writePermission)
        val launchers = context.packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN)
            .addCategory(Intent.CATEGORY_LAUNCHER).setPackage(context.packageName), 0)
        assertEquals("One launcher for the combined app", 1, launchers.size)
        val activity = instrumentation.startActivitySync(Intent(context,
            net.oxog.phonebox.deskpanel.MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        fun find(view: View): WebView? {
            if (view is WebView) return view
            if (view is ViewGroup) for (i in 0 until view.childCount) find(view.getChildAt(i))?.let { return it }
            return null
        }
        try {
            var web: WebView? = null
            instrumentation.runOnMainSync { web = find(activity.window.decorView) }
            assertNotNull("Panel WebView", web)
            fun js(code: String): String {
                val done = CountDownLatch(1)
                var reply = ""
                instrumentation.runOnMainSync { web!!.evaluateJavascript(code) { reply = it; done.countDown() } }
                assertTrue(done.await(10, TimeUnit.SECONDS))
                return reply
            }
            val deadline = System.currentTimeMillis() + 25_000
            var count = 0
            do {
                js("import(new URL('./registry.js', document.baseURI).href).then(m => window.__widgetCount = Object.keys(m.W).length).catch(e => window.__panelError = String(e)); true")
                Thread.sleep(250)
                count = js("window.__widgetCount || 0").toIntOrNull() ?: 0
            } while (count < 148 && System.currentTimeMillis() < deadline)
            assertTrue("All 148 widget implementations loaded: $count; " + js("window.__panelError || document.body.innerText"), count >= 148)
            assertEquals("Native bridge attached", "true", js("typeof Android !== 'undefined'"))
        } finally {
            instrumentation.runOnMainSync { activity.finish() }
        }
    }
}
