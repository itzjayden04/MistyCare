
"""
AIstyCARE - DeepSeek Client Manual Test

Tests DeepSeek client initialization,
response generation, validation,
status and shutdown.
"""


from ai.deepseek_client import (
    DeepSeekClient
)


# ==========================================
# INITIALIZE TEST
# ==========================================

print(

    "\nInitializing DeepSeek Client..."

)


deepseek = DeepSeekClient()


# ==========================================
# TEST 1 - CLIENT INITIALIZATION
# ==========================================

print(

    "\nTEST 1 - Client initialization"

)


initialized = (
    deepseek.initialize()
)


assert initialized is True


print(

    "Client initialization passed."

)


# ==========================================
# TEST 2 - CLIENT STATUS
# ==========================================

print(

    "\nTEST 2 - Client status"

)


status = (
    deepseek.get_status()
)


assert (

    status["initialized"]

    is True

)


assert (

    status["model"]

    == deepseek.model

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


result = (

    deepseek.generate_response(

        "Reply with exactly this sentence: "
        "AIstyCARE DeepSeek connection successful."

    )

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

    "DeepSeek response received:"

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

    deepseek.generate_response(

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

    deepseek.generate_response(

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
# TEST 6 - CLIENT SHUTDOWN
# ==========================================

print(

    "\nTEST 6 - Client shutdown"

)


shutdown_result = (

    deepseek.shutdown()

)


assert (

    shutdown_result

    is True

)


assert (

    deepseek.initialized

    is False

)


print(

    "Client shutdown passed."

)


# ==========================================
# FINAL RESULT
# ==========================================

print(

    "\nALL DEEPSEEK CLIENT "
    "TESTS PASSED."

)
