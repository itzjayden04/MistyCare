
"""
MistyCare - Memory Validation

Centralized validation rules for:
- Memory content
- Memory category
- Memory source
- Conversation title
- Message content
"""

# ==========================================
# VALIDATION LIMITS
# ==========================================

MAX_MEMORY_CONTENT_LENGTH = 5000

MAX_CATEGORY_LENGTH = 100

MAX_SOURCE_LENGTH = 100

MAX_CONVERSATION_TITLE_LENGTH = 200

MAX_MESSAGE_LENGTH = 20000


# ==========================================
# VALIDATION FUNCTIONS
# ==========================================

def validate_text(
    value,
    field_name,
    max_length,
    allow_none=False
):

    """
    Validate general text input.

    Returns:
        Validated and trimmed string.
    """

    if value is None:

        if allow_none:

            return None

        raise ValueError(
            f"{field_name} cannot be None."
        )

    if not isinstance(value, str):

        raise ValueError(
            f"{field_name} must be a string."
        )

    value = value.strip()

    if not value:

        raise ValueError(
            f"{field_name} cannot be empty."
        )

    if len(value) > max_length:

        raise ValueError(
            f"{field_name} exceeds maximum length "
            f"of {max_length} characters."
        )

    return value


# ==========================================
# MEMORY CONTENT VALIDATION
# ==========================================

def validate_memory_content(content):

    """
    Validate persistent memory content.
    """

    return validate_text(

        content,

        "Memory content",

        MAX_MEMORY_CONTENT_LENGTH

    )


# ==========================================
# MEMORY CATEGORY VALIDATION
# ==========================================

def validate_memory_category(category):

    """
    Validate and normalize memory category.
    """

    category = validate_text(

        category,

        "Memory category",

        MAX_CATEGORY_LENGTH

    )

    return category.upper()


# ==========================================
# MEMORY SOURCE VALIDATION
# ==========================================

def validate_memory_source(source):

    """
    Validate memory source.

    Source is optional.
    """

    return validate_text(

        source,

        "Memory source",

        MAX_SOURCE_LENGTH,

        allow_none=True

    )


# ==========================================
# CONVERSATION TITLE VALIDATION
# ==========================================

def validate_conversation_title(title):

    """
    Validate conversation title.

    Title is optional.
    """

    if title is None:

        return None

    return validate_text(

        title,

        "Conversation title",

        MAX_CONVERSATION_TITLE_LENGTH

    )


# ==========================================
# MESSAGE CONTENT VALIDATION
# ==========================================

def validate_message_content(content):

    """
    Validate conversation message content.
    """

    return validate_text(

        content,

        "Message content",

        MAX_MESSAGE_LENGTH

    )


# ==========================================
# MESSAGE ROLE VALIDATION
# ==========================================

def validate_message_role(role):

    """
    Validate message role.
    """

    if not isinstance(role, str):

        raise ValueError(
            "Message role must be a string."
        )

    role = role.strip().upper()

    allowed_roles = {

        "USER",

        "ASSISTANT",

        "SYSTEM"

    }

    if role not in allowed_roles:

        raise ValueError(
            "Message role must be USER, ASSISTANT or SYSTEM."
        )

    return role
