package com.threadsdocumentarynews.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar
import java.util.concurrent.TimeUnit

/** Opt-in background X trend polling. Uses the encrypted on-device key and a conservative free-tier budget. */
class XTrendMonitorWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val context = applicationContext
        val key = try { ApiDirectCredentialStore.read(context) } catch (_: Exception) { null }
            ?: return Result.failure()
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val month = Calendar.getInstance().let { "${it.get(Calendar.YEAR)}-${it.get(Calendar.MONTH) + 1}" }
        val storedMonth = prefs.getString("month", "") ?: ""
        val used = if (storedMonth == month) prefs.getInt("requests", 0) else 0
        // Leave room under the provider's published 50-request monthly free allowance.
        if (used >= 30) return Result.success()
        return try {
            val trends = ApiDirectXClient.loadEgyptTrends(key)
            val previous = prefs.getStringSet("known_names", emptySet()) ?: emptySet()
            val current = trends.map { it.name }.toSet()
            val fresh = current - previous
            val snapshot = JSONArray()
            trends.forEach { item ->
                snapshot.put(JSONObject().put("name", item.name).put("detail", item.detail).put("url", item.sourceUrl))
            }
            prefs.edit()
                .putString("month", month)
                .putInt("requests", used + 1)
                .putStringSet("known_names", current.toMutableSet())
                .putString("last_snapshot", snapshot.toString())
                .putLong("last_checked_at", System.currentTimeMillis())
                .apply()
            if (fresh.isNotEmpty()) notifyNewTrends(fresh.take(5))
            Result.success()
        } catch (_: Exception) {
            Result.retry()
        }
    }

    private fun notifyNewTrends(names: List<String>) {
        val manager = applicationContext.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) {
            manager.createNotificationChannel(NotificationChannel(CHANNEL_ID, "رصد ترندات X", NotificationManager.IMPORTANCE_DEFAULT))
        }
        val intent = Intent(applicationContext, RadarActivity::class.java)
        val pending = PendingIntent.getActivity(applicationContext, 4301, intent,
            PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 23) PendingIntent.FLAG_IMMUTABLE else 0)
        val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(applicationContext, CHANNEL_ID)
            else Notification.Builder(applicationContext)
        val notification = builder.setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("World News — ترندات جديدة على X")
            .setContentText(names.joinToString(" • ").take(180))
            .setStyle(Notification.BigTextStyle().bigText(names.joinToString("\n")))
            .setContentIntent(pending)
            .setAutoCancel(true)
            .build()
        if (manager.areNotificationsEnabled()) runCatching { manager.notify(4301, notification) }
    }

    companion object {
        private const val PREFS = "world_news_x_monitor"
        private const val CHANNEL_ID = "x-trend-monitor"
    }
}

object XTrendMonitorScheduler {
    private const val UNIQUE_WORK = "world-news-x-trend-monitor"
    private const val PREFS = "world_news_x_monitor"

    @JvmStatic
    fun isEnabled(context: Context): Boolean =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("enabled", false)

    @JvmStatic
    fun start(context: Context) {
        val constraints = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
        val request = PeriodicWorkRequestBuilder<XTrendMonitorWorker>(24, TimeUnit.HOURS)
            .setConstraints(constraints)
            .setBackoffCriteria(androidx.work.BackoffPolicy.EXPONENTIAL, 30, TimeUnit.MINUTES)
            .build()
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(
            UNIQUE_WORK, ExistingPeriodicWorkPolicy.UPDATE, request
        )
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putBoolean("enabled", true).apply()
    }

    @JvmStatic
    fun stop(context: Context) {
        WorkManager.getInstance(context).cancelUniqueWork(UNIQUE_WORK)
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putBoolean("enabled", false).apply()
    }
}
