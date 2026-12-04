package com.karthi.adaptivelink

import org.junit.Assert.*
import org.junit.Test

class PhoneAudioControlTest {
    @Test fun onlyAUseMessageTurnsTheDevicesOnOrOff() {
        assertEquals(true, PhoneAudioControl.use("""{"use":true}"""))
        assertEquals(false, PhoneAudioControl.use("""{"use":false}"""))
        assertNull(PhoneAudioControl.use("""{"ok":true}"""))
        assertNull(PhoneAudioControl.use("not json"))
        assertNull(PhoneAudioControl.use(""))
    }
}
