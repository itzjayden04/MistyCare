# Opt-in topic preferences

Authenticated `GET` and `PUT /api/v1/settings/topic-preferences` manage a persisted profile with an `enabled` flag and topic tags selected from a fixed allowlist: family, health/wellness, hobbies, daily routine, food, music, travel, technology, and general. Enabling the profile requires at least one tag. The dashboard offers the same controls.

When enabled, the conversation engine maps tags through fixed prompt guidance. It does not forward free-form preference memories or topic text. The prompt tells DeepSeek to use the topics only when relevant and treats them as preferences rather than instructions. Reads, saves, and application are recorded as metadata-only profile audit actions. The default is disabled.
