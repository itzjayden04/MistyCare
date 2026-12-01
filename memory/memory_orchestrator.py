
"""
MistyCare - Memory Orchestration Service

Coordinates memory retrieval and context assembly.
"""

from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error

from memory.retrieval import MemoryRetrievalService
from memory.context_builder import MemoryContextBuilder


# ==========================================
# MEMORY ORCHESTRATOR
# ==========================================

class MemoryOrchestrator:

    """
    Coordinates memory retrieval and context building.

    This service provides a unified interface
    for preparing memory context for future AI use.
    """

    def __init__(self):

        self.logger = setup_logger(
            "MemoryOrchestrator"
        )

        self.retrieval_service = (
            MemoryRetrievalService()
        )

        self.context_builder = (
            MemoryContextBuilder()
        )


    # ==========================================
    # PREPARE MEMORY CONTEXT
    # ==========================================

    def prepare_context(
        self,
        query,
        limit=5,
        category=None,
        max_context_length=6000
    ):

        """
        Retrieve relevant memories and build context.

        Args:
            query: User query.
            limit: Maximum retrieved memories.
            category: Optional memory category filter.
            max_context_length: Context character limit.

        Returns:
            Dictionary containing retrieved memories,
            formatted context and diagnostic metadata.
        """

        try:

            # ==================================
            # RETRIEVE RELEVANT MEMORIES
            # ==================================

            memories = (

                self.retrieval_service
                .search_memories(

                    query=query,

                    limit=limit,

                    category=category

                )

            )


            # ==================================
            # BUILD CONTEXT
            # ==================================

            context = (

                self.context_builder
                .build_context(

                    memories=memories,

                    max_length=(
                        max_context_length
                    )

                )

            )


            # ==================================
            # PREPARE RESULT
            # ==================================

            result = {

                "success": True,

                "query": query,

                "memories": memories,

                "memory_count": len(memories),

                "context": context,

                "context_length": len(context)

            }


            # ==================================
            # LOG RESULT
            # ==================================

            self.logger.info(

                "Memory orchestration completed. "
                "Retrieved %s memories. "
                "Context length: %s characters.",

                result["memory_count"],

                result["context_length"]

            )


            return result


        except Exception as error:

            handle_error(

                "MemoryOrchestrator",

                error

            )


            return {

                "success": False,

                "query": query,

                "memories": [],

                "memory_count": 0,

                "context": "",

                "context_length": 0

            }


    # ==========================================
    # MEMORY DIAGNOSTICS
    # ==========================================

    def get_status(self):

        """
        Return basic orchestration service status.
        """

        return {

            "module": (
                "MemoryOrchestrator"
            ),

            "status": "HEALTHY",

            "retrieval_service": (
                "AVAILABLE"
            ),

            "context_builder": (
                "AVAILABLE"
            )

        }
