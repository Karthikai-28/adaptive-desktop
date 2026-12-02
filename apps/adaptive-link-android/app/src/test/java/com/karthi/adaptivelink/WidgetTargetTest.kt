package com.karthi.adaptivelink

import org.junit.Assert.*
import org.junit.Test

class WidgetTargetTest {
    @Test fun queuedActionsCannotFollowAComputerSwitchOrUnpairing() {
        assertTrue(WidgetTarget.matches("laptop-a", "laptop-a"))
        assertFalse(WidgetTarget.matches("laptop-a", "laptop-b"))
        assertFalse(WidgetTarget.matches("laptop-a", null))
        assertFalse(WidgetTarget.matches(null, "laptop-a"))
        assertFalse(WidgetTarget.matches("", "laptop-a"))
        assertTrue(WidgetTarget.matches("", null))
    }
}
