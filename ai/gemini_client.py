
"""
AIstyCARE - Gemini AI Client

Provides a dedicated client for communicating
with Google's Gemini Developer API.
"""


from google import genai

from config import Config

from monitoring.logger import setup_logger

from monitoring.error_handler import handle_error


# ==========================================
# GEMINI AI CLIENT
# ==========================================

class GeminiClient:

    """
    Manages communication with Gemini API.
    """

    def __init__(self):

        self.logger = setup_logger(
            "GeminiClient"
        )

        self.client = None

        self.initialized = False

        self.model = Config.GEMINI_MODEL


    # ======================================
    # INITIALIZE CLIENT
    # ======================================

    def initialize(self):

        """
        Initialize Gemini API client.

        Returns:
            True if initialization succeeds.
            False otherwise.
        """

        try:

            # ==================================
            # API KEY VALIDATION
            # ==================================

            if not Config.GEMINI_API_KEY:

                raise ValueError(

                    "GEMINI_API_KEY is not configured."

                )


            # ==================================
            # CREATE API CLIENT
            # ==================================

            self.client = genai.Client(

                api_key=(
                    Config.GEMINI_API_KEY
                )

            )


            # ==================================
            # INITIALIZATION STATUS
            # ==================================

            self.initialized = True


            self.logger.info(

                "Gemini client initialized. "
                "Model: %s",

                self.model

            )


            return True


        except Exception as error:

            self.initialized = False

            self.client = None


            handle_error(

                "GeminiClient",

                error

            )


            return False


    # ======================================
    # GENERATE RESPONSE
    # ======================================

    def generate_response(
        self,
        prompt
    ):

        """
        Send a prompt to Gemini and
        retrieve a text response.

        Args:
            prompt: Input text.

        Returns:
            Dictionary containing response data.
        """

        try:

            # ==================================
            # CLIENT STATE VALIDATION
            # ==================================

            if not self.initialized:

                raise RuntimeError(

                    "Gemini client is not initialized."

                )


            # ==================================
            # PROMPT VALIDATION
            # ==================================

            if not isinstance(
                prompt,
                str
            ):

                raise ValueError(

                    "Prompt must be a string."

                )


            prompt = prompt.strip()


            if not prompt:

                raise ValueError(

                    "Prompt cannot be empty."

                )


            # ==================================
            # API REQUEST
            # ==================================

            self.logger.info(

                "Sending request to Gemini."

            )


            response = (

                self.client.models
                .generate_content(

                    model=self.model,

                    contents=prompt

                )

            )


            # ==================================
            # RESPONSE EXTRACTION
            # ==================================

            response_text = (
                response.text
            )


            if not response_text:

                raise RuntimeError(

                    "Gemini returned an empty response."

                )


            # ==================================
            # SUCCESS RESULT
            # ==================================

            self.logger.info(

                "Gemini response received successfully."

            )


            return {

                "success": True,

                "model": (
                    self.model
                ),

                "response": (
                    response_text
                )

            }


        except Exception as error:

            handle_error(

                "GeminiClient",

                error

            )


            return {

                "success": False,

                "model": (
                    self.model
                ),

                "response": None,

                "error": str(
                    error
                )

            }


    # ======================================
    # CLIENT STATUS
    # ======================================

    def get_status(self):

        """
        Return Gemini client status.
        """

        return {

            "module": (
                "GeminiClient"
            ),

            "initialized": (
                self.initialized
            ),

            "model": (
                self.model
            )

        }


    # ======================================
    # SHUTDOWN
    # ======================================

    def shutdown(self):

        """
        Release client resources.
        """

        try:

            if self.client is not None:

                self.client.close()


            self.client = None

            self.initialized = False


            self.logger.info(

                "Gemini client shut down."

            )


            return True


        except Exception as error:

            handle_error(

                "GeminiClient",

                error

            )


            self.client = None

            self.initialized = False


            return False
