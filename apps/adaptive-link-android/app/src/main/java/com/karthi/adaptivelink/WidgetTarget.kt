package com.karthi.adaptivelink

internal object WidgetTarget {
    const val EXTRA = "widget_computer"
    fun matches(expected: String?, current: String?): Boolean = expected != null && expected == current.orEmpty()
    fun refresh(what: String?): Boolean = what == null || what == "look" || what == "reconnect"
    fun mayDeliver(what: String?, deliveries: Int): Boolean = refresh(what) || deliveries <= 1
}
