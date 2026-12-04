package com.karthi.adaptivelink

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

/** One place in the bottom bar: a shell route, and for a native page the page itself. */
internal data class ShellTab(val id: String, val label: String, val route: String, val page: Page? = null, val icon: ImageVector = Icons.Default.Apps)

/** The bottom bar is the one way to every place, so Home, the drawer and pins never repeat it. */
internal object ShellTabs {
    val all = listOf(
        ShellTab("native:home", "Home", "home", icon = Icons.Default.Home),
        ShellTab("native:drawer", "Apps", "drawer", icon = Icons.Default.Apps),
        ShellTab("native:recents", "Running", "recents", icon = Icons.Default.ViewCarousel),
        ShellTab("native:desk", "Desk", "native", Page.Desk, Icons.Default.DashboardCustomize),
        ShellTab("native:office", "Office", "native", Page.Office, Icons.Default.Groups),
        ShellTab("native:files", "Files", "native", Page.Files, Icons.Default.Folder),
        ShellTab("native:control", "Control", "control", icon = Icons.Default.Tune),
        ShellTab("native:connections", "Laptop", "connections", icon = Icons.Default.Laptop),
    )
    /** Entries the bar covers; the island is a setting in Control, not a place of its own. */
    val ids = all.map { it.id }.toSet() + "native:island"
    /** Control Center's own pages count as Control. */
    private val controlPages = setOf(Page.Island, Page.Network, Page.Bluetooth, Page.DisplaySound, Page.More,
        Page.Devices, Page.Desktop, Page.Tasks, Page.Services)

    fun selected(location: String, page: Page?): String? = when (location) {
        "home" -> "native:home"
        "drawer" -> "native:drawer"
        "recents" -> "native:recents"
        "control" -> "native:control"
        "connections" -> "native:connections"
        "native" -> when (page) {
            Page.Desk -> "native:desk"
            Page.Office -> "native:office"
            Page.Files -> "native:files"
            in controlPages -> "native:control"
            else -> null
        }
        else -> null
    }
    /** Every tab gets this much room before the bar scrolls instead of squeezing labels. */
    const val MIN_TAB = 50
}

@Composable
internal fun ShellTabBar(tabs: List<ShellTab>, selected: String?, onSelect: (ShellTab) -> Unit) {
    BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 6.dp)) {
        val fits = maxWidth.value >= tabs.size * ShellTabs.MIN_TAB + 8
        Surface(shape = RoundedCornerShape(26.dp), color = MaterialTheme.colorScheme.surfaceContainer,
            border = BorderStroke(0.5.dp, MaterialTheme.colorScheme.outlineVariant), modifier = Modifier.fillMaxWidth()) {
            Row(Modifier.padding(4.dp).then(if (fits) Modifier else Modifier.horizontalScroll(rememberScrollState())),
                verticalAlignment = Alignment.CenterVertically) {
                tabs.forEach { tab ->
                    val on = tab.id == selected
                    Column(
                        (if (fits) Modifier.weight(1f) else Modifier.width(ShellTabs.MIN_TAB.dp + 8.dp))
                            .clip(RoundedCornerShape(20.dp))
                            .background(if (on) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainer)
                            .clickable(role = Role.Tab) { onSelect(tab) }
                            .semantics { contentDescription = tab.label; this.selected = on }
                            .padding(vertical = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Icon(tab.icon, null, Modifier.size(21.dp),
                            tint = if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
                        Text(tab.label, style = MaterialTheme.typography.labelSmall, maxLines = 1, overflow = TextOverflow.Clip,
                            fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium,
                            color = if (on) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
    }
}
