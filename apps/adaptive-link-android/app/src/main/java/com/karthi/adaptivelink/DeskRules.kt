package com.karthi.adaptivelink

/** Shared lifecycle rules, independent of activities and clocks. */
internal object DeskRules {
    fun night(hour: Int, start: Int, end: Int, locked: Boolean): Boolean =
        locked || if (start > end) hour >= start || hour < end else hour in start until end
    fun keepAwake(charging: Boolean, connected: Boolean, visible: Boolean) = charging && connected && visible
    fun shift(now: Long): Int = (((now / 120000) % 5).toInt() - 2) * 2
    fun signingMessage(choice: String, nonce: String): ByteArray {
        require(choice == "allow" || choice == "session")
        require(Regex("[0-9a-f]{48}").matches(nonce))
        return "adaptive-link claude\n$choice\n$nonce".toByteArray(Charsets.UTF_8)
    }
}
