package com.karthi.adaptivelink

import org.junit.Assert.*
import org.junit.Test
import org.json.JSONObject

class DailyCardRulesTest {
    @Test fun defaultOrderAndEmptyChoicesAreDistinct() {
        assertEquals(listOf("connection", "health", "continue", "usage"), DailyCardRules.order(null))
        assertEquals(emptyList<String>(), DailyCardRules.order(emptyList()))
        assertEquals(listOf("health", "focus"), DailyCardRules.order(listOf("health", "bad", "health", "focus")))
        assertEquals(listOf("health", "connection"), DailyCardRules.move(listOf("connection", "health"), "health", -1))
        assertEquals(listOf("health"), DailyCardRules.move(listOf("health"), "health", 1))
    }
    @Test fun pollingRequiresVisibleEnabledHome() {
        for (home in listOf(false, true)) for (foreground in listOf(false, true)) for (enabled in listOf(false, true))
            assertEquals(home && foreground && enabled, DailyCardRules.poll(home, foreground, enabled))
    }
    @Test fun continueNeverSelectsAnotherComputerOrAcceptsArbitraryRoutes() {
        assertEquals("continue", DailyCardRules.route("continue", "a", "a", listOf("a", "b")))
        assertNull(DailyCardRules.route("continue", "a", "b", listOf("a", "b")))
        assertNull(DailyCardRules.route("continue", "a", "a", emptyList()))
        assertNull(DailyCardRules.route("continue", null, null, emptyList()))
        assertNull(DailyCardRules.route("app", "a", "a", listOf("a")))
    }
    @Test fun healthUsesLoadNotCpuPercentAndHandlesMissingSensors() {
        val summary = JSONObject("""{"memory":{"total":8589934592,"available":4294967296},"load":[1.25],"disks":[{"free":10737418240}]}""")
        val health = JSONObject("""{"battery":{"percent":75,"charging":true}}""")
        val text = DailyCardText.health(summary, health)
        assertTrue(text.contains("75% · charging")); assertTrue(text.contains("CPU load (1 min):"))
        assertFalse(text.substringAfter("CPU load").substringBefore('\n').contains('%'))
        assertTrue(text.contains("4.0 GB") || text.contains("4,0 GB"))
        assertEquals(4, DailyCardText.health(null, null).split("Unavailable").size - 1)
        assertFalse(DailyCardText.valid("/v1/machine/summary", JSONObject("""{"error":"not supported"}""")))
        assertTrue(DailyCardText.valid("/v1/machine/summary", summary))
    }
    @Test fun cachedConnectionIsNeverPresentedAsOnline() {
        val status = JSONObject("""{"capabilities":{},"via":"usb"}""")
        assertTrue(DailyCardText.connection(CardReading(status, 100)).startsWith("Unreachable"))
        assertEquals("Connected · USB", DailyCardText.connection(CardReading(status, 100, true)))
        assertEquals("Updated 2m ago", DailyCardRules.age(1000, 121000))
        assertTrue(CardReading(status, 100).caption().startsWith("Saved"))
    }
}
