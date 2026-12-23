package com.raahsaathi.app.ui.screens

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Psychology
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.AudioBars
import com.raahsaathi.app.ui.components.ErrorBanner
import com.raahsaathi.app.ui.components.InfoCard
import com.raahsaathi.app.ui.components.PillButton
import com.raahsaathi.app.ui.components.PulsingOrb
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.ScreenHeader
import com.raahsaathi.app.ui.components.SecondaryActionButton
import com.raahsaathi.app.ui.components.SectionLabel
import com.raahsaathi.app.ui.theme.BrightBlue
import com.raahsaathi.app.ui.theme.DeepNavy
import com.raahsaathi.app.ui.theme.MidnightNavy
import com.raahsaathi.app.ui.theme.RoyalBlue
import com.raahsaathi.app.ui.viewmodel.AppLanguage
import com.raahsaathi.app.ui.viewmodel.AppUiState
import com.raahsaathi.app.ui.viewmodel.AssistantPhase
import com.raahsaathi.app.ui.viewmodel.CameraSource
import kotlinx.coroutines.delay

@Composable
fun VoiceAssistantScreen(
    state: AppUiState,
    onStart: () -> Unit,
    onStop: () -> Unit,
    onBack: () -> Unit,
) {
    val haptics = LocalHapticFeedback.current
    RaahSaathiBackground {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        ScreenHeader(
            title = "Voice Assistant",
            onBack = onBack,
            modifier = Modifier.fillMaxWidth(),
        )
        Text(
            "Say a command in ${state.language.label}.",
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
            modifier = Modifier.fillMaxWidth(),
        )
        PulsingOrb(
            icon = Icons.Filled.Mic,
            size = 128.dp,
            onClick = {
                haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                onStart()
            },
            contentDescription = "Start voice assistant using Android speech recognition",
        )
        Text(
            "Tap to speak",
            style = MaterialTheme.typography.titleLarge,
            color = MaterialTheme.colorScheme.onBackground,
            modifier = Modifier.semantics { heading() },
        )
        Text(
            state.assistantError ?: "Ready when you are. Tap the microphone and speak.",
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )
        state.assistantError?.let { ErrorBanner(it) }

        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SectionLabel("TRY SAYING")
            listOf(
                "What is in front of me?",
                "Read this text",
                "Describe my surroundings",
                "Repeat that",
                "Call my emergency contact",
            ).forEach { example ->
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = MaterialTheme.colorScheme.surface,
                    shadowElevation = 1.dp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .semantics { contentDescription = "Example command: $example" },
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Icon(
                            Icons.Filled.GraphicEq,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.size(22.dp),
                        )
                        Text(
                            "\"$example\"",
                            style = MaterialTheme.typography.bodyLarge,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                    }
                }
            }
        }

        InfoCard(
            title = "Demo assistant",
            message = "Speech uses Android's installed recognizer. Replies are mock text; scene understanding is not connected.",
            icon = Icons.Filled.Psychology,
        )
        if (state.assistantPhase != AssistantPhase.IDLE) {
            SecondaryActionButton("Stop assistant", onStop)
        }
    }
    }
}

@Composable
fun ListeningScreen(
    language: AppLanguage,
    onCancel: () -> Unit,
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(MidnightNavy, DeepNavy, RoyalBlue, BrightBlue),
                ),
            ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Text(
                "Listening...",
                style = MaterialTheme.typography.headlineLarge,
                color = Color.White,
                modifier = Modifier.semantics {
                    heading()
                    liveRegion = LiveRegionMode.Polite
                    contentDescription = "Listening. Speak now in ${language.label}"
                },
            )
            Text(
                "Speak now",
                style = MaterialTheme.typography.bodyLarge,
                color = Color.White.copy(alpha = 0.85f),
            )
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.padding(vertical = 18.dp),
            ) {
                AudioBars(
                    modifier = Modifier
                        .width(56.dp)
                        .height(44.dp),
                    color = Color.White,
                    animated = true,
                )
                ListeningOrb()
                AudioBars(
                    modifier = Modifier
                        .width(56.dp)
                        .height(44.dp),
                    color = Color.White,
                    animated = true,
                )
            }
            Surface(
                shape = RoundedCornerShape(50),
                color = Color.White.copy(alpha = 0.16f),
                modifier = Modifier.semantics {
                    contentDescription = "Listening for your command"
                    liveRegion = LiveRegionMode.Polite
                },
            ) {
                Text(
                    "Listening for your command...",
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp),
                    style = MaterialTheme.typography.bodyMedium,
                    color = Color.White,
                )
            }
            Text(
                "Speech recognition is provided by Android. This app does not save an audio recording.",
                style = MaterialTheme.typography.bodySmall,
                color = Color.White.copy(alpha = 0.8f),
                textAlign = TextAlign.Center,
                modifier = Modifier.padding(top = 6.dp),
            )
            Box(modifier = Modifier.weight(1f))
            PillButton(
                label = "Cancel",
                onClick = onCancel,
                containerColor = Color.White.copy(alpha = 0.18f),
                contentColor = Color.White,
                icon = Icons.Filled.Close,
                contentDescription = "Cancel voice request",
            )
        }
    }
}

@Composable
private fun ListeningOrb() {
    val transition = rememberInfiniteTransition(label = "listening-orb")
    val ringScale by transition.animateFloat(
        initialValue = 0.94f,
        targetValue = 1.16f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1100, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "listening-ring",
    )
    Box(
        modifier = Modifier.size(196.dp),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier
                .size(128.dp * ringScale)
                .border(2.dp, Color.White.copy(alpha = 0.35f), CircleShape),
        )
        Box(
            modifier = Modifier
                .size(150.dp)
                .border(2.dp, Color.White.copy(alpha = 0.22f), CircleShape),
        )
        Box(
            modifier = Modifier
                .size(108.dp)
                .clip(CircleShape)
                .background(Brush.radialGradient(listOf(Color(0xFF5B93FF), RoyalBlue))),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                Icons.Filled.Mic,
                contentDescription = null,
                tint = Color.White,
                modifier = Modifier.size(48.dp),
            )
        }
    }
}

@Composable
fun ProcessingScreen(
    request: String,
    cameraSource: CameraSource,
    onStop: () -> Unit,
    onComplete: () -> Unit,
) {
    LaunchedEffect(request) {
        delay(700)
        onComplete()
    }
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(
                        MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.55f),
                        MaterialTheme.colorScheme.background,
                    ),
                ),
            ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Text(
                "Processing...",
                style = MaterialTheme.typography.headlineLarge,
                color = MaterialTheme.colorScheme.onBackground,
                modifier = Modifier.semantics {
                    heading()
                    liveRegion = LiveRegionMode.Polite
                },
            )
            Text(
                "Please wait",
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            ProcessingOrb()
            Text(
                "Understanding your request...",
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            InfoCard(
                title = "You said",
                message = request,
                icon = Icons.Filled.GraphicEq,
            )
            InfoCard(
                title = "Camera source",
                message = "${cameraSource.label}. Live image analysis is not connected.",
                icon = Icons.Filled.Psychology,
            )
            Box(modifier = Modifier.weight(1f, fill = false))
            PillButton(
                label = "Cancel",
                onClick = onStop,
                containerColor = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.onSurface,
                icon = Icons.Filled.Close,
                contentDescription = "Cancel processing request",
            )
        }
    }
}

@Composable
private fun ProcessingOrb() {
    val transition = rememberInfiniteTransition(label = "processing-orb")
    val ringScale by transition.animateFloat(
        initialValue = 0.94f,
        targetValue = 1.1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1300, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "processing-ring",
    )
    Box(
        modifier = Modifier
            .size(200.dp)
            .semantics {
                contentDescription = "Processing your request"
                liveRegion = LiveRegionMode.Polite
            },
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier
                .size(142.dp * ringScale)
                .border(2.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.35f), CircleShape),
        )
        Box(
            modifier = Modifier
                .size(166.dp)
                .border(2.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.2f), CircleShape),
        )
        Box(
            modifier = Modifier
                .size(116.dp)
                .clip(CircleShape)
                .background(Brush.radialGradient(listOf(BrightBlue, RoyalBlue))),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                Icons.Filled.Psychology,
                contentDescription = null,
                tint = Color.White,
                modifier = Modifier.size(52.dp),
            )
        }
    }
}

@Composable
fun SpeakingScreen(
    response: String,
    onStop: () -> Unit,
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(
                        MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.4f),
                        MaterialTheme.colorScheme.background,
                    ),
                ),
            ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Text(
                "Speaking...",
                style = MaterialTheme.typography.headlineLarge,
                color = MaterialTheme.colorScheme.onBackground,
                modifier = Modifier.semantics {
                    heading()
                    liveRegion = LiveRegionMode.Polite
                },
            )
            Text(
                "Here you go!",
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            SpeakerOrb()
            Surface(
                shape = RoundedCornerShape(24.dp),
                color = MaterialTheme.colorScheme.surface,
                shadowElevation = 2.dp,
                modifier = Modifier
                    .fillMaxWidth()
                    .semantics {
                        contentDescription = "RaahSaathi said: $response"
                        liveRegion = LiveRegionMode.Polite
                    },
            ) {
                Column(
                    modifier = Modifier.padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        "RAAHSAATHI SAID",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary,
                    )
                    Text(
                        "\"$response\"",
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Text(
                        "Mock response · spoken with Android TextToSpeech",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            AudioBars(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(48.dp)
                    .padding(horizontal = 12.dp),
                animated = true,
            )
            Box(modifier = Modifier.weight(1f, fill = false))
            PillButton(
                label = "Tap to stop",
                onClick = onStop,
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                icon = Icons.Filled.Stop,
                contentDescription = "Stop speaking",
            )
        }
    }
}

@Composable
private fun SpeakerOrb() {
    val transition = rememberInfiniteTransition(label = "speaker-orb")
    val ringScale by transition.animateFloat(
        initialValue = 0.95f,
        targetValue = 1.12f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1200, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "speaker-ring",
    )
    Box(
        modifier = Modifier.size(200.dp),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier
                .size(150.dp)
                .border(6.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.25f), CircleShape),
        )
        Box(
            modifier = Modifier
                .size((150.dp * ringScale))
                .border(2.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.4f), CircleShape),
        )
        OrbCenter(icon = Icons.AutoMirrored.Filled.VolumeUp, size = 118.dp)
    }
}

@Composable
private fun OrbCenter(icon: ImageVector, size: androidx.compose.ui.unit.Dp) {
    Box(
        modifier = Modifier
            .size(size)
            .clip(CircleShape)
            .background(Brush.radialGradient(listOf(BrightBlue, RoyalBlue))),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            icon,
            contentDescription = null,
            tint = Color.White,
            modifier = Modifier.size(size * 0.44f),
        )
    }
}
