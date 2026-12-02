package com.karthi.adaptivelink

import org.junit.Assert.*
import org.junit.Test

class DeskRulesTest {
    @Test fun chargingAloneCannotHoldTheScreenOn() {
        assertTrue(DeskRules.keepAwake(true, true, true))
        assertFalse(DeskRules.keepAwake(false, true, true))
        assertFalse(DeskRules.keepAwake(true, false, true))
        assertFalse(DeskRules.keepAwake(true, true, false))
    }
    @Test fun nightSpansMidnightAndLaptopLockOverridesHours() {
        assertTrue(DeskRules.night(23, 22, 7, false))
        assertTrue(DeskRules.night(6, 22, 7, false))
        assertFalse(DeskRules.night(7, 22, 7, false))
        assertFalse(DeskRules.night(12, 22, 7, false))
        assertTrue(DeskRules.night(12, 22, 7, true))
        assertFalse(DeskRules.night(12, 7, 7, false))
    }
    @Test fun PixelShiftIsBoundedAndChangesOnlyEveryTwoMinutes() {
        assertEquals(DeskRules.shift(0), DeskRules.shift(119999))
        assertNotEquals(DeskRules.shift(0), DeskRules.shift(120000))
        assertEquals(DeskRules.shift(0), DeskRules.shift(600000))
        (0L..1000000L step 1000).forEach { assertTrue(DeskRules.shift(it) in -4..4) }
    }
    @Test fun permissionChoiceIsBoundIntoTheSignature() {
        val nonce = "a".repeat(48)
        assertEquals("adaptive-link claude\nallow\n$nonce", String(DeskRules.signingMessage("allow", nonce)))
        assertFalse(DeskRules.signingMessage("allow", nonce).contentEquals(DeskRules.signingMessage("session", nonce)))
        assertThrows(IllegalArgumentException::class.java) { DeskRules.signingMessage("allow", "bad") }
        assertThrows(IllegalArgumentException::class.java) { DeskRules.signingMessage("other", nonce) }
    }
}
