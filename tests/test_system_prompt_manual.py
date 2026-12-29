
# ==========================================
# AISTYCARE - SYSTEM PROMPT TEST
# Section 9.2.2
# ==========================================

from ai.system_prompt import SystemPromptManager


def run_tests():

    print("\n==========================================")
    print("TEST: SYSTEM PROMPT MANAGER")
    print("==========================================\n")

    # ------------------------------------------
    # TEST 1: Manager creation
    # ------------------------------------------

    print("[TEST 1] Creating SystemPromptManager...")

    manager = SystemPromptManager()

    assert manager is not None

    print("Manager creation passed.")

    # ------------------------------------------
    # TEST 2: Default system prompt
    # ------------------------------------------

    print("\n[TEST 2] Retrieving default system prompt...")

    prompt = manager.get_system_prompt()

    assert isinstance(prompt, str)
    assert len(prompt) > 0
    assert "AIstyCARE" in prompt

    print("Default system prompt retrieval passed.")

    # ------------------------------------------
    # TEST 3: Prompt content
    # ------------------------------------------

    print("\n[TEST 3] Verifying prompt sections...")

    required_sections = [
        "PERSONALITY",
        "COMMUNICATION STYLE",
        "COMPANIONSHIP GUIDELINES",
        "SAFETY AND TRUST GUIDELINES",
        "MEMORY AND PRIVACY GUIDELINES",
        "RESPONSE GUIDELINES"
    ]

    for section in required_sections:

        assert section in prompt, (
            f"Missing prompt section: {section}"
        )

    print("Prompt content verification passed.")

    # ------------------------------------------
    # TEST 4: Prompt validation
    # ------------------------------------------

    print("\n[TEST 4] Validating default prompt...")

    result = manager.validate_prompt()

    print(result)

    assert result["valid"] is True
    assert result["length"] > 0

    print("Prompt validation passed.")

    # ------------------------------------------
    # TEST 5: Status
    # ------------------------------------------

    print("\n[TEST 5] Checking manager status...")

    status = manager.get_status()

    print(status)

    assert status["initialized"] is True
    assert status["custom_prompt_active"] is False

    print("Status verification passed.")

    # ------------------------------------------
    # TEST 6: Custom prompt
    # ------------------------------------------

    print("\n[TEST 6] Testing custom prompt...")

    custom_manager = SystemPromptManager(
        custom_prompt="You are a friendly robot assistant."
    )

    custom_prompt = custom_manager.get_system_prompt()

    assert custom_prompt == (
        "You are a friendly robot assistant."
    )

    assert custom_manager.get_status()[
        "custom_prompt_active"
    ] is True

    print("Custom prompt test passed.")

    # ------------------------------------------
    # TEST 7: Empty custom prompt
    # ------------------------------------------

    print("\n[TEST 7] Testing empty custom prompt...")

    empty_manager = SystemPromptManager(
        custom_prompt="   "
    )

    try:

        empty_manager.get_system_prompt()

        raise AssertionError(
            "Empty custom prompt should be rejected."
        )

    except ValueError:

        print("Empty custom prompt rejected.")

    # ------------------------------------------
    # TEST 8: Invalid custom prompt type
    # ------------------------------------------

    print("\n[TEST 8] Testing invalid custom prompt type...")

    invalid_manager = SystemPromptManager(
        custom_prompt=123
    )

    try:

        invalid_manager.get_system_prompt()

        raise AssertionError(
            "Invalid custom prompt type should be rejected."
        )

    except TypeError:

        print("Invalid custom prompt type rejected.")

    # ------------------------------------------
    # TEST 9: Direct validation of invalid prompt
    # ------------------------------------------

    print("\n[TEST 9] Testing direct prompt validation...")

    result = manager.validate_prompt("")

    assert result["valid"] is False

    result = manager.validate_prompt(123)

    assert result["valid"] is False

    print("Invalid prompt validation passed.")

    # ------------------------------------------
    # TEST 10: Default prompt consistency
    # ------------------------------------------

    print("\n[TEST 10] Testing default prompt consistency...")

    prompt_1 = manager.get_system_prompt()
    prompt_2 = manager.get_system_prompt()

    assert prompt_1 == prompt_2

    print("Default prompt consistency passed.")

    print("\n==========================================")
    print("ALL SYSTEM PROMPT TESTS PASSED")
    print("==========================================\n")


if __name__ == "__main__":
    run_tests()
