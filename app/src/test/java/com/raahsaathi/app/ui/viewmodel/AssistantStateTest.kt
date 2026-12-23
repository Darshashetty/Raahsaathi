package com.raahsaathi.app.ui.viewmodel

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AssistantStateTest {
    @Test
    fun requestMovesThroughListeningProcessingAndSpeaking() {
        val viewModel = AppViewModel()

        viewModel.startListening()
        assertEquals(AssistantPhase.LISTENING, viewModel.state.value.assistantPhase)

        viewModel.acceptRecognizedRequest("Please help me")
        assertEquals(AssistantPhase.PROCESSING, viewModel.state.value.assistantPhase)
        assertTrue(viewModel.state.value.assistantResponse.contains("connected"))

        viewModel.beginSpeaking()
        assertEquals(AssistantPhase.SPEAKING, viewModel.state.value.assistantPhase)

        viewModel.finishSpeaking()
        assertEquals(AssistantPhase.IDLE, viewModel.state.value.assistantPhase)
    }

    @Test
    fun blankSpeechIsReportedInsteadOfReturningASuccessResponse() {
        val viewModel = AppViewModel()

        viewModel.acceptRecognizedRequest(" ")

        assertEquals(AssistantPhase.ERROR, viewModel.state.value.assistantPhase)
        assertTrue(viewModel.state.value.assistantError.orEmpty().isNotBlank())
        assertEquals("", viewModel.state.value.assistantResponse)
    }

    @Test
    fun recognizedFeatureCommandsReturnARealAccessibleDestination() {
        val viewModel = AppViewModel()

        viewModel.acceptRecognizedRequest("Open my smart glasses")

        assertEquals("smart-glasses", viewModel.state.value.assistantNavigationRoute)
        assertTrue(viewModel.state.value.assistantResponse.contains("connected"))
    }
}
