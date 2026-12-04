package com.karthi.adaptivelink

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.os.Build
import android.os.PowerManager
import android.util.Log
import kotlinx.coroutines.CompletableDeferred
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.util.Timer
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.schedule
import kotlin.concurrent.thread

/** What the computer says about its Phone Microphone / Phone Speaker; pure, so it is unit-tested. */
internal object PhoneAudioControl {
    /** true/false for a `{"use": …}` message, null for anything else. */
    fun use(text: String): Boolean? = runCatching { JSONObject(text) }.getOrNull()
        ?.takeIf { it.has("use") }?.optBoolean("use")
    /** A computer from before these messages never sends one: then the devices start as they used to. */
    const val LEGACY_START_MS = 5_000L
}

/**
 * A background, full-duplex meeting headset carried by the Adaptive Link.
 *
 * The connection stays open while the switch is on, so the computer always lists Phone Microphone
 * and Phone Speaker. The microphone, the speaker, the call audio mode and the wake lock are taken
 * only while an app on the computer uses them, and given back when it stops.
 */
internal class PhoneAudioSession(context: Context, private val client: LinkClient) {
    private val app = context.applicationContext
    private val manager = app.getSystemService(AudioManager::class.java)
    private val power = app.getSystemService(PowerManager::class.java)
    private val ended = CompletableDeferred<Unit>()
    private val opened = AtomicBoolean(false)
    private val finished = AtomicBoolean(false)
    private val told = AtomicBoolean(false)
    private val lock = Any()
    @Volatile private var socket: WebSocket? = null
    @Volatile private var devices: Devices? = null
    private var legacy: Timer? = null
    // The route this session changed, so only that is put back: never another app's call.
    private var routed = false
    private var previousMode = AudioManager.MODE_NORMAL
    private var previousSpeaker = false

    private class Devices(val recorder: AudioRecord, val player: AudioTrack, val echo: AcousticEchoCanceler?,
                          val wake: PowerManager.WakeLock) {
        @Volatile var active = true
    }

    suspend fun run(): Boolean {
        socket = client.socket("/v1/phone/audio", object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                opened.set(true)
                legacy = Timer("link-phone-audio-legacy", true).apply {
                    schedule(PhoneAudioControl.LEGACY_START_MS) { if (!told.get()) use(webSocket, true) }
                }
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val wanted = PhoneAudioControl.use(text) ?: return
                told.set(true)
                use(webSocket, wanted)
            }

            override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                val player = devices?.player ?: return
                val pcm = bytes.toByteArray()
                runCatching { player.write(pcm, 0, pcm.size, AudioTrack.WRITE_NON_BLOCKING) }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = finish()
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = finish()
        })
        try {
            ended.await()
        } finally {
            close()
        }
        return opened.get()
    }

    private fun use(webSocket: WebSocket, wanted: Boolean) {
        if (finished.get()) return
        if (wanted) { if (!startDevices(webSocket)) webSocket.close(1011, "Phone audio is unavailable") }
        else stopDevices()
    }

    @SuppressLint("MissingPermission") // The switch that starts the service asks first.
    private fun startDevices(webSocket: WebSocket): Boolean = synchronized(lock) {
        if (devices != null) return true
        val recordSize = maxOf(AudioRecord.getMinBufferSize(MIC_RATE, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT), 4096)
        val playSize = maxOf(AudioTrack.getMinBufferSize(SPEAKER_RATE, AudioFormat.CHANNEL_OUT_STEREO,
            AudioFormat.ENCODING_PCM_16BIT), SPEAKER_RATE / 5 * 4)
        val input = runCatching {
            AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, MIC_RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, recordSize)
        }.getOrNull()
        val output = runCatching {
            AudioTrack.Builder()
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(SPEAKER_RATE).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
                .setBufferSizeInBytes(playSize).setTransferMode(AudioTrack.MODE_STREAM).build()
        }.getOrNull()
        if (input?.state != AudioRecord.STATE_INITIALIZED || output?.state != AudioTrack.STATE_INITIALIZED) {
            input?.release()
            output?.release()
            return false
        }
        route()
        val echo = if (AcousticEchoCanceler.isAvailable())
            runCatching { AcousticEchoCanceler.create(input.audioSessionId)?.apply { enabled = true } }.getOrNull()
        else null
        if (runCatching { output.play(); input.startRecording() }.isFailure) {
            echo?.release()
            runCatching { output.stop() }
            output.release()
            input.release()
            restoreRoute()
            return false
        }
        val wake = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "AdaptiveLink:PhoneAudio")
            .apply { setReferenceCounted(false); acquire() }
        val started = Devices(input, output, echo, wake)
        devices = started
        warnIfSilenced(input)
        thread(name = "link-phone-audio", isDaemon = true) {
            val chunk = ByteArray(MIC_RATE / 25 * 2)
            try {
                while (started.active) {
                    val read = input.read(chunk, 0, chunk.size)
                    if (read < 0) break
                    if (read > 0 && webSocket.queueSize() < MIC_RATE * 2)
                        webSocket.send(chunk.toByteString(0, read - read % 2))
                }
            } finally {
                // This thread owns its own recorder and echo canceller: a later start has its own.
                runCatching { input.stop() }
                started.echo?.release()
                input.release()
            }
        }
        true
    }

    private fun stopDevices() = synchronized(lock) {
        val current = devices ?: return
        devices = null
        current.active = false
        runCatching { current.recorder.stop() } // ends the reading thread's read; it releases the recorder
        runCatching { current.player.stop() }
        current.player.release()
        if (current.wake.isHeld) current.wake.release()
        restoreRoute()
    }

    /** Android silences a microphone that a service opened without its app having been in front since boot. */
    private fun warnIfSilenced(input: AudioRecord) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return
        val silenced = manager.activeRecordingConfigurations.any {
            it.clientAudioSessionId == input.audioSessionId && it.isClientSilenced
        }
        if (silenced) Log.w("AdaptiveLink", "Phone microphone is silenced by Android: open Adaptive Link once to allow it")
    }

    private fun route() {
        if (routed) return
        previousMode = manager.mode
        @Suppress("DEPRECATION")
        previousSpeaker = manager.isSpeakerphoneOn
        manager.mode = AudioManager.MODE_IN_COMMUNICATION
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            manager.availableCommunicationDevices.firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
                ?.let { manager.setCommunicationDevice(it) }
        } else {
            @Suppress("DEPRECATION")
            manager.isSpeakerphoneOn = true
        }
        routed = true
    }

    private fun restoreRoute() {
        if (!routed) return
        routed = false
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) manager.clearCommunicationDevice()
        else {
            @Suppress("DEPRECATION")
            manager.isSpeakerphoneOn = previousSpeaker
        }
        // A phone call that began meanwhile owns the mode now: leave it alone.
        if (manager.mode == AudioManager.MODE_IN_COMMUNICATION) manager.mode = previousMode
    }

    private fun finish() {
        if (finished.compareAndSet(false, true)) ended.complete(Unit)
    }

    fun close() {
        finished.set(true)
        legacy?.cancel()
        legacy = null
        stopDevices()
        socket?.cancel()
        socket = null
    }

    private companion object {
        const val MIC_RATE = 16000
        const val SPEAKER_RATE = 48000
    }
}
