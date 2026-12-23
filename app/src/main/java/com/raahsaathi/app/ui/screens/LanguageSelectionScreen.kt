package com.raahsaathi.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Language
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.BackButtonPill
import com.raahsaathi.app.ui.components.HonestNote
import com.raahsaathi.app.ui.components.PrimaryActionButton
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.SecondaryActionButton
import com.raahsaathi.app.ui.components.SelectableOptionCard
import com.raahsaathi.app.ui.viewmodel.AppLanguage
import com.raahsaathi.app.ui.viewmodel.AppUiState

@Composable
fun LanguageSelectionScreen(
    state: AppUiState,
    onSelect: (AppLanguage) -> Unit,
    onPreview: () -> Unit,
    onDone: () -> Unit,
    onBack: () -> Unit,
) {
    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Box(modifier = Modifier.fillMaxWidth()) {
                BackButtonPill(onClick = onBack, modifier = Modifier.align(Alignment.CenterStart))
            }
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Surface(
                    shape = CircleShape,
                    color = MaterialTheme.colorScheme.primaryContainer,
                    modifier = Modifier.size(72.dp),
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            Icons.Filled.Language,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.size(36.dp),
                        )
                    }
                }
                Spacer(Modifier.height(2.dp))
                Text(
                    "Select Language",
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.semantics { heading() },
                )
                Text(
                    "Choose your preferred language",
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
            }

            AppLanguage.entries.forEach { language ->
                SelectableOptionCard(
                    label = language.label,
                    sublabel = language.nativeLabel(),
                    selected = state.language == language,
                    onClick = { onSelect(language) },
                )
            }

            SecondaryActionButton("Preview spoken guidance", onClick = onPreview)
            HonestNote(
                "Speech recognition and TextToSpeech require Android voice data for the selected language.",
            )
            PrimaryActionButton("Continue", onClick = onDone)
            Text(
                "Selected: ${state.language.label}. Tapping Continue applies this language for speech.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

private fun AppLanguage.nativeLabel(): String = when (this) {
    AppLanguage.ENGLISH -> "English"
    AppLanguage.HINDI -> "हिन्दी"
    AppLanguage.KANNADA -> "ಕನ್ನಡ"
    AppLanguage.MARATHI -> "मराठी"
}
