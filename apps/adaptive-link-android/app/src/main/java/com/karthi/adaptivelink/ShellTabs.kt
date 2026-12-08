package com.karthi.adaptivelink

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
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
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** One place in the bottom bar: a shell route, and for a native page the page itself. The hero is drawn raised. */
internal data class ShellTab(val id: String, val label: String, val route: String, val page: Page? = null,
                             val icon: ImageVector = Icons.Default.Apps, val hero: Boolean = false)

/** The bottom bar is the one way to every place, so Home, the drawer and pins never repeat it. */
internal object ShellTabs {
    val all = listOf(
        ShellTab("native:home", "Home", "home", icon = Icons.Default.Home),
        ShellTab("native:drawer", "Apps", "drawer", icon = Icons.Default.Apps),
        ShellTab("native:recents", "Running", "recents", icon = Icons.Default.ViewCarousel),
        // In the middle and raised: the laptop's screen and every tool for it.
        ShellTab("native:connections", "Laptop tools", "connections", icon = Icons.Default.Laptop, hero = true),
        ShellTab("native:desk", "Desk", "native", Page.Desk, Icons.Default.DashboardCustomize),
        ShellTab("native:office", "Office", "native", Page.Office, Icons.Default.Groups),
        ShellTab("native:files", "Files", "native", Page.Files, Icons.Default.Folder),
        ShellTab("native:control", "Control", "control", icon = Icons.Default.Tune),
    )
    /** Entries the bar covers; the island is a setting in Control, not a place of its own. */
    val ids = all.map { it.id }.toSet() + "native:island"
    /** Control Center's own pages count as Control. */
    private val controlPages = setOf(Page.Island, Page.Network, Page.Bluetooth, Page.DisplaySound, Page.More,
        Page.Devices, Page.Desktop, Page.Tasks, Page.Services)
    /** Laptop tools' own pages light Laptop tools. */
    private val toolPages = setOf(Page.Screen, Page.FullControl)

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
            in toolPages -> "native:connections"
            else -> null
        }
        else -> null
    }
    /** The least room a tab gets, icon only; below it the bar scrolls rather than squeeze. */
    const val MIN_TAB = 40
    /** With this much room for every tab, each shows its label; with less only the chosen one does. */
    const val LABELLED_TAB = 64
    /** The bar's own inset either side, in dp. */
    private const val INSET = 8
    fun fits(widthDp: Float, count: Int) = widthDp >= count * MIN_TAB + INSET
    fun labelled(widthDp: Float, count: Int) = widthDp >= count * LABELLED_TAB + INSET
}

/**
 * The bottom bar, built like a feed app's: icons only on a phone so every
 * place fits, the chosen one's name popping in under it, a pill that slides
 * to it on a spring, a small tick under the thumb, and the hero raised.
 */
@Composable
internal fun ShellTabBar(tabs: List<ShellTab>, selected: String?, onSelect: (ShellTab) -> Unit) {
    val haptics = LocalHapticFeedback.current
    BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 6.dp)) {
        val fits = ShellTabs.fits(maxWidth.value, tabs.size)
        val labelled = ShellTabs.labelled(maxWidth.value, tabs.size)
        val tabWidth = if (fits) (maxWidth - 8.dp) / tabs.size else (ShellTabs.MIN_TAB + 8).dp
        val index = tabs.indexOfFirst { it.id == selected }
        val scroll = rememberScrollState()
        val density = LocalDensity.current
        // Scrolling only where even icons cannot fit: the chosen tab is brought into view.
        LaunchedEffect(index, fits) {
            if (!fits && index >= 0) scroll.animateScrollTo(with(density) { (tabWidth * index).roundToPx() } - scroll.viewportSize / 3)
        }
        val slide by animateDpAsState(tabWidth * index.coerceAtLeast(0), spring(.72f, Spring.StiffnessMediumLow), label = "tab-pill")
        val shown by animateFloatAsState(if (index >= 0) 1f else 0f, tween(180), label = "tab-pill-alpha")
        Surface(shape = RoundedCornerShape(28.dp), color = MaterialTheme.colorScheme.surfaceContainer,
            border = BorderStroke(0.5.dp, MaterialTheme.colorScheme.outlineVariant), modifier = Modifier.fillMaxWidth()) {
            Box(Modifier.padding(4.dp).then(if (fits) Modifier.fillMaxWidth() else Modifier.horizontalScroll(scroll)).height(52.dp)) {
                Box(Modifier.offset(x = slide).width(tabWidth).fillMaxHeight().graphicsLayer { alpha = shown }
                    .clip(RoundedCornerShape(22.dp)).background(MaterialTheme.colorScheme.primaryContainer))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    tabs.forEach { tab ->
                        TabCell(tab, tab.id == selected, labelled, Modifier.width(tabWidth).fillMaxHeight()) {
                            haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            onSelect(tab)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun TabCell(tab: ShellTab, on: Boolean, labelled: Boolean, modifier: Modifier, onClick: () -> Unit) {
    // Chosen, the icon pops: squashed a little, then a loose spring back.
    val pop = remember { Animatable(1f) }
    LaunchedEffect(on) {
        if (on) { pop.snapTo(.78f); pop.animateTo(1f, spring(.32f, 520f)) }
    }
    Column(
        // Not clipped: the chosen tab's name may be wider than the tab, and is drawn over its empty neighbours.
        modifier.clickable(onClick = onClick)
            .clearAndSetSemantics { contentDescription = tab.label; role = Role.Tab; this.selected = on },
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
    ) {
        val tint = if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant
        if (tab.hero) Box(
            Modifier.size(30.dp).graphicsLayer { scaleX = pop.value; scaleY = pop.value }
                .clip(RoundedCornerShape(10.dp)).background(Brush.linearGradient(Reel.story)),
            contentAlignment = Alignment.Center,
        ) { Icon(tab.icon, null, Modifier.size(18.dp), tint = Color.White) }
        else Icon(tab.icon, null, Modifier.size(22.dp).graphicsLayer { scaleX = pop.value; scaleY = pop.value }, tint = tint)
        // A slot as tall as a label always, so choosing never moves the icons.
        Box(Modifier.height(14.dp), contentAlignment = Alignment.Center) {
            val label: @Composable () -> Unit = {
                Text(tab.label, Modifier.wrapContentWidth(unbounded = true), style = MaterialTheme.typography.labelSmall,
                    fontSize = 10.sp, maxLines = 1, softWrap = false, overflow = TextOverflow.Visible,
                    fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium,
                    color = if (on) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (labelled) label() else PopIn(on, label)
        }
    }
}

/** The chosen tab's name, rising into its slot as it fades in. */
@Composable
private fun PopIn(visible: Boolean, content: @Composable () -> Unit) {
    AnimatedVisibility(visible, enter = fadeIn(tween(160)) + slideInVertically(spring(.6f, 700f)) { it / 2 },
        exit = fadeOut(tween(90))) { content() }
}
