package com.karthi.adaptivelink

import android.content.Context

internal fun clipboardPolicy(version: Int, enabled: Boolean): Pair<Boolean, Int> =
    if (version < 2) true to 2 else enabled to version

/** What the app remembers: the computers it is paired with, which of them it is talking to, and a few switches. */
class Store(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("link", Context.MODE_PRIVATE)

    init {
        // Version 2 makes protected clipboard sharing the normal paired-device
        // behaviour. A later explicit opt-out keeps this version and sticks.
        val version = prefs.getInt("clipboard_policy_version", 0)
        val migrated = clipboardPolicy(version, prefs.getBoolean("sync_clipboard", false))
        if (version != migrated.second) {
            prefs.edit().putBoolean("sync_clipboard", migrated.first).putInt("clipboard_policy_version", migrated.second).commit()
        }
    }

    /** Every computer this phone is paired with. One paired before there could be several is carried over. */
    val computers: List<Computer>
        get() = Computers.fromJson(prefs.getString("computers", null))
            ?: listOfNotNull(prefs.getString("computer", null)?.let { Computer.fromJson(it) })

    /**
     * The computer the app is talking to. Setting it keeps what is known of
     * that computer (a new one is added, and becomes the one talked to);
     * setting it to nothing forgets the one talked to and moves to another,
     * if there is one.
     */
    var computer: Computer?
        get() = Computers.current(computers, prefs.getString("current", null))
        // Written at once, not in the background: being paired or not must
        // never depend on whether the app lived long enough to save it.
        set(value) {
            val now = computer
            val (kept, current) = Computers.after(computers, now?.fingerprint, value)
            prefs.edit().putString("computers", Computers.toJson(kept)).remove("computer")
                .putString("current", current).commit()
        }

    /** Talk to another of the paired computers. */
    fun switchTo(fingerprint: String) {
        if (computers.any { it.fingerprint == fingerprint }) prefs.edit().putString("current", fingerprint).commit()
    }

    /** Ask for fingerprint or screen lock every time the app is opened. */
    var lockOnOpen: Boolean
        get() = prefs.getBoolean("lock_on_open", true)
        set(value) { prefs.edit().putBoolean("lock_on_open", value).commit() }

    /** Send this phone's notifications to the computer. */
    var relayNotifications: Boolean
        get() = prefs.getBoolean("relay_notifications", false)
        set(value) = prefs.edit().putBoolean("relay_notifications", value).apply()

    /** Show on this phone the computer's alerts (a full disk, a finished command). */
    var computerAlerts: Boolean
        get() = prefs.getBoolean("computer_alerts", false)
        set(value) { prefs.edit().putBoolean("computer_alerts", value).commit() }

    /** The Agent Office's alerts: failed or blocked work, approvals waiting, finished work (OfficeAlerts). */
    var officeAlerts: Boolean
        get() = prefs.getBoolean("office_alerts", true)
        set(value) { prefs.edit().putBoolean("office_alerts", value).commit() }

    /** The last Agent Office notification shown here (the office's own numbering). */
    var lastOfficeNotification: Long
        get() = prefs.getLong("last_office_notification", 0L)
        set(value) = prefs.edit().putLong("last_office_notification", value).apply()

    /** ...and the computer's own notifications. */
    var computerNotifications: Boolean
        get() = prefs.getBoolean("computer_notifications", false)
        set(value) { prefs.edit().putBoolean("computer_notifications", value).commit() }

    /** What is copied on one can be pasted on the other. */
    var syncClipboard: Boolean
        get() = prefs.getBoolean("sync_clipboard", false)
        set(value) { prefs.edit().putBoolean("sync_clipboard", value).commit() }

    /** The last clipboard text that came from, or went to, the computer: not to be sent again. */
    var clipboardSeen: String
        get() = prefs.getString("clipboard_seen", "") ?: ""
        set(value) = prefs.edit().putString("clipboard_seen", value.take(20_000)).apply()

    var clipboardSkipSeen: String
        get() = prefs.getString("clipboard_skip_seen", "") ?: ""
        set(value) = prefs.edit().putString("clipboard_skip_seen", value.take(500)).apply()

    /** App contents need authentication again after Android locks the device. */
    var needsUnlock: Boolean
        get() = prefs.getBoolean("needs_unlock", true)
        set(value) { prefs.edit().putBoolean("needs_unlock", value).commit() }

    fun continuity(fingerprint: String): String = prefs.getString("continuity_$fingerprint", "") ?: ""
    fun continuity(fingerprint: String, value: String) {
        prefs.edit().putString("continuity_$fingerprint", value.take(4096)).commit()
    }

    /** Route and small UI selections for restoring the same mobile workspace after process death. */
    fun shellState(fingerprint: String): String = prefs.getString("shell_state_$fingerprint", "") ?: ""
    fun shellState(fingerprint: String, value: String) {
        prefs.edit().putString("shell_state_$fingerprint", value.take(8192)).apply()
    }

    /** The computer may make this phone ring, to find it. */
    var findPhone: Boolean
        get() = prefs.getBoolean("find_phone", false)
        set(value) { prefs.edit().putBoolean("find_phone", value).commit() }

    /** This phone's fingerprint approves things on the computer: unlocking it, sudo. */
    var approvals: Boolean
        get() = prefs.getBoolean("approvals", false)
        set(value) { prefs.edit().putBoolean("approvals", value).commit() }

    /** Tell the computer this phone is on its network, so it can lock when the phone leaves. */
    var presence: Boolean
        get() = prefs.getBoolean("presence", false)
        set(value) { prefs.edit().putBoolean("presence", value).commit() }

    /** This phone's calls and text messages are shown on the computer, and it sends texts written there. */
    var phoneMessages: Boolean
        get() = prefs.getBoolean("phone_messages", false)
        set(value) { prefs.edit().putBoolean("phone_messages", value).commit() }

    /** New photos are copied to the computer when it is reached on its own network. */
    var copyPhotos: Boolean
        get() = prefs.getBoolean("copy_photos", false)
        set(value) { prefs.edit().putBoolean("copy_photos", value).commit() }

    /** When the newest photo already copied was taken (seconds). */
    var photosCopiedTo: Long
        get() = prefs.getLong("photos_copied_to", 0L)
        set(value) = prefs.edit().putLong("photos_copied_to", value).apply()

    /** Lock, play and pause as buttons on a notification - which a watch shows too. */
    var remoteNotification: Boolean
        get() = prefs.getBoolean("remote_notification", false)
        set(value) { prefs.edit().putBoolean("remote_notification", value).commit() }

    /** The computer may ask for this phone's screen, and what is done in its window there is done here. */
    var castFromComputer: Boolean
        get() = prefs.getBoolean("cast_from_computer", false)
        set(value) { prefs.edit().putBoolean("cast_from_computer", value).commit() }

    /** Keep this phone available as the computer's meeting microphone and speaker. */
    var phoneAudio: Boolean
        get() = prefs.getBoolean("phone_audio", false)
        set(value) { prefs.edit().putBoolean("phone_audio", value).commit() }

    /** Whether anything needs the phone to stay connected to the computer. */
    val listens: Boolean
        get() = computer != null || computerAlerts || computerNotifications || syncClipboard || findPhone || approvals || presence ||
            phoneMessages || copyPhotos || remoteNotification || castFromComputer || phoneAudio || officeAlerts

    /** The last thing the computer said that this phone has shown. */
    var lastEvent: Long
        get() = prefs.getLong("last_event", 0L)
        set(value) = prefs.edit().putLong("last_event", value).apply()

    /** The owner's relay, as JSON, or "" (Relay.fromJson). Its password is in it: it stays in the app's private storage. */
    var relay: String
        get() = prefs.getString("relay", "") ?: ""
        set(value) = prefs.edit().putString("relay", value).apply()

    /** The screen as video (less data) rather than a picture at a time. */
    var screenVideo: Boolean
        get() = prefs.getBoolean("screen_video", true)
        set(value) = prefs.edit().putBoolean("screen_video", value).apply()

    /** The computer's sound with the screen. */
    var screenSound: Boolean
        get() = prefs.getBoolean("screen_sound", true)
        set(value) = prefs.edit().putBoolean("screen_sound", value).apply()

    var screenQuality: String
        get() = prefs.getString("screen_quality", "ultra") ?: "ultra"
        set(value) = prefs.edit().putString("screen_quality", value).apply()

    /** This phone as a display: how large things are on it (larger, standard, more), which side of the computer's screen it is on, and whether it turns with the phone. */
    var displaySize: String
        get() = prefs.getString("display_size", "standard") ?: "standard"
        set(value) = prefs.edit().putString("display_size", value).apply()

    var displaySide: String
        get() = prefs.getString("display_side", "right") ?: "right"
        set(value) = prefs.edit().putString("display_side", value).apply()

    var displayTurns: Boolean
        get() = prefs.getBoolean("display_turns", true)
        set(value) = prefs.edit().putBoolean("display_turns", value).apply()

    /** Commands kept to be run with one tap (the Run screen). */
    var savedCommands: List<SavedCommand>
        get() = SavedCommand.listFromJson(prefs.getString("saved_commands", "[]") ?: "[]")
        set(value) = prefs.edit().putString("saved_commands", SavedCommand.listToJson(value)).apply()

    /** The owner's own page of buttons (the Controls screen). */
    var controls: List<Control>
        get() = Control.listFromJson(prefs.getString("controls", "[]") ?: "[]")
        set(value) = prefs.edit().putString("controls", Control.listToJson(value)).apply()

    /**
     * What a tag written by this app carries besides the button's name, so
     * that nothing else on the phone can press the owner's buttons by
     * knowing their names. Made once, kept.
     */
    val tagSecret: String
        get() = prefs.getString("tag_secret", null) ?: java.util.UUID.randomUUID().toString().replace("-", "").also {
            prefs.edit().putString("tag_secret", it).commit()
        }

    /** What is waiting to be sent to the computer when it can next be reached (Outbox). */
    var outbox: String
        get() = prefs.getString("outbox", "[]") ?: "[]"
        set(value) { prefs.edit().putString("outbox", value).commit() }

    var commandHistory: List<String>
        get() = prefs.getString("history", "")!!.split('\n').filter { it.isNotBlank() }
        set(value) = prefs.edit().putString("history", value.take(30).joinToString("\n")).apply()

    /**
     * How sharply laptop apps are drawn for this phone (phone_form.py on the
     * laptop): "auto" (twice the phone's size in dp), or 1, 2 or 3 times.
     * Sharper is more for the laptop to draw and send.
     */
    var phoneSharpness: String
        get() = prefs.getString("phone_sharpness", "auto") ?: "auto"
        set(value) = prefs.edit().putString("phone_sharpness", value).apply()

    /** The app in the colours of the phone's wallpaper (Material You, Android 12 and later). */
    var wallpaperColours: Boolean
        get() = prefs.getBoolean("wallpaper_colours", false)
        set(value) = prefs.edit().putBoolean("wallpaper_colours", value).commit().let { }
}
