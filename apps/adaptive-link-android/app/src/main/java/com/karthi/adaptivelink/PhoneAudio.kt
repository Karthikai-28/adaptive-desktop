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
import kotlinx.coroutines.CompletableDeferred
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/** A background, full-duplex meeting headset carried by the Adaptive Link. */
internal class PhoneAudioSession(context: Context, private val client: LinkClient) {
    private val app = context.applicationContext
    private val manager = app.getSystemService(AudioManager::class.java)
    private val power = app.getSystemService(PowerManager::class.java)
    private val ended = CompletableDeferred<Unit>()
    private val opened = AtomicBoolean(false)
    private val finished = AtomicBoolean(false)
    @Volatile private var active = false
    @Volatile private var socket: WebSocket? = null
    private var recorder: AudioRecord? = null
    private var player: AudioTrack? = null
    private var echoCanceler: AcousticEchoCanceler? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var previousMode = AudioManager.MODE_NORMAL
    private var previousSpeaker = false

    suspend fun run(): Boolean {
        socket = client.socket("/v1/phone/audio", object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                opened.set(true)
                if (!startDevices(webSocket)) webSocket.close(1011, "Phone audio is unavailable")
            }

            override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                val pcm = bytes.toByteArray()
                player?.write(pcm, 0, pcm.size, AudioTrack.WRITE_NON_BLOCKING)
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

    @SuppressLint("MissingPermission") // The switch that starts the service asks first.
    private fun startDevices(webSocket: WebSocket): Boolean {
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
            finish()
            return false
        }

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
        recorder = input
        player = output
        echoCanceler = if (AcousticEchoCanceler.isAvailable())
            AcousticEchoCanceler.create(input.audioSessionId)?.apply { enabled = true }
        else null
        active = true
        if (runCatching { output.play(); input.startRecording() }.isFailure) {
            active = false
            echoCanceler?.release()
            echoCanceler = null
            runCatching { output.stop() }
            output.release()
            input.release()
            recorder = null
            player = null
            restoreRoute()
            finish()
            return false
        }
        wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,
            "AdaptiveLink:PhoneAudio").apply { setReferenceCounted(false); acquire() }
        thread(name = "link-phone-audio", isDaemon = true) {
            val chunk = ByteArray(MIC_RATE / 25 * 2)
            try {
                while (active) {
                    val read = input.read(chunk, 0, chunk.size)
                    if (read > 0 && webSocket.queueSize() < MIC_RATE * 2)
                        webSocket.send(chunk.toByteString(0, read - read % 2))
                }
            } finally {
                runCatching { input.stop() }
                echoCanceler?.release()
                echoCanceler = null
                input.release()
                if (recorder === input) recorder = null
            }
        }
        return true
    }

    private fun finish() {
        if (finished.compareAndSet(false, true)) ended.complete(Unit)
    }

    fun close() {
        active = false
        runCatching { recorder?.stop() }
        recorder = null
        player?.let { runCatching { it.stop() }; it.release() }
        player = null
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
        restoreRoute()
        socket?.cancel()
        socket = null
    }

    private fun restoreRoute() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) manager.clearCommunicationDevice()
        else {
            @Suppress("DEPRECATION")
            manager.isSpeakerphoneOn = previousSpeaker
        }
        manager.mode = previousMode
    }

    private companion object {
        const val MIC_RATE = 16000
        const val SPEAKER_RATE = 48000
    }
}
