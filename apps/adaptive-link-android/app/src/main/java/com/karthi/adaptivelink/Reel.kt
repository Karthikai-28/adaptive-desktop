package com.karthi.adaptivelink

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Fullscreen
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay

/**
 * Short-video motion for the phone: things arrive on a spring one after
 * another, a live computer wears a turning ring, the hero catches the light
 * now and then, and every round button gives under the thumb. Every loop
 * here is read in the draw phase only, so nothing recomposes per frame.
 */
internal object Reel {
    /** The ring's colours: the app's blue, through indigo and purple, to pink. */
    val story = listOf(Color(0xFF0A84FF), Color(0xFF5E5CE6), Color(0xFFAF52DE), Color(0xFFFF375F))
    val idle = listOf(Color(0xFF48484A), Color(0xFF3A3A3C))
    /** Between one arrival and the next, and the most a cascade waits in all. */
    const val STAGGER_MS = 40L
    const val STAGGER_MAX = 12

    /** How long the item at [index] waits before arriving: in order, then all together. */
    fun stagger(index: Int): Long = index.coerceIn(0, STAGGER_MAX) * STAGGER_MS
}

/**
 * Arrives from a little below, slightly small and clear, on a spring: once
 * per [key], so a grid scrolled back does not play it again ([seen] holds
 * what has arrived already).
 */
internal fun Modifier.cascadeIn(index: Int, key: Any, seen: MutableSet<Any>? = null): Modifier = composed {
    val arrived = seen?.contains(key) == true
    val progress = remember(key) { Animatable(if (arrived) 1f else 0f) }
    LaunchedEffect(key) {
        if (progress.value < 1f) {
            delay(Reel.stagger(index))
            progress.animateTo(1f, spring(.72f, 340f))
        }
        seen?.add(key)
    }
    graphicsLayer {
        val p = progress.value
        alpha = p.coerceIn(0f, 1f)
        translationY = (1f - p) * 36.dp.toPx()
        scaleX = .94f + .06f * p
        scaleY = .94f + .06f * p
    }
}

/** A diagonal band of light that passes over the content every few seconds. */
internal fun Modifier.shimmer(on: Boolean = true, periodMs: Int = 3600): Modifier = if (!on) this else composed {
    val sweep = rememberInfiniteTransition(label = "shimmer")
    val at by sweep.animateFloat(-1f, 2f, infiniteRepeatable(tween(periodMs, easing = FastOutSlowInEasing)), label = "shimmer-at")
    drawWithContent {
        drawContent()
        val x = at * size.width
        drawRect(Brush.linearGradient(listOf(Color.Transparent, Color.White.copy(alpha = .10f), Color.Transparent),
            start = Offset(x - size.width / 3, 0f), end = Offset(x, size.height)))
    }
}

/** Around a picture: a ring of the story colours while [live] (turning if [turning]), a still grey one when not. */
@Composable
internal fun StoryRing(live: Boolean, size: Dp = 56.dp, turning: Boolean = live, content: @Composable () -> Unit) {
    val turn = rememberInfiniteTransition(label = "ring")
    val angle by turn.animateFloat(0f, 360f, infiniteRepeatable(tween(4200, easing = LinearEasing)), label = "ring-angle")
    Box(
        Modifier.size(size).drawBehind {
            val stroke = 2.6.dp.toPx()
            rotate(if (turning) angle else 0f) {
                drawCircle(Brush.sweepGradient(if (live) Reel.story + Reel.story.first() else Reel.idle + Reel.idle.first()),
                    radius = this.size.minDimension / 2 - stroke / 2, style = Stroke(stroke))
            }
        },
        contentAlignment = Alignment.Center,
    ) {
        Box(Modifier.size(size - 9.dp).clip(CircleShape).background(Color(0xFF1C1C1E)), contentAlignment = Alignment.Center) { content() }
    }
}

/** LIVE with a breathing dot, or the word for why not. */
@Composable
internal fun LivePill(live: Boolean, text: String = if (live) "LIVE" else "OFFLINE") {
    val colour = if (live) Color(0xFFFF375F) else Color(0xFF8E8E93)
    Row(
        Modifier.clip(RoundedCornerShape(8.dp)).background(colour.copy(alpha = .18f))
            .border(0.5.dp, colour.copy(alpha = .4f), RoundedCornerShape(8.dp)).padding(horizontal = 7.dp, vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (live) PulseDot(colour, 5) else Box(Modifier.size(5.dp).clip(CircleShape).background(colour))
        Spacer(Modifier.width(4.dp))
        Text(text, color = colour, fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = .6.sp)
    }
}

/** One round shortcut with a story ring and its name under it. */
internal data class Bubble(val page: Page, val label: String, val icon: ImageVector)

/** A row of story bubbles: each pops in after the one before and gives under the thumb. */
@Composable
internal fun BubbleRow(bubbles: List<Bubble>, enabled: Boolean, onOpen: (Page) -> Unit) {
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        bubbles.forEachIndexed { index, bubble ->
            val arrive = remember { Animatable(0f) }
            LaunchedEffect(Unit) { delay(Reel.stagger(index) + 60); arrive.animateTo(1f, spring(.45f, 420f)) }
            Column(
                Modifier.width(66.dp).graphicsLayer { scaleX = arrive.value; scaleY = arrive.value; alpha = arrive.value.coerceIn(0f, 1f) }
                    .clip(RoundedCornerShape(16.dp))
                    .then(if (enabled) Modifier.pressable { onOpen(bubble.page) } else Modifier)
                    .clearAndSetSemantics { contentDescription = bubble.label; role = Role.Button }
                    .padding(vertical = 4.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                StoryRing(live = enabled, size = 58.dp, turning = false) {
                    Box(Modifier.size(49.dp).background(Brush.linearGradient(if (enabled) Reel.story.map { it.copy(alpha = .22f) } else Reel.idle)),
                        contentAlignment = Alignment.Center) {
                        Icon(bubble.icon, null, Modifier.size(24.dp), tint = if (enabled) Color.White else Color(0xFF8E8E93))
                    }
                }
                Spacer(Modifier.height(4.dp))
                Text(bubble.label, fontSize = 11.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    textAlign = TextAlign.Center, color = if (enabled) Color(0xFFF5F5F7) else Color(0xFF8E8E93))
            }
        }
    }
}

/**
 * The laptop's whole screen on this phone, one tap away: the first thing on
 * Laptop tools, wide and lit, catching the light while the laptop is there.
 */
@Composable
internal fun ScreenHero(enabled: Boolean, onFull: () -> Unit) {
    Box(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(26.dp))
            .background(Brush.linearGradient(listOf(Color(0xFF0B2A52), Color(0xFF1E1A4D), Color(0xFF2A1238))))
            .border(0.5.dp, Color(0x33FFFFFF), RoundedCornerShape(26.dp))
            .shimmer(enabled)
            .then(if (enabled) Modifier.pressable(onClick = onFull) else Modifier)
            .clearAndSetSemantics { contentDescription = "Full screen control"; role = Role.Button }
            .padding(18.dp),
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                LivePill(enabled)
                Spacer(Modifier.weight(1f))
                Icon(Icons.Default.Fullscreen, null, Modifier.size(22.dp), tint = Color(0xCCFFFFFF))
            }
            Text("Take over the screen", color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold, letterSpacing = (-.4).sp)
            Text("Edge to edge: tap to click, drag to move, pinch to zoom. Keyboard and scroll wait on the right.",
                color = Color(0xB3FFFFFF), fontSize = 13.sp, lineHeight = 18.sp)
            Spacer(Modifier.height(2.dp))
            Row(
                Modifier.clip(RoundedCornerShape(14.dp)).background(if (enabled) Color.White else Color(0x33FFFFFF))
                    .padding(horizontal = 14.dp, vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Default.PlayArrow, null, Modifier.size(18.dp),
                    tint = if (enabled) Color.Black else Color(0xFF8E8E93))
                Spacer(Modifier.width(6.dp))
                Text(if (enabled) "Go full screen" else "Waiting for the laptop", fontWeight = FontWeight.SemiBold, fontSize = 14.sp,
                    color = if (enabled) Color.Black else Color(0xFF8E8E93))
            }
        }
    }
}

/**
 * The column of round buttons down the right of a full screen, as a short
 * video's: each slides in from the edge after the one above it.
 */
@Composable
internal fun ReelRail(modifier: Modifier, actions: List<RailAction>) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(14.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        actions.forEachIndexed { index, action ->
            val arrive = remember { Animatable(0f) }
            LaunchedEffect(Unit) { delay(Reel.stagger(index)); arrive.animateTo(1f, spring(.55f, 380f)) }
            Column(
                Modifier.graphicsLayer { translationX = (1f - arrive.value) * 64.dp.toPx(); alpha = arrive.value.coerceIn(0f, 1f) },
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Box(
                    Modifier.size(46.dp).clip(CircleShape)
                        .background(if (action.on) Color(0xE60A84FF) else Color(0x8C1C1C1E))
                        .border(0.5.dp, Color(0x40FFFFFF), CircleShape)
                        .pressable(onClick = action.onClick)
                        .clearAndSetSemantics { contentDescription = action.label; role = Role.Button },
                    contentAlignment = Alignment.Center,
                ) { Icon(action.icon, null, Modifier.size(22.dp), tint = Color.White) }
                Spacer(Modifier.height(3.dp))
                Text(action.short, color = Color.White, fontSize = 10.sp, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.clearAndSetSemantics { })
            }
        }
    }
}

internal data class RailAction(val label: String, val short: String, val icon: ImageVector, val on: Boolean = false, val onClick: () -> Unit)

/** True while a page holds the whole screen: the shell's own bar and notes step aside for it. */
internal object Immersive {
    var on by androidx.compose.runtime.mutableStateOf(false)
}
