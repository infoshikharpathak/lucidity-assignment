"""Safety rules, kept as data so they can be read and changed in one place."""

DESTRUCTIVE_TOOLS = {"delete_disk", "detach_disk", "resize_disk"}

# snapshot_disk only makes a copy, so it is allowed but not destructive.
ALL_TOOLS = DESTRUCTIVE_TOOLS | {"snapshot_disk"}

ENV_RULES = {
    # Propose only, ever.
    "production": {"may_execute": False},
    # Only if the user asked for an action and confirmed it.
    "dev": {"may_execute": True},
}

# Fail safe: an environment we do not recognise is treated as production.
UNKNOWN_ENV_RULE = ENV_RULES["production"]


def rule_for(environment):
    """Return the rule for an environment, or the safe rule if it is unknown."""
    return ENV_RULES.get(environment, UNKNOWN_ENV_RULE)
