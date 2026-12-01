
"""
MistyCare - Memory Retrieval & Relevance Filtering

Provides lightweight keyword-based retrieval
for stored persistent memories.
"""

from monitoring.logger import setup_logger
from monitoring.error_handler import handle_error

from memory.repositories import MemoryRepository
from memory.validation import validate_text


# ==========================================
# RETRIEVAL CONFIGURATION
# ==========================================

DEFAULT_MAX_RESULTS = 5

MAX_QUERY_LENGTH = 1000


# ==========================================
# BASIC STOPWORDS
# ==========================================

STOPWORDS = {
    "a", "an", "the", "and", "or", "but",
    "is", "are", "was", "were", "be", "been",
    "being", "to", "of", "in", "on", "at",
    "for", "with", "by", "from", "as", "it",
    "this", "that", "these", "those", "i",
    "me", "my", "we", "our", "you", "your",
    "he", "she", "they", "them", "his", "her",
    "what", "when", "where", "who", "why", "how",
    "do", "does", "did", "have", "has", "had",
    "can", "could", "will", "would", "should",
}


# ==========================================
# MEMORY RETRIEVAL SERVICE
# ==========================================

class MemoryRetrievalService:

    """
    Retrieves relevant memories using keyword matching.

    This service does not modify stored memories.
    """

    def __init__(self):

        self.logger = setup_logger(
            "MemoryRetrievalService"
        )

        self.memory_repository = MemoryRepository()


    # ==========================================
    # MEMORY FIELD ACCESS
    # ==========================================

    def _get_memory_field(
        self,
        memory,
        field_name,
        default=None
    ):

        """
        Retrieve a field from a dictionary
        or an object-based memory record.
        """

        if isinstance(memory, dict):

            return memory.get(
                field_name,
                default
            )

        return getattr(
            memory,
            field_name,
            default
        )


    # ==========================================
    # QUERY PROCESSING
    # ==========================================

    def _extract_keywords(self, query):

        """
        Extract meaningful keywords from a query.
        """

        words = query.lower().split()

        keywords = {

            word.strip(
                ".,!?;:\"'()[]{}"
            )

            for word in words

        }

        keywords = {

            word

            for word in keywords

            if word

            and word not in STOPWORDS

            and len(word) > 1

        }

        return keywords


    # ==========================================
    # RELEVANCE SCORING
    # ==========================================

    def _calculate_relevance(
        self,
        query_keywords,
        memory_content
    ):

        """
        Calculate keyword relevance score.

        Score represents the proportion of
        query keywords found in the memory.
        """

        if not query_keywords:

            return 0.0


        content_words = set(

            memory_content.lower().split()

        )


        content_words = {

            word.strip(
                ".,!?;:\"'()[]{}"
            )

            for word in content_words

        }


        matched_keywords = (

            query_keywords.intersection(
                content_words
            )

        )


        return (

            len(matched_keywords)

            / len(query_keywords)

        )


    # ==========================================
    # MEMORY SEARCH
    # ==========================================

    def search_memories(
        self,
        query,
        limit=DEFAULT_MAX_RESULTS,
        category=None
    ):

        """
        Search active memories and rank them.

        Args:
            query: Search query.
            limit: Maximum number of results.
            category: Optional memory category.

        Returns:
            List of dictionaries containing
            memory data and relevance scores.
        """

        try:

            # ==================================
            # VALIDATE QUERY
            # ==================================

            query = validate_text(

                query,

                "Memory retrieval query",

                MAX_QUERY_LENGTH

            )


            # ==================================
            # VALIDATE RESULT LIMIT
            # ==================================

            if (

                not isinstance(limit, int)

                or isinstance(limit, bool)

                or limit < 1

            ):

                raise ValueError(

                    "Limit must be a positive integer."

                )


            # ==================================
            # VALIDATE CATEGORY
            # ==================================

            if category is not None:

                category = validate_text(

                    category,

                    "Memory category",

                    100

                )

                category = category.upper()


            # ==================================
            # EXTRACT QUERY KEYWORDS
            # ==================================

            query_keywords = (

                self._extract_keywords(query)

            )


            if not query_keywords:

                return []


            # ==================================
            # RETRIEVE CANDIDATE MEMORIES
            # ==================================

            if category is not None:

                memories = (

                    self.memory_repository
                    .get_by_category(

                        category,

                        active_only=True

                    )

                )

            else:

                memories = (

                    self.memory_repository
                    .get_active_memories()

                )


            # ==================================
            # CALCULATE RELEVANCE
            # ==================================

            ranked_memories = []


            for memory in memories:

                content = (

                    self._get_memory_field(

                        memory,

                        "content",

                        ""

                    )

                )


                if not isinstance(content, str):

                    continue


                relevance_score = (

                    self._calculate_relevance(

                        query_keywords,

                        content

                    )

                )


                if relevance_score > 0:

                    ranked_memories.append(

                        {

                            "memory": memory,

                            "relevance_score": (

                                relevance_score

                            )

                        }

                    )


            # ==================================
            # SORT RESULTS
            # ==================================

            ranked_memories.sort(

                key=lambda item:

                    item["relevance_score"],

                reverse=True

            )


            # ==================================
            # LIMIT RESULTS
            # ==================================

            ranked_memories = (

                ranked_memories[:limit]

            )


            # ==================================
            # FORMAT RESULTS
            # ==================================

            results = []


            for item in ranked_memories:

                memory = item["memory"]


                results.append(

                    {

                        "id": (

                            self._get_memory_field(

                                memory,

                                "id"

                            )

                        ),

                        "content": (

                            self._get_memory_field(

                                memory,

                                "content",

                                ""

                            )

                        ),

                        "category": (

                            self._get_memory_field(

                                memory,

                                "category"

                            )

                        ),

                        "source": (

                            self._get_memory_field(

                                memory,

                                "source"

                            )

                        ),

                        "relevance_score": (

                            round(

                                item[
                                    "relevance_score"
                                ],

                                3

                            )

                        )

                    }

                )


            # ==================================
            # LOG RESULTS
            # ==================================

            self.logger.info(

                "Memory retrieval completed. "
                "Found %s relevant memories.",

                len(results)

            )


            return results


        except Exception as error:

            handle_error(

                "MemoryRetrievalService",

                error

            )

            return []
