package com.threadsdocumentarynews.app

import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.nio.charset.StandardCharsets

/**
 * Direct connector for the official X API v2 Trends-by-WOEID endpoint.
 *
 * The caller must supply a valid OAuth access token at runtime. Never hard-code
 * tokens or client secrets in the APK, source tree, or build configuration.
 * This class performs one read only; scheduling, OAuth, and publishing are separate.
 */
data class XOfficialTrend(
    val name: String,
    val postCount: Long?,
    val rank: Int
)

object XOfficialTrendsClient {
    private const val BASE_URL = "https://api.x.com/2/trends/by/woeid/"
    private const val EGYPT_WOEID = 23424802
    private const val MAX_RESPONSE_BYTES = 512_000

    @JvmStatic
    @Throws(Exception::class)
    fun loadEgyptTrends(accessToken: String, maxTrends: Int = 20): List<XOfficialTrend> {
        require(accessToken.isNotBlank()) { "مطلوب رمز وصول رسمي من X." }
        require(maxTrends in 1..50) { "عدد الترندات يجب أن يكون بين 1 و50." }

        val address = BASE_URL + EGYPT_WOEID + "?max_trends=" + maxTrends +
            "&trend.fields=trend_name,tweet_count"
        var connection: HttpURLConnection? = null
        try {
            connection = (URL(address).openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 15_000
                readTimeout = 20_000
                instanceFollowRedirects = false
                setRequestProperty("Accept", "application/json")
                setRequestProperty("Authorization", "Bearer $accessToken")
                setRequestProperty("User-Agent", "WorldNews-Android")
            }

            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.use { readBounded(it) }.orEmpty()
            if (status !in 200..299) {
                val message = runCatching {
                    JSONObject(body).optString("detail",
                        JSONObject(body).optString("message", ""))
                }.getOrDefault("").replace(Regex("[\\r\\n\\t]+"), " ").take(160)
                throw IllegalStateException(
                    "X API أعاد HTTP $status" +
                        if (message.isBlank()) ". راجع صلاحية الوصول والرصيد وحدود الطلبات." else ": $message"
                )
            }
            return parseTrendsJson(body)
        } finally {
            connection?.disconnect()
        }
    }

    /** Kept public for deterministic parser tests without making a live API call. */
    @JvmStatic
    fun parseTrendsJson(json: String): List<XOfficialTrend> {
        val data = JSONObject(json).optJSONArray("data") ?: return emptyList()
        val trends = ArrayList<XOfficialTrend>()
        for (index in 0 until data.length()) {
            val item = data.optJSONObject(index) ?: continue
            val name = item.optString("trend_name", "").trim().take(120)
            if (name.isBlank()) continue
            val countValue = item.opt("tweet_count")
            val count = (countValue as? Number)?.toLong()
            trends += XOfficialTrend(name, count, trends.size + 1)
        }
        return trends
    }

    private fun readBounded(input: InputStream): String {
        val output = ByteArrayOutputStream()
        val buffer = ByteArray(8_192)
        var total = 0
        while (true) {
            val count = input.read(buffer)
            if (count < 0) break
            total += count
            require(total <= MAX_RESPONSE_BYTES) { "استجابة X API تجاوزت الحد المسموح." }
            output.write(buffer, 0, count)
        }
        return output.toString(StandardCharsets.UTF_8.name())
    }
}
