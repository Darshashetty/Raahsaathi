package com.raahsaathi.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.BackButtonPill
import com.raahsaathi.app.ui.components.HonestNote
import com.raahsaathi.app.ui.components.LogoMark
import com.raahsaathi.app.ui.components.PrimaryActionButton
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.RaahSaathiTextField

@Composable
fun LoginScreen(
    onSubmit: () -> Unit,
    onForgotPassword: () -> Unit,
    onCreateAccount: () -> Unit,
    onBack: (() -> Unit)? = null,
) {
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 22.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (onBack != null) {
                Box(modifier = Modifier.fillMaxWidth()) {
                    BackButtonPill(onClick = onBack, modifier = Modifier.align(Alignment.CenterStart))
                }
            } else {
                Spacer(Modifier.height(16.dp))
            }
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                LogoMark(modifier = Modifier.size(56.dp))
                Spacer(Modifier.height(4.dp))
                Text(
                    "RaahSaathi",
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.primary,
                )
                Text(
                    "Welcome Back",
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.semantics { heading() },
                )
                Text(
                    "Log in to continue",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.height(4.dp))

            RaahSaathiTextField(
                value = email,
                onValueChange = { email = it; error = null },
                label = "Email address",
                placeholder = "Enter your email",
                keyboardType = KeyboardType.Email,
            )
            RaahSaathiTextField(
                value = password,
                onValueChange = { password = it; error = null },
                label = "Password",
                placeholder = "Enter your password",
                password = true,
                passwordVisible = showPassword,
                onTogglePassword = { showPassword = !showPassword },
                keyboardType = KeyboardType.Password,
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
            ) {
                TextButton(onClick = onForgotPassword) {
                    Text("Forgot password?", style = MaterialTheme.typography.labelMedium)
                }
            }
            error?.let {
                Text(
                    it,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Assertive },
                )
            }
            PrimaryActionButton("Log In", onClick = {
                error = when {
                    !email.isValidEmail() -> "Enter a valid email address."
                    password.isBlank() -> "Enter your password."
                    else -> null
                }
                if (error == null) onSubmit()
            })
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                TextButton(onClick = onCreateAccount) {
                    Text("Create an account", style = MaterialTheme.typography.labelMedium)
                }
            }
            HonestNote("Account sign-in is a preview. Your entries are not saved or sent.")
        }
    }
}

@Composable
fun CreateAccountScreen(
    onSubmit: () -> Unit,
    onLogin: () -> Unit,
    onBack: (() -> Unit)? = null,
) {
    var fullName by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var shareWithCompanion by remember { mutableStateOf(false) }

    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 22.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (onBack != null) {
                Box(modifier = Modifier.fillMaxWidth()) {
                    BackButtonPill(onClick = onBack, modifier = Modifier.align(Alignment.CenterStart))
                }
            } else {
                Spacer(Modifier.height(16.dp))
            }
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                LogoMark(modifier = Modifier.size(56.dp))
                Spacer(Modifier.height(4.dp))
                Text(
                    "Create Account",
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.semantics { heading() },
                )
                Text(
                    "Join RaahSaathi",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.height(4.dp))

            RaahSaathiTextField(
                value = fullName,
                onValueChange = { fullName = it; error = null },
                label = "Full name",
                placeholder = "Enter your name",
            )
            RaahSaathiTextField(
                value = email,
                onValueChange = { email = it; error = null },
                label = "Email address",
                placeholder = "Enter your email",
                keyboardType = KeyboardType.Email,
            )
            RaahSaathiTextField(
                value = password,
                onValueChange = { password = it; error = null },
                label = "Password",
                placeholder = "Create a password",
                password = true,
                passwordVisible = showPassword,
                onTogglePassword = { showPassword = !showPassword },
                keyboardType = KeyboardType.Password,
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Checkbox(
                    checked = shareWithCompanion,
                    onCheckedChange = { shareWithCompanion = it },
                    modifier = Modifier.semantics {
                        contentDescription = "Choose to share with a companion after setup"
                    },
                )
                Text(
                    "Share basic status with a companion after setup",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.weight(1f),
                )
            }
            error?.let {
                Text(
                    it,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyMedium,
                    textAlign = TextAlign.Start,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Assertive },
                )
            }
            PrimaryActionButton("Create Account", onClick = {
                error = when {
                    fullName.isBlank() -> "Enter your full name."
                    !email.isValidEmail() -> "Enter a valid email address."
                    password.length < 8 -> "Use a password with at least 8 characters."
                    else -> null
                }
                if (error == null) onSubmit()
            })
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "Already registered?",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                TextButton(onClick = onLogin) { Text("Log in") }
            }
            HonestNote(
                "Account creation is not connected. Your entries and sharing preference are not saved or sent.",
            )
        }
    }
}

private fun String.isValidEmail(): Boolean =
    Regex("^[A-Za-z0-9+_.-]+@[A-Za-z0-9.-]+$").matches(trim())
