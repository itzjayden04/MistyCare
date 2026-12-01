
"""
MistyCare - Gemini Client Manual Test

Tests Gemini client initialization,
response generation, status and shutdown.
"""


from ai.gemini_client import (
    GeminiClient
)


# ==========================================
# INITIALIZE TEST
# ==========================================

print(
    "\nInitializing Gemini Client..."
)


gemini = GeminiClient()


# ==========================================
# TEST 1 - CLIENT INITIALIZATION
# ==========================================

print(
    "\nTEST 1 - Client initialization"
)


initialized = gemini.initialize()


assert initialized is True


print(
    "Client initialization passed."
)


# ==========================================
# TEST 2 - STATUS
# ==========================================

print(
    "\nTEST 2 - Client status"
)


status = gemini.get_status()


assert (

    status["initialized"]

    is True

)


assert (

    status["model"]

    == gemini.model

)


print(
    "Client status passed."
)


# ==========================================
# TEST 3 - RESPONSE GENERATION
# ==========================================

print(
    "\nTEST 3 - Response generation"
)


result = gemini.generate_response(

    "Reply with exactly this sentence: "
    "MistyCare Gemini connection successful."

)


assert (

    result["success"]

    is True

)


assert isinstance(

    result["response"],

    str

)


assert (

    len(result["response"])

    > 0

)


print(
    "Gemini response received:"
)


print(
    result["response"]
)


print(
    "Response generation passed."
)


# ==========================================
# TEST 4 - EMPTY PROMPT
# ==========================================

print(
    "\nTEST 4 - Empty prompt validation"
)


empty_result = (

    gemini.generate_response(
        ""
    )

)


assert (

    empty_result["success"]

    is False

)


print(
    "Empty prompt rejected."
)


# ==========================================
# TEST 5 - INVALID PROMPT TYPE
# ==========================================

print(
    "\nTEST 5 - Invalid prompt type"
)


invalid_result = (

    gemini.generate_response(
        123
    )

)


assert (

    invalid_result["success"]

    is False

)


print(
    "Invalid prompt rejected."
)


# ==========================================
# TEST 6 - SHUTDOWN
# ==========================================

print(
    "\nTEST 6 - Client shutdown"
)


shutdown_result = (
    gemini.shutdown()
)


assert (

    shutdown_result

    is True

)


assert (

    gemini.initialized

    is False

)


print(
    "Client shutdown passed."
)


# ==========================================
# FINAL RESULT
# ==========================================

print(

    "\nALL GEMINI CLIENT TESTS "
    "PASSED."

)
