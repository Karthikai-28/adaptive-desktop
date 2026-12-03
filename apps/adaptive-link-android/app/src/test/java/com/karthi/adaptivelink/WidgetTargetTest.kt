package com.karthi.adaptivelink

import org.junit.Assert.*
import org.junit.Test

class WidgetTargetTest {
    @Test fun onlyReadsCanBeRedeliveredAfterAnInterruptedJob() {
        for (what in listOf(null, "look", "reconnect")) assertTrue(WidgetTarget.mayDeliver(what, 2))
        for (what in listOf("play-pause", "lock", "press:Build")) {
            assertTrue(WidgetTarget.mayDeliver(what, 1))
            assertFalse(WidgetTarget.mayDeliver(what, 2))
        }
    }
    @Test fun queuedActionsCannotFollowAComputerSwitchOrUnpairing() {
        assertTrue(WidgetTarget.matches("laptop-a", "laptop-a"))
        assertFalse(WidgetTarget.matches("laptop-a", "laptop-b"))
        assertFalse(WidgetTarget.matches("laptop-a", null))
        assertFalse(WidgetTarget.matches(null, "laptop-a"))
        assertFalse(WidgetTarget.matches("", "laptop-a"))
        assertTrue(WidgetTarget.matches("", null))
    }
}
