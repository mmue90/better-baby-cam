package io.github.mmue90.betterbabycam.prototype.core.monitoring

import android.content.Context

internal enum class AlarmCategory(val label: String) {
    NOTIFICATION("Benachrichtigung"), ALARM("Alarm / Wecker");
    companion object {
        fun parse(value: String?) = entries.firstOrNull { it.name == value } ?: NOTIFICATION
    }
}
internal class AlarmSettings(context: Context) {
    private val preferences = context.applicationContext.getSharedPreferences("lab-alarm-v1",Context.MODE_PRIVATE)
    fun category() = AlarmCategory.parse(preferences.getString("category",null))
    fun save(category: AlarmCategory) {
        preferences.edit().putString("category",category.name).apply()
    }
}
