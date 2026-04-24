package com.example.social_assistant.ime

data class Candidate(val strategy: String, val text: String)

sealed class LlmResult {
    data class Ok(val cards: List<Candidate>) : LlmResult()

    data class Err(val reason: String) : LlmResult()
}
