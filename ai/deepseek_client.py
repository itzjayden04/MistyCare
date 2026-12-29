
"""
AIstyCARE - DeepSeek AI Client

Provides a dedicated client for communicating
with the DeepSeek API.
"""


import requests

from config import Config

from monitoring.logger import setup_logger

from monitoring.error_handler import handle_error


# ==========================================
# DEEPSEEK AI CLIENT
# ==========================================

class DeepSeekClient:

    """
    Manages communication with DeepSeek API.
    """

    API_BASE_URL = (
        "https://api.deepseek.com"
    )

    CHAT_ENDPOINT = (
        "/chat/completions"
    )

    REQUEST_TIMEOUT = 60


    # ======================================
    # INITIALIZATION
    # ======================================

    def __init__(self):

        self.logger = setup_logger(
            "DeepSeekClient"
        )

        self.session = None

        self.initialized = False

        self.model = (
            Config.DEEPSEEK_MODEL
        )

        # Step-by-step thinking (owner request 2026-12-30). None = the provider's
        # default (DeepSeek thinks unless told not to); False = quicker answers.
        self.thinking = None


    # ======================================
    # INITIALIZE CLIENT
    # ======================================

    def initialize(self):

        """
        Initialize the DeepSeek API client.

        Returns:
            True if initialization succeeds.
            False otherwise.
        """

        try:

            # ==================================
            # API KEY VALIDATION
            # ==================================

            if not Config.DEEPSEEK_API_KEY:

                raise ValueError(

                    "DEEPSEEK_API_KEY "
                    "is not configured."

                )


            # ==================================
            # CREATE HTTP SESSION
            # ==================================

            self.session = (
                requests.Session()
            )


            self.session.headers.update({

                "Authorization": (

                    "Bearer "

                    + Config.DEEPSEEK_API_KEY

                ),

                "Content-Type": (
                    "application/json"
                )

            })


            # ==================================
            # INITIALIZATION STATUS
            # ==================================

            self.initialized = True


            self.logger.info(

                "DeepSeek client initialized. "
                "Model: %s",

                self.model

            )


            return True


        except Exception as error:

            self.initialized = False

            self.session = None


            handle_error(

                "DeepSeekClient",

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
        Send a prompt to DeepSeek and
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

                    "DeepSeek client "
                    "is not initialized."

                )


            # ==================================
            # PROMPT VALIDATION
            # ==================================

            if isinstance(prompt, str):
                prompt = prompt.strip()
                if not prompt:
                    raise ValueError("Prompt cannot be empty.")
                messages = [{"role": "user", "content": prompt}]
            elif isinstance(prompt, list):
                if not prompt:
                    raise ValueError("Messages cannot be empty.")
                messages = []
                for index, item in enumerate(prompt):
                    if not isinstance(item, dict):
                        raise ValueError(f"Message {index} must be a dictionary.")
                    role = item.get("role")
                    content = item.get("content")
                    if role not in {"system", "user", "assistant"}:
                        raise ValueError(f"Message {index} has an invalid role.")
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError(f"Message {index} content must be a non-empty string.")
                    messages.append({"role": role, "content": content.strip()})
                if messages[0]["role"] != "system" or messages[-1]["role"] != "user":
                    raise ValueError("Messages must start with system and end with user.")
            else:
                raise ValueError("Prompt must be a string or a list of chat messages.")


            # ==================================
            # API REQUEST CONFIGURATION
            # ==================================

            payload = {

                "model": self.model,

                "messages": messages,

                "stream": False

            }

            if self.thinking is not None:
                payload["thinking"] = {"type": "enabled" if self.thinking else "disabled"}


            url = (

                self.API_BASE_URL

                + self.CHAT_ENDPOINT

            )


            # ==================================
            # SEND API REQUEST
            # ==================================

            self.logger.info(

                "Sending request to DeepSeek."

            )


            response = (

                self.session.post(

                    url,

                    json=payload,

                    timeout=(
                        self.REQUEST_TIMEOUT
                    )

                )

            )


            # ==================================
            # HTTP ERROR HANDLING
            # ==================================

            response.raise_for_status()


            # ==================================
            # PARSE API RESPONSE
            # ==================================

            response_data = (
                response.json()
            )


            choices = (
                response_data.get(
                    "choices",
                    []
                )
            )


            if not choices:

                raise RuntimeError(

                    "DeepSeek API returned "
                    "no response choices."

                )


            message = (

                choices[0].get(
                    "message",
                    {}
                )

            )


            response_text = (

                message.get(
                    "content"
                )

            )


            # ==================================
            # RESPONSE VALIDATION
            # ==================================

            if not isinstance(
                response_text,
                str
            ):

                raise RuntimeError(

                    "DeepSeek returned "
                    "an invalid response."

                )


            response_text = (
                response_text.strip()
            )


            if not response_text:

                raise RuntimeError(

                    "DeepSeek returned "
                    "an empty response."

                )


            # ==================================
            # SUCCESS RESULT
            # ==================================

            self.logger.info(

                "DeepSeek response "
                "received successfully."

            )


            return {

                "success": True,

                "model": (
                    self.model
                ),

                "response": (
                    response_text
                ),
                "finish_reason": choices[0].get("finish_reason"),
                # The model's own reasoning text: shown live, never stored or spoken.
                "reasoning": message.get("reasoning_content") if isinstance(
                    message.get("reasoning_content"), str) else None,
                "usage": response_data.get("usage")

            }


        except requests.exceptions.Timeout as error:

            handle_error(

                "DeepSeekClient",

                error

            )


            return {

                "success": False,

                "model": (
                    self.model
                ),

                "response": None,

                "error": (
                    "DeepSeek API request "
                    "timed out."
                ),
                "retryable": True

            }


        except requests.exceptions.HTTPError as error:

            status_code = (
                error.response.status_code
                if error.response is not None
                else None
            )


            self.logger.error(
                "DeepSeek API HTTP failure. "

                "Status: %s.",

                status_code

            )


            return {

                "success": False,

                "model": (
                    self.model
                ),

                "response": None,

                "error": (
                    "HTTP "

                    + str(status_code)

                    + ": "

                    + "DeepSeek provider request failed."

                ),
                "retryable": status_code in {408, 425, 429, 500, 502, 503, 504}
            }


        except requests.exceptions.RequestException as error:

            handle_error(

                "DeepSeekClient",

                error

            )


            return {

                "success": False,

                "model": (
                    self.model
                ),

                "response": None,

                "error": "DeepSeek transport request failed.",
                "retryable": isinstance(
                    error,
                    (requests.exceptions.ConnectionError, requests.exceptions.ChunkedEncodingError),
                )

            }


        except Exception as error:

            handle_error(

                "DeepSeekClient",

                error

            )


            return {

                "success": False,

                "model": (
                    self.model
                ),

                "response": None,

                "error": "DeepSeek request could not be completed.",
                "retryable": False

            }


    # ======================================
    # CLIENT STATUS
    # ======================================

    def get_status(self):

        """
        Return DeepSeek client status.
        """

        return {

            "module": (
                "DeepSeekClient"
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
        Release HTTP session resources.
        """

        try:

            if self.session is not None:

                self.session.close()


            self.session = None

            self.initialized = False


            self.logger.info(

                "DeepSeek client shut down."

            )


            return True


        except Exception as error:

            handle_error(

                "DeepSeekClient",

                error

            )


            self.session = None

            self.initialized = False


            return False
