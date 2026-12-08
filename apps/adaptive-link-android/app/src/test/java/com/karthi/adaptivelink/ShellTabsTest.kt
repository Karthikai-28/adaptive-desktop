package com.karthi.adaptivelink

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class ShellTabsTest {
    @Test fun everyPlaceHasExactlyOneTab() {
        assertEquals(ShellTabs.all.size, ShellTabs.all.map { it.id }.toSet().size)
        listOf("home", "drawer", "recents", "control", "connections").forEach { route ->
            assertNotNull(route, ShellTabs.selected(route, null))
        }
        assertEquals("native:desk", ShellTabs.selected("native", Page.Desk))
        assertEquals("native:files", ShellTabs.selected("native", Page.Files))
        assertEquals("native:office", ShellTabs.selected("native", Page.Office))
        // Control Center's own pages keep Control lit; tools opened from Apps light nothing.
        assertEquals("native:control", ShellTabs.selected("native", Page.Network))
        assertNull(ShellTabs.selected("native", Page.Trackpad))
        assertNull(ShellTabs.selected("app", null))
    }
    @Test fun barPlacesAreNeverPinnedOrListedAgain() {
        listOf("native:office", "native:files", "native:control", "native:connections", "native:drawer", "native:island")
            .forEach { assertTrue(it, it in ShellTabs.ids) }
        assertFalse("native:trackpad" in ShellTabs.ids)
        ShellTabs.all.filter { it.route == "native" }.forEach { assertNotNull(it.id, it.page) }
    }
    @Test fun laptopToolsIsInTheBarRaisedAndLitByTheScreen() {
        val tools = ShellTabs.all.single { it.id == "native:connections" }
        assertEquals("Laptop tools", tools.label)
        assertTrue(tools.hero)
        assertEquals(1, ShellTabs.all.count { it.hero })
        // Near the middle, not the last place, which scrolls out of sight on a phone.
        assertTrue(ShellTabs.all.indexOf(tools) in 2..ShellTabs.all.size - 3)
        assertEquals("native:connections", ShellTabs.selected("native", Page.Screen))
        assertEquals("native:connections", ShellTabs.selected("native", Page.FullControl))
    }
    @Test fun everyTabFitsOnAPhoneWithoutScrolling() {
        val n = ShellTabs.all.size
        // A 360 dp phone: 344 dp inside the bar's margins.
        assertTrue(ShellTabs.fits(344f, n))
        assertFalse(ShellTabs.labelled(344f, n))
        // A 412 dp phone still shows only the chosen label; a tablet shows them all.
        assertFalse(ShellTabs.labelled(396f, n))
        assertTrue(ShellTabs.labelled(784f, n))
        // Narrower than any phone sold: the bar scrolls rather than squeeze.
        assertFalse(ShellTabs.fits(300f, n))
    }
    @Test fun cascadesArriveInOrderThenTogether() {
        assertEquals(0L, Reel.stagger(0))
        assertTrue(Reel.stagger(1) > Reel.stagger(0))
        assertEquals(Reel.stagger(Reel.STAGGER_MAX), Reel.stagger(40))
        assertTrue(Reel.stagger(40) <= 600L)
    }
    @Test fun staleUsageSaysHowOldItIs() {
        val now = 1_796_350_000_000L
        val usage = JSONObject().put("claude", JSONObject().put("stale", true).put("ts", (now - 7 * 3_600_000) / 1000.0))
            .put("gemini", JSONObject().put("stale", false).put("ts", now / 1000.0))
        assertEquals("Updated 7h ago", UsageState.staleNote(usage, "claude", now))
        assertNull(UsageState.staleNote(usage, "gemini", now))
        assertEquals(now - 7 * 3_600_000, UsageState.measuredAt(usage, "claude"))
        assertEquals("Not updated yet", UsageState.staleNote(JSONObject().put("claude", JSONObject()), "claude", now))
    }
    @Test fun healthRowsKeepTheWidgetText() {
        val summary = JSONObject("""{"load":[0.5],"memory":{"total":8589934592,"available":4294967296},"disks":[{"free":1073741824}]}""")
        val rows = DailyCardText.healthRows(summary, JSONObject("""{"battery":{"percent":75}}"""))
        assertEquals(listOf("Battery", "Memory", "CPU load (1 min)", "Disk free"), rows.map { it.first })
        assertTrue(rows.none { it.second == "Unavailable" })
        assertTrue(DailyCardText.health(summary, null).contains("Battery: Unavailable"))
    }
}
