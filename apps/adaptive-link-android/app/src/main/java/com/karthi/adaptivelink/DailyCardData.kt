package com.karthi.adaptivelink

import android.content.Context
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject

internal class DailyCardStore(context: Context, fingerprint: String) {
    private val prefs = context.getSharedPreferences("daily-cards-$fingerprint", Context.MODE_PRIVATE)
    fun order(): List<String> = DailyCardRules.order(prefs.getString("order", null)?.let {
        runCatching { JSONArray(it).strings() }.getOrNull()
    })
    fun order(value: List<String>) { prefs.edit().putString("order", JSONArray(DailyCardRules.order(value)).toString()).apply() }
    fun read(endpoint: String): CardReading {
        val value = prefs.getString(endpoint, null)?.let { runCatching { JSONObject(it) }.getOrNull() }
        val data = value?.optJSONObject("data")?.takeIf { DailyCardText.valid(endpoint, it) }
        return CardReading(data, if (data == null) 0 else value.optLong("at"))
    }
    fun clear(endpoint: String) { prefs.edit().remove(endpoint).apply() }
    fun save(endpoint: String, value: JSONObject): CardReading {
        if (!DailyCardText.valid(endpoint, value)) return read(endpoint)
        val at = System.currentTimeMillis()
        prefs.edit().putString(endpoint, JSONObject().put("data", value).put("at", at).toString()).apply()
        return CardReading(value, at, true)
    }
}

/** Serialize refreshes per computer/endpoint and share concurrent requests, never actions. */
internal object DailyCardData {
    private class Gate {
        val lock = Mutex()
        @Volatile var version = 0L
        var result = CardReading()
    }
    private val gates = java.util.concurrent.ConcurrentHashMap<String, Gate>()
    suspend fun read(context: Context, client: LinkClient?, fingerprint: String, endpoint: String): CardReading {
        if (client == null || client.computer.fingerprint != fingerprint) return DailyCardStore(context, fingerprint).read(endpoint)
        return fetch(context, fingerprint, endpoint) { client.get(endpoint) }
    }
    internal suspend fun fetch(context: Context, fingerprint: String, endpoint: String, request: suspend () -> JSONObject?): CardReading {
        val gate = gates.getOrPut("$fingerprint:$endpoint") { Gate() }
        val observed = gate.version
        return gate.lock.withLock {
            val store = DailyCardStore(context, fingerprint)
            if (Store(context).computer?.fingerprint != fingerprint) return@withLock CardReading()
            if (gate.version != observed) return@withLock gate.result
            val reply = try { withTimeoutOrNull(12_000) { request() } }
                catch (cancelled: CancellationException) { throw cancelled }
                catch (_: Exception) { null }
            if (Store(context).computer?.fingerprint != fingerprint) return@withLock CardReading()
            val result = if (DailyCardText.valid(endpoint, reply)) store.save(endpoint, reply!!)
                else if (reply?.has("error") == true) { store.clear(endpoint); CardReading(error = reply.optString("error")) }
                else store.read(endpoint)
            gate.result = result
            gate.version++
            result
        }
    }
}
