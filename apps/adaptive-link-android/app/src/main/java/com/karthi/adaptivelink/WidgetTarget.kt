package com.karthi.adaptivelink

internal object WidgetTarget {
    const val EXTRA = "widget_computer"
    fun matches(expected: String?, current: String?): Boolean = expected != null && expected == current.orEmpty()
}
