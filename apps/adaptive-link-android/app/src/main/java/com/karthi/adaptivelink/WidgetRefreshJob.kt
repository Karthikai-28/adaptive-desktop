package com.karthi.adaptivelink

import android.app.job.*
import android.appwidget.AppWidgetManager
import android.content.*
import android.os.PersistableBundle
import android.widget.Toast
import kotlinx.coroutines.*

/** Network work belongs to a scheduled job, never a short-lived widget broadcast. */
class WidgetRefreshJob : JobService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val tasks = java.util.concurrent.ConcurrentHashMap<Int, Job>()
    override fun onStartJob(params: JobParameters): Boolean {
        val kind = params.extras.getString("kind")
        val widget = provider(kind)
        if (widget == null && kind != "QuickActions") return false
        tasks[params.jobId] = scope.launch {
            try {
                while (isActive) {
                    val work = params.dequeueWork() ?: break
                    fun complete() {
                        work.intent.getStringExtra("refresh_key")?.let { queued.remove(it) }
                        params.completeWork(work)
                    }
                    val target = work.intent.getStringExtra(WidgetTarget.EXTRA)
                    if (!WidgetTarget.mayDeliver(work.intent.getStringExtra(LinkWidgetBase.WHAT), work.deliveryCount)) { complete(); continue }
                    fun current() = WidgetTarget.matches(target, Store(this@WidgetRefreshJob).computer?.fingerprint)
                    if (!current()) { complete(); continue }
                    if (kind == "QuickActions") {
                        val action = work.intent.getStringExtra(LinkWidgetBase.WHAT)
                        if (action in QuickActions.NAMES) {
                            val message = try { QuickActions.run(this@WidgetRefreshJob, action!!, target) }
                                catch (cancelled: CancellationException) { throw cancelled }
                                catch (_: Exception) { "Could not send action" }
                            withContext(Dispatchers.Main) { Toast.makeText(this@WidgetRefreshJob, message, Toast.LENGTH_SHORT).show() }
                        }
                        complete()
                        continue
                    }
                    widget!!
                    val manager = AppWidgetManager.getInstance(this@WidgetRefreshJob)
                    val ids = manager.getAppWidgetIds(ComponentName(this@WidgetRefreshJob, widget.javaClass))
                    if (ids.isNotEmpty()) {
                        // First draw cached/offline state. Network failure must not leave an empty widget.
                        val cached = widget.draw(this@WidgetRefreshJob, null)
                        for (id in ids) manager.updateAppWidget(id, widget.fit(android.widget.RemoteViews(cached), manager.getAppWidgetOptions(id)))
                        try {
                            if (widget is AppsWidget || widget is ContinueWidget) { complete(); continue }
                            withTimeout(45_000) {
                                val client = Link.client(this@WidgetRefreshJob)
                                val what = work.intent.getStringExtra(LinkWidgetBase.WHAT)
                                if (what == "reconnect") client?.networkChanged()
                                val reached = client != null && client.connect() != null
                                if (!current()) return@withTimeout
                                val said = if (reached && client != null && what != null && what !in listOf("look", "reconnect")) widget.tapped(this@WidgetRefreshJob, client, what)
                                    else if (what != null && what !in listOf("look", "reconnect")) "Computer unavailable. Action was not sent." else null
                                if (!current()) return@withTimeout
                                val views = widget.draw(this@WidgetRefreshJob, client?.takeIf { reached })
                                if (current()) for (id in ids) manager.updateAppWidget(id, widget.fit(android.widget.RemoteViews(views), manager.getAppWidgetOptions(id)))
                                if (said != null) withContext(Dispatchers.Main) { Toast.makeText(this@WidgetRefreshJob, said, Toast.LENGTH_SHORT).show() }
                            }
                        } catch (_: TimeoutCancellationException) {
                            // Keep the already-rendered saved state. Never repeat an uncertain action.
                        } catch (cancelled: CancellationException) { throw cancelled
                        } catch (_: Exception) { /* Keep the cached view, then accept the next manual refresh. */ }
                    }
                    complete()
                }
            } finally {
                queued.removeAll { it.startsWith("$kind:") }
                tasks.remove(params.jobId)
                if (currentCoroutineContext().isActive) jobFinished(params, false)
            }
        }
        return true
    }
    override fun onStopJob(params: JobParameters): Boolean { tasks.remove(params.jobId)?.cancel(); return false }
    override fun onDestroy() { scope.cancel(); super.onDestroy() }
    companion object {
        private val queued = java.util.concurrent.ConcurrentHashMap.newKeySet<String>()
        fun cancelLegacyUsage(context: Context) { context.getSystemService(JobScheduler::class.java).cancel(478231) }
        private val kinds = listOf("StatusWidget", "MediaWidget", "ControlsWidget", "UsageWidget", "AppsWidget", "QuickActions", "FocusWidget", "SessionsWidget", "HealthWidget", "ContinueWidget")
        private fun provider(kind: String?): LinkWidgetBase? = when (kind) {
            "StatusWidget" -> StatusWidget(); "MediaWidget" -> MediaWidget()
            "ControlsWidget" -> ControlsWidget(); "UsageWidget" -> UsageWidget(); "AppsWidget" -> AppsWidget()
            "FocusWidget" -> FocusWidget(); "SessionsWidget" -> SessionsWidget(); "HealthWidget" -> HealthWidget(); "ContinueWidget" -> ContinueWidget(); else -> null
        }
        fun schedule(context: Context, kind: String, what: String?) {
            val index = kinds.indexOf(kind)
            if (index < 0) return
            cancelLegacyUsage(context)
            val target = Store(context).computer?.fingerprint.orEmpty()
            val key = if (WidgetTarget.refresh(what)) "$kind:$target:${if (what == "reconnect") "reconnect" else "look"}" else null
            if (key != null && !queued.add(key)) return
            val info = JobInfo.Builder(478240 + index, ComponentName(context, WidgetRefreshJob::class.java))
                .setExtras(PersistableBundle().apply { putString("kind", kind) }).setOverrideDeadline(0).build()
            val result = context.getSystemService(JobScheduler::class.java).enqueue(info,
                JobWorkItem(Intent().putExtra(LinkWidgetBase.WHAT, what)
                    .putExtra(WidgetTarget.EXTRA, target).putExtra("refresh_key", key)))
            if (result != JobScheduler.RESULT_SUCCESS && key != null) queued.remove(key)
        }
    }
}
