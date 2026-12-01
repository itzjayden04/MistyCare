
"""
MistyCare - Memory Context Builder

Converts retrieved memories into a structured
context block for future AI integration.
"""


from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error


# ==========================================
# CONTEXT CONFIGURATION
# ==========================================

MAX_CONTEXT_LENGTH = 6000

DEFAULT_CONTEXT_HEADER = (
    "Relevant stored memories about the user:"
)


# ==========================================
# MEMORY CONTEXT BUILDER
# ==========================================

class MemoryContextBuilder:

    """
    Formats retrieved memories into structured
    text suitable for future LLM integration.
    """

    def __init__(self):

        self.logger = setup_logger(
            "MemoryContextBuilder"
        )


    # ==========================================
    # BUILD CONTEXT
    # ==========================================

    def build_context(
        self,
        memories,
        max_length=MAX_CONTEXT_LENGTH
    ):

        """
        Build a context block from memory records.

        Args:
            memories: List of memory dictionaries.
            max_length: Maximum context length.

        Returns:
            Formatted context string.
        """

        try:

            # ==================================
            # INPUT VALIDATION
            # ==================================

            if not isinstance(memories, list):

                raise ValueError(
                    "Memories must be a list."
                )


            if (

                not isinstance(max_length, int)

                or isinstance(max_length, bool)

                or max_length < 1

            ):

                raise ValueError(
                    "max_length must be "
                    "a positive integer."
                )


            # ==================================
            # HANDLE EMPTY MEMORIES
            # ==================================

            if not memories:

                return ""


            # ==================================
            # PREPARE CONTEXT HEADER
            # ==================================

            context = (

                DEFAULT_CONTEXT_HEADER

                + "\n"

            )


            # ==================================
            # FORMAT MEMORY ENTRIES
            # ==================================

            formatted_memories = []


            for index, memory in enumerate(
                memories,
                start=1
            ):

                if not isinstance(
                    memory,
                    dict
                ):

                    continue


                content = memory.get(
                    "content",
                    ""
                )


                category = memory.get(
                    "category",
                    "GENERAL"
                )


                if not isinstance(
                    content,
                    str
                ):

                    continue


                content = content.strip()


                if not content:

                    continue


                if not isinstance(
                    category,
                    str
                ):

                    category = "GENERAL"


                category = category.strip()


                formatted_entry = (

                    f"{index}. "

                    f"[{category}] "

                    f"{content}"

                )


                formatted_memories.append(

                    formatted_entry

                )


            # ==================================
            # BUILD FINAL CONTEXT
            # ==================================

            for entry in formatted_memories:

                addition = (

                    entry

                    + "\n"

                )


                if (

                    len(context)

                    + len(addition)

                    > max_length

                ):

                    break


                context += addition


            # ==================================
            # FINAL LENGTH CONTROL
            # ==================================

            if len(context) > max_length:

                context = context[
                    :max_length
                ]


            # ==================================
            # LOGGING
            # ==================================

            self.logger.info(

                "Memory context built. "
                "Context length: %s characters.",

                len(context)

            )


            return context.strip()


        except Exception as error:

            handle_error(

                "MemoryContextBuilder",

                error

            )

            return ""
