package com.raahsaathi.app.navigation

import android.Manifest
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.result.PickVisualMediaRequest
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.MoreHoriz
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.core.content.ContextCompat
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.raahsaathi.app.ui.alerts.AlertDeliveryController
import com.raahsaathi.app.ui.components.RaahSaathiScaffold
import com.raahsaathi.app.ui.screens.AccessibleHomeScreen
import com.raahsaathi.app.ui.screens.AccessibleSettingsScreen
import com.raahsaathi.app.ui.screens.CreateAccountScreen
import com.raahsaathi.app.ui.screens.CompanionDashboardScreen
import com.raahsaathi.app.ui.screens.CompanionSettingsScreen
import com.raahsaathi.app.ui.screens.EmergencyAlertsScreen
import com.raahsaathi.app.ui.screens.EmergencyContactsScreen
import com.raahsaathi.app.ui.screens.EmergencySosScreen
import com.raahsaathi.app.ui.screens.LanguageSelectionScreen
import com.raahsaathi.app.ui.screens.ListeningScreen
import com.raahsaathi.app.ui.screens.LoginScreen
import com.raahsaathi.app.ui.screens.LocationSharingScreen
import com.raahsaathi.app.ui.screens.ModeSelectionScreen
import com.raahsaathi.app.ui.screens.OcrScreen
import com.raahsaathi.app.ui.screens.PrivacyPermissionsScreen
import com.raahsaathi.app.ui.screens.ProcessingScreen
import com.raahsaathi.app.ui.screens.SafetyMonitoringScreen
import com.raahsaathi.app.ui.screens.SmartGlassesScreen
import com.raahsaathi.app.ui.screens.SpeakingScreen
import com.raahsaathi.app.ui.screens.VoiceAssistantScreen
import com.raahsaathi.app.ui.screens.WelcomeScreen
import com.raahsaathi.app.ui.screens.WelcomeFooter
import com.raahsaathi.app.ui.speech.TextToSpeechController
import com.raahsaathi.app.ui.viewmodel.AppViewModel
import com.raahsaathi.app.ui.viewmodel.AssistantPhase
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.launch

@Composable
fun RaahSaathiNavHost(
    navController: NavHostController = rememberNavController(),
    appViewModel: AppViewModel = viewModel(),
    isDarkTheme: Boolean,
    onToggleTheme: () -> Unit,
) {
    val context = LocalContext.current
    val state by appViewModel.state.collectAsState()
    var selectedImageName by remember { mutableStateOf<String?>(null) }
    var ttsReady by remember { mutableStateOf<Boolean?>(null) }
    val ttsController = remember(context) {
        TextToSpeechController(context) { isReady -> ttsReady = isReady }
    }
    val alertDeliveryController = remember(context) {
        AlertDeliveryController(context)
    }

    DisposableEffect(ttsController, alertDeliveryController) {
        onDispose {
            alertDeliveryController.close()
            ttsController.close()
        }
    }

    LaunchedEffect(appViewModel, alertDeliveryController) {
        appViewModel.alertEvents.collect { decision ->
            alertDeliveryController.deliver(
                decision = decision,
                language = appViewModel.state.value.language,
                ttsController = ttsController,
            )
        }
    }

    val currentEntry by navController.currentBackStackEntryAsState()
    val destination = AppDestination.fromRoute(currentEntry?.destination?.route)
    LaunchedEffect(destination) {
        if (destination != AppDestination.SafetyMonitoring) {
            appViewModel.resetSafetyMonitoring()
        }
    }
    val snackbarHostState = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()

    fun openAssistant() {
        navController.navigate(AppDestination.VoiceAssistant.route) {
            popUpTo(AppDestination.VoiceAssistant.route) {
                inclusive = false
            }
            launchSingleTop = true
        }
    }

    val recognitionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            val request = result.data
                ?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                ?.firstOrNull()
            if (request.isNullOrBlank()) {
                appViewModel.failAssistant("No speech was recognized. Please try again.")
                openAssistant()
            } else {
                appViewModel.acceptRecognizedRequest(request)
                navController.navigate(AppDestination.Processing.route)
            }
        } else {
            appViewModel.failAssistant("Speech recognition was canceled or unavailable.")
            openAssistant()
        }
    }

    val launchSpeechRecognition: () -> Unit = {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(
                RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM,
            )
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, state.language.languageTag)
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Say a request")
        }
        if (intent.resolveActivity(context.packageManager) == null) {
            appViewModel.failAssistant("No speech recognition service is installed.")
            openAssistant()
        } else {
            recognitionLauncher.launch(intent)
        }
    }

    val microphonePermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) {
            launchSpeechRecognition()
        } else {
            appViewModel.failAssistant("Microphone permission was not granted.")
            openAssistant()
        }
    }

    val imagePicker = rememberLauncherForActivityResult(
        ActivityResultContracts.PickVisualMedia(),
    ) { uri ->
        selectedImageName = uri?.lastPathSegment
            ?.substringAfterLast('/')
            ?.takeIf { it.isNotBlank() }
            ?: if (uri != null) "Image selected" else null
    }

    LaunchedEffect(state.assistantPhase, ttsReady, state.assistantResponse) {
        if (state.assistantPhase != AssistantPhase.SPEAKING) return@LaunchedEffect
        when (ttsReady) {
            true -> ttsController.speak(state.assistantResponse, state.language) { success ->
                if (success) {
                    appViewModel.finishSpeaking()
                    val target = state.assistantNavigationRoute
                    if (target == null) {
                        openAssistant()
                    } else {
                        appViewModel.clearAssistantNavigationRoute()
                        navController.navigate(target) {
                            popUpTo(AppDestination.VoiceAssistant.route) {
                                inclusive = false
                            }
                            launchSingleTop = true
                        }
                    }
                } else {
                    appViewModel.failAssistant(
                        "TextToSpeech could not speak this language. Check Android voice data.",
                    )
                    openAssistant()
                }
            }

            false -> {
                appViewModel.failAssistant("Android TextToSpeech could not be initialized.")
                openAssistant()
            }

            null -> Unit
        }
    }

    val activeVoiceFlow = destination in setOf(
        AppDestination.Listening,
        AppDestination.Processing,
        AppDestination.Speaking,
    )
    val hasBottomBar = destination == AppDestination.Welcome ||
        destination.showsAccessibleBottomBar ||
        destination.showsCompanionBottomBar

    Scaffold(
        snackbarHost = { SnackbarHost(snackbarHostState) },
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        bottomBar = {
            if (destination == AppDestination.Welcome) {
                WelcomeFooter(
                    onLogin = { navController.navigate(AppDestination.Login.route) },
                    onCreateAccount = {
                        navController.navigate(AppDestination.CreateAccount.route)
                    },
                )
            } else if (destination.showsAccessibleBottomBar) {
                NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                    listOf(
                        Triple(AppDestination.AccessibleHome, "Home", Icons.Filled.Home),
                        Triple(AppDestination.AccessibleSettings, "Settings", Icons.Filled.Settings),
                        Triple(AppDestination.ModeSelection, "More", Icons.Filled.MoreHoriz),
                    ).forEach { (target, label, icon) ->
                        NavigationBarItem(
                            selected = target != AppDestination.ModeSelection &&
                                destination.bottomBarDestination == target,
                            onClick = {
                                navController.navigate(target.route) {
                                    launchSingleTop = true
                                }
                            },
                            icon = { Icon(icon, contentDescription = label) },
                            label = { Text(label) },
                            alwaysShowLabel = true,
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = MaterialTheme.colorScheme.primary,
                                selectedTextColor = MaterialTheme.colorScheme.primary,
                                indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                                unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant,
                            ),
                        )
                    }
                }
            } else if (destination.showsCompanionBottomBar) {
                NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                    listOf(
                        Triple(AppDestination.CompanionDashboard, "Home", Icons.Filled.Home),
                        Triple(AppDestination.EmergencyAlerts, "Alerts", Icons.Filled.Notifications),
                        Triple(AppDestination.CompanionSettings, "Settings", Icons.Filled.Settings),
                    ).forEach { (target, label, icon) ->
                        NavigationBarItem(
                            selected = destination.companionBottomBarDestination == target,
                            onClick = {
                                navController.navigate(target.route) {
                                    launchSingleTop = true
                                }
                            },
                            icon = { Icon(icon, contentDescription = label) },
                            label = { Text(label) },
                            alwaysShowLabel = true,
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = MaterialTheme.colorScheme.primary,
                                selectedTextColor = MaterialTheme.colorScheme.primary,
                                indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                                unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant,
                            ),
                        )
                    }
                }
            }
        },
    ) { padding ->
        NavHost(
            navController = navController,
            startDestination = AppDestination.Login.route,
            modifier = Modifier.padding(
                bottom = if (hasBottomBar) padding.calculateBottomPadding() else 0.dp,
            ),
        ) {
            AppDestination.entries.forEach { screen ->
                composable(screen.route) {
                    val backAction: () -> Unit = {
                        if (activeVoiceFlow) {
                            ttsController.stop()
                            appViewModel.stopAssistant()
                            openAssistant()
                        } else {
                            navController.popBackStack()
                            Unit
                        }
                    }
                    // Every screen renders its own reference-style header.
                    RaahSaathiScaffold(
                        title = screen.title,
                        showTopBar = false,
                    ) { innerPadding ->
                        Box(
                            modifier = Modifier
                                .fillMaxSize()
                                .padding(innerPadding),
                        ) {
                        when (screen) {
                            AppDestination.Welcome -> WelcomeScreen(
                                isDarkTheme = isDarkTheme,
                                language = state.language,
                                onToggleTheme = onToggleTheme,
                                onLanguage = {
                                    navController.navigate(AppDestination.LanguageSelection.route)
                                },
                                onAccessibleMode = {
                                    navController.navigate(AppDestination.AccessibleHome.route)
                                },
                                onCompanionMode = {
                                    navController.navigate(AppDestination.CompanionDashboard.route)
                                },
                                onModeSelection = {
                                    navController.navigate(AppDestination.ModeSelection.route)
                                },
                            )

                            AppDestination.Login -> LoginScreen(
                                onSubmit = {
                                    navController.navigate(AppDestination.ModeSelection.route) {
                                        launchSingleTop = true
                                    }
                                },
                                onForgotPassword = {
                                    scope.launch {
                                        snackbarHostState.showSnackbar(
                                            "Password recovery is not connected in this preview.",
                                        )
                                    }
                                },
                                onCreateAccount = {
                                    navController.navigate(AppDestination.CreateAccount.route)
                                },
                            )

                            AppDestination.CreateAccount -> CreateAccountScreen(
                                onSubmit = {
                                    navController.navigate(AppDestination.ModeSelection.route) {
                                        popUpTo(AppDestination.CreateAccount.route) {
                                            inclusive = true
                                        }
                                        launchSingleTop = true
                                    }
                                },
                                onLogin = {
                                    navController.navigate(AppDestination.Login.route) {
                                        popUpTo(AppDestination.Login.route) {
                                            inclusive = false
                                        }
                                        launchSingleTop = true
                                    }
                                },
                            )

                            AppDestination.ModeSelection -> ModeSelectionScreen(
                                onAccessibleMode = {
                                    navController.navigate(AppDestination.AccessibleHome.route)
                                },
                                onCompanionMode = {
                                    navController.navigate(AppDestination.CompanionDashboard.route)
                                },
                                onBack = backAction,
                            )

                            AppDestination.AccessibleHome -> AccessibleHomeScreen(
                                state = state,
                                onNavigate = { navController.navigate(it) },
                                onOpenModes = {
                                    navController.navigate(AppDestination.ModeSelection.route)
                                },
                                onOpenAlerts = {
                                    navController.navigate(AppDestination.EmergencyAlerts.route)
                                },
                            )

                            AppDestination.VoiceAssistant -> VoiceAssistantScreen(
                                state = state,
                                onBack = backAction,
                                onStart = {
                                    appViewModel.startListening()
                                    navController.navigate(AppDestination.Listening.route)
                                    val permission = ContextCompat.checkSelfPermission(
                                        context,
                                        Manifest.permission.RECORD_AUDIO,
                                    )
                                    if (permission == PackageManager.PERMISSION_GRANTED) {
                                        launchSpeechRecognition()
                                    } else {
                                        microphonePermissionLauncher.launch(
                                            Manifest.permission.RECORD_AUDIO,
                                        )
                                    }
                                },
                                onStop = {
                                    ttsController.stop()
                                    appViewModel.stopAssistant()
                                },
                            )

                            AppDestination.Listening -> ListeningScreen(
                                language = state.language,
                                onCancel = {
                                    appViewModel.stopAssistant()
                                    openAssistant()
                                },
                            )

                            AppDestination.Processing -> ProcessingScreen(
                                request = state.assistantRequest,
                                cameraSource = state.cameraSource,
                                onStop = {
                                    appViewModel.stopAssistant()
                                    openAssistant()
                                },
                                onComplete = {
                                    appViewModel.beginSpeaking()
                                    navController.navigate(AppDestination.Speaking.route)
                                },
                            )

                            AppDestination.Speaking -> SpeakingScreen(
                                response = state.assistantResponse,
                                onStop = {
                                    ttsController.stop()
                                    appViewModel.stopAssistant()
                                    openAssistant()
                                },
                            )

                            AppDestination.SmartGlasses -> SmartGlassesScreen(
                                state = state,
                                onSelectSource = appViewModel::selectCameraSource,
                                onOpenSettings = {
                                    navController.navigate(AppDestination.AccessibleSettings.route)
                                },
                                onBack = backAction,
                            )

                            AppDestination.SafetyMonitoring -> SafetyMonitoringScreen(
                                state = state.safetyMonitoring,
                                onOpenSettings = {
                                    navController.navigate(AppDestination.AccessibleSettings.route)
                                },
                                onBack = backAction,
                            )
                            AppDestination.Ocr -> OcrScreen(
                                onBack = backAction,
                                selectedImageName = selectedImageName,
                                onChooseImage = {
                                    imagePicker.launch(
                                        PickVisualMediaRequest(
                                            ActivityResultContracts.PickVisualMedia.ImageOnly,
                                        ),
                                    )
                                },
                            )

                            AppDestination.EmergencySos -> EmergencySosScreen(
                                onBack = backAction,
                                contacts = state.emergencyContacts,
                                onOpenDialer = {
                                    try {
                                        context.startActivity(Intent(Intent.ACTION_DIAL))
                                    } catch (_: ActivityNotFoundException) {
                                        scope.launch {
                                            snackbarHostState.showSnackbar(
                                                "No phone dialer is available on this device.",
                                            )
                                        }
                                    }
                                },
                            )

                            AppDestination.LanguageSelection -> LanguageSelectionScreen(
                                state = state,
                                onSelect = appViewModel::selectLanguage,
                                onPreview = {
                                    ttsController.speak(
                                        "This is a preview in ${state.language.label}.",
                                        state.language,
                                    ) { success ->
                                        if (!success) {
                                            scope.launch {
                                                snackbarHostState.showSnackbar(
                                                    "Speech preview is unavailable. Check Android voice data.",
                                                )
                                            }
                                        }
                                    }
                                },
                                onDone = { navController.popBackStack() },
                                onBack = backAction,
                            )

                            AppDestination.AccessibleSettings -> AccessibleSettingsScreen(
                                state = state,
                                onAudioChange = appViewModel::setAudioAlertsEnabled,
                                onVibrationChange = appViewModel::setVibrationEnabled,
                                onLanguage = {
                                    navController.navigate(AppDestination.LanguageSelection.route)
                                },
                                onPrivacy = {
                                    navController.navigate(AppDestination.PrivacyPermissions.route)
                                },
                                isDarkTheme = isDarkTheme,
                                onToggleTheme = onToggleTheme,
                                onCameraSource = {
                                    navController.navigate(AppDestination.SmartGlasses.route)
                                },
                            )

                            AppDestination.CompanionDashboard -> CompanionDashboardScreen(
                                state = state,
                                onNavigate = { navController.navigate(it) },
                            )

                            AppDestination.EmergencyAlerts -> EmergencyAlertsScreen()
                            AppDestination.LocationSharing -> LocationSharingScreen(
                                consentGranted = state.locationConsentGranted,
                                onConsentChange = appViewModel::setLocationConsent,
                                onBack = backAction,
                            )

                            AppDestination.EmergencyContacts -> EmergencyContactsScreen(
                                contacts = state.emergencyContacts,
                                onAddContact = appViewModel::addEmergencyContact,
                                onBack = backAction,
                            )

                            AppDestination.PrivacyPermissions -> PrivacyPermissionsScreen(
                                onBack = backAction,
                                onOpenSystemSettings = {
                                    try {
                                        context.startActivity(
                                            Intent(
                                                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                                Uri.fromParts("package", context.packageName, null),
                                            ),
                                        )
                                    } catch (_: ActivityNotFoundException) {
                                        scope.launch {
                                            snackbarHostState.showSnackbar(
                                                "Android app settings could not be opened.",
                                            )
                                        }
                                    }
                                },
                            )

                            AppDestination.CompanionSettings -> CompanionSettingsScreen(
                                onBack = backAction,
                                onTryLink = { code ->
                                    scope.launch {
                                        snackbarHostState.showSnackbar(
                                            if (code.isBlank()) {
                                                "Enter an invite code. Linking is not connected in this preview."
                                            } else {
                                                "Invite-code linking is not connected. No code was sent or saved."
                                            },
                                        )
                                    }
                                },
                            )
                        }
                        }
                    }
                }
            }
        }
    }
}
