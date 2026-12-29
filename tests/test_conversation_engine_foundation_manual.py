
# ==========================================
# AISTYCARE - CONVERSATION ENGINE TEST
# Section 9.2.1 - Foundation
# ==========================================

from ai.conversation_engine import ConversationEngine


def run_tests():

    print("\n==========================================")
    print("TEST: CONVERSATION ENGINE FOUNDATION")
    print("==========================================\n")

    # ------------------------------------------
    # TEST 1: Creation
    # ------------------------------------------

    print("[TEST 1] Creating ConversationEngine...")

    engine = ConversationEngine()

    print("Engine created:", engine is not None)

    # ------------------------------------------
    # TEST 2: Status before initialization
    # ------------------------------------------

    print("\n[TEST 2] Checking initial status...")

    status = engine.get_status()

    print(status)

    assert status["initialized"] is False
    assert status["ai_client_available"] is False

    # ------------------------------------------
    # TEST 3: Initialization without AI client
    # ------------------------------------------

    print("\n[TEST 3] Initialization without AI client...")

    result = engine.initialize()

    print(result)

    assert result["success"] is False

    # ------------------------------------------
    # TEST 4: Initialization with mock AI client
    # ------------------------------------------

    print("\n[TEST 4] Initialization with mock AI client...")

    mock_ai_client = object()

    engine = ConversationEngine(
        ai_client=mock_ai_client
    )

    result = engine.initialize()

    print(result)

    assert result["success"] is True
    assert engine.initialized is True

    # ------------------------------------------
    # TEST 5: Status after initialization
    # ------------------------------------------

    print("\n[TEST 5] Checking initialized status...")

    status = engine.get_status()

    print(status)

    assert status["initialized"] is True
    assert status["ai_client_available"] is True

    # ------------------------------------------
    # TEST 6: Duplicate initialization
    # ------------------------------------------

    print("\n[TEST 6] Testing duplicate initialization...")

    result = engine.initialize()

    print(result)

    assert result["success"] is True
    assert engine.initialized is True

    # ------------------------------------------
    # TEST 7: Shutdown
    # ------------------------------------------

    print("\n[TEST 7] Testing shutdown...")

    result = engine.shutdown()

    print(result)

    assert result["success"] is True
    assert engine.initialized is False

    # ------------------------------------------
    # TEST 8: Duplicate shutdown
    # ------------------------------------------

    print("\n[TEST 8] Testing duplicate shutdown...")

    result = engine.shutdown()

    print(result)

    assert result["success"] is True

    print("\n==========================================")
    print("ALL CONVERSATION ENGINE FOUNDATION TESTS PASSED")
    print("==========================================\n")


if __name__ == "__main__":
    run_tests()
